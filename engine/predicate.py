"""布尔判定谓词 DSL：解析、求值、错误类型。

catalog/*.json 里的 `criteria` 字段就是本 DSL 的表达式。校验脚本先把表达式
解析成 AST，再对每个缺陷例子的 `facts` 求值，于是「判定条件 → 例子」变成
可执行的机器校验，而不是只能人工阅读的散文。

语法（EBNF）：

    expr     := or_expr
    or_expr  := and_expr { "or" and_expr }
    and_expr := not_expr { "and" not_expr }
    not_expr := [ "not" ] atom
    atom     := "(" expr ")"
              | path ( ("=="|"!="|">="|"<="|">"|"<") literal
                     | "in" "[" literal { "," literal } "]" )
              | path
    path     := ident { "." ident }
    literal  := number | string | true | false

示例：

    impact_area in ['money','authz'] or (functional == 'blocked' and workaround == 'none')
"""

from __future__ import annotations

import re


class PredicateSyntaxError(ValueError):
    """表达式无法解析（拼写、括号、引号、多余记号）。"""


class PredicateEvalError(ValueError):
    """表达式语法正确，但求值失败（字段缺失、类型不匹配、非布尔真值判断）。"""


_TOKEN_RE = re.compile(
    r"\s*(?:"
    r"(?P<op>==|!=|>=|<=|>|<)"
    r"|(?P<number>-?\d+(?:\.\d+)?)"
    r"|(?P<string>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")"
    r"|(?P<ident>[A-Za-z_][A-Za-z0-9_.]*)"
    r"|(?P<punct>[()\[\],])"
    r")"
)

_KEYWORDS = ("and", "or", "not", "in", "true", "false")


def _unescape(text: str) -> str:
    out = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            nxt = text[index + 1]
            out.append({"n": "\n", "t": "\t", "\\": "\\", "'": "'", '"': '"'}.get(nxt, nxt))
            index += 2
        else:
            out.append(char)
            index += 1
    return "".join(out)


def tokenize(text: str):
    """把表达式切成 (kind, value) 记号序列。"""
    if not isinstance(text, str) or not text.strip():
        raise PredicateSyntaxError("表达式为空")
    tokens = []
    pos = 0
    length = len(text)
    while pos < length:
        match = _TOKEN_RE.match(text, pos)
        if match is None:
            if text[pos:].strip() == "":
                break
            raise PredicateSyntaxError(f"位置 {pos} 出现无法识别的记号：{text[pos:pos + 12]!r}")
        pos = match.end()
        kind = match.lastgroup
        raw = match.group(kind)
        if kind == "ident":
            low = raw.lower()
            if low in _KEYWORDS:
                tokens.append(("kw", low))
            else:
                if raw.startswith(".") or raw.endswith(".") or ".." in raw:
                    raise PredicateSyntaxError(f"非法字段路径：{raw!r}")
                tokens.append(("path", raw))
        elif kind == "string":
            tokens.append(("literal", _unescape(raw[1:-1])))
        elif kind == "number":
            tokens.append(("literal", float(raw) if "." in raw else int(raw)))
        elif kind == "op":
            tokens.append(("op", raw))
        else:
            tokens.append(("punct", raw))
    if not tokens:
        raise PredicateSyntaxError("表达式为空")
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def _peek(self, offset=0):
        index = self.pos + offset
        if index >= len(self.tokens):
            return ("eof", None)
        return self.tokens[index]

    def _take(self):
        token = self._peek()
        self.pos += 1
        return token

    def _expect_punct(self, value):
        kind, token_value = self._take()
        if kind != "punct" or token_value != value:
            raise PredicateSyntaxError(f"期望 {value!r}，实际得到 {token_value!r}")

    def parse(self):
        node = self._parse_or()
        if self.pos != len(self.tokens):
            _, value = self._peek()
            raise PredicateSyntaxError(f"表达式末尾有多余记号：{value!r}")
        return node

    def _parse_or(self):
        node = self._parse_and()
        while self._peek() == ("kw", "or"):
            self._take()
            node = ("or", node, self._parse_and())
        return node

    def _parse_and(self):
        node = self._parse_not()
        while self._peek() == ("kw", "and"):
            self._take()
            node = ("and", node, self._parse_not())
        return node

    def _parse_not(self):
        if self._peek() == ("kw", "not"):
            self._take()
            return ("not", self._parse_not())
        return self._parse_atom()

    def _parse_atom(self):
        kind, value = self._peek()
        if kind == "punct" and value == "(":
            self._take()
            node = self._parse_or()
            self._expect_punct(")")
            return node
        if kind == "kw" and value in ("true", "false"):
            self._take()
            return ("const", value == "true")
        if kind != "path":
            raise PredicateSyntaxError(f"期望字段名或括号表达式，实际得到 {value!r}")
        self._take()
        path = value
        next_kind, _ = self._peek()
        if next_kind == "op":
            _, op = self._take()
            literal = self._parse_literal()
            return ("cmp", path, op, literal)
        if self._peek() == ("kw", "in"):
            self._take()
            self._expect_punct("[")
            items = [self._parse_literal()]
            while self._peek() == ("punct", ","):
                self._take()
                items.append(self._parse_literal())
            self._expect_punct("]")
            return ("in", path, tuple(items))
        return ("truthy", path)

    def _parse_literal(self):
        kind, value = self._take()
        if kind == "literal":
            return value
        if kind == "kw" and value in ("true", "false"):
            return value == "true"
        raise PredicateSyntaxError(f"期望字面量（字符串需加引号），实际得到 {value!r}")


_PARSE_CACHE = {}


def parse(text):
    """把表达式解析成 AST；结果按表达式文本缓存。"""
    if not isinstance(text, str):
        raise PredicateSyntaxError(f"表达式必须是字符串，实际为 {type(text).__name__}")
    if text not in _PARSE_CACHE:
        _PARSE_CACHE[text] = _Parser(tokenize(text)).parse()
    return _PARSE_CACHE[text]


def _resolve(path, facts):
    current = facts
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            raise PredicateEvalError(f"事实缺少字段：{path}（在 {part!r} 处断开）")
        current = current[part]
    return current


def _compare(left, op, right, path):
    if isinstance(left, bool) or isinstance(right, bool):
        if op not in ("==", "!="):
            raise PredicateEvalError(f"布尔字段 {path} 只支持 == 与 !=，实际 {op}")
        equal = left == right
        return equal if op == "==" else not equal
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        pass
    elif isinstance(left, str) and isinstance(right, str):
        pass
    else:
        raise PredicateEvalError(f"字段 {path} 的值 {left!r} 与字面量 {right!r} 类型不匹配")
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    if op == ">=":
        return left >= right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    if op == "<":
        return left < right
    raise PredicateEvalError(f"未知比较运算符：{op}")


def evaluate(node, facts):
    """对 AST 求值；facts 为扁平字典，支持点号路径。"""
    tag = node[0]
    if tag == "const":
        return node[1]
    if tag == "or":
        return evaluate(node[1], facts) or evaluate(node[2], facts)
    if tag == "and":
        return evaluate(node[1], facts) and evaluate(node[2], facts)
    if tag == "not":
        return not evaluate(node[1], facts)
    if tag == "truthy":
        value = _resolve(node[1], facts)
        if not isinstance(value, bool):
            raise PredicateEvalError(f"字段 {node[1]} 不是布尔值，不能单独作为条件：{value!r}")
        return value
    if tag == "cmp":
        return _compare(_resolve(node[1], facts), node[2], node[3], node[1])
    if tag == "in":
        return _resolve(node[1], facts) in node[2]
    raise PredicateEvalError(f"未知 AST 节点：{tag}")


def evaluate_text(text, facts):
    """解析并求值一次，供脚本与测试直接调用。"""
    return evaluate(parse(text), facts)


def fields(text_or_node):
    """列出表达式引用到的所有事实字段，用于文档与完整性检查。"""
    node = parse(text_or_node) if isinstance(text_or_node, str) else text_or_node
    found = set()

    def walk(current):
        if current[0] == "not":
            walk(current[1])
        elif current[0] in ("and", "or"):
            walk(current[1])
            walk(current[2])
        elif current[0] in ("cmp", "truthy"):
            found.add(current[1])
        elif current[0] == "in":
            found.add(current[1])

    walk(node)
    return found


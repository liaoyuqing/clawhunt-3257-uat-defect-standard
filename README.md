# 会员空间平台 · UAT 缺陷严重程度与优先级判定标准

把「这条缺陷有多严重、先修哪一个、能不能带缺陷上线」变成**可复算的判定**，而不是评审会上吵出来的结论。

本仓库同时交付两份文档与一套机器清单：判定条件写在 JSON 里，正文的判定表由清单渲染，校验脚本会把每个例子的事实代进去重算等级。改口径必须改清单，手改正文会被判红。

| 交付物 | 位置 | 内容 |
| --- | --- | --- |
| 判定标准正文 | [`docs/defect-severity-standard.md`](docs/defect-severity-standard.md) | 四级严重程度、P0–P3 优先级、8 个虚构例子、6 个边界用例 |
| 阻止上线条件 | [`docs/release-blocking.md`](docs/release-blocking.md) | 五条闸门规则、豁免流程、上线前检查单 |
| 机器可校验清单 | [`catalog/`](catalog) | 严重程度、优先级、闸门规则、边界用例四份 JSON |
| 判定引擎 | [`engine/`](engine) | 谓词求值、定级、优先级、闸门、渲染、反向对照 |
| 命令入口 | [`scripts/`](scripts) | 渲染、校验、单条定级、上线闸门判定 |
| 实跑证据 | [`evidence/`](evidence) | 下面每条命令的真实输出与退出码 |

## 环境与依赖

- Python 3.11+，**只用标准库**，不需要安装任何第三方包；
- 不连接数据库、缓存或外部服务，所有命令离线可跑；
- 在仓库根目录执行下列命令。

## 三步自查

```text
python scripts/render_matrix.py --check
python scripts/validate_catalog.py
python scripts/validate_catalog.py --self-test-negative
```

| 命令 | 检查什么 | 通过时的退出码 |
| --- | --- | --- |
| `render_matrix.py --check` | 正文标记块、生成文件是否与 catalog 渲染结果一致 | 0 |
| `validate_catalog.py` | 四级结构、每级 2 个例子、事实字段、例子等级可复算、优先级关系、闸门规则、正文锚点与表格、凭据与敏感信息卫生 | 0 |
| `validate_catalog.py --self-test-negative` | 15 个故意改坏的样本是否逐个变红（反向对照） | 0 |

单元测试：

```text
python -m unittest discover -s tests -t . -v
```

## 怎么用

### 给一条缺陷定级

```text
python scripts/classify_defect.py --example B1
python scripts/classify_defect.py --facts examples/facts-sample.json
```

`--example` 用 catalog 里的虚构例子自检；`--facts` 读取一个 JSON 文件（六个事实字段），输出严重程度、优先级与命中的判定条件。

### 判断这一版能不能上线

```text
python scripts/gate_check.py --defects examples/open-defects-blocked.json
```

三份样例分别覆盖三种结论：

| 清单 | 内容 | 结论 | 退出码 |
| --- | --- | --- | --- |
| `examples/open-defects-blocked.json` | 阻断级、资金/权限红线、严重级无豁免 | 阻止上线 | 1 |
| `examples/open-defects-allowed.json` | 只剩一般级与轻微级 | 允许上线 | 0 |
| `examples/open-defects-waived.json` | 严重级已取得完整的 7 天豁免材料 | 允许上线 | 0 |

输入格式与输出解读见 [`docs/release-blocking.md`](docs/release-blocking.md) 第 7 节。

## 判定口径速览

严重程度四级，**按顺序求值、首个命中即结论**：

| 级别 | 一句话 |
| --- | --- |
| 阻断 | 资金金额或权限越权、数据丢失/损坏/泄露、核心流程不可用且无绕行 |
| 严重 | 功能不可用但有绕行、需人工修数、结果不对且影响 ≥30 家或落在核心流程与对接 |
| 一般 | 功能可用但结果不对，或报表/性能问题影响 ≥30 家 |
| 轻微 | 功能正确，只是观感、文案、默认值或操作习惯 |

优先级 P0–P3 只在这两级之上叠加**影响会员企业数**（30 家、50 家两个阈值）与**绕行方案完整度**（none / partial / full）；优先级只排序，**不改变严重程度**，也不能让阻断级通过上线闸门。

五条阻止上线规则：B-01 任一未关闭阻断级、B-02 任一未关闭 P0、B-03 严重级影响 ≥30 家且绕行不完整（唯一可豁免，需三条材料且 7 天内修复）、B-04 资金/权限/数据红线、B-05 未关闭一般级超过 15 条。

## 目录结构

```text
.
├── catalog/            四级严重程度、P0–P3、五条闸门规则、六个边界用例（单一事实来源）
├── docs/
│   ├── defect-severity-standard.md   判定标准正文（判定表由 catalog 渲染）
│   ├── release-blocking.md           阻止上线条件与闸门用法
│   └── generated/defect-matrix.md    机器生成的判定矩阵
├── engine/             谓词求值、定级、优先级、闸门、渲染、反向对照
├── examples/           三份可直接运行的未关闭缺陷清单
├── evidence/           每条命令的真实输出与退出码
├── scripts/            渲染、校验、单条定级、闸门判定
└── tests/              unittest：谓词、定级、闸门、正文一致性、反向对照
```

## 数据与合规

- 文档与清单中的会员企业编号（M-014、M-031 等）、缺陷编号（UAT-101 等）、报价金额均为虚构，用于说明判定口径，不对应任何真实企业、真实客户或真实个人信息；
- 仓库不含任何平台凭据、令牌、内网地址或真实提交号；卫生检查（`validate_catalog.py` 内的 `E_SECRET_SCAN`）会扫正文与清单，命中即判红；
- 正文中的命令一律用仓库相对路径，克隆后在根目录直接执行。

## 判定口径变更

1. 改 `catalog/*.json`；
2. `python scripts/render_matrix.py --update` 刷新正文标记块与生成文件；
3. `python scripts/validate_catalog.py` 与 `--self-test-negative` 必须同时通过；
4. 单元测试全绿后再提交。

正文表格带生成标记，手改会与 catalog 漂移，校验直接报 `E_DOC_BLOCK_STALE`。

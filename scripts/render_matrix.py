"""由 catalog 渲染判定表：--update 写入正文标记块与生成文件，--check 只校验。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.catalog import BLOCKING_DOC, MATRIX_DOC, STANDARD_DOC, load_catalog
from engine.render import (
    render_matrix_document,
    stale_blocks,
    update_blocks,
)

STANDARD_BLOCKS = ("severity-table", "priority-table", "matrix-table", "example-table")
RELEASE_BLOCKS = ("blocking-table",)


def main(argv=None):
    parser = argparse.ArgumentParser(description="渲染判定表")
    parser.add_argument("--update", action="store_true", help="写回正文标记块与生成文件")
    parser.add_argument("--check", action="store_true", help="只校验，不写文件")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root)
    catalog = load_catalog(root)
    doc_path = root / STANDARD_DOC
    release_path = root / BLOCKING_DOC
    matrix_path = root / MATRIX_DOC
    doc_text = doc_path.read_text(encoding="utf-8")
    release_text = release_path.read_text(encoding="utf-8")
    if args.update:
        new_text, changed = update_blocks(doc_text, catalog, STANDARD_BLOCKS)
        if changed:
            doc_path.write_text(new_text, encoding="utf-8")
            print(f"[update] 定级正文标记块已更新：{'、'.join(changed)}")
        else:
            print("[update] 定级正文标记块已是最新")
        release_new, release_changed = update_blocks(release_text, catalog, RELEASE_BLOCKS)
        if release_changed:
            release_path.write_text(release_new, encoding="utf-8")
            print(f"[update] 闸门正文标记块已更新：{'、'.join(release_changed)}")
        else:
            print("[update] 闸门正文标记块已是最新")
        matrix_path.parent.mkdir(parents=True, exist_ok=True)
        matrix_path.write_text(render_matrix_document(catalog), encoding="utf-8")
        print(f"[update] 已生成 {MATRIX_DOC}")
        return 0
    stale = stale_blocks(doc_text, catalog, STANDARD_BLOCKS)
    stale += [f"{BLOCKING_DOC}#{name}" for name in stale_blocks(release_text, catalog, RELEASE_BLOCKS)]
    if stale:
        print(f"[check] 正文标记块与 catalog 不一致：{'、'.join(stale)}")
    else:
        print("[check] 正文标记块与 catalog 一致")
    expected = render_matrix_document(catalog)
    if not matrix_path.exists():
        print(f"[check] 缺少生成文件 {MATRIX_DOC}")
        return 1
    if matrix_path.read_text(encoding="utf-8") != expected:
        print(f"[check] 生成文件 {MATRIX_DOC} 与 catalog 不一致")
        return 1
    print(f"[check] 生成文件 {MATRIX_DOC} 与 catalog 一致")
    return 0 if not stale else 1


if __name__ == "__main__":
    sys.exit(main())

"""One-command script to organize workspace materials into 6-step × functional files.

Usage (from 07_新框架_v0/):
    python tools/organize_step_materials.py
    python tools/organize_step_materials.py --workspace workspace --full-excerpt
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from nw.materials.step_organizer import organize_workspace_materials


def main() -> int:
    parser = argparse.ArgumentParser(description='按六步工作流与功能分类整理运行资料（零丢失 + 兜底池 + 分类对账单）')
    parser.add_argument('--workspace', default=str(ROOT / 'workspace'), help='工作区目录（内含 materials/catalog.db）')
    parser.add_argument('--output', default='', help='输出目录（默认 <workspace>/materials_by_step）')
    parser.add_argument('--rules', default='', help='自定义分类规则 JSON 路径（默认 step_material_rules.json）')
    parser.add_argument('--full-excerpt', action='store_true', help='从 catalog.db 读取更完整的原文摘录（耗时略增）')
    args = parser.parse_args()

    ws = Path(args.workspace).resolve()
    out = Path(args.output).resolve() if args.output else None
    rules = Path(args.rules).resolve() if args.rules else None
    report = organize_workspace_materials(
        ws, out, rules_path=rules, include_full_excerpt=args.full_excerpt,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

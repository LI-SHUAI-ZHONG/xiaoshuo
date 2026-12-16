# -*- coding: utf-8 -*-
"""Standalone CLI evaluator for individual Skills and Step Agents (zero API cost).

Examples:
  python tools/run_step_agent_eval.py --audit-skills
  python tools/run_step_agent_eval.py --agent step5 --input payload.json --snapshot-dir out_snap
  python tools/run_step_agent_eval.py --agent step6 --draft ch1.md --pov 林砚 --names 林砚,周长顺,林老栓
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nw.step_agents import build_step_agent_packet, evaluate_review_agent, verify_all_skills_and_agents


def main() -> int:
    parser = argparse.ArgumentParser(description='Single-skill & single-agent isolated evaluator')
    parser.add_argument('--audit-skills', action='store_true', help='Verify all 6 core skills + addons integrity & material bindings')
    parser.add_argument('--agent', type=str, default='', help='Target agent: step1..step6')
    parser.add_argument('--input', type=str, default='', help='JSON payload path for build_step_agent_packet')
    parser.add_argument('--draft', type=str, default='', help='Markdown/text draft path for step6 evaluation')
    parser.add_argument('--pov', type=str, default='', help='POV character name for step6 evaluation')
    parser.add_argument('--names', type=str, default='', help='Comma-separated character names for step6 evaluation')
    parser.add_argument('--person', type=str, default='third_limited', help='Narrative person mode')
    parser.add_argument('--genres', type=str, default='', help='Comma-separated genre IDs (e.g. GENRE_XIANXIA)')
    parser.add_argument('--snapshot-dir', type=str, default='', help='Optional directory to dump transparent prompt snapshot')
    args = parser.parse_args()

    if args.audit_skills:
        report = verify_all_skills_and_agents()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['passed'] else 1

    if args.agent == 'step6' and args.draft:
        text = Path(args.draft).read_text(encoding='utf-8')
        names = [x.strip() for x in args.names.split(',') if x.strip()]
        genres = [x.strip() for x in args.genres.split(',') if x.strip()] or None
        res = evaluate_review_agent(
            text,
            genre_ids=genres,
            narrative_person=args.person,
            pov_name=args.pov,
            character_names=names,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res['passed'] else 2

    if args.agent and args.input:
        payload = json.loads(Path(args.input).read_text(encoding='utf-8'))
        snap = Path(args.snapshot_dir) if args.snapshot_dir else None
        pkt = build_step_agent_packet(args.agent, payload, snapshot_dir=snap)
        print(json.dumps({
            'agent': pkt['agent'],
            'total_chars': pkt['total_chars'],
            'system_chars': len(pkt['system_prompt']),
            'user_chars': len(pkt['user_prompt']),
        }, ensure_ascii=False, indent=2))
        return 0

    parser.print_help()
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""CLI Diagnostic Guard: checks 3-layer Skill integrity, Step 1-4 Story Readiness, and Step 5A Anti-Bloat Slimness.

Usage:
  python tools/check_story_readiness.py --audit-all
  python tools/check_story_readiness.py --scene-json path/to/scene.json [--outline-json path/to/outline.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / 'src') not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / 'src'))

from nw.skill_loader import audit_skill_packages, audit_step5_slimness
from nw.step_agents import audit_story_pipeline_readiness, build_step_agent_packet, verify_all_skills_and_agents


def main() -> int:
    parser = argparse.ArgumentParser(description='Audit Skill packages, Step 1-4 story readiness, and Step 5A slimness budget.')
    parser.add_argument('--audit-all', action='store_true', help='Run Skill integrity audit + default Step 5A slimness check.')
    parser.add_argument('--outline-json', type=str, default='', help='Optional Step 1 outline JSON path.')
    parser.add_argument('--scene-json', type=str, default='', help='Optional Step 4 scene or Step 5 payload JSON path.')
    args = parser.parse_args()

    report: dict[str, object] = {}
    if args.audit_all or (not args.outline_json and not args.scene_json):
        report['skills_and_agents'] = verify_all_skills_and_agents()

    outline_obj = json.loads(Path(args.outline_json).read_text(encoding='utf-8')) if args.outline_json else None
    scene_obj = json.loads(Path(args.scene_json).read_text(encoding='utf-8')) if args.scene_json else None
    if outline_obj is not None or scene_obj is not None:
        raw_scene = scene_obj
        if isinstance(scene_obj, dict) and isinstance(scene_obj.get('items'), list):
            pkt = build_step_agent_packet('step5', scene_obj)
            report['step5_slimness'] = pkt.get('slimness_audit') or audit_step5_slimness(pkt['user_prompt'], system_prompt=pkt['system_prompt'])
            for it in scene_obj['items']:
                if isinstance(it, dict) and str(it.get('source') or '').startswith('scene:'):
                    raw_scene = json.loads(str(it.get('text') or '{}'))
                    break
        report['story_readiness'] = audit_story_pipeline_readiness(
            step1_outline=outline_obj if isinstance(outline_obj, dict) else None,
            step4_scene=raw_scene if isinstance(raw_scene, dict) else None,
        )

    print(json.dumps(report, ensure_ascii=False, indent=2))
    skills_ok = bool(report.get('skills_and_agents', {'passed': True})['passed'])  # type: ignore[index]
    slim_ok = bool(report.get('step5_slimness', {'passed': True})['passed'])  # type: ignore[index]
    return 0 if (skills_ok and slim_ok) else 1


if __name__ == '__main__':
    raise SystemExit(main())

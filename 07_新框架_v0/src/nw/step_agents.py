# -*- coding: utf-8 -*-
"""Dedicated Six-Step Specialist Agent Layer (3-Layer Skill-Driven, Single-Responsibility).

Each step runs as an isolated specialist agent that loads ONLY:
  1. Layer 1: Its own genre-agnostic core Step Skill (`skills/step0X_*/SKILL.md`)
  2. Layer 2: ONLY the current step's production-method slice from the book's matching
     Genre Skill(s) (`skills/genres/*/SKILL.md` — supports multi-genre primary + secondary!)
  3. Layer 3: Orthogonal situational Addons (`skills/addons/*`) ONLY when the current
     chapter actually triggers them (pov_switch / solo_mind / cognitive_shock / confrontation)
  4. Clean upstream artifacts from existing `Store` / `substep_pipeline` / `briefing_compiler`

This ensures NO step ever binds a single novel genre, EVERY step adapts its production method
to the book's actual genre(s), and every Skill or Step Agent can be tested independently.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from nw.skill_loader import (
    STEP_TO_SKILL_ID,
    audit_skill_packages,
    audit_step5_slimness,
    list_optional_skills_catalog,
    load_skill,
    render_fixed_step_skill_block,
    resolve_genre_skills,
    resolve_model_selected_addons,
)


@dataclass(frozen=True)
class StepAgentSpec:
    step_id: str
    skill_id: str
    agent_name: str
    responsibility: str
    supports_pov_addon: bool = False
    supports_situational_addons: bool = False


STEP_AGENTS: dict[str, StepAgentSpec] = {
    'step1': StepAgentSpec('step1', 'step01_outline', '立项总编 Agent', '按本书题材制法定方向、立主角成长弧总轨、写因果书纲与第2步建卡清单'),
    'step2': StepAgentSpec('step2', 'step02_world_cast', '世界与人物架构师 Agent', '按本书题材制法建行动导向世界规则卡、含旧经验底本与弧光的活人档案与真实关系网'),
    'step3': StepAgentSpec('step3', 'step03_volume', '卷纲导演 Agent', '按本书题材制法排本卷主角弧光递进、多样章型节奏与聚焦实事详纲'),
    'step4': StepAgentSpec('step4', 'step04_chapter_card', '单章编剧 Agent', '定视角知情边界、突出主角戏眼与弧光微进、裁剪废戏交干净分场剧本', supports_pov_addon=True, supports_situational_addons=True),
    'step5': StepAgentSpec('step5', 'step05_draft_prose', '正文执笔 Agent', '吃第5步固定技能卡+本书题材执笔片+触发情境包与干净剧本/活人/弧光/尾段，直写正文', supports_pov_addon=True, supports_situational_addons=True),
    'step6': StepAgentSpec('step6', 'step06_review_update', '红笔主编与账房 Agent', '6A按本书题材风味与因果5问定点精修，6B纯客观记账交接下一章', supports_pov_addon=True, supports_situational_addons=False),
}


def _extract_scene_dict(payload: dict[str, Any]) -> dict[str, Any]:
    scene = payload.get('scene') if isinstance(payload.get('scene'), dict) else {}
    if not scene and isinstance(payload.get('items'), list):
        for it in payload['items']:
            if isinstance(it, dict) and str(it.get('source') or '').startswith('scene:'):
                try:
                    scene = json.loads(str(it.get('text') or '{}'))
                except Exception:
                    scene = {}
                break
    return scene


def _extract_genre_routing_signals(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract `(combo_profile, genre_ids, paradigm_id, brief_text)` from any step payload."""
    combo_profile = payload.get('combo_profile') if isinstance(payload.get('combo_profile'), dict) else None
    genre_ids: list[str] = []
    if isinstance(payload.get('genre_ids'), (list, tuple)):
        genre_ids.extend(str(g).strip() for g in payload['genre_ids'] if str(g).strip())
    paradigm_id = str(payload.get('paradigm_id') or '').strip()
    brief_text = str(payload.get('brief_text') or payload.get('author_idea') or '').strip()

    scene = _extract_scene_dict(payload)
    if not paradigm_id and scene.get('paradigm_id'):
        paradigm_id = str(scene.get('paradigm_id') or '').strip()

    # Also inspect `project_card` or `items` (`project_card` / `brief`)
    pc = payload.get('project_card') if isinstance(payload.get('project_card'), dict) else None
    if pc is None and isinstance(payload.get('items'), list):
        for it in payload['items']:
            if not isinstance(it, dict):
                continue
            src = str(it.get('source') or '')
            if src in ('project_card', 'project_card_reference') or src.startswith('project_card:'):
                try:
                    pc = json.loads(str(it.get('text') or '{}'))
                except Exception:
                    pc = None
            elif src == 'brief' and not brief_text:
                try:
                    bobj = json.loads(str(it.get('text') or '{}'))
                    if isinstance(bobj, dict):
                        brief_text = str(bobj.get('text') or bobj.get('idea') or '').strip()
                except Exception:
                    brief_text = str(it.get('text') or '').strip()[:240]

    if isinstance(pc, dict):
        card = pc.get('card') if isinstance(pc.get('card'), dict) else pc
        if combo_profile is None and isinstance(card.get('combo_profile'), dict):
            combo_profile = card['combo_profile']
        if not genre_ids and isinstance(card.get('genres'), list):
            for g in card['genres']:
                if isinstance(g, dict) and g.get('id'):
                    genre_ids.append(str(g['id']).strip())
                elif isinstance(g, str) and g.strip():
                    genre_ids.append(g.strip())
        if not brief_text:
            brief_text = str(card.get('author_idea') or card.get('premise') or '').strip()

    return {
        'combo_profile': combo_profile,
        'genre_ids': genre_ids,
        'paradigm_id': paradigm_id,
        'brief_text': brief_text[:300],
    }


def _needs_pov_addon(payload: dict[str, Any]) -> bool:
    """Mount `addons/pov_switch` ONLY when the chapter actually uses omniscient/secondary POV or person mix."""
    scene = _extract_scene_dict(payload)
    np = str(scene.get('narrative_person') or payload.get('narrative_person') or '').strip().lower()
    if np in ('third_omniscient', 'second'):
        return True
    if scene.get('secondary_pov_beats') or scene.get('person_mix_beats'):
        return True
    for sc in (scene.get('chapter_script') or ()):
        if isinstance(sc, dict):
            m = str(sc.get('scene_pov_mode') or '').strip().lower()
            if m in ('third_omniscient', 'secondary_pov_cut', 'first_insert', 'second_insert'):
                return True
    return False


def get_step_agent(step_or_skill: str) -> StepAgentSpec:
    key = str(step_or_skill or '').strip().lower()
    if key in STEP_AGENTS:
        return STEP_AGENTS[key]
    sid = STEP_TO_SKILL_ID.get(key, key)
    for spec in STEP_AGENTS.values():
        if spec.skill_id == sid:
            return spec
    raise KeyError(f'Unknown step agent: {step_or_skill}')


def build_step_agent_packet(
    step_or_skill: str,
    payload: dict[str, Any],
    *,
    include_pov_addon: bool | None = None,
    explicit_genre_skills: tuple[str, ...] | list[str] | None = None,
    snapshot_dir: Path | None = None,
    skills_root: Path | None = None,
) -> dict[str, Any]:
    """Assemble a transparent, isolated 3-layer Skill prompt packet for ONE specialist step agent."""
    spec = get_step_agent(step_or_skill)
    scene = _extract_scene_dict(payload)
    use_pov = bool(spec.supports_pov_addon and (_needs_pov_addon(payload) if include_pov_addon is None else include_pov_addon))
    # Respect model's own on-demand `selected_skills` choice (0, 1, or multiple) instead of forcing addons!
    addons: list[str] = resolve_model_selected_addons(scene, include_pov=use_pov) if spec.supports_situational_addons else (['pov_switch'] if use_pov else [])

    gsig = _extract_genre_routing_signals(payload)
    if explicit_genre_skills:
        mounted_genres = [str(x).strip() for x in explicit_genre_skills if str(x).strip()][:2]
    else:
        p_gid, s_gids = resolve_genre_skills(
            combo_profile=gsig['combo_profile'],
            genre_ids=gsig['genre_ids'],
            paradigm_id=gsig['paradigm_id'],
            brief_text=gsig['brief_text'],
            skills_root=skills_root,
        )
        mounted_genres = ([p_gid] if p_gid else []) + list(s_gids)

    pkg = load_skill(spec.skill_id, skills_root=skills_root)
    # For Step 5, keep SYSTEM ultra-slim (~320 chars Xingyue heart + ONLY model-selected addons;
    # genre flavor reference already lives concisely in USER Section 4 — zero duplication!).
    if spec.step_id == 'step5':
        skill_block = render_fixed_step_skill_block(
            spec.skill_id,
            include_pov_addon=use_pov,
            addon_ids=['pov_switch'] if use_pov else [],
            explicit_genre_skills=None,
            compact=False,
            skills_root=skills_root,
        )
    else:
        from nw.whitelist_pack import (
            render_hard_constraints_block,
            render_native_reference_catalog,
            render_unified_step_spec,
        )
        skill_block = render_fixed_step_skill_block(
            spec.skill_id,
            include_pov_addon=use_pov,
            addon_ids=addons,
            explicit_genre_skills=mounted_genres or None,
            compact=False,
            skills_root=skills_root,
        )
        unified_blk = render_unified_step_spec(spec.step_id)
        if unified_blk:
            skill_block = skill_block + '\n\n' + unified_blk
        hard_blk = render_hard_constraints_block(spec.step_id)
        if hard_blk:
            skill_block = skill_block + '\n\n' + hard_blk
        if spec.step_id in ('step1', 'step2', 'step3', 'step4', 'step6'):
            native_cat = render_native_reference_catalog(spec.step_id)
            if native_cat:
                skill_block = skill_block + '\n\n' + native_cat
        if spec.step_id == 'step4':
            skill_block = skill_block + '\n\n' + list_optional_skills_catalog(skills_root=skills_root)

    user_prompt = ''
    if spec.step_id == 'step1':
        from nw.substep_pipeline import compile_sub1a_briefing
        user_prompt = compile_sub1a_briefing(payload)
    elif spec.step_id == 'step2':
        from nw.substep_pipeline import compile_sub2a_briefing
        user_prompt = compile_sub2a_briefing(payload)
    elif spec.step_id == 'step3':
        from nw.substep_pipeline import compile_sub3a_briefing
        user_prompt = compile_sub3a_briefing(payload)
    elif spec.step_id == 'step4':
        from nw.substep_pipeline import compile_sub4b_briefing
        user_prompt = compile_sub4b_briefing(payload)
    elif spec.step_id == 'step5':
        from nw.context.briefing_compiler import compile_writer_briefing
        user_prompt = compile_writer_briefing(payload)
    elif spec.step_id == 'step6':
        draft = str(payload.get('draft_prose') or '').strip()
        scene_txt = json.dumps(scene or {}, ensure_ascii=False, indent=2)
        user_prompt = f'## 待审章节卡\n{scene_txt}\n\n## 待审正文\n{draft}'

    from nw.whitelist_pack import resolve_selected_native_cards
    native_cards_mounted = resolve_selected_native_cards(scene) if spec.step_id == 'step5' else []
    slimness = audit_step5_slimness(user_prompt, system_prompt=skill_block) if spec.step_id == 'step5' else None
    packet = {
        'agent': {
            'step_id': spec.step_id,
            'skill_id': spec.skill_id,
            'agent_name': spec.agent_name,
            'responsibility': spec.responsibility,
            'pov_addon_mounted': use_pov,
            'genre_skills_mounted': mounted_genres,
            'addons_mounted': addons,
            'native_cards_mounted': native_cards_mounted,
            'skill_version': pkg['manifest'].get('version'),
        },
        'skill_manifest': pkg['manifest'],
        'system_prompt': skill_block,
        'user_prompt': user_prompt,
        'total_chars': len(skill_block) + len(user_prompt),
        **({'slimness_audit': slimness} if slimness is not None else {}),
    }

    if snapshot_dir is not None:
        sdir = Path(snapshot_dir)
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / f'{spec.step_id}_{spec.skill_id}_prompt.md').write_text(
            f'# {spec.agent_name}（{spec.skill_id} v{pkg["manifest"].get("version")}）输入快照\n\n'
            f'- 挂载题材技能包：`{mounted_genres}`\n'
            f'- 挂载情境专项包：`{addons}`\n\n'
            f'## SYSTEM（3层技能包）\n\n{skill_block}\n\n---\n\n'
            f'## USER（上游编译简报）\n\n{user_prompt}\n',
            encoding='utf-8',
        )
        (sdir / f'{spec.step_id}_manifest_used.json').write_text(
            json.dumps(packet['agent'], ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
    return packet


def evaluate_review_agent(
    draft_text: str,
    *,
    store: Any = None,
    scene_id: str = '',
    genre_ids: list[str] | tuple[str, ...] | None = None,
    narrative_person: str = 'third_limited',
    scene_pov_modes: tuple[str, ...] = (),
    pov_name: str = '',
    character_names: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Run the standalone Step 6 Red-Pen Editor Agent deterministically (zero API calls)."""
    from nw.blind_reader_critic import run_blind_reader_regression_checks
    from nw.five_ring_engine import audit_ring4_crispness_and_dialogue
    from nw.pre_review_gate import run_pre_review_gate

    extra_names = {str(n).strip() for n in character_names if str(n).strip()}
    if pov_name:
        extra_names.add(str(pov_name).strip())

    gate = run_pre_review_gate(
        store,
        scene_id,
        draft_text,
        genre_ids=list(genre_ids) if genre_ids else None,
        extra_canonical_names=extra_names or None,
    )
    blind = run_blind_reader_regression_checks(
        draft_text,
        genre_ids=list(genre_ids) if genre_ids else None,
        narrative_person=narrative_person,
        scene_pov_modes=scene_pov_modes,
        pov_name=pov_name,
    )
    blocking = [i for i in gate.get('issues', ()) if i.get('tier') in ('hard', 'review_required')]
    advisory = [i for i in gate.get('issues', ()) if i.get('tier') not in ('hard', 'review_required')]

    # Reconnect five_ring_engine Ring 4 post-draft checks (post-fact explanation tails,
    # zero-risk chore bloat, hollow adjectives, standup-without-speech, passive look dead-ends).
    seen_codes = {str(i.get('code') or '') for i in blocking + advisory}
    ring4_hits = audit_ring4_crispness_and_dialogue(draft_text)
    for rh in ring4_hits:
        rc = str(rh.get('code') or '')
        if rc in seen_codes:
            continue
        sev = str(rh.get('severity') or 'advisory')
        norm_issue = {
            'code': rc,
            'category': 'ring4_crispness',
            'severity': 'review_required' if sev == 'review' else 'warning',
            'tier': 'review_required' if sev == 'review' else 'advisory',
            'message': str(rh.get('diagnosis') or ''),
            'quote': str(rh.get('excerpt') or ''),
            'paragraph_index': rh.get('paragraph_index'),
            'overridable': True,
        }
        if sev == 'review':
            blocking.append(norm_issue)
        else:
            advisory.append(norm_issue)
        seen_codes.add(rc)

    return {
        'agent': STEP_AGENTS['step6'].agent_name,
        'skill_id': STEP_AGENTS['step6'].skill_id,
        'passed': (not blocking) and bool(blind.get('passed')),
        'blocking_count': len(blocking),
        'advisory_count': len(advisory),
        'blocking_issues': blocking,
        'advisory_issues': advisory,
        'blind_passed': bool(blind.get('passed')),
        'blind_issues': blind.get('issues', []),
        'ring4_checked': True,
    }


def audit_story_pipeline_readiness(
    *,
    step1_outline: dict[str, Any] | None = None,
    step4_scene: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Non-blocking pre-draft diagnostic: checks whether Step 1 / Step 4 actually established a
    gripping selling point / optional golden finger / conflict / protagonist agency / hook / skip_fast
    before wasting a Step 5 draft on a flat pseudo-script. Advisory only — never locks out creative choices!"""
    advisories: list[str] = []
    signals: dict[str, bool] = {}

    if isinstance(step1_outline, dict) and step1_outline:
        s1_blob = json.dumps(step1_outline, ensure_ascii=False)
        has_hook = bool(step1_outline.get('core_selling_point') or step1_outline.get('book_mainline') or any(k in s1_blob for k in ('卖点', '主线', '死局', '危机', '悬念')))
        has_leverage = bool(step1_outline.get('golden_finger') or step1_outline.get('core_leverage') or any(k in s1_blob for k in ('金手指', '系统', '底牌', '异宝', '绝活', '手艺', '破局')))
        signals['step1_has_selling_point_and_mainline'] = has_hook
        signals['step1_has_gold_finger_or_core_leverage'] = has_leverage
        if not has_hook:
            advisories.append('第1步书纲缺少清晰的核心卖点/切身死局或主线方向，开篇可能偏平淡。')
        if not has_leverage:
            advisories.append('第1步书纲未见金手指或主角核心破局底牌（若为无金手指写实题材可忽略，否则建议补清触发与爽感）。')

    if isinstance(step4_scene, dict) and step4_scene:
        s4_blob = json.dumps(step4_scene, ensure_ascii=False)
        has_conflict = bool(step4_scene.get('obstacle_and_reversal') or step4_scene.get('conflict') or any(k in s4_blob for k in ('死局', '阻', '逼', '抢', '压', '拆穿', '反杀', '翻盘', '危机', '对赌', '淘汰', '卡')))
        has_payoff_or_hook = bool(step4_scene.get('chapter_payoff') or step4_scene.get('ending_hook') or any(k in s4_blob for k in ('钩子', '反转', '震', '激活', '突破', '赢', '签', '新危机', '伏笔', '警告')))
        has_craft_ctrl = bool(step4_scene.get('chosen_craft') or step4_scene.get('skip_fast') or any(isinstance(sc, dict) and sc.get('scene_craft') for sc in (step4_scene.get('chapter_script') or ())))
        signals['step4_has_conflict_or_obstacle'] = has_conflict
        signals['step4_has_payoff_or_hook'] = has_payoff_or_hook
        signals['step4_has_craft_or_skip_fast'] = has_craft_ctrl
        if not has_conflict:
            advisories.append('第4步章卡缺少明确的阻力/冲突压迫，直接进第5步容易写出平淡流水账。')
        if not has_payoff_or_hook:
            advisories.append('第4步章卡缺少本章兑现（爽点/破局/金手指亮效）或章尾追读钩子。')
        if not has_craft_ctrl:
            advisories.append('第4步章卡未填写 `chosen_craft` / `skip_fast` / `scene_craft`，建议按本章需要自选拍法与一笔带过清单以防写手堆废描写。')
        _raw_script = step4_scene.get('chapter_script')
        if isinstance(_raw_script, list) and _raw_script:
            from nw.five_ring_engine import prune_chapter_script_chores
            _, _chore_notes = prune_chapter_script_chores(_raw_script)
            signals['step4_zero_risk_chores_clean'] = not bool(_chore_notes)
            if _chore_notes:
                advisories.append('第4步分场存在零风险家务或无用过场（五环剪辑台建议砍除或一句带过）：' + '；'.join(_chore_notes[:2]))

    return {
        'ready': not advisories,
        'signals': signals,
        'advisories': advisories,
    }


OPTIONAL_STEP_AGENTS: dict[str, StepAgentSpec] = {
    'step5b': StepAgentSpec(
        'step5b',
        'step05_draft_prose',
        '星月三问轻检主编 Agent（可选·默认放行）',
        '完全可选的写后轻检：对照星月三问只剃明显的说明书、摄影机空转过场与重复解释，原稿干净直接 PASS_UNTOUCHED 一字不动',
    ),
}

STEP5B_XINGYUE_LIGHT_EDITOR_PROMPT: str = (
    '你是小说【第5B步·星月三问轻检主编（可选·默认放行）】。你不看大纲，只站在挑剔读者角度对照三个问题轻检初稿：\n'
    '1. 有没有退到旁边写“产品说明书”或“摄影机观察报告”的句子？\n'
    '2. 有没有把无阻力位移、穿戴、取物、起居准备写成独立大段，或既不带新信息/新难处/新决定也不带有效蓄压的空转过场？\n'
    '3. 行动和结果已经说透之后，有没有画蛇添足的总结解释尾巴？\n'
    '原则：如果原稿已经身临其境、干净顺口，**直接回复 PASS_UNTOUCHED 一字不动**；'
    '确有上述赘肉时仅做极克制的局部删并（总字数只减不增），完整保护主角感官念头、高危过程、静气留白、人名与活人烟火气。'
)


def build_step5b_light_edit_packet(
    draft_text: str,
    *,
    pov_name: str = '',
    source_names: tuple[str, ...] = (),
    snapshot_dir: Path | None = None,
) -> dict[str, Any]:
    """Build an isolated, OPTIONAL Step 5B light-subtraction packet (defaults to PASS_UNTOUCHED)."""
    from nw.first_principles_compiler import build_step5b_blind_subtraction_messages

    msgs = build_step5b_blind_subtraction_messages(
        draft_text,
        pov_name=pov_name,
        source_names=source_names,
    )
    user_prompt = msgs[-1]['content'] if msgs else draft_text
    spec = OPTIONAL_STEP_AGENTS['step5b']
    packet = {
        'agent': {
            'step_id': spec.step_id,
            'skill_id': spec.skill_id,
            'agent_name': spec.agent_name,
            'responsibility': spec.responsibility,
            'optional': True,
            'default_action': 'PASS_UNTOUCHED',
        },
        'system_prompt': STEP5B_XINGYUE_LIGHT_EDITOR_PROMPT,
        'user_prompt': user_prompt,
        'total_chars': len(STEP5B_XINGYUE_LIGHT_EDITOR_PROMPT) + len(user_prompt),
    }
    if snapshot_dir is not None:
        sdir = Path(snapshot_dir)
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / 'step5b_light_editor_prompt.md').write_text(
            f'# {spec.agent_name} 输入快照\n\n## SYSTEM\n\n{STEP5B_XINGYUE_LIGHT_EDITOR_PROMPT}\n\n---\n\n## USER\n\n{user_prompt}\n',
            encoding='utf-8',
        )
    return packet


def verify_all_skills_and_agents() -> dict[str, Any]:
    """Quick health-check verifying every step agent maps to a valid, audited 3-layer skill hierarchy."""
    audit = audit_skill_packages()
    agent_check = [
        {'step_id': s.step_id, 'skill_id': s.skill_id, 'agent_name': s.agent_name}
        for s in STEP_AGENTS.values()
    ]
    return {
        'passed': audit['passed'] and len(agent_check) == 6,
        'agents': agent_check,
        'skill_audit': audit,
    }

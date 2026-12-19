"""Six-step readable-design-doc workflow engine.

The novel-writing path uses six readable, model-friendly steps:
  1. book_outline       - 定方向、写书纲
  2. story_cards        - 建世界卡和人物卡（含非对称关系与弧光起点）
  3. volume_outline     - 写卷纲（单卷短篇书纲已完整时 0 调用直接沿用）
  4. chapter_card       - 写章节卡（默认整章单场，确有转场才分场；通过后直进写正文）
  5. draft_chapter      - 写正文（按需读取资料库，不强制动作回执）
  6. review_and_update  - 审稿、定稿后更新卡片、续写下一章
"""
from __future__ import annotations

from dataclasses import asdict
from functools import partial
import json
import re
from typing import Any, Callable
from uuid import uuid4

from nw.book_direction_flow import choose_direction
from nw.book_proposal import (
    OUTLINE_REVISION_VERSION, OUTLINE_VERSION, PROPOSAL_STEP, PROPOSAL_VERSION,
    validate_proposal, world_proposal_input,
)
from nw.call_budget import prepare_call
from nw.call_control import model_settings
from nw.cards import _append, _body, card_input_ref, decide_card, read_card
from nw.models import Chapter, Scene
from nw.novel_calls import JobCalls, call_id
from nw.novel_store import JobPaused, Journal
from nw.store import Store, now
from nw.step_materials_reader import step_usage_rules
from nw.story_models import CardRef, StateHead
from nw.story_state import baseline_for, current_head, replay, revision_state, selected_operations, write_revision
from nw.task_models import (
    INITIAL_WORLD_TEXT_VERSION, WORLD_MAP_TEXT_VERSION, WORLD_TEXT_VERSIONS,
    WORLD_SYSTEMS_TEXT_VERSION, WORLD_ROSTER_TEXT_VERSION,
    InputManifest, TaskRequest, canonical, content_sha256,
)
from nw.tasks import freeze_manifest, read_input_manifest
from nw.project_card import author_idea_text
from nw.world_map import (
    DESIGN_STEP, INITIAL_WORLD_PROMPT, INITIAL_WORLD_STEP, build_world_map_prompt,
    compile_initial_world_briefing, WORLD_SYSTEMS_PROMPT, WORLD_SYSTEMS_STEP,
    WORLD_ROSTER_PROMPT, WORLD_ROSTER_STEP, save_world_map, validate_world_text, world_map_payload,
)

WORKFLOW_POLICY = 'readable-six-step-v1'

SIX_STEP_SPECS: tuple[dict[str, str], ...] = (
    {
        'id': 'book_outline',
        'order': '1',
        'title': '1. 立项、世界设计与大纲',
        'deliverable': '全书立项、世界地图、初始设定、题材专属设定、势力与人物分布、全书大纲',
        'detail': '从作者构想和类型流派发展全书立项，依此设计世界，再据完整立项与世界资料创作大纲。',
    },
    {
        'id': 'story_cards',
        'order': '2',
        'title': '2. 建世界卡和人物卡',
        'deliverable': '一组短而具体的设定文本',
        'detail': '世界卡只收会影响故事的规则、地点、资源和权限；人物卡写欲望、处境、非对称关系、知情范围、能力限制、说话与行为习惯、弧光起点。随剧情增补。',
    },
    {
        'id': 'volume_outline',
        'order': '3',
        'title': '3. 卷纲、分章安排与章纲',
        'deliverable': '本卷完整事件、支线归属和逐章经过',
        'detail': '展开全书大纲分给本卷的事件，按转折和节奏分章。章纲写明人物因何采取何种办法、各方反应、结果和后续变化。',
    },
    {
        'id': 'chapter_card',
        'order': '4',
        'title': '4. 视角与分场细纲',
        'deliverable': '供本章写手使用的章节卡',
        'detail': '从本章章纲确定在场人物、视角和知情范围，细化情节的承接、变化、详略和收场。现场描写留给正文。',
    },
    {
        'id': 'draft_chapter',
        'order': '5',
        'title': '5. 写正文',
        'deliverable': '一章完整小说',
        'detail': '写手读取章节卡、相关人物和世界卡、前文及本场可知信息。写到具体段落时按需读取资料库（动作、对白、句式、情感、节奏、范例），自行组织叙事。',
    },
    {
        'id': 'review_and_update',
        'order': '6',
        'title': '6. 审稿、更新、续写',
        'deliverable': '定稿与本章实际发生的变化',
        'detail': '审稿看剧情完成度、人物合理性、知情边界和文字有效性。通过定稿后把实际发生的关系/知情/状态变化更新到相关卡片，自动续写下一章。',
    },
)

STEP_LABELS_ZH: dict[str, str] = {s['id']: s['title'] for s in SIX_STEP_SPECS}


def six_step_overview() -> dict[str, Any]:
    return {
        'policy': WORKFLOW_POLICY,
        'title': '六步可读设计稿写作流程',
        'summary': (
            '前面逐步交付能直接阅读的小说设计稿（立项 → 世界地图设计 → 世界地图 → 世界初始设定 → 题材专属设定 → 势力与人物分布 → 大纲 → 世界卡/人物卡 → 卷纲 → 章纲 → 细纲），'
            '细纲通过后进入正文写作。写作模型按需取用资料库，审稿聚焦剧情、人物、知情边界与文字有效性，'
            '定稿后将实际变化写回卡片并自动续写下一章。'
        ),
        'steps': [dict(s) for s in SIX_STEP_SPECS],
    }


def _active_cards(store: Store, head: StateHead) -> list[dict]:
    snap = revision_state(store, head)
    return [read_card(store, CardRef(row['card_id'], row['version'])) for row in snap['settings']]


def _latest_card_by_kind(cards: list[dict], kind: str) -> dict | None:
    matches = [c for c in cards if c['kind'] == kind]
    return matches[-1] if matches else None


def _next_chapter_index(store: Store, head: StateHead | None = None) -> int:
    if head is not None:
        branch_chapters: list[int] = []
        for card in _active_cards(store, head):
            if card.get('kind') == 'chapter':
                m = re.search(r'(\d+)$', str(card.get('card_id') or ''))
                if m:
                    branch_chapters.append(int(m.group(1)))
        if branch_chapters:
            return max(branch_chapters) + 1
        if head.branch_id != 'main':
            return 1
    chapters = store.list('chapter')
    return (max(c.index for c in chapters) + 1) if chapters else 1


def _next_story_order(store: Store) -> int:
    max_order = 0
    for sc in store.list('scene'):
        try:
            order = int(json.loads(sc.card_json).get('story', {}).get('story_order', 0))
            max_order = max(max_order, order)
        except (ValueError, TypeError):
            pass
    return max_order + 1


_PROSE_KEY_LABELS: dict[str, str] = {
    'pov_scope': '视角范围',
    'protagonist_knows': '主角确知',
    'protagonist_may_infer_but_cannot_confirm': '可推断未坐实',
    'withheld_information': '暂未揭晓',
    'surface_mystery': '表层主线谜题',
    'hidden_truth': '底层真相',
    'core_plot_items': '核心剧情道具',
    'core_advantages': '主角过人之处',
    'payoff_signature': '性格绑定爽感',
    'stage_evolution': '多阶段爽感换挡',
    'leverage_arc': '金手指/核心底牌长线演进',
    'forbidden_ooc_payoff': '防OOC跑偏红线',
    'private_obsession': '核心私欲与执念',
    'signature_means': '惯用手段与真本事',
    'human_complexity': '人性复杂面与体面',
    'defeat_reaction': '失算或绝境时的真实反应',
}


_SEMANTIC_KEY_ORDER: tuple[str, ...] = (
    'core_advantages', '过人亮点', 'signature_edge',
    'payoff_signature', '性格绑定爽感',
    'early_stage', '初段',
    'mid_stage', '中段',
    'strong_stage', '强盛期',
    'stage_evolution', '多阶段爽感换挡',
    'first_chapter_spark', '首章火花',
    'leverage_arc', '条件与上限', '硬代价', '长线演进',
    'forbidden_ooc_payoff', '防跑偏红线',
    'private_obsession', '核心私欲与执念',
    'signature_means', '惯用手段与真本事',
    'human_complexity', '人性复杂面与体面',
    'defeat_reaction', '失算或绝境时的真实反应',
)
_SEMANTIC_KEY_RANK: dict[str, int] = {k: idx for idx, k in enumerate(_SEMANTIC_KEY_ORDER)}


def _nonempty(val: Any, fallback: str = '') -> str:
    """Convert scalar, list, or dict values cleanly to readable Chinese prose (never raw Python repr)."""
    if val is None:
        return fallback
    if isinstance(val, str):
        text = val.strip()
        return text or fallback
    if isinstance(val, list):
        parts = [_nonempty(item) for item in val]
        joined = '；'.join(p for p in parts if p)
        return joined or fallback
    if isinstance(val, dict):
        if not val:
            return fallback
        nm = _nonempty(val.get('name') or val.get('title'))
        desc = _nonempty(val.get('role') or val.get('desc') or val.get('meaning') or val.get('summary') or val.get('text'))
        if nm and desc and len(val) <= 4:
            return f'「{nm}」（{desc}）'
        ordered_items = sorted(
            val.items(),
            key=lambda kv: (_SEMANTIC_KEY_RANK.get(str(kv[0]).strip(), 999), str(kv[0]).strip()),
        )
        parts = []
        for k, v in ordered_items:
            vt = _nonempty(v)
            if not vt:
                continue
            lbl = _PROSE_KEY_LABELS.get(str(k).strip(), str(k).strip())
            parts.append(f'{lbl}：{vt}')
        joined = '；'.join(parts)
        return joined or fallback
    text = str(val).strip()
    return text or fallback


_MODEL_TEXT_META_KEYS = frozenset({
    'id', 'card_id', 'title', 'name', 'visibility', 'single_volume', 'kb_query', 'hint', 'status',
    'version', 'pov', 'characters', 'scene_splits', 'length_plan', 'updated_at_chapter',
})


def _model_text(data: dict, *fields: str) -> str:
    for field in ('text', *fields):
        value = data.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list) and (lines := [part.strip() for part in value if isinstance(part, str) and part.strip()]):
            return '\n'.join(lines)
        if isinstance(value, (dict, list)) and value:
            txt = _nonempty(value)
            if txt:
                return txt
    # Fallback for strong models (e.g. Gemini-4) that return rich nested structured JSON sections
    # instead of flat `text`/`conflict` keys: preserve substantive content rather than rejecting as empty.
    rich_parts: list[str] = []
    for k, v in data.items():
        if str(k).strip() in _MODEL_TEXT_META_KEYS:
            continue
        vt = _nonempty(v)
        if vt:
            lbl = _PROSE_KEY_LABELS.get(str(k).strip(), str(k).strip())
            rich_parts.append(f'{lbl}：{vt}')
    joined = '\n'.join(rich_parts).strip()
    if len(joined) >= 30:
        return joined
    return ''


MAX_PLAN_KB_LOOKUPS = 2

_PLAN_KB_HINT = (
    '\n【按需查库权限】如当前输入里的 step_materials 不够，你需要从本步资料库补查特定规则、人设、结构或伏笔做法，'
    '可先只输出一行 JSON {"kb_query": "检索关键词", "hint": "可选功能分类名"}（最多2次，无需回执）；'
    '否则请直接输出本步最终 JSON 产物。'
)


def _is_plan_kb_query(data: Any) -> bool:
    return isinstance(data, dict) and isinstance(data.get('kb_query'), str) and bool(data['kb_query'].strip())


def _current_chapter_action(detail: Any) -> str:
    """Use the planned onstage events and relationships, excluding future and offstage threads."""
    if not isinstance(detail, dict):
        return ''
    return '\n'.join(str(detail[key]).strip() for key in ('event_progression', 'character_dynamics')
                     if isinstance(detail.get(key), str) and detail[key].strip())


def _revision_source(payload: dict) -> str:
    """Revisions and editorial gates need the submitted draft in either transport."""
    parts = []
    for key, label in (('candidate_book_outline', '全书大纲'),
                       ('candidate_volume_outline', '卷纲与章纲'),
                       ('candidate_detailed_chapters', '本批章纲')):
        if payload.get(key):
            parts.append('## 待核对的' + label + '原稿\n' + canonical(payload[key]))
    if parts and payload.get('substance_issues'):
        parts.append('## 已发现的问题\n' + canonical(payload['substance_issues']))
    return '\n\n'.join(parts)


def _run_json_step(
    calls: JobCalls,
    step_key: str,
    prompt: str,
    user_payload: dict[str, Any],
    validate: Callable[[dict], None],
    prompt_version: str,
    *,
    step_id: str = '',
    max_kb_lookups: int = MAX_PLAN_KB_LOOKUPS,
    briefing_compiler: Callable[[dict[str, Any]], str] | None = None,
    briefing_prefix: str = '',
    include_corpus_refs: bool = True,
    stage_engine: dict[str, Any] | None = None,
    include_stage_handoff: bool = True,
) -> dict:
    from nw.project_card import project_card_reference, reference_combo_id, reference_combo_playbook, reference_genre_ids
    from nw.materials.phase_routes import REFERENCE_READING

    j = calls.journal
    done = j.latest(step_key)
    if done and done['status'] == 'DONE' and isinstance(done.get('output'), dict) and 'parsed' in done['output']:
        if not _is_plan_kb_query(done['output']['parsed']):
            return done['output']['parsed']

    volume_substep = step_id == 'volume_outline' and (
        step_key.endswith(':sub1_story') or 'volume_story_3a' in user_payload or step_key.startswith('sixstep:volume_rolling:')
    )
    base_manifest_id = f'sixstep:{call_id(j.id, step_key, 1)}'
    if j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (base_manifest_id,)).fetchone():
        _, user_payload = read_input_manifest(j.store, base_manifest_id)
    elif prompt_version not in WORLD_TEXT_VERSIONS:
        reference = project_card_reference(j.store)
        if step_id == 'book_outline' and 'project_card_reference' in user_payload:
            reference = user_payload['project_card_reference']
        if reference:
            if volume_substep:
                from nw.substep_pipeline import chapter_outline_project_reference
                user_payload = {**user_payload, 'project_card_reference': chapter_outline_project_reference(reference)}
            else:
                user_payload = {**user_payload, 'project_card_reference': reference}
        prefs_now = _wizard_prefs(j)
        genre_ids = reference_genre_ids(reference) if reference else []
        if not genre_ids:
            genre_ids = list(prefs_now.get('genre_ids') or ())
        combo_id = reference_combo_id(reference) or str(prefs_now.get('combo_id') or '').strip()
        from nw.studio.combo_playbooks import resolve_runtime_combo_playbook
        _brief_hint = ''
        try:
            _brs = j.store.briefs()
            if _brs:
                _brief_hint = ((user_payload.get('brief') or {}).get('text') or author_idea_text(j.store))[:600]
        except Exception:
            _brief_hint = ''
        combo_playbook = resolve_runtime_combo_playbook(reference, prefs_now, brief_text=_brief_hint)
        if not combo_playbook:
            combo_playbook = reference_combo_playbook(reference) or (
                prefs_now.get('combo_playbook') if isinstance(prefs_now.get('combo_playbook'), dict) else None
            )
        if step_id:
            chapter_action = _current_chapter_action(user_payload.get('current_detailed_chapter')) if step_id == 'chapter_card' else ''
            _sub_tag = step_id
            if ':sub1_contract' in step_key:
                _sub_tag = '1A'
            elif step_id == 'book_outline' and ':sub' not in step_key:
                _sub_tag = '1B'
            elif ':sub1_world' in step_key:
                _sub_tag = '2A'
            elif ':sub2_cast' in step_key:
                _sub_tag = '2B'
            elif step_id == 'story_cards' and step_key == 'sixstep:story_cards':
                _sub_tag = '2C' if 'character_cards_2b' in user_payload else 'story_cards'
            elif ':sub1_story' in step_key:
                _sub_tag = '3A'
            elif step_id == 'volume_outline' and step_key.endswith((':unit_1', ':unit')):
                _sub_tag = '3U'
            elif step_key.startswith('sixstep:volume_rolling:'):
                _sub_tag = '3C'
            elif step_id == 'volume_outline' and ':sub' not in step_key:
                _sub_tag = '3B'
            elif ':sub1_director' in step_key:
                _sub_tag = '4A'
            elif step_id == 'chapter_card' and ':sub' not in step_key:
                _sub_tag = '4B'
            selected = ((reference or {}).get('card') or {}).get('combo_profile') or prefs_now.get('combo_profile') or {}
            if isinstance(selected, dict) and selected.get('label') and selected.get('main_type'):
                # The studio's legacy scopes index broad parent categories only.
                user_payload.pop('genre_scope', None)
            if _sub_tag in ('2A', '2B', '2C', '3A', '3U', '3B', '3C', '4A', '4B') and isinstance(selected, dict) and selected.get('label'):
                # Use this book's interpretation of the combination, not one
                # independent plot engine per genre in the old taxonomy.
                guidance = '本书流派组合　' + str(selected['label'])
                if _sub_tag in ('2C', '3B', '3C', '3U'):
                    if premise := (user_payload.get('book_outline') or {}).get('combo_design_blueprint'):
                        guidance += '\n' + str(premise)
                user_payload = {**user_payload, 'combo_playbook_guidance': guidance}
            elif combo_playbook:
                from nw.studio.combo_playbooks import format_playbook_for_step
                _ch_idx = int(user_payload.get('chapter_index') or 1)
                _ctx_bits: list[str] = []
                for _ck in ('chapter_detail', 'detailed_chapter', 'chapter_outline', 'director_plan'):
                    _cv = user_payload.get(_ck)
                    if isinstance(_cv, dict):
                        _ctx_bits.append(' '.join(str(v) for v in _cv.values() if isinstance(v, str))[:700])
                    elif isinstance(_cv, str) and _cv.strip():
                        _ctx_bits.append(_cv[:700])
                if not _ctx_bits:
                    _vb = user_payload.get('volume_outline')
                    if isinstance(_vb, dict):
                        for _dc in (_vb.get('detailed_chapters') or ()):
                            if isinstance(_dc, dict) and int(_dc.get('chapter_index') or _dc.get('chapter') or 0) == _ch_idx:
                                _ctx_bits.append(' '.join(str(v) for v in _dc.values() if isinstance(v, str))[:700])
                                break
                _ctx_blob = (chapter_action or ' '.join(_ctx_bits))[:1200]
                if pb_txt := format_playbook_for_step(
                    combo_playbook,
                    step_id,
                    stage_engine=stage_engine,
                    context_text=_ctx_blob,
                    chapter_index=_ch_idx,
                    substep=_sub_tag,
                ):
                    user_payload = {**user_payload, 'combo_playbook_guidance': pb_txt}
            # Precision 35-Genre Knowledge Base bridge (v6.8): wire world/cast/plot/execution genre KBs into Steps 1-4!
            try:
                from nw.genre_kb_bridge import build_step_genre_kb_packet
                _cp_kb = (
                    (reference.get('card') or {}).get('combo_profile')
                    if isinstance(reference, dict)
                    else prefs_now.get('combo_profile')
                )
                _gkb_pkt = build_step_genre_kb_packet(
                    j.store.directory.parent,
                    step_id,
                    genre_ids,
                    combo_profile=_cp_kb if isinstance(_cp_kb, dict) else None,
                    combo_id=combo_id,
                    brief_text=_brief_hint,
                    substep=_sub_tag,
                    use_book_selection=True,
                )
                if _gkb_pkt.get('prompt_block'):
                    user_payload = {**user_payload, 'genre_kb_guidance': _gkb_pkt['prompt_block']}
            except Exception:
                pass
            # Four-platform writing-step channel routing (Fanqie default / Qidian / Jinjiang / Qimao)
            try:
                from nw.platform_channels import format_platform_step_guidance, normalize_platform_channel
                from nw.project_card import reference_platform_channel
                _plat_ch = reference_platform_channel(reference) if reference else normalize_platform_channel(
                    prefs_now.get('platform_channel') or prefs_now.get('platform')
                )
                _sub_p = ''
                if ':sub1_contract' in step_key:
                    _sub_p = '1A'
                elif step_id == 'book_outline' and ':sub' not in step_key:
                    _sub_p = '1B'
                elif ':sub1_world' in step_key:
                    _sub_p = '2A'
                elif ':sub2_cast' in step_key:
                    _sub_p = '2B'
                elif step_id == 'story_cards' and step_key == 'sixstep:story_cards':
                    _sub_p = '2C' if 'character_cards_2b' in user_payload else ''
                elif ':sub1_story' in step_key:
                    _sub_p = '3A'
                elif step_id == 'volume_outline' and step_key.endswith((':unit_1', ':unit')):
                    _sub_p = '3U'
                elif step_key.startswith('sixstep:volume_rolling:'):
                    _sub_p = '3C'
                elif step_id == 'volume_outline' and ':sub' not in step_key:
                    _sub_p = '3B'
                elif ':sub1_director' in step_key:
                    _sub_p = '4A'
                elif step_id == 'chapter_card' and ':sub' not in step_key:
                    _sub_p = '4B'
                user_payload = {**user_payload, 'platform_channel': _plat_ch}
                if _plat_txt := format_platform_step_guidance(_plat_ch, step_id, substep=_sub_p):
                    user_payload = {**user_payload, 'platform_step_guidance': _plat_txt}
            except Exception:
                pass
            if include_corpus_refs:
                from nw.production_methods.sources import step_deconstruct_references, step_method_references
                methods = step_method_references(j.store.directory.parent, step_id, genre_ids, combo_id=combo_id or None)
                if methods:
                    user_payload = {**user_payload, 'corpus_method_references': methods}
                decon_refs = step_deconstruct_references(j.store.directory.parent, step_id, genre_ids,
                                                        combo_id=combo_id or None, query_text=chapter_action)
                if decon_refs:
                    user_payload = {**user_payload, 'deconstruct_method_references': decon_refs}

    from nw.context.briefing_compiler import should_use_natural_briefing
    from nw.context.stage_briefings import compile_plan_briefing
    use_natural = (bool(step_id) or briefing_compiler is not None) and should_use_natural_briefing(
        calls.provider.name, calls.config, store=j.store,
    )
    collab_header = ''
    # Specific steps already describe their own deliverable. A broad phase header
    # would ask 1A to write 1B's volume roadmap and 2A to design the cast.
    if (use_natural and step_id and include_stage_handoff and not volume_substep
            and briefing_compiler is None and not briefing_prefix):
        from nw.studio.combo_playbooks import format_pipeline_collab_header
        collab_header = format_pipeline_collab_header(step_id)
    if (prompt_version in WORLD_TEXT_VERSIONS or prompt_version == PROPOSAL_VERSION) and briefing_compiler is not None:
        user_content = briefing_compiler(user_payload)
    elif use_natural:
        compiled = briefing_compiler(user_payload) if briefing_compiler is not None else compile_plan_briefing(step_id, user_payload)
        if original := _revision_source(user_payload):
            compiled = original if ':stress_gate:' in step_key else compiled + '\n\n' + original
        user_content = (briefing_prefix.strip() + '\n\n' + compiled) if briefing_prefix.strip() else compiled
        user_content += (
            '\n\n【严格输出格式要求】请直接输出单个合法 JSON 对象（以 `{` 开头、以 `}` 结尾），'
            '严格沿用系统提示中指定的顶层字段名（勿擅自包裹外层壳键或改写键名），'
            '不输出 Markdown 标题、分节报告或额外解释文字。'
        )
    elif step_id == 'volume_outline' and step_key.endswith(':sub1_story'):
        from nw.substep_pipeline import compile_sub3a_briefing
        user_content = canonical({'volume_index': user_payload.get('volume_index'), 'volume_brief': compile_sub3a_briefing(user_payload)})
    elif (step_id == 'chapter_card' and step_key == f"sixstep:chapter_card:{user_payload.get('chapter_index')}"
          and isinstance(detail := user_payload.get('current_detailed_chapter'), dict) and detail.get('event_progression')):
        # Keep the JSON transport for this mode, with the same approved chapter
        # scope. The full world cards stay server-side for an explicit lookup.
        from nw.substep_pipeline import compile_sub4b_briefing
        user_content = canonical({'chapter_index': user_payload['chapter_index'], 'director': briefing_prefix,
                                  'chapter_brief': compile_sub4b_briefing(user_payload)})
    else:
        if step_id == 'book_outline' or prompt_version == 'sixstep-story-cards-2a-v1':
            user_content = canonical(user_payload)
        else:
            from nw.world_design import local_world_sections, without_world_documents

            scoped = without_world_documents(user_payload)
            if prompt_version in ('sixstep-story-cards-2b-v1', 'sixstep-volume-unlock-2v-v1'):
                refs = local_world_sections(
                    user_payload.get('book_outline'), int(user_payload.get('volume_index') or 1),
                    local_cards=user_payload.get('world_cards_2a') or (),
                )
                if refs:
                    scoped['local_world_reference'] = '\n'.join(refs)
            user_content = canonical(scoped)
    frozen_request = (done or {}).get('input', {}).get('request')
    sys_content = prompt if prompt_version in WORLD_TEXT_VERSIONS else (
        (collab_header + '\n\n' if collab_header else '')
        + REFERENCE_READING + '\n' + prompt + (_PLAN_KB_HINT.replace('最多2次', f'最多{max_kb_lookups}次') if max_kb_lookups else '')
    )
    messages: list[dict[str, str]] = frozen_request['payload']['messages'] if frozen_request else [
        {'role': 'system', 'content': sys_content},
        {'role': 'user', 'content': user_content},
    ]

    for lookup_round in range(max_kb_lookups + 1):
        round_key = step_key if lookup_round == 0 else f'{step_key}:kb{lookup_round}'
        allow_lookup = bool(step_id) and lookup_round < max_kb_lookups

        def _round_validate(data: dict, _allow: bool = allow_lookup) -> None:
            if _allow and _is_plan_kb_query(data):
                return
            try:
                validate(data)
            except ValueError as exc:
                raise ValueError(f'MATERIAL_STAGE: {exc}') from exc

        def prepare(_msgs: list[dict[str, str]] = list(messages), _rkey: str = round_key, _r: int = lookup_round) -> TaskRequest:
            j.check_active(_rkey)
            base_params = dict(calls.config.params or {})
            params, _ = prepare_call(
                j.store, j.id, calls.provider.name, base_params, _msgs,
                context_window_tokens=getattr(calls.config, 'context_window_tokens', None),
            )
            ident = call_id(j.id, _rkey, 1)
            manifest_id = f'sixstep:{ident}'
            frozen_pkg = {**user_payload, 'kb_lookup_round': _r} if _r > 0 else user_payload
            manifest = InputManifest(
                manifest_id, 'material_work',
                model_settings(calls.provider, calls.config.model, params, prompt_version),
                content_sha256(frozen_pkg),
                branch_id=j.head.branch_id,
                state_revision=j.head.revision,
                story_order=0,
                disclosure_order=(0, 0, 0),
                novel_job_id=j.id,
            )
            if not j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (manifest_id,)).fetchone():
                freeze_manifest(j.store, manifest, frozen_pkg)
            return TaskRequest(ident, j.store.project().id, 'material_work', manifest_id, {'messages': _msgs}, j.id)

        fix_key = f'{round_key}:jsonfix'
        existing_fix = j.latest(fix_key)
        if existing_fix is not None and existing_fix['status'] == 'DONE':
            # Reuse the already-completed jsonfix result instead of re-executing the failed base step on resume.
            result = calls.task(fix_key, lambda _m=messages, _fk=fix_key, _r=lookup_round: prepare(_m, _fk, _r), _round_validate)
        else:
            try:
                result = calls.task(round_key, prepare, _round_validate)
            except JobPaused as pause_exc:
                reason_txt = str(pause_exc)
                can_json_repair = (
                    prompt_version not in WORLD_TEXT_VERSIONS and calls.provider.name != 'fake'
                    and ('FINISHED/INVALID' in reason_txt or 'MATERIAL_STAGE:' in reason_txt)
                )
                if not can_json_repair:
                    raise
                bad_out = ''
                try:
                    tid = (pause_exc.outputs or {}).get('task_id')
                    if tid:
                        trow = j.store.connection.execute(
                            'SELECT output_text_json FROM task_calls WHERE id=?', (tid,)
                        ).fetchone()
                        if trow and trow[0]:
                            bad_out = str(json.loads(trow[0]) or '')
                except Exception:
                    bad_out = ''
                # Never feed leaked English reasoning/CoT back as an `assistant` turn: it traps thinking models in a loop.
                if bad_out:
                    ascii_alpha = sum(1 for ch in bad_out if 'A' <= ch <= 'Z' or 'a' <= ch <= 'z')
                    if '{' not in bad_out and ascii_alpha > len(bad_out) * 0.45:
                        bad_out = ''
                fix_directive = (
                    f'上次输出未通过结构化校验（{reason_txt[:220]}）。'
                    '请**直接输出单个合法 JSON 对象**'
                    '（必须以 `{` 开头、以 `}` 结尾，严禁输出英文思考过程、Markdown 标题、代码块外说明或多余文本），'
                    '并确保所有必填字段齐全且通过校验。'
                )
                if bad_out:
                    fix_msgs = [
                        *messages,
                        {'role': 'assistant', 'content': bad_out},
                        {'role': 'user', 'content': '保留已成立的内容，按校验信息修复原稿。' + fix_directive},
                    ]
                else:
                    fix_msgs = [dict(m) for m in messages]
                    if fix_msgs and fix_msgs[-1].get('role') == 'user':
                        fix_msgs[-1]['content'] = str(fix_msgs[-1].get('content') or '') + '\n\n【严格 JSON 纠偏】' + fix_directive
                    else:
                        fix_msgs.append({'role': 'user', 'content': fix_directive})
                result = calls.task(
                    fix_key,
                    lambda _m=fix_msgs, _fk=fix_key, _r=lookup_round: prepare(_m, _fk, _r),
                    _round_validate,
                )
        parsed = result.parsed
        if not (allow_lookup and _is_plan_kb_query(parsed)):
            return parsed

        messages = j.latest(round_key)['input']['request']['payload']['messages']
        q = str(parsed['kb_query']).strip()
        if (step_id == 'chapter_card' or (step_id == 'volume_outline' and step_key.endswith(':sub1_story'))) and 'world_card' in parsed:
            from nw.substep_pipeline import lookup_chapter_world_condition
            if step_id == 'volume_outline' and parsed.get('world_card') == 'book_outline':
                from nw.substep_pipeline import lookup_volume_book_condition
                answer = lookup_volume_book_condition(user_payload, parsed)
            else:
                answer = lookup_chapter_world_condition(user_payload, parsed)
            messages = [*messages, {'role': 'assistant', 'content': canonical(parsed)},
                        {'role': 'user', 'content': answer}]
            continue
        hint = str(parsed.get('hint') or '').strip()
        from nw.step_materials_reader import retrieve_step_materials
        _kb_prefs = _wizard_prefs(j)
        _kb_ref = project_card_reference(j.store)
        _kb_genres = reference_genre_ids(_kb_ref) if _kb_ref else list(_kb_prefs.get('genre_ids') or ())
        _kb_cp = (_kb_ref.get('card') or {}).get('combo_profile') if isinstance(_kb_ref, dict) else _kb_prefs.get('combo_profile')
        items = retrieve_step_materials(
            j.store.directory.parent,
            step_id,
            q,
            functional_hint=hint,
            limit=4,
            test_mode=j.store.test_mode,
            purify=True, for_author=True,
            genre_ids=_kb_genres,
            combo_profile=_kb_cp if isinstance(_kb_cp, dict) else None,
        )
        if items:
            lines = [f'以下是本步资料库中与「{q}」相关的参考条目（自由取用，无需回执）：']
            for idx, item in enumerate(items, 1):
                lines.append(f'{idx}. 【{item["key"]} · {item.get("source_file", "")}】{item["excerpt"]}')
            lines.append('\n请结合上述参考直接输出本步最终 JSON 产物。')
            reply = '\n'.join(lines)
        else:
            reply = f'资料库未检出与「{q}」直接相关的条目。请直接按已有上下文输出本步最终 JSON 产物。'
        messages = [
            *messages,
            {'role': 'assistant', 'content': canonical(parsed)},
            {'role': 'user', 'content': reply},
        ]

    raise ValueError(f'Step {step_key} exceeded max on-demand KB lookup rounds')


def _saved_design(journal: Journal, phase: str) -> tuple[list[dict], list[dict]] | None:
    row = journal.store.connection.execute(
        "SELECT output_json FROM novel_steps WHERE job_id=? AND step_key=? AND status='DONE'",
        (journal.id, f'sixstep_saved:{phase}'),
    ).fetchone()
    if row is None:
        return None
    saved = json.loads(row[0])
    journal.head = StateHead(**saved['head'])
    refs = saved['cards']
    cards = [read_card(journal.store, CardRef(ref['card_id'], ref['version'])) for ref in refs]
    return cards, saved['chapters']


def _commit_cards_to_branch(
    journal: Journal,
    phase: str,
    card_specs: list[tuple[str, str, dict]],
    reason: str,
    *,
    chapter_materialization: dict | None = None,
    proposal_tag: str = 'sixstep',
) -> tuple[list[dict], list[dict]]:
    """Persist new/updated readable cards and advance the branch revision atomically."""
    store = journal.store
    key = f'sixstep_saved:{phase}'
    approvals: list[dict] = []
    saved_cards: list[dict] = []
    chapters_out: list[dict] = []

    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        journal.check_active(key, check_head=False)
        head = current_head(store, journal.head.branch_id)
        snap = revision_state(store, head)
        settings = list(snap['settings'])
        active = {row['card_id']: row for row in settings}
        specs = [(ident, kind, _body(kind, body)) for ident, kind, body in card_specs]
        # Existing six-step jobs can have committed cards from before save checkpoints.
        if head != journal.head:
            commits = store.connection.execute(
                'SELECT id FROM story_commits WHERE branch_id=? AND revision>?',
                (head.branch_id, journal.head.revision),
            ).fetchall()
            legacy = commits and all(re.fullmatch(r'sixstep-[\w-]+:[0-9a-f]{12}', row['id']) for row in commits)
            if legacy and chapter_materialization is None:
                saved_cards = [read_card(store, CardRef(ident, active[ident]['version']))
                               for ident, _, _ in specs if ident in active]
                if len(saved_cards) == len(specs) and all(
                        card['status'] == 'approved' and card['kind'] == kind and card['body'] == body
                        for card, (_, kind, body) in zip(saved_cards, specs, strict=True)):
                    journal.head = head
                    return saved_cards, chapters_out
            journal.check_active(key)

        for card_id, kind, body in specs:
            current = active.get(card_id)
            if current is not None and chapter_materialization is None:
                card = read_card(store, CardRef(card_id, current['version']))
                if card['status'] == 'approved' and card['kind'] == kind and card['body'] == body:
                    saved_cards.append(card)
                    continue
            row = store.connection.execute(
                'SELECT MAX(version) FROM cards WHERE card_id=?', (card_id,)
            ).fetchone()
            expected_v = row[0] if row and row[0] is not None else None
            ref = _append(store, {
                'card_id': card_id,
                'kind': kind,
                'origin': 'model',
                'body': body,
                'source_refs': [],
            }, expected_v)
            dec_id = uuid4().hex
            store.connection.execute(
                'INSERT INTO card_decisions VALUES (?,?,?,?,?,?)',
                (dec_id, ref.card_id, ref.version, 'approved', reason, now()),
            )
            entry = {'card_id': ref.card_id, 'version': ref.version, 'decision_id': dec_id}
            # Replace older version of the same card_id in active settings.
            settings = [s for s in settings if s['card_id'] != ref.card_id]
            settings.append(entry)
            approvals.append(entry)
            saved_cards.append(read_card(store, ref))

        if chapter_materialization is not None:
            project = store.project()
            ch_index = int(chapter_materialization['chapter_index'])
            ch_title = chapter_materialization['chapter_title']
            existing_ch = next((c for c in store.list('chapter') if c.index == ch_index), None)
            if existing_ch is None:
                store._invalidate_outline()
                chapter_row = store._insert('chapter', Chapter(uuid4().hex, project.id, ch_index, ch_title))
            else:
                chapter_row = existing_ch
            existing_sc = {(s.chapter_id, s.index) for s in store.list('scene')}
            ch_entry = {'chapter_id': chapter_row.id, 'index': chapter_row.index, 'scenes': []}
            for sc_spec in chapter_materialization['scenes']:
                sc_idx = int(sc_spec['index'])
                if (chapter_row.id, sc_idx) in existing_sc:
                    continue
                binding = {
                    'scene_ref': {'card_id': sc_spec['card_id'], 'version': sc_spec['version']},
                    'story_order': int(sc_spec['story_order']),
                }
                sc_payload = {'story': binding, 'workflow': WORKFLOW_POLICY}
                sc_row = store._insert('scene', Scene(uuid4().hex, chapter_row.id, sc_idx, canonical(sc_payload)))
                ch_entry['scenes'].append({'scene_id': sc_row.id, 'index': sc_row.index, **binding})
            chapters_out.append(ch_entry)

        next_head = head
        if approvals or chapters_out:
            snap['settings'] = settings
            next_head = StateHead(head.branch_id, head.revision + 1)
            commit_id = f'{proposal_tag}:{journal.id}'
            payload = {'approvals': approvals, 'chapters': chapters_out, 'workflow': WORKFLOW_POLICY}
            write_revision(store, next_head, head.revision, commit_id, content_sha256(payload), snap)
        saved = {'head': asdict(next_head), 'chapters': chapters_out,
                 'cards': [{k: card[k] for k in ('card_id', 'version')} for card in saved_cards]}
        store.connection.execute("""INSERT INTO novel_steps
            (job_id,step_key,attempt,status,input_json,output_json) VALUES (?,?,1,'DONE','{}',?)""",
                                 (journal.id, key, canonical(saved)))

    journal.head = next_head
    return saved_cards, chapters_out


# ── Step 1: 定方向、写书纲 ─────────────────────────────────────────────────

BOOK_OUTLINE_PROMPT = (
    '沿作者已选方向原文和本书构想，写一份能交给下一步继续制作的书纲。'
    '写清主要人物想要什么、冲突从哪里来、局面怎样转折，以及关键选择、代价和结尾的回应。'
    '按题材决定哪些世界规则和人物对剧情必要。适用时说明开篇如何由小及大、读者会期待什么，'
    '以及特殊能力的使用条件和代价。'
    '以 JSON 对象交付，可直接用 {"title":"书名","text":"书纲文本"}。'
    '单卷且书纲已经讲清全卷推进时，可附 single_volume=true，由客户端直接沿用。'
)


def _validate_book_outline(data: dict) -> None:
    if not isinstance(data, dict) or not _model_text(data, 'protagonist_want', 'conflict', 'key_turns',
                                                     'choice', 'cost', 'consequence', 'ending_direction'):
        raise ValueError('请交付有实际故事内容的书纲，可用正文式 text 描述')
    # Catch genuinely obscure/rare character names at Step 1B before book_outline locks them downstream.
    declared_names: list[str] = []
    if isinstance(data.get('protagonist'), dict) and data['protagonist'].get('name'):
        declared_names.append(str(data['protagonist']['name']).strip())
    if data.get('protagonist_name'):
        declared_names.append(str(data['protagonist_name']).strip())
    for list_key in ('core_cast', 'characters', 'key_cast', 'antagonists', 'supporting_cast'):
        for row in (data.get(list_key) or ()):
            if isinstance(row, dict) and row.get('name'):
                declared_names.append(str(row['name']).strip())
    if declared_names:
        from nw.genre_kb_bridge import detect_rare_obscure_chars
        bad_names: list[str] = []
        for nm in dict.fromkeys(n for n in declared_names if n):
            rep = detect_rare_obscure_chars(nm)
            if rep.get('rare_chars'):
                bad_names.append(f"「{nm}」含「{'、'.join(rep['rare_chars'])}」")
        if bad_names:
            raise ValueError(f"书纲角色命名含生僻/冷门字：{'；'.join(bad_names)}，请改用清亮顺口的一级常用汉字。")


def _wizard_prefs(journal: Journal) -> dict[str, Any]:
    req = getattr(journal, 'request', None) or {}
    gov = req.get('governance_inputs') or {}
    prefs = gov.get('wizard_preferences')
    return dict(prefs) if isinstance(prefs, dict) else {}


def _studio_signals(journal: Journal, step_id: str) -> dict[str, Any]:
    req = getattr(journal, 'request', None) or {}
    gov = req.get('governance_inputs') or {}
    sig = gov.get('studio_signals') if isinstance(gov.get('studio_signals'), dict) else {}
    out: dict[str, Any] = {}
    scopes = sig.get('genre_scope_by_step') or gov.get('genre_scope_by_step')
    if isinstance(scopes, dict) and scopes.get(step_id):
        out['genre_scope'] = scopes[step_id]
    if step_id == 'volume_outline':
        if guard := (sig.get('signal_vs_spoiler_guard') or gov.get('signal_vs_spoiler_guard')):
            out['signal_vs_spoiler_guard'] = guard
        if opp := (sig.get('foreshadowing_opportunities') or gov.get('foreshadowing_opportunities')):
            out['foreshadowing_opportunities'] = opp
    if step_id == 'chapter_card':
        if corr := (sig.get('serial_health_corrections') or gov.get('serial_health_corrections')):
            out['serial_health_corrections'] = corr
        if guard := (sig.get('signal_vs_spoiler_guard') or gov.get('signal_vs_spoiler_guard')):
            out['signal_vs_spoiler_guard'] = guard
        if fc := (sig.get('adopted_forecast_plan') or gov.get('adopted_forecast_plan')):
            out['adopted_forecast_plan'] = fc
    return out


def _load_craft_specs(journal: Journal) -> dict[str, dict[str, Any] | None]:
    from nw.craft_specs import load_all_craft_specs
    return load_all_craft_specs(journal.store, wizard=_wizard_prefs(journal))


def _parse_chapter_bounds(row: dict[str, Any], fallback_idx: int) -> tuple[int, int]:
    ci = row.get('chapter_index') if row.get('chapter_index') is not None else row.get('chapter_number')
    if type(ci) is int and ci >= 1:
        return ci, ci
    cs = row.get('chapter_start')
    ce = row.get('chapter_end')
    if type(cs) is int and cs >= 1:
        return cs, ce if (type(ce) is int and ce >= cs) else cs
    text = str(row.get('chapter_range') or '')
    nums = [int(m) for m in re.findall(r'\d+', text)]
    if len(nums) >= 2:
        return nums[0], max(nums[0], nums[1])
    if len(nums) == 1:
        return nums[0], nums[0]
    return fallback_idx, fallback_idx


def _normalize_volume_arcs(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(raw[:6], 1):
        if isinstance(item, str) and item.strip():
            out.append({'id': f'arc_{idx}', 'title': item.strip()[:80], 'chapter_range': '', 'status': 'planned'})
        elif isinstance(item, dict) and _nonempty(item.get('title') or item.get('name')):
            start, end = _parse_chapter_bounds(item, idx)
            ch_range = _nonempty(item.get('chapter_range'))
            row: dict[str, Any] = {
                'id': _nonempty(item.get('id'), f'arc_{idx}'),
                'title': _nonempty(item.get('title') or item.get('name'))[:80],
                'chapter_range': ch_range,
                'status': _nonempty(item.get('status'), 'active' if idx == 1 else 'planned'),
            }
            if ch_range or item.get('chapter_start') or item.get('chapter_end'):
                row['chapter_start'] = start
                row['chapter_end'] = end
            for fk in (
                'growth_incentive', 'key_opponent', 'opponent_depth_and_moves',
                'protagonist_advantage_and_counter', 'payoff_tier_and_flavor',
                'leverage_evolution', 'harvest_and_shift',
            ):
                if val := _nonempty(item.get(fk)):
                    row[fk] = val[:900]
            out.append(row)
    return out


def _volume_master_event_for(book_body: dict[str, Any] | None, volume_index: int) -> dict[str, str] | str:
    """Extract the target volume's L1 volume_master_event (7-slot dict or string) from book_outline.volume_roadmap."""
    if not isinstance(book_body, dict):
        return ''
    vr = book_body.get('volume_roadmap')
    if not isinstance(vr, list):
        return ''
    from nw.major_event_specs import normalize_major_event_blueprint

    for idx, row in enumerate(vr, 1):
        if not isinstance(row, dict):
            continue
        try:
            vi = int(row.get('volume_index') or idx)
        except (TypeError, ValueError):
            vi = idx
        if vi == int(volume_index or 1):
            norm = normalize_major_event_blueprint(row.get('volume_master_event'))
            if norm:
                return norm
    return ''


def _normalize_sub_arcs(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    from nw.major_event_specs import normalize_subplot_category

    out: list[dict[str, str]] = []
    for idx, item in enumerate(raw, 1):
        if isinstance(item, str) and item.strip():
            out.append({'title': item.strip()[:120]})
        elif isinstance(item, dict) and _nonempty(item.get('title') or item.get('name')):
            row: dict[str, str] = {
                'title': _nonempty(item.get('title') or item.get('name'))[:120],
            }
            for fk in (
                'id',
                # Book-level & volume-level concrete subplot schema
                'volume_span', 'chapter_span', 'subplot_category', 'origin_type', 'exit_mode', 'axis_type',
                'root_and_cast', 'source_and_cast', 'concrete_steps',
                'protagonist_gain_and_shift', 'closure_static_changes', 'mainline_handoff',
                # Legacy subplot schema compatibility
                'start_chapters', 'turning_points', 'convergence_stage', 'volume_outcome',
                'trigger_and_person', 'protagonist_benefit', 'foreshadow_and_conflict',
                'main_line_return', 'drift_check', 'status',
            ):
                if val := _nonempty(item.get(fk)):
                    row[fk] = val
            if norm_cat := normalize_subplot_category(item.get('subplot_category'), item.get('axis_type')):
                row['subplot_category'] = norm_cat[:40]
            if 'id' not in row:
                row['id'] = f'sub_arc_{idx}'
            out.append(row)
    return out


def _normalize_event_closures(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw[:6]:
        if isinstance(item, str) and item.strip():
            out.append({'event': item.strip()[:260]})
        elif isinstance(item, dict) and _nonempty(item.get('event') or item.get('title')):
            row: dict[str, str] = {
                'event': _nonempty(item.get('event') or item.get('title'))[:260],
            }
            for fk in ('track', 'cause', 'clash_and_emotion', 'ending_action', 'ending_thought_hook', 'foreshadow_followup'):
                if val := _nonempty(item.get(fk)):
                    row[fk] = val[:500]
            out.append(row)
    return out


def _normalize_pacing_table(raw_table: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_table, list):
        return []
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_table, 1):
        if not isinstance(item, dict):
            continue
        start, end = _parse_chapter_bounds(item, idx)
        ch_range = _nonempty(
            item.get('chapter_range'),
            f'第{start}章' if start == end else f'第{start}-{end}章',
        )
        rhythm_raw = _nonempty(
            item.get('chapter_rhythm_type') or item.get('pacing_type') or item.get('rhythm_type')
        )
        rhythm_map = {'重': '重章', '中': '中章', '轻': '轻章', '空': '空章'}
        rhythm_norm = rhythm_map.get(rhythm_raw, rhythm_raw)
        default_tension = '高' if '重' in rhythm_norm else ('低' if ('轻' in rhythm_norm or '空' in rhythm_norm) else '中')
        tension = _nonempty(item.get('tension_level') or item.get('tension'), default_tension)
        beat_role = _nonempty(
            item.get('beat_role') or item.get('main_action') or item.get('chapter_title') or item.get('event') or item.get('summary'),
            '推进',
        )
        row: dict[str, Any] = {
            'chapter_range': ch_range,
            'chapter_start': start,
            'chapter_end': end,
            'tension_level': tension,
            'beat_role': beat_role[:180],
            'status': _nonempty(item.get('status'), 'planned'),
        }
        if rhythm_norm:
            row['chapter_rhythm_type'] = rhythm_norm
        chosen_craft = _nonempty(
            item.get('chosen_craft')
            or item.get('technique_applied')
            or item.get('craft_technique')
            or item.get('writing_technique')
            or item.get('lens_technique')
            or item.get('narrative_technique')
        )
        if chosen_craft:
            row['chosen_craft'] = chosen_craft[:220]
        if _nonempty(item.get('promise_slot')):
            row['promise_slot'] = _nonempty(item.get('promise_slot'))
        hook_dir = _nonempty(
            item.get('hook_direction') or item.get('hook_and_payoff') or item.get('chapter_hook') or item.get('hook')
        )
        if hook_dir:
            row['hook_direction'] = hook_dir[:220]
        if _nonempty(item.get('actual_note')):
            row['actual_note'] = _nonempty(item.get('actual_note'))
        out.append(row)
    return out


def _slice_pacing_table(pacing_table: Any, chapter_index: int) -> dict[str, list[dict[str, Any]]]:
    rows = _normalize_pacing_table(pacing_table)
    if not rows:
        return {}
    previous = [r for r in rows if r['chapter_end'] < chapter_index][-2:]
    current = [r for r in rows if r['chapter_start'] <= chapter_index <= r['chapter_end']]
    upcoming = [r for r in rows if r['chapter_start'] > chapter_index][:2]
    if not (previous or current or upcoming):
        return {}
    return {
        **({'previous': previous} if previous else {}),
        **({'current': current} if current else {}),
        **({'upcoming': upcoming} if upcoming else {}),
    }


def _normalize_arc_milestones(raw_arcs: Any) -> list[dict[str, Any]]:
    from nw.outline_refinement import is_offscreen_milestone

    if not isinstance(raw_arcs, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw_arcs:
        if is_offscreen_milestone(item):
            continue
        if isinstance(item, str) and item.strip():
            out.append({'stage': item.strip(), 'trigger': '', 'status': 'planned'})
        elif isinstance(item, dict) and _nonempty(item.get('stage')):
            st = _nonempty(item.get('status'), 'planned')
            if st not in ('planned', 'active', 'done'):
                st = 'planned'
            row: dict[str, Any] = {
                'stage': _nonempty(item.get('stage')),
                'trigger': _nonempty(item.get('trigger')),
                'status': st,
            }
            if type(item.get('chapter')) is int and item['chapter'] >= 1:
                row['chapter'] = item['chapter']
            if _nonempty(item.get('note')):
                row['note'] = _nonempty(item.get('note'))
            out.append(row)
    # Legacy growth ladders omitted status altogether. An explicit plan stays a plan.
    if out and not any(isinstance(r, dict) and r.get('status') for r in raw_arcs):
        out[0]['status'] = 'active'
    return out


def _active_character_arcs(chars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from nw.outline_refinement import is_offscreen_milestone

    out: list[dict[str, Any]] = []
    for c in chars:
        body = c.get('body') or {}
        if body.get('lifecycle_status') in ('dead', 'retired', 'dormant', 'unintroduced'):
            continue
        arcs = body.get('arc_milestones')
        if not isinstance(arcs, list) or not arcs:
            continue
        arcs = [a for a in arcs if isinstance(a, dict) and not is_offscreen_milestone(a)]
        active_stage = next((a for a in arcs if a.get('status') == 'active'), None)
        if not arcs or (active_stage is None and any(a.get('status') != 'done' for a in arcs)):
            continue
        done_count = sum(1 for a in arcs if a.get('status') == 'done')
        out.append({
            'id': c['card_id'],
            'name': str(body.get('name') or c['card_id']),
            'tier': str(body.get('character_tier') or 'core'),
            'arc_type': str(body.get('arc_type') or 'positive'),
            'progress': f'{done_count}/{len(arcs)}',
            'current_stage': active_stage.get('stage', '') if active_stage else '已完成全部弧光阶段',
            **({'chapter': active_stage['chapter']} if active_stage and active_stage.get('chapter') else {}),
            'trigger': active_stage.get('trigger', '') if active_stage else '',
        })
    return out


def _cast_appearance_recency(
    chars: list[dict[str, Any]],
    prev_chapters: list[dict[str, Any]],
    current_chapter_index: int,
) -> list[dict[str, Any]]:
    if not chars or not prev_chapters:
        return []
    last_seen: dict[str, int] = {}
    for ch in prev_chapters:
        body = ch.get('body') or {}
        idx = body.get('updated_at_chapter')
        if type(idx) is not int:
            m = re.search(r'(\d+)$', str(ch.get('card_id') or ''))
            idx = int(m.group(1)) if m else 0
        if idx <= 0:
            continue
        appeared = set(body.get('characters') or ())
        if body.get('pov'):
            appeared.add(body['pov'])
        for cid in appeared:
            if cid not in last_seen or idx > last_seen[cid]:
                last_seen[cid] = idx
    out: list[dict[str, Any]] = []
    for c in chars:
        cid = c['card_id']
        seen = last_seen.get(cid)
        out.append({
            'id': cid,
            'name': str(c['body'].get('name') or cid),
            'role': str(c['body'].get('role') or ''),
            'last_appeared_chapter': seen,
            'chapters_since_last': (current_chapter_index - seen) if seen is not None else None,
        })
    return out


_OPENING_ONLY_TOKENS = (
    '黄金三章', '123.4_', '112.1_', '112.2_', '112.3_', '112.4_',
    '第一句话设计', '第一页信息释放', '开篇场景选择',
)
_ENDING_ONLY_TOKENS = (
    '终章', '大结局', '112.5_', '112.6_', '112.7_', '112.8_', '112.9_', '112.10_',
    '结尾余波', '结尾类型', '结尾与开篇呼应', '结尾的不可逆性', '最后一句话设计',
)


def _is_opening_only_material(item: dict[str, Any]) -> bool:
    key = str(item.get('key') or '')
    return any(tok in key for tok in _OPENING_ONLY_TOKENS)


def _is_ending_only_material(item: dict[str, Any]) -> bool:
    key = str(item.get('key') or '')
    return any(tok in key for tok in _ENDING_ONLY_TOKENS)


def _step_materials(
    journal: Journal,
    step_id: str,
    query_text: str,
    *,
    limit: int = 4,
    functional_hint: str = '',
    exclude_opening_only: bool = False,
    exclude_ending_only: bool = False,
    exclude_filenames: tuple[str, ...] = (),
) -> list[dict[str, str]]:
    from nw.project_card import project_card_reference, reference_genre_ids
    from nw.step_materials_reader import retrieve_step_materials
    prefs = _wizard_prefs(journal)
    ref = project_card_reference(journal.store)
    genre_ids = reference_genre_ids(ref) if ref else list(prefs.get('genre_ids') or ())
    combo_prof = (ref.get('card') or {}).get('combo_profile') if isinstance(ref, dict) else prefs.get('combo_profile')
    extra = (4 if exclude_opening_only else 0) + (4 if exclude_ending_only else 0)
    items = retrieve_step_materials(
        journal.store.directory.parent,
        step_id,
        query_text,
        functional_hint=functional_hint,
        exclude_filenames=exclude_filenames,
        limit=limit + extra,
        test_mode=journal.store.test_mode,
        purify=True, for_author=True,
        genre_ids=genre_ids,
        combo_profile=combo_prof if isinstance(combo_prof, dict) else None,
    )
    if exclude_opening_only:
        items = [it for it in items if not _is_opening_only_material(it)]
    if exclude_ending_only:
        items = [it for it in items if not _is_ending_only_material(it)]
    return items[:limit]


def _resolve_job_paradigm(
    journal: Journal,
    prefs: dict[str, Any] | None = None,
    book_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically resolve the active Narrative Paradigm (`P1`–`P8`) + Overlay Plugins for this job."""
    from nw.narrative_paradigms import PARADIGMS, resolve_narrative_paradigm
    from nw.project_card import project_card_reference, reference_genre_ids

    prefs_d = prefs if isinstance(prefs, dict) else {}
    ref = project_card_reference(journal.store)
    card = ref.get('card') if isinstance(ref, dict) and isinstance(ref.get('card'), dict) else {}
    cp = card.get('combo_profile') if isinstance(card.get('combo_profile'), dict) else {}
    gids = reference_genre_ids(ref) if ref else []
    if not gids:
        gids = list(prefs_d.get('genre_ids') or ())
    brief_text = ''
    try:
        brs = journal.store.briefs()
        if brs:
            brief_text = author_idea_text(journal.store)[:800]
    except Exception:
        brief_text = ''
    if isinstance(book_body, dict) and book_body:
        explicit_pid = str(book_body.get('paradigm_id') or '').strip().upper()
        if explicit_pid in PARADIGMS:
            resolved = resolve_narrative_paradigm(
                combo_profile=cp,
                genre_ids=gids,
                brief_text=brief_text,
                target_words=prefs_d.get('target_words'),
                length_mode=str(prefs_d.get('length_mode') or ''),
            )
            if resolved['id'] != explicit_pid:
                base = dict(PARADIGMS[explicit_pid])
                base['resolved_channel'] = resolved.get('resolved_channel', base.get('channel', 'male'))
                base['overlay_plugins'] = resolved.get('overlay_plugins', ())
                return base
            return resolved
    lp = card.get('length_preferences') if isinstance(card.get('length_preferences'), dict) else {}
    tw = prefs_d.get('target_words') or lp.get('target_words')
    lm = str(prefs_d.get('length_mode') or lp.get('length_mode') or '')
    return resolve_narrative_paradigm(
        combo_profile=cp,
        genre_ids=gids,
        brief_text=brief_text,
        target_words=(int(tw) if isinstance(tw, (int, float)) and int(tw) > 0 else None),
        length_mode=lm,
    )


def _merge_explicit_materials(
    journal: Journal,
    step_id: str,
    key_specs: list[tuple[str, str]] | tuple[tuple[str, str], ...],
    existing_mats: list[dict[str, str]] | None = None,
    *,
    limit: int = 8,
) -> list[dict[str, str]]:
    """Prepend deterministically pinned gold craft materials (with explicit `use_for`) ahead of fuzzy matches."""
    from nw.step_materials_reader import retrieve_explicit_materials
    pinned = retrieve_explicit_materials(
        journal.store.directory.parent,
        step_id,
        key_specs,
        test_mode=journal.store.test_mode,
        purify=True, for_author=True,
    )
    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    # Search hits are discovery aids. When this stage has curated methods,
    # chapter formulas and prose examples retrieved by a shared word are not instructions.
    candidates = pinned if any(row.get('use_for') for row in pinned) else (existing_mats or pinned)
    for item in candidates:
        if not isinstance(item, dict):
            continue
        k = str(item.get('key') or '').strip()
        if not k or k in seen:
            continue
        seen.add(k)
        merged.append(item)
        if len(merged) >= limit:
            break
    return merged


def _complete_world_designs(plan_calls: JobCalls, selection: dict, frozen_initial: dict, initial: dict,
                            *, proposal: dict | None = None) -> dict:
    """Develop shared world facts before specifying the protagonist's individual situation."""
    from nw.world_design import compile_world_specialty, world_references

    world_designs = {'initial_world': initial}
    shared = {key: value for key, value in frozen_initial.items() if key != 'proposal_reference'}

    def design_world(step, instruction, version, **extra):
        return _run_json_step(
            plan_calls, step, instruction, {**shared, **world_designs, **extra},
            validate_world_text, version, step_id='book_outline',
            max_kb_lookups=0, briefing_compiler=compile_world_specialty,
            include_corpus_refs=False, include_stage_handoff=False,
        )

    world_designs['world_systems'] = design_world(
        WORLD_SYSTEMS_STEP, WORLD_SYSTEMS_PROMPT, WORLD_SYSTEMS_TEXT_VERSION,
        references=world_references(plan_calls.journal.store, selection),
        **world_proposal_input(proposal, 'systems'),
    )
    world_designs['world_roster'] = design_world(
        WORLD_ROSTER_STEP, WORLD_ROSTER_PROMPT, WORLD_ROSTER_TEXT_VERSION,
        **world_proposal_input(proposal, 'roster'),
    )
    return world_designs


def _started_with_map(journal: Journal) -> bool:
    # Use the first recorded request, including an interrupted attempt.
    row = journal.store.connection.execute(
        'SELECT step_key FROM novel_steps WHERE job_id=? AND step_key IN (?,?) ORDER BY rowid LIMIT 1',
        (journal.id, DESIGN_STEP, PROPOSAL_STEP),
    ).fetchone()
    return row is not None and row[0] == DESIGN_STEP


def _run_world_designs(plan_calls: JobCalls, prefs: dict, *, proposal: dict | None = None,
                       proposal_input: dict | None = None) -> tuple[dict, dict]:
    from nw.substep_pipeline import compile_sub1w_briefing, validate_sub1w_world_atlas
    from nw.world_map_materials import render_world_map_selection

    j = plan_calls.journal
    world_designs = {}
    map_input = world_map_payload(j, prefs, proposal_input=proposal_input)
    map_input.update(world_proposal_input(proposal, 'map'))
    design = _run_json_step(
        plan_calls, DESIGN_STEP,
        build_world_map_prompt(map_input.get('selection'), book_context=map_input.get('book_context')),
        map_input,
        validate_sub1w_world_atlas, WORLD_MAP_TEXT_VERSION, step_id='book_outline',
        max_kb_lookups=0, briefing_compiler=compile_sub1w_briefing,
        include_corpus_refs=False, include_stage_handoff=False,
    )
    sub1w = save_world_map(j, design)
    # Only plain-text maps have an original text to forward. Legacy structured maps
    # continue on their original path when resuming a historical job.
    if isinstance(sub1w.get('text'), str):
        # A resumed job must keep the same selection that produced this map.
        map_manifest = j.latest(DESIGN_STEP)['input']['request']['manifest_id']
        _, frozen_map_input = read_input_manifest(j.store, map_manifest)
        initial_world = _run_json_step(
            plan_calls, INITIAL_WORLD_STEP, INITIAL_WORLD_PROMPT,
            {'selection_text': render_world_map_selection(frozen_map_input.get('selection') or {}),
             'map_text': sub1w['text'],
             'author_idea': (proposal_input['brief']['text'] if proposal_input is not None
                             else author_idea_text(j.store)),
             **world_proposal_input(proposal, 'initial')},
            validate_world_text, INITIAL_WORLD_TEXT_VERSION, step_id='book_outline',
            max_kb_lookups=0, briefing_compiler=compile_initial_world_briefing,
            include_corpus_refs=False, include_stage_handoff=False,
        )

        world_designs['initial_world'] = initial_world
        initial_manifest = j.latest(INITIAL_WORLD_STEP)['input']['request']['manifest_id']
        _, frozen_initial = read_input_manifest(j.store, initial_manifest)
        # Completed initial worlds from the previous pipeline had no author input.
        # Leave their existing sequence and approved downstream outputs intact.
        if 'author_idea' in frozen_initial:
            world_designs = _complete_world_designs(
                plan_calls, frozen_map_input.get('selection') or {}, frozen_initial, initial_world,
                proposal=proposal,
            )
    return sub1w, world_designs


def run_book_outline(calls: JobCalls, decide: Callable, *, direction_review: bool = False) -> dict:
    j = calls.journal
    if saved := _saved_design(j, 'book_outline'):
        return saved[0][0]
    plan_calls = calls.for_stage('plan')
    from nw.substep_pipeline import (
        LEGACY_SUB1A_CONTRACT_PROMPT,
        SUB1A_CONTRACT_PROMPT,
        SUB1B_OUTLINE_SYSTEM_PROMPT,
        chapter_planning_method,
        compile_sub1a_briefing,
        format_contract_for_sub1b,
        merge_book_outline_with_contract,
        should_use_substeps,
        validate_sub1a_contract,
    )
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)
    prefs = _wizard_prefs(j)
    world_designs = {}
    legacy_world_first = use_substeps and _started_with_map(j)
    if legacy_world_first:
        sub1w, world_designs = _run_world_designs(plan_calls, prefs)

    approved_direction = None
    if direction_review:
        established = {'world_macro_atlas': sub1w, **world_designs} if world_designs else None
        approved_direction = choose_direction(plan_calls, decide, world=established)

    brief = j.store.briefs()[-1]
    q_terms = ' '.join([
        author_idea_text(j.store)[:240],
        ' '.join(str(x) for x in (prefs.get('genre_ids') or ())),
        ' '.join(str(x) for x in (prefs.get('structure_ids') or ())),
        '构想开发 题材流派 核心卖点 读者期待',
    ])
    single_genre = len(prefs.get('genre_ids') or ()) <= 1
    from nw.narrative_paradigms import get_explicit_material_specs
    job_paradigm = _resolve_job_paradigm(j, prefs)
    _step1_pinned = list(get_explicit_material_specs('1B'))
    mats = _merge_explicit_materials(
        j, 'book_outline', _step1_pinned,
        _step_materials(
            j, 'book_outline', q_terms, limit=5,
            exclude_filenames=('多类型组合与冲突.jsonl',) if single_genre else (),
        ),
        limit=7,
    )
    usage_rules = step_usage_rules('book_outline')
    from nw.craft_specs import build_direction_specs_summary, build_stage_craft_spec_packet
    craft_specs = _load_craft_specs(j)
    craft_plot = build_stage_craft_spec_packet('book_outline', 'book', craft_specs)
    craft_summary = build_direction_specs_summary(craft_specs)
    suggest_length = prefs.get('length_mode') == 'tiered' and not prefs.get('target_words')
    length_context = {}
    prompt = BOOK_OUTLINE_PROMPT
    if suggest_length:
        from nw.length_settings import WORD_TIERS, book_word_range

        length_context['available_tiers'] = [
            {'target_words': tier, 'minimum_words': book_word_range(tier)[0],
             'maximum_words': book_word_range(tier)[1]}
            for tier in WORD_TIERS
        ]
        if recommendation := j.request.get('governance_inputs', {}).get('length_recommendation'):
            length_context['reference_recommendation'] = recommendation
        prompt += ('作者已将全书篇幅档位交给你提出。结合故事体量从 length_context.available_tiers 选一档，'
                   '可随书纲附 length_plan，写入该档的 target_words，以及可选的 chapter_count（估计章数）和 reason。')
    step1_toolbox = _build_step1_adaptive_toolbox(j, prefs, job_paradigm, limit=4)
    if use_substeps:
        mats_1a = _merge_explicit_materials(
            j, 'book_outline', get_explicit_material_specs('1A'),
            _step_materials(
                j, 'book_outline', q_terms + ' 剧情构思 金手指 关键转折 节奏变化', limit=4,
                functional_hint='全书剧情构想、独特卖点与主角优势、重要转折和节奏',
                exclude_filenames=('多类型组合与冲突.jsonl',) if single_genre else (),
            ),
            limit=10,
        )
        payload_1a = {
            'chapter_planning_method': chapter_planning_method(craft_specs.get('plot_pacing')),
            **({'world_macro_atlas': sub1w, **world_designs} if world_designs else {}),
            'brief': {'text': author_idea_text(j.store), 'constraints': brief.constraints},
            'approved_direction': approved_direction,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_specs_summary': craft_summary} if craft_summary else {}),
            **({'adaptive_craft_toolbox': step1_toolbox} if step1_toolbox else {}),
            **_studio_signals(j, 'book_outline'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats_1a} if mats_1a else {}),
        }
        sub1a = _run_json_step(
            plan_calls, PROPOSAL_STEP,
            LEGACY_SUB1A_CONTRACT_PROMPT if legacy_world_first else SUB1A_CONTRACT_PROMPT, payload_1a,
            validate_sub1a_contract if legacy_world_first else validate_proposal,
            'sixstep-book-outline-1a-v1' if legacy_world_first else PROPOSAL_VERSION, step_id='book_outline',
            max_kb_lookups=1, briefing_compiler=partial(compile_sub1a_briefing, legacy_world_first=legacy_world_first),
            include_corpus_refs=False,
        )
        proposal_input = payload_1a
        if not legacy_world_first:
            # The manifest holds the original author input even on a retry or a KB follow-up.
            _, proposal_input = read_input_manifest(j.store, f'sixstep:{call_id(j.id, PROPOSAL_STEP, 1)}')
            sub1w, world_designs = _run_world_designs(
                plan_calls, prefs, proposal=sub1a, proposal_input=proposal_input,
            )
        mats_1b = _merge_explicit_materials(
            j, 'book_outline', _step1_pinned,
            _step_materials(
                j, 'book_outline',
                q_terms + ' 主线结构 长篇发展 阶段变化 期待兑现 伏笔 结局回应',
                limit=6,
                functional_hint='从立项发展全书大事、阶段变化与结局回应',
                exclude_filenames=('多类型组合与冲突.jsonl',),
            ),
            limit=22,
        )
        payload = {
            'brief': proposal_input['brief'],
            **({'approved_direction': approved_direction} if legacy_world_first else
               {'project_card_reference': proposal_input.get('project_card_reference')}),
            'substep_1a_contract': sub1a,
            'chapter_planning_method': proposal_input['chapter_planning_method'],
            'world_macro_atlas': sub1w,
            **world_designs,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'length_context': length_context} if length_context else {}),
            **({'craft_specs_summary': craft_summary} if craft_summary else {}),
            **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
            **({'adaptive_craft_toolbox': step1_toolbox} if step1_toolbox else {}),
            **_studio_signals(j, 'book_outline'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats_1b} if mats_1b else {}),
        }
        _prompt_1b = SUB1B_OUTLINE_SYSTEM_PROMPT
        if suggest_length:
            _prompt_1b += ('\n作者已将全书篇幅档位交给你提出。结合故事体量从 length_context.available_tiers 选一档，'
                           '随书纲附 length_plan，写入 target_words、chapter_count 与 reason。')
        parsed_1b = _run_json_step(
            plan_calls, 'sixstep:book_outline', _prompt_1b, payload,
            _validate_book_outline, 'sixstep-book-outline-1b-v1' if legacy_world_first else OUTLINE_VERSION,
            step_id='book_outline',
            briefing_prefix=format_contract_for_sub1b(sub1a, payload, world_macro_atlas=sub1w),
        )
        parsed = merge_book_outline_with_contract(sub1a, parsed_1b, world_macro_atlas=sub1w)
        # Step 1.5: zero-token substance check + optional editorial stress-test gate (1 surgical repair if weak)
        from nw.substep_pipeline import check_book_outline_substance
        _gov1 = j.request.get('governance_inputs') if isinstance(j.request.get('governance_inputs'), dict) else {}
        _enable_outline_gate = _gov1.get('enable_outline_gate', False) is True
        _sub1_issues = check_book_outline_substance(parsed, substep_mode=True)
        _upgrade_notes_1: list[str] = list(_sub1_issues)
        if _enable_outline_gate:
            from nw.narrative_paradigms import build_outline_stress_test_prompt
            _gate1 = _run_json_step(
                plan_calls,
                'sixstep:book_outline:stress_gate:v1',
                build_outline_stress_test_prompt(job_paradigm),
                {'candidate_book_outline': parsed, 'substance_issues': _sub1_issues},
                lambda d: None if isinstance(d, dict) and d.get('verdict') else (_ for _ in ()).throw(ValueError('invalid gate')),
                'sixstep-book-outline-gate-v1',
                step_id='book_outline',
                max_kb_lookups=0,
                include_corpus_refs=False,
            )
            if isinstance(_gate1, dict) and str(_gate1.get('verdict') or '').strip() == 'rework_outline':
                _upgrade_notes_1.extend(str(x) for x in (_gate1.get('weaknesses') or ()) if str(x or '').strip())
                if _su1 := _nonempty(_gate1.get('surgical_upgrade')):
                    _upgrade_notes_1.append(_su1)
        if _upgrade_notes_1 and (not j.store.test_mode):
            _repair_prefix_1 = (
                format_contract_for_sub1b(sub1a, payload, world_macro_atlas=sub1w)
                + '\n\n## 【第 1.5 步书纲体检定点补强指令（只修以下具体漏洞，保留其余精华）】\n'
                + '\n'.join(f'- {x}' for x in _upgrade_notes_1[:8])
            )
            _repaired_1b = _run_json_step(
                plan_calls, 'sixstep:book_outline:upgrade1', _prompt_1b,
                {**payload, 'candidate_book_outline': parsed_1b, 'outline_upgrade_issues': _upgrade_notes_1[:8]},
                _validate_book_outline,
                'sixstep-book-outline-1b-upgrade-v1' if legacy_world_first else OUTLINE_REVISION_VERSION,
                step_id='book_outline',
                briefing_prefix=_repair_prefix_1,
            )
            parsed = merge_book_outline_with_contract(sub1a, {**parsed_1b, **_repaired_1b}, world_macro_atlas=sub1w)
    else:
        payload = {
            'brief': {'text': author_idea_text(j.store), 'constraints': brief.constraints},
            'approved_direction': approved_direction,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'length_context': length_context} if length_context else {}),
            **({'craft_specs_summary': craft_summary} if craft_summary else {}),
            **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
            **({'adaptive_craft_toolbox': step1_toolbox} if step1_toolbox else {}),
            **_studio_signals(j, 'book_outline'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats} if mats else {}),
        }
        parsed = _run_json_step(
            plan_calls, 'sixstep:book_outline', prompt, payload,
            _validate_book_outline, 'sixstep-book-outline-v1', step_id='book_outline',
        )
    def _flatten_outline_val(val: Any, limit: int = 520) -> str:
        if isinstance(val, str):
            return val.strip()[:limit]
        if isinstance(val, dict):
            parts = []
            for sk, sv in val.items():
                txt = _flatten_outline_val(sv, 180)
                if txt:
                    parts.append(f'{sk}：{txt}')
            return '；'.join(parts)[:limit]
        if isinstance(val, list):
            parts = [_flatten_outline_val(x, 160) for x in val[:6]]
            return '；'.join(p for p in parts if p)[:limit]
        return ''

    # Bridge nested/synonym Step 1 fields (e.g. Gemini-4's `power_and_cheat_system`, `theme_and_reader_promise`, `book_title`)
    # so `golden_finger`, `opening_hook`, `protagonist_payoff_dna` NEVER silently drop to empty strings!
    trp = parsed.get('theme_and_reader_promise') if isinstance(parsed.get('theme_and_reader_promise'), dict) else {}
    nested_title = (
        parsed.get('book_meta', {}).get('title')
        if isinstance(parsed.get('book_meta'), dict)
        else ''
    ) or parsed.get('book_title')
    if not _nonempty(parsed.get('core_selling_point')):
        csp = _flatten_outline_val(parsed.get('core_pitch') or trp.get('core_appeal'), 480)
        if csp:
            parsed = {**parsed, 'core_selling_point': csp}
    if not _nonempty(parsed.get('reader_promise')):
        rp = _flatten_outline_val(trp.get('reader_promise'), 480)
        if rp:
            parsed = {**parsed, 'reader_promise': rp}
    if not _nonempty(parsed.get('golden_finger')):
        gf_raw = (
            parsed.get('cheat_system')
            or parsed.get('power_and_cheat_system')
            or parsed.get('system')
            or parsed.get('cheat')
            or parsed.get('golden_finger_system')
        )
        if gf_txt := _flatten_outline_val(gf_raw, 520):
            parsed = {**parsed, 'golden_finger': gf_txt}
    if not _nonempty(parsed.get('protagonist_payoff_dna')):
        dna_raw = (
            parsed.get('payoff_dna')
            or trp.get('core_appeal')
            or parsed.get('core_pitch')
            or (parsed.get('protagonist_profile', {}).get('payoff_style') if isinstance(parsed.get('protagonist_profile'), dict) else None)
        )
        if dna_txt := _flatten_outline_val(dna_raw, 420):
            parsed = {**parsed, 'protagonist_payoff_dna': dna_txt}
    if not _nonempty(parsed.get('opening_hook')):
        oh_raw = (
            parsed.get('opening_design')
            or parsed.get('first_three_chapters_hook')
            or parsed.get('golden_three_chapters')
            or parsed.get('opening_situation')
        )
        if oh_txt := _flatten_outline_val(oh_raw, 420):
            parsed = {**parsed, 'opening_hook': oh_txt}
    if not _nonempty(parsed.get('conflict')):
        cf_txt = _flatten_outline_val(parsed.get('core_conflict') or parsed.get('main_conflict'), 420)
        if cf_txt:
            parsed = {**parsed, 'conflict': cf_txt}
    if not _nonempty(parsed.get('protagonist_want')):
        pw_raw = (
            parsed.get('protagonist_goal')
            or parsed.get('core_motivation')
            or (parsed.get('protagonist_profile', {}).get('want') if isinstance(parsed.get('protagonist_profile'), dict) else None)
            or parsed.get('core_pitch')
        )
        if pw_txt := _flatten_outline_val(pw_raw, 420):
            parsed = {**parsed, 'protagonist_want': pw_txt}
    if not _nonempty(parsed.get('antagonist_force')):
        af_raw = parsed.get('antagonist_system') or parsed.get('main_antagonist') or parsed.get('antagonists')
        if af_txt := _flatten_outline_val(af_raw, 420):
            parsed = {**parsed, 'antagonist_force': af_txt}
    if not _nonempty(parsed.get('world_and_cast_needs')) and parsed.get('world_and_stages'):
        if wcn_txt := _flatten_outline_val(parsed.get('world_and_stages'), 520):
            parsed = {**parsed, 'world_and_cast_needs': wcn_txt}
    if not _nonempty(parsed.get('key_turns')) and isinstance(vs := (parsed.get('volume_roadmap') or parsed.get('volume_structure')), list) and vs:
        kt_parts = []
        for v in vs:
            if isinstance(v, dict):
                vt = _nonempty(v.get('title'), f"第{v.get('volume_index', '')}卷")
                major = v.get('volume_master_event')
                pivot = major.get('trigger_choice_and_turn') if isinstance(major, dict) else ''
                va = _nonempty(pivot or v.get('volume_climax') or v.get('protagonist_journey') or v.get('core_arc') or v.get('plot_progression'))
                if vt or va:
                    kt_parts.append(f'{vt}：{va}')
        if kt_parts:
            parsed = {**parsed, 'key_turns': ' → '.join(kt_parts)}

    body = {'title': _nonempty(parsed.get('title') or nested_title, j.store.project().name),
            'single_volume': parsed.get('single_volume') is True, 'visibility': 'public'}
    for field in ('text', 'positioning', 'world_concept', 'growth_route', 'ending_concept',
                  'contract_summary', 'reader_promise', 'protagonist_want', 'protagonist_payoff_dna', 'protagonist_arc_spine', 'protagonist_emotional_anchor',
                  'conflict', 'resistance', 'choice', 'key_turns',
                  'cost', 'consequence', 'ending_direction', 'ending_echo', 'core_selling_point',
                  'story_drive_mode', 'ending_tone', 'dual_climax_plan', 'combo_design_blueprint',
                  'no_easy_exit', 'escalation_ladder', 'first_30_payoff_ladder',
                  'world_factions_and_stakes', 'protagonist_daily_life_base', 'macro_events_and_schemes',
                  'core_mystery_and_symbol', 'antagonist_force', 'opening_hook', 'world_and_cast_needs', 'golden_finger',
                  'golden_finger_tree', 'power_and_world_scale', 'opening_arc_promise'):
        raw_val = parsed.get(field)
        if field == 'core_mystery_and_symbol' and isinstance(raw_val, dict):
            cms_clean = {}
            for k, v in raw_val.items():
                if isinstance(v, list):
                    v_txt = '；'.join(_nonempty(x) for x in v if _nonempty(x))
                elif isinstance(v, dict):
                    v_txt = '；'.join(f'{sk}:{_nonempty(sv)}' for sk, sv in v.items() if _nonempty(sv))
                else:
                    v_txt = _nonempty(v)
                if _nonempty(k) and v_txt:
                    cms_clean[str(k).strip()] = v_txt
            if cms_clean:
                body[field] = cms_clean
        elif field in ('golden_finger_tree', 'power_and_world_scale', 'opening_arc_promise', 'macro_events_and_schemes', 'world_factions_and_stakes', 'protagonist_daily_life_base') and isinstance(raw_val, (dict, list)):
            flat_v = _nonempty(raw_val)
            if flat_v:
                body[field] = flat_v
        elif _nonempty(raw_val):
            body[field] = _nonempty(raw_val)
    from nw.major_event_specs import (
        normalize_book_major_events,
        normalize_macro_landmarks_and_bosses,
        normalize_major_event_blueprint,
        normalize_world_macro_atlas,
    )

    if wma := normalize_world_macro_atlas(parsed.get('world_macro_atlas')):
        body['world_macro_atlas'] = wma
    body.update(world_designs)
    if fme := normalize_major_event_blueprint(parsed.get('finale_master_event')):
        body['finale_master_event'] = fme
    if bme := normalize_book_major_events(parsed.get('book_major_events')):
        body['book_major_events'] = bme
    if mlb := normalize_macro_landmarks_and_bosses(parsed.get('macro_landmarks_and_bosses')):
        body['macro_landmarks_and_bosses'] = mlb
    if isinstance(ll := parsed.get('long_lines'), list) and ll:
        clean_ll = [row for row in ll if isinstance(row, dict)]
        if clean_ll:
            body['long_lines'] = clean_ll
    if isinstance(vr := (parsed.get('volume_roadmap') or parsed.get('volume_structure')), list) and vr:
        clean_vr = []
        for row in vr:
            if isinstance(row, dict):
                rc = dict(row)
                if 'volume_master_event' in rc:
                    if norm_vme := normalize_major_event_blueprint(rc.get('volume_master_event')):
                        rc['volume_master_event'] = norm_vme
                clean_vr.append(rc)
        if clean_vr:
            body['volume_roadmap'] = clean_vr
    if not {'conflict', 'consequence'} <= body.keys():
        body['text'] = _model_text(parsed, 'protagonist_want', 'conflict', 'key_turns', 'choice',
                                   'cost', 'consequence', 'ending_direction')
    if sub_arcs := _normalize_sub_arcs(parsed.get('sub_arcs')):
        body['sub_arcs'] = sub_arcs
    if suggest_length and isinstance(plan := parsed.get('length_plan'), dict):
        target = plan.get('target_words')
        if type(target) is int and target in WORD_TIERS:
            body['length_plan'] = {'target_words': target}
            if type(count := plan.get('chapter_count')) is int and count > 0:
                body['length_plan']['chapter_count'] = count
            if reason := _nonempty(plan.get('reason')):
                body['length_plan']['reason'] = reason
    if job_paradigm and job_paradigm.get('id'):
        body['paradigm_id'] = str(job_paradigm['id'])
    saved, _ = _commit_cards_to_branch(
        j, 'book_outline', [('book_outline', 'plot', body)],
        '六步流程 · 步骤1：书纲定稿', proposal_tag='sixstep-book',
    )
    return saved[0]


# ── Step 2: 建世界卡和人物卡 ───────────────────────────────────────────────

STORY_CARDS_PROMPT = (
    '根据书纲给出短而具体、能直接用于写作的世界卡和人物卡。'
    '世界卡聚焦会影响选择的制度、地点、资源、权限和代价。'
    '人物卡写会影响剧情的动机、处境、说话腔调与处事习惯、底线和变化可能。'
    '把关系和知情范围写在对应人物卡上。写清谁知道、谁不知道、谁误以为知道，以及信息可能怎样传递。'
    '每条关系（asymmetric_relations）须从发出态度者自身认知出发写清：target_id/target_name、perceived_tier（我眼中的对方位阶，如“视对方低于自己/平级/高于自己”——主角客观实力会变，位阶完全取决于旁人当下的主观认知）、surface_attitude（表面态度）、true_attitude（背地真实态度）、knows_about_target（他以为自己知道的对方底细）以及可选 shared_history（支撑这份信任或戒心的具体亲历/听闻往事）。'
    '为主要角色补齐可公开观察的辨识锚点与一致性底线：'
    'appellations（不同人群/场合对此人的称呼体系、俗称与改口落差，如小名/官称/尊称及本人反应，可选）、'
    'speech_and_habits（独有的说话腔调/用词节奏与遇事本能习惯，删掉名字也能分清谁在说话，不靠硬造口头禅）、'
    'memory_anchor（自然融进言行决策的外在/内在反差或过目不忘的真实细节）、'
    'ooc_redline（一致性底线：此人不会怎么说话、不会做什么）及 public_persona（公开面具），避免把配角可观察特征全塞进 text。'
    '为主角（及关键成长配角）附 3–5 步清晰可感的成长阶梯 arc_milestones（[{"stage":"从起点困境/盲区到新阶段的能力、心境或地位跃迁","trigger":"触发此次成长的压力或两难抉择"}]），让读者一路能真切看到其成长。'
    '每位人物按实际剧情需要写，人物关系和状态随定稿发展更新。临时出场的人可留在当章安排里。'
    '以 JSON 对象交付，例如 {"character_cards":[{"name":"人物名","role":"身份","speech_and_habits":"腔调与处事习惯","memory_anchor":"核心反差或辨识细节","ooc_redline":"人物一致性底线","arc_milestones":[{"stage":"阶段成长","trigger":"触发压力"}],"text":"人物设定"}],'
    '"world_cards":[{"title":"规则名称","text":"世界设定"}]}。篇幅和细节由本书需要决定。'
)


def _validate_story_cards(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError('设定卡输出必须是 JSON 对象')
    chars = data.get('character_cards')
    if not isinstance(chars, list) or not chars:
        raise ValueError('至少需要建立一张人物卡')
    for c in chars:
        if not isinstance(c, dict) or not _nonempty(c.get('name')) or not _model_text(
                c, 'want', 'situation', 'personality', 'role', 'knowledge_scope', 'speech_and_habits'):
            raise ValueError('人物卡需要可识别的人物姓名和设定内容，可直接用 text 描述')
    worlds = data.get('world_cards', [])
    if not isinstance(worlds, list) or any(not isinstance(row, dict) or not _model_text(
            row, 'rule', 'limits', 'locations', 'resources', 'permissions', 'structural_tension') for row in worlds):
        raise ValueError('本书需要的世界规则请交付为可保存的设定卡')


def run_story_cards(calls: JobCalls, book_outline: dict) -> list[dict]:
    j = calls.journal
    if saved := _saved_design(j, 'story_cards'):
        return saved[0]
    plan_calls = calls.for_stage('plan')
    brief = j.store.briefs()[-1]
    existing = _active_cards(j.store, j.head)
    prefs = _wizard_prefs(j)
    q_terms = ' '.join([
        str(book_outline['body'].get('conflict') or ''),
        str(book_outline['body'].get('protagonist_want') or ''),
        ' '.join(str(x) for x in (prefs.get('world_ids') or ())),
        ' '.join(str(x) for x in (prefs.get('character_ids') or ())),
    ])
    mats = _step_materials(j, 'story_cards', q_terms, limit=5)
    usage_rules = step_usage_rules('story_cards')
    from nw.craft_specs import build_stage_craft_spec_packet
    craft_specs = _load_craft_specs(j)
    craft = build_stage_craft_spec_packet('story_cards', 'book', craft_specs) or {}
    atlas_refs: list[dict[str, Any]] = []
    try:
        from nw.project_paths import resolve_library_db_path
        from nw.studio.character_atlas import select_atlas_for_planning
        lib_db = resolve_library_db_path(j.store)
        aconn = None
        if lib_db is not None and lib_db.is_file():
            import sqlite3
            aconn = sqlite3.connect(f'file:{lib_db}?mode=ro', uri=True, timeout=5)
            aconn.row_factory = sqlite3.Row
        try:
            from nw.project_card import project_card_reference, reference_combo_id
            _ref_sc = project_card_reference(j.store)
            _sc_combo = reference_combo_id(_ref_sc) or str(prefs.get('combo_id') or '').strip()
            _protag_ctx = ' '.join(
                str(book_outline['body'].get(k) or '')
                for k in ('protagonist_want', 'opening_hook', 'conflict', 'core_selling_point', 'text')
            )[:400]
            atlas_refs = select_atlas_for_planning(
                aconn,
                prefs.get('genre_ids') or (),
                combo_id=_sc_combo or None,
                limit=5,
                protagonist_context=_protag_ctx,
            )
            if _sc_combo:
                atlas_refs = [a for a in atlas_refs if a.get('combo_id') == _sc_combo]
        finally:
            if aconn is not None:
                aconn.close()
    except Exception:
        atlas_refs = []
    from nw.substep_pipeline import (
        SUB2A_WORLD_PROMPT,
        SUB2B_CAST_PROMPT,
        SUB2C_RELATIONS_PROMPT,
        SUB2D_MAJOR_EVENTS_PROMPT,
        apply_sub2d_book_outline_calibration,
        check_story_cards_consistency,
        compile_sub2a_briefing,
        compile_sub2b_briefing,
        compile_sub2c_briefing,
        compile_sub2d_briefing,
        independent_storylines,
        merge_story_cards_substeps,
        should_use_substeps,
        validate_sub2a_world,
        validate_sub2b_cast,
        validate_sub2c_relations,
        validate_sub2d_major_events,
    )
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)
    calibrated_book_outline: dict[str, Any] | None = None
    if use_substeps:
        from nw.narrative_paradigms import get_explicit_material_specs
        from nw.substep_pipeline import card_method_reference
        # The full legacy packet contains preset roster sizes, plot ratios and cost formulas.
        # Retain author notes and reference techniques alongside the actual step materials.
        craft = {
            key: note for key, domain in [('world', 'world'), ('cast', 'cast'), ('relationships', 'cast')]
            if (note := card_method_reference(craft_specs.get(domain)))
        }
        existing_ser = [{'card_id': c['card_id'], 'kind': c['kind'], 'body': c['body']} for c in existing]
        # Sub-step 2A: World map, stage visuals, lore exposition seeds, power ladder, resource circulation & permissions
        mats_2a = _merge_explicit_materials(
            j, 'story_cards', get_explicit_material_specs('2A'),
            _step_materials(
                j, 'story_cards',
                q_terms + ' 世界地图 空间格局 势力阶层 力量体系 规则 资源 权限 代价',
                limit=5,
                functional_hint='世界规则与资源权限',
            ),
            limit=9,
        )
        payload_2a = {
            'brief': {'text': author_idea_text(j.store), 'constraints': brief.constraints},
            'book_outline': book_outline['body'],
            'existing_cards': existing_ser,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_world_spec': craft['world']} if 'world' in craft else {}),
            **_studio_signals(j, 'story_cards'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats_2a} if mats_2a else {}),
        }
        sub2a = _run_json_step(
            plan_calls, 'sixstep:story_cards:sub1_world', SUB2A_WORLD_PROMPT, payload_2a,
            validate_sub2a_world, 'sixstep-story-cards-2a-v1', step_id='story_cards',
            max_kb_lookups=1, briefing_compiler=compile_sub2a_briefing, include_corpus_refs=True,
        )
        worlds_2a = list(sub2a.get('world_cards') or [])

        # Sub-step 2B: Character psyche, motivation, abilities & habits (explicitly pinned 1.1_ + 121.3_ + 121.13_!)
        mats_2b = _merge_explicit_materials(
            j, 'story_cards', get_explicit_material_specs('2B'),
            _step_materials(
                j, 'story_cards', q_terms + ' 121.4_配角的登场时机 121.15_配角工具化检查 欲望 认知偏差 习惯 弧光', limit=4,
                functional_hint='人物动机能力与习惯',
            ),
            limit=14,
        )
        payload_2b = {
            'brief': {'text': author_idea_text(j.store), 'constraints': brief.constraints},
            'book_outline': book_outline['body'],
            'world_cards_2a': worlds_2a,
            'existing_cards': existing_ser,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_cast_spec': craft['cast']} if 'cast' in craft else {}),
            **({'character_atlas_references': atlas_refs} if atlas_refs else {}),
            **_studio_signals(j, 'story_cards'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats_2b} if mats_2b else {}),
        }
        def _validate_2b(data: dict) -> None:
            validate_sub2b_cast(data)
            errs = check_story_cards_consistency(book_outline['body'], worlds_2a, data.get('character_cards'))
            if errs:
                raise ValueError('；'.join(errs))

        sub2b = _run_json_step(
            plan_calls, 'sixstep:story_cards:sub2_cast', SUB2B_CAST_PROMPT, payload_2b,
            _validate_2b, 'sixstep-story-cards-2b-v1', step_id='story_cards',
            max_kb_lookups=1,
            briefing_compiler=lambda p, _w=worlds_2a: compile_sub2b_briefing(p, _w),
            include_corpus_refs=False,
        )
        chars_2b = list(sub2b.get('character_cards') or [])

        # Sub-step 2C: Asymmetric relations & faction tensions (explicitly pinned 5.6_ / 5.7_ / 121.11_ / 板块150!)
        mats_2c = _merge_explicit_materials(
            j, 'story_cards', get_explicit_material_specs('2C'),
            _step_materials(
                j, 'story_cards', q_terms + ' 人物关系 权力不对称 信任 情感债务 势力互动 对立关系 人性博弈', limit=4,
                functional_hint='人物非对称关系与势力',
            ),
            limit=11,
        )
        payload_2c = {
            'book_outline': book_outline['body'],
            'world_cards_2a': worlds_2a,
            'character_cards_2b': chars_2b,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_relations_spec': craft['relationships']} if 'relationships' in craft else {}),
            **({'character_atlas_references': atlas_refs} if atlas_refs else {}),
            **_studio_signals(j, 'story_cards'),
            **({'step_materials': mats_2c} if mats_2c else {}),
        }
        sub2c = _run_json_step(
            plan_calls, 'sixstep:story_cards', SUB2C_RELATIONS_PROMPT, payload_2c,
            validate_sub2c_relations, 'sixstep-story-cards-2c-v1', step_id='story_cards',
            max_kb_lookups=1,
            briefing_compiler=lambda p, _w=worlds_2a, _c=chars_2b: compile_sub2c_briefing(p, _w, _c),
            include_corpus_refs=True,
        )
        parsed = merge_story_cards_substeps(sub2a, sub2b, sub2c)
        _validate_story_cards(parsed)

        # 2D checks existing choices against the actual cards; it does not draft a second plot.
        mats_2d = _merge_explicit_materials(j, 'book_outline', get_explicit_material_specs('2D'), [], limit=6)
        merged_worlds_2d = list(parsed.get('world_cards') or worlds_2a)
        merged_chars_2d = list(parsed.get('character_cards') or chars_2b)
        payload_2d = {
            'book_outline': book_outline['body'],
            'world_cards_2a': merged_worlds_2d,
            'character_cards_2b': merged_chars_2d,
            'substep_2c_clocks': {
                'villain_schemes': list(sub2c.get('villain_schemes') or sub2c.get('antagonist_schemes') or []),
                'npc_autonomous_events': independent_storylines(sub2c),
            },
            **({'wizard_preferences': prefs} if prefs else {}),
            **_studio_signals(j, 'book_outline'),
            **({'step_materials': mats_2d} if mats_2d else {}),
        }
        from nw.major_event_specs import collect_known_story_entities

        atlas_2d = book_outline['body'].get('world_macro_atlas')
        known_ents_2d = collect_known_story_entities(
            merged_worlds_2d,
            merged_chars_2d,
            book_outline['body'].get('macro_landmarks_and_bosses'),
            world_macro_atlas=atlas_2d,
            book_major_events=book_outline['body'].get('book_major_events'),
            book_sub_arcs=book_outline['body'].get('sub_arcs'),
        )
        sub2d = _run_json_step(
            plan_calls, 'sixstep:story_cards:sub4_major_events', SUB2D_MAJOR_EVENTS_PROMPT, payload_2d,
            lambda d: validate_sub2d_major_events(
                d, known_entities=known_ents_2d, world_macro_atlas=atlas_2d, book_body=book_outline['body'],
            ),
            'sixstep-story-cards-2d-v1', step_id='book_outline',
            max_kb_lookups=0,
            briefing_compiler=lambda p, _w=merged_worlds_2d, _c=merged_chars_2d, _s2c=sub2c: compile_sub2d_briefing(p, _w, _c, _s2c),
            include_corpus_refs=False,
        )
        calibrated_book_outline = apply_sub2d_book_outline_calibration(
            book_outline['body'], sub2d, normalize_sub_arcs_fn=_normalize_sub_arcs,
        )
    else:
        payload = {
            'brief': {'text': author_idea_text(j.store), 'constraints': brief.constraints},
            'book_outline': book_outline['body'],
            'existing_cards': [{'card_id': c['card_id'], 'kind': c['kind'], 'body': c['body']} for c in existing],
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_world_spec': craft['world']} if 'world' in craft else {}),
            **({'craft_cast_spec': craft['cast']} if 'cast' in craft else {}),
            **({'craft_relations_spec': craft['relationships']} if 'relationships' in craft else {}),
            **({'character_atlas_references': atlas_refs} if atlas_refs else {}),
            **_studio_signals(j, 'story_cards'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats} if mats else {}),
        }
        def _validate_sc_full(data: dict) -> None:
            _validate_story_cards(data)
            errs = check_story_cards_consistency(
                book_outline['body'], data.get('world_cards'), data.get('character_cards')
            )
            if errs:
                raise ValueError('；'.join(errs))

        parsed = _run_json_step(
            plan_calls, 'sixstep:story_cards', STORY_CARDS_PROMPT, payload,
            _validate_sc_full, 'sixstep-story-cards-v1', step_id='story_cards',
        )
    from nw.substep_pipeline import independent_storylines, normalize_character_card, normalize_world_card

    specs: list[tuple[str, str, dict]] = []
    for idx, raw_w in enumerate(parsed.get('world_cards') or [], 1):
        w = normalize_world_card(raw_w) if isinstance(raw_w, dict) else {}
        cid = _nonempty(w.get('id'), f'world_{idx}')
        body = {'title': _nonempty(w.get('title'), f'世界规则 {idx}'), 'visibility': 'public', 'updated_at_chapter': 0}
        for opt in ('text', 'rule', 'limits', 'locations', 'travel_and_connections', 'exploration_hooks',
                    'professions_and_classes', 'physics_and_power_engine', 'advancement_paths',
                    'world_autonomous_events', 'opening_and_scene_world_anchors',
                    'lore_exposition_seeds', 'scene_visuals', 'resources', 'permissions', 'factions_and_hierarchy',
                    'time_and_terminology', 'structural_tension', 'cost', 'history', 'lifecycle_status'):
            if _nonempty(w.get(opt)):
                body[opt] = _nonempty(w.get(opt))
        if isinstance(raw_sec := (w.get('secrets') or w.get('world_secrets')), list) and raw_sec:
            clean_sec = [s for s in raw_sec[:8] if isinstance(s, dict) and (_nonempty(s.get('truth')) or _nonempty(s.get('visible_signs')))]
            if clean_sec:
                body['secrets'] = clean_sec
        if not {'rule', 'limits'} <= body.keys():
            body['text'] = _model_text(w, 'rule', 'limits', 'locations', 'professions_and_classes', 'physics_and_power_engine', 'advancement_paths', 'scene_visuals', 'resources', 'permissions', 'structural_tension')
        specs.append((cid, 'world', body))

    # Persist 2C independent_subplot_arcs / npc_autonomous_events as a dedicated world/plot tension card so Step 3 & 4 never lose them!
    raw_subplots = independent_storylines(parsed)
    if isinstance(raw_subplots, list) and raw_subplots:
        sp_lines = []
        for sp in raw_subplots:
            if isinstance(sp, dict) and _nonempty(sp.get('title')):
                trig = _nonempty(sp.get('trigger_window') or sp.get('trigger_event'))
                acts = _nonempty(sp.get('offscreen_actions') or sp.get('autonomous_actions'))
                imp = _nonempty(sp.get('convergence_impact') or sp.get('plot_turning_impact'))
                progression = sp.get('progression')
                wimp = _nonempty(sp.get('world_impact'))
                camp = _nonempty(sp.get('faction_stance'))
                actors_raw = sp.get('actors')
                actors_s = ('｜人物：' + '、'.join(str(a) for a in actors_raw if str(a).strip())) if isinstance(actors_raw, list) and actors_raw else ''
                sp_lines.append(
                    f"【{_nonempty(sp['title'])}】"
                    + (f"[{camp}]" if camp else '')
                    + actors_s
                    + (f"｜触发：{trig}" if trig else '')
                    + (f"｜自主行动：{acts}" if acts else '')
                    + (f"｜支线经过与后续安排：{progression}" if progression else '')
                    + (f"｜世界影响：{wimp}" if wimp else '')
                    + (f"｜撞线冲击：{imp}" if imp else '')
                )
        if sp_lines:
            specs.append((
                'world_independent_subplots',
                'world',
                {
                    'title': 'NPC自主事件与势力暗线时钟',
                    'world_autonomous_events': '；'.join(sp_lines)[:2400],
                    'structural_tension': '；'.join(sp_lines)[:2400],
                    'text': '\n'.join(sp_lines)[:3200],
                    'visibility': 'author_only',
                    'updated_at_chapter': 0,
                },
            ))

    # Persist 2C villain_schemes as a dedicated active tension card so Steps 3 & 4 schedule villain schemes like clockwork!
    raw_schemes = parsed.get('villain_schemes')
    if isinstance(raw_schemes, list) and raw_schemes:
        sch_lines = []
        for sc in raw_schemes[:6]:
            if isinstance(sc, dict) and _nonempty(sc.get('title')):
                mnm = _nonempty(sc.get('mastermind_name') or sc.get('mastermind_id'))
                motive = _nonempty(sc.get('motive_and_obsession'))
                tgt = _nonempty(sc.get('target_and_stakes'))
                stgs = _nonempty(sc.get('stages'))
                wk = _nonempty(sc.get('exposure_weakness'))
                trig = _nonempty(sc.get('trigger_window'))
                sch_lines.append(
                    f"【阴谋·{_nonempty(sc['title'])}】主谋：{mnm}｜动机执念：{motive}｜图谋：{tgt}｜步骤：{stgs}｜破绽：{wk}｜窗口：{trig}"
                )
        if sch_lines:
            specs.append((
                'world_villain_schemes',
                'world',
                {
                    'title': '反派阴谋链与暗流推进时钟',
                    'structural_tension': '；'.join(sch_lines)[:2400],
                    'text': '\n'.join(sch_lines)[:3200],
                    'visibility': 'author_only',
                    'updated_at_chapter': 0,
                },
            ))

    raw_chars_all = [c for c in (parsed.get('character_cards') or []) if isinstance(c, dict)]
    char_name_by_id = {
        _nonempty(c.get('id') or c.get('card_id') or c.get('character_id'), f'char_{i}'): _nonempty(c.get('name') or c.get('character_name'))
        for i, c in enumerate(raw_chars_all, 1)
    }
    for idx, raw_c in enumerate(raw_chars_all, 1):
        c = normalize_character_card(raw_c, name_by_id=char_name_by_id)
        cid = _nonempty(c.get('id'), f'char_{idx}')
        body: dict[str, Any] = {
            'name': _nonempty(c.get('name')),
            'visibility': 'public',
            'updated_at_chapter': 0,
        }
        for opt in ('text', 'role', 'want', 'character_tier', 'arc_type', 'golden_finger', 'identity_and_appearance', 'public_persona', 'appellations', 'fear_and_bottom_line', 'personal_secret',
                    'life_background', 'daily_life_and_routine', 'personal_key_events',
                    'character_depth', 'world_binding', 'story_function',
                    'decision_and_bias', 'moral_stance', 'physical_state',
                    'personality', 'emotional_traits', 'situation', 'knowledge_scope', 'ability_limits',
                    'world_cognition', 'advancement_cognition', 'resource_cognition', 'goal_cognition', 'identity_expertise',
                    'values_and_worldview_scale', 'high_value_pursuit', 'disdained_and_despised', 'obsession_or_distortion',
                    'initial_distance_to_protagonist', 'interaction_etiquette_and_tactics',
                    'cognitive_ceiling', 'cognitive_baseline', 'public_knowledge_scope', 'ongoing_affairs',
                    'operating_code', 'bound_atlas_id',
                    'speech_and_habits', 'memory_anchor', 'ooc_redline',
                    'arc_start', 'arc_direction', 'current_state', 'current_mood',
                    'lifecycle_status', 'appear_stage', 'first_appear_stage', 'last_known_location', 'attitudes_by_tier',
                    'voice', 'behavior', 'boundaries'):
            if _nonempty(c.get(opt)):
                body[opt] = _nonempty(c.get(opt))
        if c.get('first_appear_chapter') not in (None, ''):
            try:
                fac = int(c['first_appear_chapter'])
                if fac >= 0:
                    body['first_appear_chapter'] = fac
            except (TypeError, ValueError):
                pass
        if isinstance(c.get('bound_attitudes'), list):
            ba = [str(x).strip()[:60] for x in c['bound_attitudes'] if str(x or '').strip()][:4]
            if ba:
                body['bound_attitudes'] = ba
        if not {'role', 'want'} <= body.keys():
            body['text'] = _model_text(c, 'want', 'situation', 'personality', 'role', 'knowledge_scope', 'speech_and_habits')
        if _nonempty(c.get('speech_and_habits')) and 'voice' not in body:
            body['voice'] = _nonempty(c.get('speech_and_habits'))
        arcs = _normalize_arc_milestones(c.get('arc_milestones'))
        if arcs:
            body['arc_milestones'] = arcs
        rels = c.get('asymmetric_relations')
        if isinstance(rels, list) and rels:
            cleaned_rels = []
            for r in rels:
                if isinstance(r, dict) and (_nonempty(r.get('target_id')) or _nonempty(r.get('target_name'))):
                    cleaned_rels.append({
                        'target_id': _nonempty(r.get('target_id'), r.get('target_name')),
                        'target_name': _nonempty(r.get('target_name'), r.get('target_id')),
                        **({'counterparty_camp': _nonempty(r.get('counterparty_camp'))} if _nonempty(r.get('counterparty_camp')) else {}),
                        **({'initial_status': _nonempty(r.get('initial_status'))} if _nonempty(r.get('initial_status')) else {}),
                        **({'connection_event': _nonempty(r.get('connection_event'))} if _nonempty(r.get('connection_event')) else {}),
                        **({'perceived_tier': _nonempty(r.get('perceived_tier'))} if _nonempty(r.get('perceived_tier')) else {}),
                        **({'surface_attitude': _nonempty(r.get('surface_attitude'))} if _nonempty(r.get('surface_attitude')) else {}),
                        **({'true_attitude': _nonempty(r.get('true_attitude'))} if _nonempty(r.get('true_attitude')) else {}),
                        'attitude': _nonempty(r.get('attitude'), r.get('surface_attitude')),
                        'trust': _nonempty(r.get('trust')),
                        **({'shared_history': _nonempty(r.get('shared_history'))} if _nonempty(r.get('shared_history')) else {}),
                        'knows_about_target': _nonempty(r.get('knows_about_target')),
                        **({'evolution_path': _nonempty(r.get('evolution_path'))} if _nonempty(r.get('evolution_path')) else {}),
                        **({'attitude_evolution_stages': _nonempty(r.get('attitude_evolution_stages'))} if _nonempty(r.get('attitude_evolution_stages')) else {}),
                        'updated_at_chapter': 0,
                    })
            if cleaned_rels:
                body['asymmetric_relations'] = cleaned_rels
        specs.append((cid, 'character', body))

    if calibrated_book_outline and calibrated_book_outline != book_outline['body'] and book_outline.get('card_id'):
        specs.append((book_outline['card_id'], 'plot', calibrated_book_outline))
        book_outline['body'] = calibrated_book_outline

    saved, _ = _commit_cards_to_branch(
        j, 'story_cards', specs,
        '六步流程 · 步骤2：世界卡、人物卡与大纲校准', proposal_tag='sixstep-cards',
    )
    # Auto-register explicit world terminology (skip verbose descriptive titles without time_and_terminology).
    try:
        from nw.fact_ledger import upsert_fact_entry
        for cid, kind, body in specs:
            term_txt = _nonempty(body.get('time_and_terminology'))
            w_title = _nonempty(body.get('title'))
            if kind == 'world' and term_txt and w_title and len(w_title) <= 16 and '、' not in w_title and '，' not in w_title:
                upsert_fact_entry(
                    j.store,
                    name=w_title,
                    category='term',
                    first_chapter=0,
                    reader_known=term_txt[:260],
                    full_truth=_nonempty(body.get('limits') or body.get('structural_tension') or body.get('text'))[:360],
                    branch_id=j.head.branch_id,
                )
            elif kind == 'character' and (gf_txt := _nonempty(body.get('golden_finger'))) and not re.match(
                r'^(?:无|没有|暂无|无金手指|非金手指|无特殊)', gf_txt
            ):
                # The card describes the ability over the whole book. The chapter
                # plan, not the act of creating this card, schedules its use.
                gf_first_ch = 0
                gf_reveal_ch: int | None = None
                _m_gf_ch = re.search(r'第\s*(\d{1,3})\s*(?:[-–—至到]\s*\d{1,3}\s*)?章', gf_txt)
                if _m_gf_ch:
                    _parsed_gf_ch = int(_m_gf_ch.group(1))
                    if _parsed_gf_ch > 1:
                        gf_first_ch = _parsed_gf_ch
                        gf_reveal_ch = _parsed_gf_ch
                upsert_fact_entry(
                    j.store,
                    name=f"{_nonempty(body.get('name'), cid)}金手指",
                    category='term',
                    first_chapter=gf_first_ch,
                    planned_reveal_chapter=gf_reveal_ch,
                    reader_known=gf_txt[:260],
                    full_truth=_nonempty(body.get('ability_limits') or gf_txt)[:360],
                    branch_id=j.head.branch_id,
                )
    except Exception:
        pass
    return saved


# ── Step 3: 写卷纲 ─────────────────────────────────────────────────────────

VOLUME_OUTLINE_PROMPT = (
    '承接书纲、已有设定和前卷实际结果，写本卷从哪里起步、主角如何走到卷末。'
    '分章叙述主角在哪里、做了什么、当章有什么变化。谈话写所谈的事和结果，措辞交给正文写手。'
    '如有明确详略或知情界限，随相应章节记下。返回含 title 与 text 的 JSON；逐章安排可列在 detailed_chapters。'
)


def _validate_volume_outline(data: dict) -> None:
    if not isinstance(data, dict) or not _model_text(data, 'goal', 'turn', 'opening_situation',
                                                     'chapter_outline_summary', 'chapter_roadmap', 'ending_shift'):
        raise ValueError('请交付有实际推进安排的卷纲，可用正文式 text 描述')


def _volume_cast_character(row: dict, volume_index: int) -> dict:
    """Materialize a T2 volume/unit cast note with full playable living fields."""
    from nw.substep_pipeline import normalize_character_card

    norm = normalize_character_card(row) if isinstance(row, dict) else {}
    try:
        first_chapter = max(1, int(norm.get('first_appear_chapter') or row.get('first_appear_chapter') or 1))
    except (TypeError, ValueError):
        first_chapter = 1
    body: dict[str, Any] = {
        'name': _nonempty(norm.get('name') or row.get('name')),
        'role': _nonempty(norm.get('role') or row.get('role'), f'第{volume_index}卷阶段性人物'),
        'character_tier': _nonempty(norm.get('character_tier'), 'L2'),
        'appear_stage': _nonempty(norm.get('appear_stage') or row.get('appear_stage'), f'第{volume_index}卷'),
        'first_appear_chapter': first_chapter,
        'lifecycle_status': _nonempty(norm.get('lifecycle_status'), 'active' if first_chapter == 1 else 'unintroduced'),
    }
    for field, value in (
        ('want', norm.get('want') or row.get('want') or row.get('own_errand')),
        ('ongoing_affairs', norm.get('ongoing_affairs') or row.get('own_errand')),
        ('situation', norm.get('situation') or row.get('situation')),
        ('story_function', norm.get('story_function') or row.get('story_connection') or row.get('purpose')),
        ('public_persona', norm.get('public_persona') or row.get('public_persona')),
        ('speech_and_habits', norm.get('speech_and_habits') or row.get('speech_and_habits')),
        ('voice', norm.get('voice') or norm.get('speech_and_habits') or row.get('speech_and_habits')),
        ('knowledge_scope', norm.get('knowledge_scope') or row.get('knowledge_scope')),
        ('ability_limits', norm.get('ability_limits') or row.get('ability_limits')),
        ('fear_and_bottom_line', norm.get('fear_and_bottom_line') or row.get('fear_and_bottom_line')),
        ('ooc_redline', norm.get('ooc_redline') or row.get('ooc_redline')),
        ('decision_and_bias', norm.get('decision_and_bias') or row.get('decision_and_bias')),
        ('memory_anchor', norm.get('memory_anchor') or row.get('memory_anchor')),
        ('last_known_location', norm.get('last_known_location') or row.get('last_known_location')),
        ('change_conditions', row.get('exit_condition') or row.get('exit_or_reappear')),
        ('text', row.get('text') or row.get('surface_and_hidden') or row.get('story_connection') or norm.get('text')),
    ):
        if content := _nonempty(value):
            body[field] = content
    if isinstance(rels := norm.get('asymmetric_relations'), list) and rels:
        body['asymmetric_relations'] = rels
    if 'want' not in body and 'text' not in body:
        body['text'] = body.get('story_function') or body['role']
    return body


def _build_step1_adaptive_toolbox(
    j: Journal,
    prefs: dict[str, Any],
    paradigm: dict[str, Any] | None,
    *,
    limit: int = 4,
) -> list[dict[str, str]]:
    """Dynamically fetch combo/genre-matched macro-event & book-outline craft cards from library.db (read-only)."""
    try:
        from nw.narrative_paradigms import CRAFT_MODULES
        from nw.project_card import project_card_reference, reference_combo_id
        from nw.project_paths import resolve_library_db_path
        from nw.substep_pipeline import build_adaptive_craft_toolbox

        db_dims: list[str] = []
        for mid in ((paradigm or {}).get('core_craft_modules') or ()):
            for dm in (CRAFT_MODULES.get(mid, {}).get('db_dimensions') or ()):
                if dm not in db_dims:
                    db_dims.append(dm)
        ref = project_card_reference(j.store)
        combo_id = reference_combo_id(ref) or str((prefs or {}).get('combo_id') or '').strip()
        lib_db = resolve_library_db_path(j.store) or (j.store.directory.parent / 'library' / 'library.db')
        return build_adaptive_craft_toolbox(
            lib_db,
            (prefs or {}).get('genre_ids') or (),
            limit=limit,
            dimensions=db_dims,
            combo_id=combo_id or None,
            paradigm_id=(paradigm or {}).get('id'),
            target_step='book_outline',
        )
    except Exception:
        return []


def _build_step3_adaptive_toolbox(
    j: Journal,
    prefs: dict[str, Any],
    paradigm: dict[str, Any] | None,
    *,
    limit: int = 4,
) -> list[dict[str, str]]:
    """Dynamically fetch combo/genre-matched deconstructed plot/conflict/twist craft cards from library.db (read-only)."""
    try:
        from nw.narrative_paradigms import CRAFT_MODULES
        from nw.project_card import project_card_reference, reference_combo_id
        from nw.project_paths import resolve_library_db_path
        from nw.substep_pipeline import build_adaptive_craft_toolbox

        vol_db_dims: list[str] = []
        for mid in ((paradigm or {}).get('core_craft_modules') or ()):
            for dm in (CRAFT_MODULES.get(mid, {}).get('db_dimensions') or ()):
                if dm not in vol_db_dims:
                    vol_db_dims.append(dm)
        ref = project_card_reference(j.store)
        combo_id = reference_combo_id(ref) or str((prefs or {}).get('combo_id') or '').strip()
        lib_db = resolve_library_db_path(j.store) or (j.store.directory.parent / 'library' / 'library.db')
        return build_adaptive_craft_toolbox(
            lib_db,
            (prefs or {}).get('genre_ids') or (),
            limit=limit,
            dimensions=vol_db_dims,
            combo_id=combo_id or None,
            paradigm_id=(paradigm or {}).get('id'),
        )
    except Exception:
        return []


def run_volume_unlock_cards(
    calls: JobCalls,
    book_outline: dict,
    *,
    volume_index: int,
) -> dict[str, Any]:
    """Step 2V: Cross-volume on-demand unlock of new-region world cards, full character cards, and old-map dormancy.

    Triggered automatically before Step 3A when advancing to Volume 2+ under substep mode:
      - Reads 1W `world_macro_atlas` & `core_cast_roster` + prior volume summaries.
      - Upgrades dormant 1W strategic characters slated for `volume_index` into full 2B-grade living cards.
      - Expands newly entered 1W regions into tactical world cards (preserving secrets layer).
      - Transitions non-accompanying old-map characters to `lifecycle_status='dormant'` (full state intact, auto-wakeable).
    """
    j = calls.journal
    phase_tag = f'volume_unlock_v{volume_index}'
    if saved := _saved_design(j, phase_tag):
        return {'volume_index': volume_index, 'cards': saved[0], 'reused': True}

    plan_calls = calls.for_stage('plan')
    active = _active_cards(j.store, j.head)
    latest_plot = _latest_card_by_kind(active, 'plot')
    book_body = (
        latest_plot['body']
        if isinstance(latest_plot, dict) and isinstance(latest_plot.get('body'), dict)
        else (book_outline.get('body') if isinstance(book_outline, dict) else {})
    )
    existing_worlds = [c for c in active if c['kind'] == 'world']
    existing_chars = [c for c in active if c['kind'] == 'character']

    total_vols: int | None = None
    if isinstance(book_body.get('volume_roadmap'), list) and book_body['volume_roadmap']:
        total_vols = len(book_body['volume_roadmap'])
    elif isinstance(book_body.get('length_plan'), dict) and book_body['length_plan'].get('target_volumes'):
        try:
            total_vols = int(book_body['length_plan']['target_volumes'])
        except (TypeError, ValueError):
            total_vols = None

    from nw.major_event_specs import extract_volume_unlock_targets
    from nw.substep_pipeline import (
        SUB2V_VOLUME_UNLOCK_PROMPT,
        compile_sub2v_briefing,
        independent_storylines,
        normalize_character_card,
        normalize_world_card,
        validate_sub2v_unlock,
    )

    from nw.world_map import volume_map_context
    unlock_targets = extract_volume_unlock_targets(
        book_body.get('world_macro_atlas'),
        volume_index,
        existing_worlds,
        existing_chars,
        total_volumes=total_vols,
        volume_context=volume_map_context(book_body, volume_index),
    )
    req_cast_names = tuple(
        str(c.get('name') or '').strip()
        for c in (unlock_targets.get('unlock_cast') or ())
        if isinstance(c, dict) and str(c.get('name') or '').strip()
    )
    forb_cast_names = tuple(
        str(c.get('name') or '').strip()
        for c in (unlock_targets.get('future_locked_cast') or ())
        if isinstance(c, dict) and str(c.get('name') or '').strip()
    )

    protagonist_id = 'char_1'
    for c in existing_chars:
        cb = c.get('body') or {}
        if str(cb.get('character_tier') or '').strip().lower() == 'protagonist':
            protagonist_id = str(c.get('card_id') or 'char_1')
            break

    vol_summaries: list[Any] = []
    try:
        from nw.context.memory_orchestrator import list_volume_summaries
        vol_summaries = list_volume_summaries(
            j.store, branch_id=j.head.branch_id, before_chapter=max(1, _next_chapter_index(j.store, j.head)), limit=8,
        )
    except Exception:
        vol_summaries = []

    existing_char_roster = [
        {
            'id': c['card_id'],
            'name': _nonempty(c['body'].get('name')),
            'character_tier': _nonempty(c['body'].get('character_tier')),
            'role': _nonempty(c['body'].get('role')),
            'lifecycle_status': _nonempty(c['body'].get('lifecycle_status'), 'active'),
            'last_known_location': _nonempty(c['body'].get('last_known_location')),
            'current_state': _nonempty(c['body'].get('current_state')),
            'situation': _nonempty(c['body'].get('situation')),
        }
        for c in existing_chars
    ]
    existing_world_summaries = [
        f"{c['card_id']}《{_nonempty(c['body'].get('title'))}》"
        for c in existing_worlds
        if c['card_id'] not in ('world_villain_schemes', 'world_independent_subplots')
    ]

    prev_vol_map_unlock: Any = None
    prev_vol_card = next(
        (c for c in active if c['kind'] == 'volume' and c['card_id'] == f'volume_{volume_index - 1}'),
        None,
    )
    if isinstance(prev_vol_card, dict) and isinstance(prev_vol_card.get('body'), dict):
        pvb = prev_vol_card['body']
        for st_prev in reversed(pvb.get('volume_stages') or ()):
            if isinstance(st_prev, dict) and st_prev.get('map_unlock_trigger'):
                prev_vol_map_unlock = st_prev['map_unlock_trigger']
                break

    prefs = _wizard_prefs(j)
    payload_2v = {
        'volume_index': volume_index,
        'book_outline': book_body,
        'unlock_targets': unlock_targets,
        'volume_summaries': vol_summaries,
        **({'prev_volume_map_unlock': prev_vol_map_unlock} if prev_vol_map_unlock else {}),
        'existing_character_roster': existing_char_roster,
        'existing_world_summaries': existing_world_summaries,
        **({'wizard_preferences': prefs} if prefs else {}),
    }

    parsed = _run_json_step(
        plan_calls,
        f'sixstep:volume_unlock:{volume_index}:v1',
        SUB2V_VOLUME_UNLOCK_PROMPT,
        payload_2v,
        lambda d: validate_sub2v_unlock(
            d,
            required_unlock_cast_names=req_cast_names,
            forbidden_future_cast_names=forb_cast_names,
            protagonist_id=protagonist_id,
            require_any_unlock=bool(req_cast_names or (unlock_targets.get('unlock_regions')
                                                       and 'text' not in (book_body.get('world_macro_atlas') or {}))),
        ),
        'sixstep-volume-unlock-2v-v1',
        step_id='story_cards',
        max_kb_lookups=0,
        briefing_compiler=compile_sub2v_briefing,
        include_corpus_refs=False,
    )

    specs: list[tuple[str, str, dict]] = []
    cur_ch_mark = max(0, _next_chapter_index(j.store, j.head) - 1)
    existing_world_by_id = {c['card_id']: c for c in existing_worlds}
    existing_world_titles = {_nonempty(c['body'].get('title')) for c in existing_worlds}
    existing_char_by_id = {c['card_id']: c for c in existing_chars}
    existing_char_id_by_name = {
        _nonempty(c['body'].get('name')): c['card_id']
        for c in existing_chars
        if _nonempty(c['body'].get('name'))
    }

    # 1. Persist newly unlocked tactical world cards for this volume's new 1W regions
    for idx, raw_w in enumerate(parsed.get('new_world_cards') or [], 1):
        if not isinstance(raw_w, dict):
            continue
        w = normalize_world_card(raw_w)
        ttl = _nonempty(w.get('title'), f'第{volume_index}卷新域规则 {idx}')
        wid = _nonempty(w.get('id'), f'world_v{volume_index}_{idx}')
        if wid in existing_world_by_id or ttl in existing_world_titles:
            continue
        wbody: dict[str, Any] = {'title': ttl, 'visibility': 'public', 'updated_at_chapter': cur_ch_mark}
        for opt in ('text', 'rule', 'limits', 'locations', 'travel_and_connections', 'exploration_hooks',
                    'professions_and_classes', 'physics_and_power_engine', 'advancement_paths',
                    'world_autonomous_events', 'opening_and_scene_world_anchors',
                    'lore_exposition_seeds', 'scene_visuals', 'resources', 'permissions', 'factions_and_hierarchy',
                    'time_and_terminology', 'structural_tension', 'cost', 'history', 'lifecycle_status'):
            if _nonempty(w.get(opt)):
                wbody[opt] = _nonempty(w.get(opt))
        if isinstance(raw_sec := (w.get('secrets') or w.get('world_secrets')), list) and raw_sec:
            clean_sec = [s for s in raw_sec[:8] if isinstance(s, dict) and (_nonempty(s.get('truth')) or _nonempty(s.get('visible_signs')))]
            if clean_sec:
                wbody['secrets'] = clean_sec
        if not {'rule', 'limits'} <= wbody.keys():
            wbody['text'] = _model_text(
                w, 'rule', 'limits', 'locations', 'professions_and_classes',
                'physics_and_power_engine', 'advancement_paths', 'scene_visuals',
                'resources', 'permissions', 'structural_tension',
            )
        existing_world_by_id[wid] = {'card_id': wid, 'kind': 'world', 'body': wbody}
        existing_world_titles.add(ttl)
        specs.append((wid, 'world', wbody))

    # 2. Persist newly unlocked / upgraded full living character cards (2B-grade depth)
    raw_unlocked_chars = [c for c in (parsed.get('unlocked_character_cards') or []) if isinstance(c, dict)]
    name_map_2v = {
        **{cid: _nonempty(c['body'].get('name')) for cid, c in existing_char_by_id.items()},
        **{
            _nonempty(c.get('id') or c.get('card_id') or c.get('character_id'), f'char_v{volume_index}_{i}'): _nonempty(c.get('name') or c.get('character_name'))
            for i, c in enumerate(raw_unlocked_chars, 1)
        },
    }
    touched_char_ids: set[str] = set()
    for idx, raw_c in enumerate(raw_unlocked_chars, 1):
        c = normalize_character_card(raw_c, name_by_id=name_map_2v)
        cname = _nonempty(c.get('name'))
        if not cname:
            continue
        # If an existing thin/L2 card already has this exact name, upgrade it in-place rather than duplicating!
        matched_cid = existing_char_id_by_name.get(cname)
        cid = matched_cid or _nonempty(c.get('id'), f'char_v{volume_index}_{idx}')
        if not matched_cid and cid in existing_char_by_id:
            cid = f'char_v{volume_index}_{idx}'
        base_body = dict(existing_char_by_id[matched_cid]['body']) if matched_cid and matched_cid in existing_char_by_id else {}
        cbody: dict[str, Any] = {
            **base_body,
            'name': cname,
            'visibility': base_body.get('visibility') or 'public',
            'updated_at_chapter': cur_ch_mark,
        }
        for opt in ('text', 'role', 'want', 'character_tier', 'arc_type', 'golden_finger', 'identity_and_appearance',
                    'public_persona', 'appellations', 'fear_and_bottom_line', 'personal_secret',
                    'life_background', 'daily_life_and_routine', 'personal_key_events',
                    'character_depth', 'world_binding', 'story_function',
                    'decision_and_bias', 'moral_stance', 'physical_state',
                    'personality', 'emotional_traits', 'situation', 'knowledge_scope', 'ability_limits',
                    'world_cognition', 'advancement_cognition', 'resource_cognition', 'goal_cognition', 'identity_expertise',
                    'values_and_worldview_scale', 'high_value_pursuit', 'disdained_and_despised', 'obsession_or_distortion',
                    'initial_distance_to_protagonist', 'interaction_etiquette_and_tactics',
                    'cognitive_ceiling', 'cognitive_baseline', 'public_knowledge_scope', 'ongoing_affairs',
                    'operating_code', 'bound_atlas_id',
                    'speech_and_habits', 'memory_anchor', 'ooc_redline',
                    'arc_start', 'arc_direction', 'current_state', 'current_mood',
                    'appear_stage', 'first_appear_stage', 'last_known_location', 'attitudes_by_tier',
                    'voice', 'behavior', 'boundaries'):
            if _nonempty(c.get(opt)):
                cbody[opt] = _nonempty(c.get(opt))
        cbody.setdefault('appear_stage', f'第{volume_index}卷')
        if c.get('first_appear_chapter') not in (None, ''):
            try:
                fac = int(c['first_appear_chapter'])
                if fac >= 0:
                    cbody['first_appear_chapter'] = fac
            except (TypeError, ValueError):
                pass
        # Newly unlocked volume characters default to `unintroduced` until 3A/3B syncs their debut chapter or prose activates them.
        if not matched_cid:
            cbody['lifecycle_status'] = _nonempty(c.get('lifecycle_status'), 'unintroduced')
        elif cbody.get('lifecycle_status') == 'dormant':
            cbody['lifecycle_status'] = 'active'
        if not {'role', 'want'} <= cbody.keys():
            cbody['text'] = _model_text(c, 'want', 'situation', 'personality', 'role', 'knowledge_scope', 'speech_and_habits')
        if _nonempty(c.get('speech_and_habits')) and 'voice' not in cbody:
            cbody['voice'] = _nonempty(c.get('speech_and_habits'))
        if arcs := _normalize_arc_milestones(c.get('arc_milestones')):
            cbody['arc_milestones'] = arcs
        if isinstance(rels := c.get('asymmetric_relations'), list) and rels:
            existing_rels = [dict(r) for r in (base_body.get('asymmetric_relations') or ()) if isinstance(r, dict)]
            by_tgt = {str(r.get('target_id') or r.get('target_name') or ''): r for r in existing_rels}
            for r in rels:
                if isinstance(r, dict) and (_nonempty(r.get('target_id')) or _nonempty(r.get('target_name'))):
                    rk = _nonempty(r.get('target_id'), r.get('target_name'))
                    by_tgt[rk] = {
                        'target_id': rk,
                        'target_name': _nonempty(r.get('target_name'), rk),
                        **({'counterparty_camp': _nonempty(r.get('counterparty_camp'))} if _nonempty(r.get('counterparty_camp')) else {}),
                        **({'initial_status': _nonempty(r.get('initial_status'))} if _nonempty(r.get('initial_status')) else {}),
                        **({'connection_event': _nonempty(r.get('connection_event'))} if _nonempty(r.get('connection_event')) else {}),
                        **({'perceived_tier': _nonempty(r.get('perceived_tier'))} if _nonempty(r.get('perceived_tier')) else {}),
                        **({'surface_attitude': _nonempty(r.get('surface_attitude'))} if _nonempty(r.get('surface_attitude')) else {}),
                        **({'true_attitude': _nonempty(r.get('true_attitude'))} if _nonempty(r.get('true_attitude')) else {}),
                        'attitude': _nonempty(r.get('attitude'), r.get('surface_attitude')),
                        'trust': _nonempty(r.get('trust')),
                        **({'shared_history': _nonempty(r.get('shared_history'))} if _nonempty(r.get('shared_history')) else {}),
                        'knows_about_target': _nonempty(r.get('knows_about_target')),
                        'updated_at_chapter': cur_ch_mark,
                    }
            if by_tgt:
                cbody['asymmetric_relations'] = list(by_tgt.values())
        touched_char_ids.add(cid)
        existing_char_id_by_name[cname] = cid
        specs.append((cid, 'character', cbody))

    # 3. Park non-accompanying old-map characters into `dormant` (full state intact, auto-wakeable later)
    for raw_did in (parsed.get('dormant_character_ids') or []):
        did = str(raw_did or '').strip()
        if not did:
            continue
        if did not in existing_char_by_id and did in existing_char_id_by_name:
            did = existing_char_id_by_name[did]
        if did == protagonist_id or did not in existing_char_by_id or did in touched_char_ids:
            continue
        old_b = dict(existing_char_by_id[did]['body'])
        old_lc = str(old_b.get('lifecycle_status') or 'active').strip().lower()
        if old_lc in ('dead', 'retired', 'dormant'):
            continue
        old_b['lifecycle_status'] = 'dormant'
        hist = list(old_b.get('state_history') or [])
        hist.append({
            'chapter': cur_ch_mark,
            'summary': f'进入第{volume_index}卷：暂留旧域转入休眠 dormant（保留全部最新状态，重逢/传信时自动唤醒）',
            'change': 'lifecycle_status=dormant',
        })
        old_b['state_history'] = hist[-30:]
        touched_char_ids.add(did)
        specs.append((did, 'character', old_b))

    # 4. Reactivate dormant characters returning to the spotlight in this volume
    for raw_rid in (parsed.get('reactivated_character_ids') or []):
        rid = str(raw_rid or '').strip()
        if not rid:
            continue
        if rid not in existing_char_by_id and rid in existing_char_id_by_name:
            rid = existing_char_id_by_name[rid]
        if rid not in existing_char_by_id or rid in touched_char_ids:
            continue
        old_b = dict(existing_char_by_id[rid]['body'])
        old_lc = str(old_b.get('lifecycle_status') or 'active').strip().lower()
        if old_lc != 'dormant':
            continue
        old_b['lifecycle_status'] = 'active'
        hist = list(old_b.get('state_history') or [])
        hist.append({
            'chapter': cur_ch_mark,
            'summary': f'进入第{volume_index}卷：从异地休眠唤醒回 active',
            'change': 'lifecycle_status=active',
        })
        old_b['state_history'] = hist[-30:]
        touched_char_ids.add(rid)
        specs.append((rid, 'character', old_b))

    # 5. Append Vol-N villain schemes & NPC autonomous clocks into dedicated clock cards
    raw_schemes = parsed.get('villain_schemes')
    if isinstance(raw_schemes, list) and raw_schemes:
        sch_lines = []
        for sc in raw_schemes[:6]:
            if isinstance(sc, dict) and _nonempty(sc.get('title')):
                sch_lines.append(
                    f"【第{volume_index}卷阴谋·{_nonempty(sc['title'])}】"
                    f"主谋：{_nonempty(sc.get('mastermind_name') or sc.get('mastermind_id'))}"
                    f"｜动机执念：{_nonempty(sc.get('motive_and_obsession'))}"
                    f"｜图谋：{_nonempty(sc.get('target_and_stakes'))}"
                    f"｜步骤：{_nonempty(sc.get('stages'))}"
                    f"｜破绽：{_nonempty(sc.get('exposure_weakness'))}"
                    f"｜窗口：{_nonempty(sc.get('trigger_window'))}"
                )
        if sch_lines:
            prev_vs = existing_world_by_id.get('world_villain_schemes', {}).get('body') or {}
            prev_txt = _nonempty(prev_vs.get('text'))
            merged_txt = (prev_txt + '\n' + '\n'.join(sch_lines)).strip()[-3600:] if prev_txt else '\n'.join(sch_lines)[:3600]
            specs.append((
                'world_villain_schemes',
                'world',
                {
                    **prev_vs,
                    'title': prev_vs.get('title') or '反派阴谋链与暗流推进时钟',
                    'structural_tension': '；'.join(sch_lines)[:2400],
                    'text': merged_txt,
                    'visibility': 'author_only',
                    'updated_at_chapter': cur_ch_mark,
                },
            ))

    raw_auto = independent_storylines(parsed)
    if isinstance(raw_auto, list) and raw_auto:
        sp_lines = []
        for sp in raw_auto[:6]:
            if isinstance(sp, dict) and _nonempty(sp.get('title')):
                sp_lines.append(
                    f"【第{volume_index}卷暗流·{_nonempty(sp['title'])}】"
                    + (f"｜触发：{_nonempty(sp.get('trigger_window') or sp.get('trigger_event'))}" if _nonempty(sp.get('trigger_window') or sp.get('trigger_event')) else '')
                    + (f"｜自主行动：{_nonempty(sp.get('offscreen_actions') or sp.get('autonomous_actions'))}" if _nonempty(sp.get('offscreen_actions') or sp.get('autonomous_actions')) else '')
                    + (f"｜撞线冲击：{_nonempty(sp.get('convergence_impact') or sp.get('plot_turning_impact'))}" if _nonempty(sp.get('convergence_impact') or sp.get('plot_turning_impact')) else '')
                )
        if sp_lines:
            prev_sp = existing_world_by_id.get('world_independent_subplots', {}).get('body') or {}
            prev_txt = _nonempty(prev_sp.get('text'))
            merged_txt = (prev_txt + '\n' + '\n'.join(sp_lines)).strip()[-3600:] if prev_txt else '\n'.join(sp_lines)[:3600]
            specs.append((
                'world_independent_subplots',
                'world',
                {
                    **prev_sp,
                    'title': prev_sp.get('title') or 'NPC自主事件与势力暗线时钟',
                    'world_autonomous_events': '；'.join(sp_lines)[:2400],
                    'structural_tension': '；'.join(sp_lines)[:2400],
                    'text': merged_txt,
                    'visibility': 'author_only',
                    'updated_at_chapter': cur_ch_mark,
                },
            ))

    saved_cards: list[dict] = []
    if specs:
        saved_cards, _ = _commit_cards_to_branch(
            j, phase_tag, specs,
            f'六步流程 · 步骤2V：第{volume_index}卷按需解锁世界卡与人物卡',
            proposal_tag=f'sixstep-unlock-v{volume_index}',
        )
    return {
        'volume_index': volume_index,
        'cards': saved_cards,
        'unlock_targets': unlock_targets,
        'dormant_ids': list(parsed.get('dormant_character_ids') or ()),
        'reactivated_ids': list(parsed.get('reactivated_character_ids') or ()),
    }


def run_volume_outline(calls: JobCalls, book_outline: dict, *, volume_index: int = 1) -> dict:
    j = calls.journal
    if saved := _saved_design(j, 'volume_outline'):
        return saved[0][0]
    latest_plot = _latest_card_by_kind(_active_cards(j.store, j.head), 'plot')
    book_body = (latest_plot['body'] if isinstance(latest_plot, dict) and isinstance(latest_plot.get('body'), dict) else book_outline['body'])
    vol_id = f'volume_{volume_index}'
    author_revision = (j.request.get('governance_inputs') or {}).get('author_volume_stage_revision')

    # Single-volume short works whose book outline is already complete reuse it directly (0 LLM calls).
    if volume_index == 1 and book_body.get('single_volume') is True:
        if author_revision is not None:
            raise ValueError('短篇直接沿用书纲，没有可供修改后重新分章的卷级阶段')
        from nw.project_card import project_card_reference

        project_card_reference(j.store)
        roadmap = [x for x in (
            f"开篇：{book_body.get('opening_hook')}" if book_body.get('opening_hook') else '',
            f"转折：{book_body.get('key_turns')}" if book_body.get('key_turns') else '',
            f"收束：{book_body.get('ending_direction')}" if book_body.get('ending_direction') else '',
        ) if x]
        body: dict[str, Any] = {
            'title': f"第一卷 · {book_body['title']}",
            'reused_from_book': True,
            'visibility': 'public',
        }
        fields = {'opening_situation': ('opening_hook', 'conflict'), 'goal': ('protagonist_want',),
                  'key_choices': ('choice',), 'turn': ('key_turns', 'choice'), 'ending_shift': ('ending_direction',),
                  'volume_antagonist': ('antagonist_force',)}
        for key, sources in fields.items():
            value = next((book_body[name] for name in sources if book_body.get(name)), '')
            if value:
                body[key] = value
        if roadmap:
            body['chapter_roadmap'] = roadmap
        if book_body.get('text') or not {'goal', 'turn'} <= body.keys():
            body['text'] = _model_text(book_body, 'protagonist_want', 'conflict', 'key_turns',
                                       'choice', 'cost', 'consequence', 'ending_direction')
        saved, _ = _commit_cards_to_branch(
            j, 'volume_outline', [(vol_id, 'volume', body)],
            '六步流程 · 步骤3：单卷直接沿用书纲', proposal_tag='sixstep-vol-reuse',
        )
        return saved[0]

    plan_calls = calls.for_stage('plan')
    active = _active_cards(j.store, j.head)
    # Auto-compress previous volume into L2 volume_summaries when advancing to Volume N > 1.
    if volume_index > 1:
        try:
            from nw.context.memory_orchestrator import list_volume_summaries, save_volume_summary
            existing_vs = {vs['volume_index'] for vs in list_volume_summaries(j.store, branch_id=j.head.branch_id)}
            prev_vol_idx = volume_index - 1
            if prev_vol_idx not in existing_vs:
                prev_vol = next((c for c in active if c['kind'] == 'volume' and c['card_id'] == f'volume_{prev_vol_idx}'), None)
                if prev_vol:
                    vb = prev_vol['body']
                    pt = vb.get('pacing_table') if isinstance(vb.get('pacing_table'), list) else []
                    ch_starts = [int(r['chapter_start']) for r in pt if isinstance(r, dict) and type(r.get('chapter_start')) is int]
                    ch_ends = [int(r['chapter_end']) for r in pt if isinstance(r, dict) and type(r.get('chapter_end')) is int]
                    c_start = min(ch_starts) if ch_starts else 1
                    c_end = max(ch_ends) if ch_ends else max(c_start, _next_chapter_index(j.store) - 1)
                    done_notes = [str(r.get('actual_note')).strip() for r in pt if isinstance(r, dict) and str(r.get('actual_note') or '').strip()]
                    sum_parts = [
                        f"目标：{vb.get('goal', '')}",
                        f"转折：{vb.get('turn', '')}",
                        f"卷末变化：{vb.get('ending_shift', '')}" if vb.get('ending_shift') else '',
                        ('关键实写：' + '；'.join(done_notes[-4:])) if done_notes else '',
                    ]
                    open_p = [str(c['body'].get('title') or c['card_id']) for c in active if c['kind'] == 'promise']
                    save_volume_summary(
                        j.store,
                        branch_id=j.head.branch_id,
                        volume_index=prev_vol_idx,
                        title=str(vb.get('title') or f'第{prev_vol_idx}卷'),
                        chapter_start=c_start,
                        chapter_end=max(c_start, c_end),
                        summary_text='｜'.join(x for x in sum_parts if x)[:500],
                        open_promises=open_p[:12],
                    )
        except Exception:
            pass
    prefs = _wizard_prefs(j)
    outline_length_vol = book_body.get('length_plan') if isinstance(book_body.get('length_plan'), dict) else {}
    if prefs.get('length_mode') == 'tiered' and not prefs.get('target_words') and outline_length_vol.get('target_words'):
        prefs = {**prefs, 'target_words': outline_length_vol['target_words']}
    vol_words_hint = _target_words_hint(prefs)
    compact_book_for_step3 = {
        bk: book_body[bk]
        for bk in (
            'title', 'core_selling_point', 'reader_promise', 'protagonist_payoff_dna',
            'protagonist_emotional_anchor', 'no_easy_exit', 'story_drive_mode',
            'golden_finger', 'golden_finger_tree', 'escalation_ladder',
            'combo_design_blueprint', 'long_lines', 'core_mystery_and_symbol', 'length_plan', 'world_macro_atlas',
        )
        if book_body.get(bk)
    }
    if cur_vme_3 := _volume_master_event_for(book_body, volume_index):
        compact_book_for_step3['current_volume_master_event'] = cur_vme_3
    vol_q = str(book_body.get('conflict') or book_body.get('title') or '')
    if volume_index == 1:
        vol_q += ' 黄金三章 开篇'
    mats = _step_materials(
        j, 'volume_outline', vol_q, limit=4, exclude_opening_only=(volume_index > 1),
    )
    usage_rules = step_usage_rules('volume_outline')
    from nw.craft_specs import build_stage_craft_spec_packet
    craft_specs = _load_craft_specs(j)
    craft_plot = build_stage_craft_spec_packet('volume_outline', 'volume', craft_specs)
    from nw.substep_pipeline import (
        SUB3A_VOLUME_STORY_PROMPT,
        SUB3B_VOLUME_PACING_PROMPT,
        SUB3U_UNIT_CRAFT_PROMPT,
        build_adaptive_craft_toolbox,
        chapter_planning_method,
        compile_sub3a_briefing,
        compile_sub3b_briefing,
        compile_sub3u_unit_briefing,
        merge_volume_outline_substeps,
        normalize_unit_blueprint,
        should_use_substeps,
        validate_sub3a_volume_story,
        validate_sub3b_volume_pacing,
        validate_sub3u_unit_craft,
        volume_stage_display_text,
        volume_story_card_reference,
    )
    from nw.narrative_paradigms import get_explicit_material_specs
    vol_paradigm = _resolve_job_paradigm(j, prefs, book_body)
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)
    if author_revision is not None and not use_substeps:
        raise ValueError('作者修改卷级阶段需要启用分章制作流程')
    vol_start_ch_sync = 1
    if use_substeps:
        source_pre = author_revision.get('source') if author_revision is not None else None
        _skip_unlock = bool((j.request.get('governance_inputs') or {}).get('skip_volume_unlock', False))
        if volume_index >= 2 and source_pre is None and not _skip_unlock:
            run_volume_unlock_cards(calls, book_outline, volume_index=volume_index)
            active = _active_cards(j.store, j.head)
        step3_toolbox = _build_step3_adaptive_toolbox(j, prefs, vol_paradigm, limit=4)
        # Load cross-volume real ledgers (prior volume summaries, unclosed promises & confirmed static facts)
        vol_summaries_3a: list[Any] = []
        vol_fact_ledger_3a: Any = None
        vol_accepted_facts_3a: list[dict[str, Any]] = []
        vol_promises_3a = [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'promise']
        from nw.outline_refinement import collect_continuing_volume_sub_arcs
        continuing_subs_3a = collect_continuing_volume_sub_arcs(active, current_volume_index=volume_index)
        next_ch_3a = _next_chapter_index(j.store, j.head)
        try:
            from nw.context.memory_orchestrator import list_volume_summaries
            vol_summaries_3a = list_volume_summaries(j.store, branch_id=j.head.branch_id, before_chapter=max(1, next_ch_3a), limit=8)
        except Exception:
            vol_summaries_3a = []
        try:
            snap_3a = revision_state(j.store, j.head)
            ops_3a = selected_operations(j.store, snap_3a)
            raw_facts_3a = [asdict(f) for f in replay(baseline_for(j.store, j.head.branch_id), ops_3a)]
            vol_accepted_facts_3a = [
                f for f in raw_facts_3a if isinstance(f, dict) and str(f.get('claim') or '') == 'fact'
            ][-18:]
        except Exception:
            vol_accepted_facts_3a = []
        try:
            from nw.fact_ledger import build_writer_fact_ledger_packet
            vol_fact_ledger_3a = build_writer_fact_ledger_packet(
                j.store, branch_id=j.head.branch_id, chapter_index=max(1, next_ch_3a), max_chars=900
            )
        except Exception:
            vol_fact_ledger_3a = None
        mats_3a = _merge_explicit_materials(
            j, 'volume_outline', get_explicit_material_specs('3A'),
            _step_materials(
                j, 'volume_outline',
                vol_q + ' 41.6 多线并行 154 主线支线 伏笔回收 人物成长 关键选择',
                limit=4,
                exclude_opening_only=(volume_index > 1),
            ),
            limit=20,
        )
        from nw.momentum_ledger import build_momentum_advisory_packet
        vol_momentum = build_momentum_advisory_packet(
            j.store,
            branch_id=j.head.branch_id,
            current_chapter=next_ch_3a,
            book_outline=book_body,
            active_cards=active,
            pacing_speed=str(vol_paradigm.get('pacing_speed') or 'standard'),
            paradigm_id=str(vol_paradigm.get('id') or ''),
            stage_engine_id=str(vol_paradigm.get('default_stage_engine_ch1') or ''),
        )
        vol_active_chars_3a = []
        vol_dormant_guard_3a = []
        for c in active:
            if c['kind'] != 'character':
                continue
            lc_3a = str((c.get('body') or {}).get('lifecycle_status') or 'active').strip().lower()
            if lc_3a in ('dead', 'retired'):
                continue
            if lc_3a == 'dormant':
                nm_d = _nonempty((c.get('body') or {}).get('name'), c['card_id'])
                loc_d = _nonempty((c.get('body') or {}).get('last_known_location'))
                vol_dormant_guard_3a.append(
                    f"{nm_d}（{c['card_id']}，暂留{loc_d or '旧域'}，最新状态:{_nonempty((c.get('body') or {}).get('current_state'))[:70]}）"
                )
                continue
            vol_active_chars_3a.append(volume_story_card_reference({'id': c['card_id'], **c['body']}, character=True))
        payload_3a = {
            'volume_index': volume_index,
            'book_outline': book_body,
            'world_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'world'],
            'character_cards': vol_active_chars_3a,
            **({'dormant_cast_guard': vol_dormant_guard_3a} if vol_dormant_guard_3a else {}),
            'chapter_planning_method': chapter_planning_method(craft_specs.get('plot_pacing')),
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'target_words_hint': vol_words_hint} if vol_words_hint else {}),
            **({'volume_summaries': vol_summaries_3a} if vol_summaries_3a else {}),
            **({'continuing_prev_volume_sub_arcs': continuing_subs_3a} if continuing_subs_3a else {}),
            **({'active_promises': vol_promises_3a} if vol_promises_3a else {}),
            **({'accepted_facts': vol_accepted_facts_3a} if vol_accepted_facts_3a else {}),
            **({'fact_ledger': vol_fact_ledger_3a} if vol_fact_ledger_3a else {}),
            **({'adaptive_craft_toolbox': step3_toolbox} if step3_toolbox else {}),
            **({'momentum_advisory': {'recent_history': vol_momentum['recent_history']}}
               if vol_momentum.get('recent_history') else {}),
            **{k: v for k, v in _studio_signals(j, 'volume_outline').items()
               if k in ('foreshadowing_opportunities', 'signal_vs_spoiler_guard')},
            **({'step_materials': mats_3a} if mats_3a else {}),
        }
        source = author_revision.get('source') if author_revision is not None else None
        if source is not None:
            from nw.volume_editing import read_volume_revision_source

            sub3a = read_volume_revision_source(j, volume_index, source)
        else:
            from nw.major_event_specs import collect_known_story_entities

            known_ents_3a = collect_known_story_entities(
                payload_3a.get('world_cards'),
                payload_3a.get('character_cards'),
                book_body.get('macro_landmarks_and_bosses'),
                world_macro_atlas=book_body.get('world_macro_atlas'),
                book_major_events=book_body.get('book_major_events'),
                book_sub_arcs=book_body.get('sub_arcs'),
            )
            sub3a = _run_json_step(
                plan_calls, f'sixstep:volume_outline:{volume_index}:sub1_story', SUB3A_VOLUME_STORY_PROMPT, payload_3a,
                lambda d, _ke=known_ents_3a: validate_sub3a_volume_story(d, known_entities=_ke),
                'sixstep-volume-outline-3a-v1', step_id='volume_outline',
                max_kb_lookups=1, briefing_compiler=compile_sub3a_briefing,
            )
        volume_key = f'sixstep:volume_outline:{volume_index}'
        edit_key = volume_key + ':stage_edit'
        stages = sub3a.get('volume_stages') or []
        stage_rows = [
            {'stage': n, 'journey': stage['protagonist_journey'],
             **{key: stage[key] for key in ('title', 'chapter_range', 'key_encounters_and_turns', 'consequence_ripples') if stage.get(key)}}
            for n, stage in enumerate(stages, 1)
            if isinstance(stage, dict) and isinstance(stage.get('protagonist_journey'), str) and stage['protagonist_journey'].strip()
        ]
        # Resuming a volume with a previously frozen chapter plan keeps its original handoff.
        # Stage-edit review is opt-in (avoids an extra rewrite pass on every volume by default).
        _gov3_edit = j.request.get('governance_inputs') if isinstance(j.request.get('governance_inputs'), dict) else {}
        _enable_stage_edit = _gov3_edit.get('enable_volume_stage_edit', False) is True
        if (
            source is None
            and stage_rows
            and plan_calls.provider.name != 'fake'
            and (j.latest(edit_key) or (_enable_stage_edit and not j.latest(volume_key)))
        ):
            from nw.context.stage_briefings import format_project_card_prose
            from nw.volume_editing import VOLUME_EDITOR_PROMPT, apply_volume_edits

            def _compile_stage_edit_briefing(p: dict[str, Any]) -> str:
                lines = [f"## 本卷标题：{p.get('volume_title') or f'第{volume_index}卷'}"]
                bs = p.get('book_story') if isinstance(p.get('book_story'), dict) else {}
                if bs.get('opening_arc_promise'):
                    lines.append(f"- 开篇承诺：{bs['opening_arc_promise']}")
                if bs.get('text'):
                    lines.append(f"- 全书书纲：{str(bs['text'])[:1200]}")
                lines.append('\n## 待审校的卷内阶段经过（按 stage 编号审视重复与起承衔接）')
                for st in (p.get('stages') or ()):
                    if not isinstance(st, dict):
                        continue
                    hdr = f"### 阶段 {st.get('stage', '')}"
                    if st.get('title'):
                        hdr += f" · {st['title']}"
                    if st.get('chapter_range'):
                        hdr += f"（{st['chapter_range']}）"
                    lines.append(hdr)
                    lines.append(f"- 经过：{st.get('journey', '')}")
                    if st.get('key_encounters_and_turns'):
                        lines.append(f"- 关键转折：{st['key_encounters_and_turns']}")
                    if st.get('consequence_ripples'):
                        lines.append(f"- 后果余波：{st['consequence_ripples']}")
                if p.get('ending'):
                    lines.append(f"\n## 本卷卷末抵达变化\n{p['ending']}")
                if proj := format_project_card_prose(p.get('project_card_reference'), compact_concept_guide=True):
                    lines.append('\n' + proj)
                return '\n'.join(lines)

            edit_result = _run_json_step(
                calls.for_stage('review'), edit_key, VOLUME_EDITOR_PROMPT,
                {'book_story': {key: book_body[key] for key in ('text', 'opening_arc_promise', 'volume_roadmap') if book_body.get(key)},
                 'volume_title': sub3a.get('title'),
                 'stages': stage_rows, 'ending': sub3a.get('ending_shift')},
                lambda result: apply_volume_edits(sub3a, result), 'sixstep-volume-stage-edit-v1',
                max_kb_lookups=0, briefing_compiler=_compile_stage_edit_briefing,
                include_corpus_refs=False, include_stage_handoff=False,
            )
            sub3a = apply_volume_edits(sub3a, edit_result)
        if author_revision is not None:
            from nw.volume_editing import apply_author_volume_revision

            sub3a = apply_author_volume_revision(sub3a, author_revision, volume_index)
        char_arc_roster = [
            {
                'id': c['card_id'],
                'name': c['body'].get('name', ''),
                'role': c['body'].get('role', ''),
                'character_tier': c['body'].get('character_tier', ''),
                'want': c['body'].get('want', ''),
                'arc_start': c['body'].get('arc_start', ''),
                'arc_direction': c['body'].get('arc_direction', ''),
                'arc_milestones': c['body'].get('arc_milestones') or [],
            }
            for c in active if c['kind'] == 'character'
        ]
        # Resolve true volume starting chapter (Vol 1 starts at 1; Vol 2+ starts at next_ch_3a or roadmap/stage span!)
        vol_start_ch = max(1, int(next_ch_3a or 1))
        if volume_index > 1 and vol_start_ch == 1:
            if isinstance(sub3a.get('volume_stages'), list) and sub3a['volume_stages'] and isinstance(sub3a['volume_stages'][0], dict):
                st0_lo, _ = _parse_chapter_bounds(sub3a['volume_stages'][0], 1)
                if st0_lo > 1:
                    vol_start_ch = st0_lo
            if vol_start_ch == 1 and isinstance(book_body.get('volume_roadmap'), list):
                for _vr_item in book_body['volume_roadmap']:
                    if isinstance(_vr_item, dict) and str(_vr_item.get('volume_index') or '') == str(volume_index):
                        _rm_nums = [int(m) for m in re.findall(r'\d+', str(_vr_item.get('chapter_span') or _vr_item.get('chapter_range') or ''))]
                        if _rm_nums and _rm_nums[0] > 1:
                            vol_start_ch = _rm_nums[0]
                        break
        vol_start_ch_sync = vol_start_ch
        from nw.volume_allocation import unassigned_chapters, volume_last_chapter
        last_ch = volume_last_chapter(sub3a, book_body, volume_index)
        vol_end_ch = min(vol_start_ch + 4, last_ch) if last_ch and last_ch >= vol_start_ch else vol_start_ch + 4
        missing_slots = unassigned_chapters(sub3a, vol_start_ch, vol_end_ch)
        unit_1_bp: dict[str, Any] | None = None
        if missing_slots and not j.store.test_mode:
            mats_3u = _merge_explicit_materials(
                j,
                'volume_outline',
                get_explicit_material_specs('3U'),
                _step_materials(
                    j,
                    'volume_outline',
                    '122.8 章节推进量 详略取舍 分章 情节承接',
                    limit=3,
                    exclude_opening_only=(volume_index > 1),
                ),
                limit=15,
            )
            payload_3u = {
            'volume_story_3a': sub3a,
                'volume_index': volume_index,
                'start_chapter': vol_start_ch,
                'end_chapter': vol_end_ch,
                **({'book_outline': compact_book_for_step3} if compact_book_for_step3 else {}),
                'world_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'world'],
                'character_cards': vol_active_chars_3a,
                **({'dormant_cast_guard': vol_dormant_guard_3a} if vol_dormant_guard_3a else {}),
                **({'volume_sub_arcs': sub3a['sub_arcs']} if isinstance(sub3a.get('sub_arcs'), list) and sub3a['sub_arcs'] else {}),
                **({'volume_summaries': vol_summaries_3a} if vol_summaries_3a else {}),
                **({'active_promises': vol_promises_3a} if vol_promises_3a else {}),
                **({'accepted_facts': vol_accepted_facts_3a} if vol_accepted_facts_3a else {}),
                **({'fact_ledger': vol_fact_ledger_3a} if vol_fact_ledger_3a else {}),
                **({'adaptive_craft_toolbox': step3_toolbox} if step3_toolbox else {}),
                **({'wizard_preferences': prefs} if prefs else {}),
                **({'target_words_hint': vol_words_hint} if vol_words_hint else {}),
                **({'step_materials': mats_3u} if mats_3u else {}),
            }
            raw_unit_1 = _run_json_step(
                plan_calls,
                f'sixstep:volume_outline:{volume_index}:unit_1',
                SUB3U_UNIT_CRAFT_PROMPT,
                payload_3u,
                lambda d: validate_sub3u_unit_craft(d, missing=missing_slots),
                'sixstep-volume-unit-3u-v1',
                step_id='volume_outline',
                max_kb_lookups=0,
                briefing_compiler=lambda p, _vs=sub3a: compile_sub3u_unit_briefing(p, _vs),
                include_corpus_refs=False,
            )
            unit_1_bp = normalize_unit_blueprint(raw_unit_1, start_chapter=vol_start_ch, end_chapter=vol_end_ch)
            # A frozen legacy unit can describe an episode without allocating
            # its later chapters. Request only the contiguous assigned prefix.
            if not unit_1_bp.get('chapter_slots') and missing_slots[0] > vol_start_ch:
                vol_end_ch = missing_slots[0] - 1

        mats_3b = _merge_explicit_materials(
            j,
            'volume_outline',
            get_explicit_material_specs('3B'),
            _step_materials(
                j,
                'volume_outline',
                '122.8 章节推进量 事件取舍 人物选择 变化与后果',
                limit=3,
                exclude_opening_only=(volume_index > 1),
            ),
            limit=14,
        )
        payload_3b = {
            'volume_index': volume_index,
            'start_chapter': vol_start_ch,
            'end_chapter': vol_end_ch,
            'volume_story_3a': sub3a,
            **({'volume_sub_arcs': sub3a['sub_arcs']} if isinstance(sub3a.get('sub_arcs'), list) and sub3a['sub_arcs'] else {}),
            **({'active_promises': vol_promises_3a} if vol_promises_3a else {}),
            **({'current_unit_blueprint': unit_1_bp} if unit_1_bp else {}),
            **({'book_outline': compact_book_for_step3} if compact_book_for_step3 else {}),
            **({'author_volume_stage_receipt': {
                'base_sha256': author_revision['base_sha256'], 'adopted_sha256': content_sha256(sub3a),
                'reason': author_revision['reason'], 'source': source,
            }} if author_revision is not None else {}),
            'world_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'world'],
            'character_cards': vol_active_chars_3a,
            **({'dormant_cast_guard': vol_dormant_guard_3a} if vol_dormant_guard_3a else {}),
            **({'character_arcs': char_arc_roster} if char_arc_roster else {}),
            **({'volume_summaries': vol_summaries_3a} if vol_summaries_3a else {}),
            **({'accepted_facts': vol_accepted_facts_3a} if vol_accepted_facts_3a else {}),
            **({'fact_ledger': vol_fact_ledger_3a} if vol_fact_ledger_3a else {}),
            **({'adaptive_craft_toolbox': step3_toolbox} if step3_toolbox else {}),
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'target_words_hint': vol_words_hint} if vol_words_hint else {}),
            'chapter_planning_method': chapter_planning_method(craft_specs.get('plot_pacing')),
            **({'step_materials': mats_3b} if mats_3b else {}),
        }
        def check_initial_batch(data):
            validate_sub3b_volume_pacing(data, start_chapter=vol_start_ch, end_chapter=vol_end_ch)

        sub3b = _run_json_step(
            plan_calls, f'sixstep:volume_outline:{volume_index}', SUB3B_VOLUME_PACING_PROMPT, payload_3b,
            check_initial_batch, 'sixstep-volume-outline-3b-v1', step_id='volume_outline',
            max_kb_lookups=1,
            briefing_compiler=lambda p, _vs=sub3a: compile_sub3b_briefing(p, _vs),
            include_corpus_refs=True,
        )
        parsed = merge_volume_outline_substeps(sub3a, sub3b, unit_blueprint=unit_1_bp)
        _validate_volume_outline(parsed)
        # Step 3.5: zero-token chapter-blueprint substance check + optional editorial stress-test gate (1 surgical repair)
        from nw.substep_pipeline import check_volume_chapters_substance
        _gov3 = j.request.get('governance_inputs') if isinstance(j.request.get('governance_inputs'), dict) else {}
        _enable_vol_gate = _gov3.get('enable_volume_gate', False) is True
        _sub3_issues = check_volume_chapters_substance(parsed.get('detailed_chapters'))
        _upgrade_notes_3: list[str] = list(_sub3_issues)
        if _enable_vol_gate:
            from nw.narrative_paradigms import build_volume_blueprint_stress_test_prompt
            _gate3 = _run_json_step(
                plan_calls,
                f'sixstep:volume_outline:{volume_index}:stress_gate:v1',
                build_volume_blueprint_stress_test_prompt(vol_paradigm),
                {'candidate_volume_outline': parsed, 'substance_issues': _sub3_issues},
                lambda d: None if isinstance(d, dict) and d.get('verdict') else (_ for _ in ()).throw(ValueError('invalid gate')),
                'sixstep-volume-blueprint-gate-v1',
                step_id='volume_outline',
                max_kb_lookups=0,
                include_corpus_refs=False,
            )
            if isinstance(_gate3, dict) and str(_gate3.get('verdict') or '').strip() == 'rework_volume':
                _upgrade_notes_3.extend(str(x) for x in (_gate3.get('weaknesses') or ()) if str(x or '').strip())
                if _su3 := _nonempty(_gate3.get('surgical_upgrade')):
                    _upgrade_notes_3.append(_su3)
        if _upgrade_notes_3 and (not j.store.test_mode):
            _repair_prefix_3 = (
                '## 【第 3.5 步卷纲与章纲体检定点补强参考（补实具体事件、张弛节奏与可见局面变化）】\n'
                + '\n'.join(f'- {x}' for x in _upgrade_notes_3[:8])
            )
            _repaired_3b = _run_json_step(
                plan_calls, f'sixstep:volume_outline:{volume_index}:upgrade1', SUB3B_VOLUME_PACING_PROMPT,
                {**payload_3b, 'candidate_detailed_chapters': parsed.get('detailed_chapters') or [], 'volume_upgrade_issues': _upgrade_notes_3[:8]},
                check_initial_batch, 'sixstep-volume-outline-3b-upgrade-v1', step_id='volume_outline',
                max_kb_lookups=1,
                briefing_prefix=_repair_prefix_3,
                briefing_compiler=lambda p, _vs=sub3a: compile_sub3b_briefing(p, _vs),
                include_corpus_refs=False,
            )
            parsed = merge_volume_outline_substeps(sub3a, {**sub3b, **_repaired_3b}, unit_blueprint=unit_1_bp)
            _validate_volume_outline(parsed)
    else:
        from nw.narrative_paradigms import CRAFT_MODULES
        vol_db_dims: list[str] = []
        for mid in (vol_paradigm.get('core_craft_modules') or ()):
            for dm in (CRAFT_MODULES.get(mid, {}).get('db_dimensions') or ()):
                if dm not in vol_db_dims:
                    vol_db_dims.append(dm)
        from nw.project_card import project_card_reference, reference_combo_id
        from nw.project_paths import resolve_library_db_path
        _v3_ref = project_card_reference(j.store)
        _v3_combo = reference_combo_id(_v3_ref) or str(prefs.get('combo_id') or '').strip()
        lib_db_v3 = resolve_library_db_path(j.store) or (j.store.directory.parent / 'library' / 'library.db')
        adaptive_toolbox = build_adaptive_craft_toolbox(
            lib_db_v3,
            prefs.get('genre_ids') or (),
            limit=6,
            dimensions=vol_db_dims,
            combo_id=_v3_combo or None,
            paradigm_id=vol_paradigm.get('id'),
        )
        payload = {
            'volume_index': volume_index,
            'book_outline': book_body,
            'world_cards': [c['body'] for c in active if c['kind'] == 'world'],
            'character_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'character'],
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
            **({'adaptive_craft_toolbox': adaptive_toolbox} if adaptive_toolbox else {}),
            **_studio_signals(j, 'volume_outline'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats} if mats else {}),
        }
        parsed = _run_json_step(
            plan_calls, f'sixstep:volume_outline:{volume_index}', VOLUME_OUTLINE_PROMPT, payload,
            _validate_volume_outline, 'sixstep-volume-outline-v1', step_id='volume_outline',
        )
    from nw.substep_pipeline import normalize_volume_outline
    parsed = normalize_volume_outline(parsed)
    body = {
        'title': _nonempty(parsed.get('title'), f'第{volume_index}卷'),
        'visibility': 'public',
    }
    for opt in ('text', 'goal', 'turn', 'opening_situation', 'volume_antagonist', 'key_choices', 'ending_shift',
                'protagonist_arc_stage', 'volume_promises', 'chapter_outline_summary', 'ending_direction', 'chosen_craft'):
        if _nonempty(parsed.get(opt)):
            body[opt] = _nonempty(parsed.get(opt))
    if not parsed.get('volume_stages') and not {'goal', 'turn'} <= body.keys():
        body['text'] = _model_text(parsed, 'goal', 'turn', 'opening_situation',
                                   'chapter_outline_summary', 'chapter_roadmap', 'ending_shift')
    if isinstance(parsed.get('chapter_roadmap'), list):
        rm = [str(x).strip() for x in parsed['chapter_roadmap'] if str(x).strip()]
        if rm:
            body['chapter_roadmap'] = rm
    if vol_arcs := _normalize_volume_arcs(parsed.get('volume_arcs')):
        body['volume_arcs'] = vol_arcs
    if isinstance(v_stages := parsed.get('volume_stages'), list) and v_stages:
        clean_vs = [row for row in v_stages if isinstance(row, dict)]
        if clean_vs:
            body['volume_stages'] = clean_vs
            if 'text' not in body and (display := volume_stage_display_text(clean_vs)):
                body['text'] = display
    if isinstance(l2_cast := parsed.get('volume_l2_cast'), list) and l2_cast:
        clean_l2 = [row for row in l2_cast[:16] if isinstance(row, dict) and _nonempty(row.get('name'))]
        if clean_l2:
            body['volume_l2_cast'] = clean_l2
    if isinstance(c_slots := parsed.get('chapter_slots'), list) and c_slots:
        clean_cs = [row for row in c_slots if isinstance(row, dict)]
        if clean_cs:
            body['chapter_slots'] = clean_cs
    if isinstance(u_bps := parsed.get('unit_blueprints'), list) and u_bps:
        clean_ub = [row for row in u_bps if isinstance(row, dict)]
        if clean_ub:
            body['unit_blueprints'] = clean_ub
    if isinstance(det_chs := parsed.get('detailed_chapters'), list) and det_chs:
        clean_dc = [row for row in det_chs if isinstance(row, dict) and row.get('chapter_index') is not None]
        if clean_dc:
            body['detailed_chapters'] = clean_dc
    if isinstance(sec_led := parsed.get('secret_unlock_ledger'), list) and sec_led:
        clean_sl = [row for row in sec_led if isinstance(row, dict) and _nonempty(row.get('secret'))]
        if clean_sl:
            body['secret_unlock_ledger'] = clean_sl
    if vol_sub_arcs := _normalize_sub_arcs(parsed.get('sub_arcs') or parsed.get('volume_sub_arcs')):
        body['sub_arcs'] = vol_sub_arcs
    pt = _normalize_pacing_table(parsed.get('pacing_table') or parsed.get('chapters'))
    if pt:
        body['pacing_table'] = pt
    if vol_paradigm and vol_paradigm.get('id'):
        body['paradigm_id'] = str(vol_paradigm['id'])

    # Bug 3 fix: synchronize authoritative Step-3 `first_appear_chapter` back onto L1 character cards
    # so Step-2 rough chapter guesses NEVER collide with Step-3's detailed_chapters / volume_stages!
    vol_specs: list[tuple[str, str, dict]] = [(vol_id, 'volume', body)]
    if isinstance(body.get('volume_l2_cast'), list) and body['volume_l2_cast']:
        # v8.0 handoff fix: materialize declared L2 volume cast entries into lightweight Store character cards
        # when not already present, eliminating dangling l2_v1_* references in Steps 4A/4B/5B/6!
        existing_char_ids = {
            str(c.get('card_id') or '').strip()
            for c in active
            if isinstance(c, dict) and c.get('kind') == 'character'
        }
        existing_char_names = {
            str((c.get('body') or {}).get('name') or '').strip()
            for c in active
            if isinstance(c, dict) and c.get('kind') == 'character' and isinstance(c.get('body'), dict)
        }
        for l2_idx, l2_row in enumerate(body['volume_l2_cast'], 1):
            l2_id = str(l2_row.get('id') or f'l2_v{volume_index}_{l2_idx}').strip()
            l2_name = str(l2_row.get('name') or '').strip()
            if not l2_id or not l2_name or l2_id in existing_char_ids or l2_name in existing_char_names:
                continue
            existing_char_ids.add(l2_id)
            existing_char_names.add(l2_name)
            vol_specs.append((l2_id, 'character', _volume_cast_character(l2_row, volume_index)))
    if isinstance(body.get('detailed_chapters'), list) and body['detailed_chapters']:
        char_first_ch: dict[str, int] = {}
        for dc in body['detailed_chapters']:
            if not isinstance(dc, dict):
                continue
            try:
                cidx_dc = int(dc.get('chapter_index') or 0)
            except (TypeError, ValueError):
                cidx_dc = 0
            if cidx_dc < 1:
                continue
            for pid_ref in (dc.get('present_cast_ids') or ()):
                ps = str(pid_ref or '').strip()
                if ps and (ps not in char_first_ch or cidx_dc < char_first_ch[ps]):
                    char_first_ch[ps] = cidx_dc
        if char_first_ch:
            for c_card in active:
                if c_card.get('kind') != 'character':
                    continue
                cid_c = str(c_card.get('card_id') or '')
                cbody_old = c_card.get('body') if isinstance(c_card.get('body'), dict) else {}
                cname_c = str(cbody_old.get('name') or '')
                matched_ch = char_first_ch.get(cid_c) or char_first_ch.get(cname_c)
                if matched_ch and cbody_old.get('first_appear_chapter') != matched_ch:
                    cbody_sync = dict(cbody_old)
                    cbody_sync['first_appear_chapter'] = matched_ch
                    if matched_ch <= vol_start_ch_sync and cbody_sync.get('lifecycle_status') == 'unintroduced':
                        cbody_sync['lifecycle_status'] = 'active'
                    vol_specs.append((cid_c, 'character', cbody_sync))

    saved, _ = _commit_cards_to_branch(
        j, 'volume_outline', vol_specs,
        f'六步流程 · 步骤3：第{volume_index}卷卷纲定稿', proposal_tag='sixstep-vol',
    )
    return saved[0]


# ── Step 4: 写章节卡（通过后直进写正文） ──────────────────────────────────

CHAPTER_CARD_PROMPT = (
    '依据已确认的本章详纲和前文，讲清主角在哪里、在那里做了什么，事情到章末有什么变化。'
    '沿用既定详略和视角：谈话交代事情与结果，措辞与现场表演交给正文写手。'
    '输出 JSON，title 为章名，pov 为已有的视角人物，text 为本章梗概。'
)


SUB4B_BASE_PROMPT = (
    '你负责编排这一章。以已确认的本章详纲为准，承接 4A 核对的前情与视角。'
    '输出单个 JSON 对象。pov 沿用已有的视角人物。'
)


def _validate_chapter_card(data: dict) -> None:
    if isinstance(data, dict) and 'chapter_script' in data:
        from nw.substep_pipeline import validate_chapter_script_valve
        if errors := validate_chapter_script_valve(data):
            raise ValueError('；'.join(errors))
        return
    if not isinstance(data, dict) or not _model_text(data, 'chapter_synopsis', 'core_event', 'goal', 'plot_beats'):
        raise ValueError('请交付本章可写的推进内容，可用正文式 text 描述')


def _validate_chapter_card_4b(data: dict) -> None:
    """Validate the actual 4B delivery before merging in the director's metadata."""
    if isinstance(data, dict) and 'chapter_script' in data:
        _validate_chapter_card(data)
        return
    # Older responses can express the chapter through a synopsis or beats alone.
    from nw.substep_pipeline import normalize_chapter_card
    legacy = normalize_chapter_card(data)
    if legacy.get('chapter_script'):
        _validate_chapter_card(legacy)
    elif not any(_nonempty(legacy.get(key)) for key in ('text', 'chapter_synopsis', 'core_event', 'plot_beats', 'goal')):
        raise ValueError('4B 需要交付本章发生的事件')


def _chapter_cast(data: dict, cards: list[dict], chapter_index: int) -> tuple[str, list[str], list[tuple[str, dict]]]:
    names = {card['card_id']: card['body'].get('name') for card in cards}
    additions = []
    proposed = data.get('new_character_cards')
    if isinstance(proposed, list):
        for index, card in enumerate(proposed, 1):
            if not isinstance(card, dict) or not _nonempty(card.get('name')) or not _model_text(
                    card, 'want', 'situation', 'personality', 'role', 'knowledge_scope', 'speech_and_habits'):
                continue
            ident = _nonempty(card.get('id'), f'char_ch{chapter_index}_{index}')
            if ident in names:
                raise ValueError('新增人物的 ID 与已有卡片重复，请引用已有卡片或使用新的 ID')
            names[ident] = _nonempty(card['name'])
            additions.append((ident, card))

    def resolve(value: Any) -> str:
        if isinstance(value, dict):
            for k in ('id', 'card_id', 'character_id', 'character', 'pov_character', 'pov_id', 'pov', 'name'):
                if hit := resolve(value.get(k)):
                    return hit
            return ''
        name = _nonempty(value)
        if not name:
            return ''
        if name in names:
            return name
        matches = [ident for ident, label in names.items() if label == name]
        if len(matches) == 1:
            return matches[0]
        # Handle annotated labels like "char_2（罗绍庭）" or "罗绍庭（管事）"
        prefix = re.split(r'[\s（(·:：]', name, maxsplit=1)[0].strip()
        if prefix and prefix != name:
            if prefix in names:
                return prefix
            p_matches = [ident for ident, label in names.items() if label == prefix]
            if len(p_matches) == 1:
                return p_matches[0]
        return ''

    proposed_cast = data.get('characters')
    cast = list(dict.fromkeys(filter(None, map(resolve, proposed_cast)))) if isinstance(proposed_cast, list) else []
    # Older cards sometimes gave only mood-map keys as their roster.
    raw_moods = data.get('character_initial_moods')
    if not proposed_cast and isinstance(raw_moods, dict):
        for mk in raw_moods.keys():
            resolved_mk = resolve(mk)
            if resolved_mk and resolved_mk not in cast:
                cast.append(resolved_mk)
    raw_pov = data.get('pov')
    pov = resolve(raw_pov)
    if not raw_pov and len(cast or names) == 1:
        pov = next(iter(cast or names))
    if not pov:
        raise ValueError('请用一张明确的人物卡 ID 或姓名标明本章视角')
    if pov not in cast:
        cast.insert(0, pov)
    return pov, cast, additions


def _normalize_initial_moods(
    raw: Any,
    cards: list[dict],
    new_cast: list[tuple[str, dict]],
) -> dict[str, str]:
    """Normalize chapter-level character initial moods, resolving names to card IDs when unambiguous."""
    if not isinstance(raw, dict):
        return {}
    names: dict[str, str] = {
        str(card['card_id']): str(card['body'].get('name') or '').strip()
        for card in cards
        if card.get('card_id')
    }
    for cid, cbody in new_cast:
        names[str(cid)] = str(cbody.get('name') or '').strip()
    out: dict[str, str] = {}
    for raw_k, raw_v in raw.items():
        k = _nonempty(raw_k)
        v = _nonempty(raw_v)
        if not k or not v:
            continue
        if k in names:
            resolved = k
        else:
            matches = [ident for ident, label in names.items() if label and label == k]
            resolved = matches[0] if len(matches) == 1 else k
        out[resolved] = v
    return out


def _previous_accepted_prose_tail(store: Store, snap: dict[str, Any], *, max_chars: int = 800) -> str:
    slots = snap.get('slots') or {}
    if not slots:
        return ''
    ranked: list[tuple[tuple[int, int], str]] = []
    for scene_id, slot in slots.items():
        if not isinstance(slot, dict) or not slot.get('draft_id'):
            continue
        try:
            sc = store.get('scene', scene_id)
            ch = store.get('chapter', sc.chapter_id)
            ranked.append(((ch.index, sc.index), slot['draft_id']))
        except Exception:
            continue
    if not ranked:
        return ''
    _, latest_draft_id = max(ranked)
    try:
        text = store.get('draft', latest_draft_id).text.strip()
        return text[-max_chars:] if len(text) > max_chars else text
    except Exception:
        return ''


def _normalize_narrative_person(raw: Any) -> str:
    txt = str(raw or '').strip()
    if not txt:
        return ''
    low = txt.lower()
    if low in ('first', 'second', 'third_limited', 'third_omniscient'):
        return low
    if any(tok in txt for tok in ('第一人称', '我视角', '主视角「我」')):
        return 'first'
    if '第二人称' in txt:
        return 'second'
    if any(tok in txt for tok in ('弹性', '多机位', '全知', '上帝视角')):
        return 'third_omniscient'
    if '第三人称' in txt or '有限' in txt:
        return 'third_limited'
    return ''


def _resolve_narrative_person(
    parsed: dict[str, Any],
    prefs: dict[str, Any],
    store: Store | None = None,
) -> str:
    if direct := _normalize_narrative_person(parsed.get('narrative_person')):
        return direct
    if pref_direct := _normalize_narrative_person(prefs.get('narrative_person')):
        return pref_direct
    for key in ('narration_ids', 'preferences'):
        val = prefs.get(key)
        if isinstance(val, list):
            for item in val:
                cand = (
                    f"{item.get('id', '')} {item.get('name', '')}"
                    if isinstance(item, dict) else str(item or '')
                )
                if found := _normalize_narrative_person(cand):
                    return found
    if store is not None:
        try:
            from nw.project_card import project_card_reference
            ref = project_card_reference(store) or {}
            card_prefs = (ref.get('card') or {}).get('preferences') or ()
            for row in card_prefs:
                if not isinstance(row, dict):
                    continue
                if row.get('slot') == 'narration' or '第一人称' in str(row.get('name') or '') or '第三人称' in str(row.get('name') or ''):
                    cand = f"{row.get('id', '')} {row.get('name', '')}"
                    if found := _normalize_narrative_person(cand):
                        return found
        except Exception:
            pass
    return ''


def _scale_words_hint_for_scene(hint: str, total_scenes: int) -> str:
    """Scale a chapter-level word-count hint proportionally when materialized into >1 scenes."""
    text = str(hint or '').strip()
    if not text or total_scenes <= 1:
        return text
    nums = [int(n) for n in re.findall(r'\d{3,5}', text)]
    if len(nums) >= 2:
        lo = max(500, round(nums[0] / total_scenes / 100) * 100)
        hi = max(lo + 200, round(nums[1] / total_scenes / 100) * 100)
        return f'约 {lo}–{hi} 字（本章共 {total_scenes} 场，本场仅占其中 1 场篇幅，简短收口切场，勿原地注水拖戏）'
    if len(nums) == 1:
        est = max(600, round(nums[0] / total_scenes / 100) * 100)
        return f'约 {est} 字（本章共 {total_scenes} 场，本场仅占其中 1 场篇幅，勿原地注水拖戏）'
    return text


def _target_words_hint(prefs: dict[str, Any], *, parsed_hint: str = '') -> str:
    tw = prefs.get('target_words')
    tc = prefs.get('target_chapters')
    lm = prefs.get('length_mode')
    if isinstance(tw, int) and isinstance(tc, int) and tw > 0 and tc > 0:
        from nw.length_settings import resolve_chapter_word_budget
        return resolve_chapter_word_budget(prefs)['label']
    if parsed_hint and parsed_hint.strip():
        return parsed_hint.strip()[:120]
    if (isinstance(tw, int) and tw > 0) or (isinstance(tc, int) and tc > 0) or lm == 'tiered':
        from nw.length_settings import resolve_chapter_word_budget
        return resolve_chapter_word_budget(prefs)['label']
    return ''


def run_chapter_card(
    calls: JobCalls,
    decide: Callable | None = None,
    *,
    chapter_index: int | None = None,
    confirm_chapter_card: bool = False,
) -> tuple[dict, list[dict]]:
    j = calls.journal
    if saved := _saved_design(j, 'chapter_card'):
        cards, chapters = saved
        return next(card for card in cards if card['kind'] == 'chapter'), chapters
    plan_calls = calls.for_stage('plan')
    ch_idx = chapter_index if chapter_index is not None else _next_chapter_index(j.store, j.head)
    active = _active_cards(j.store, j.head)
    book_outline = _latest_card_by_kind(active, 'plot')
    volume_outline = _latest_card_by_kind(active, 'volume')
    chars = [c for c in active if c['kind'] == 'character']
    worlds = [c for c in active if c['kind'] == 'world']
    promises = [c for c in active if c['kind'] == 'promise']
    prev_chapters = [c for c in active if c['kind'] == 'chapter']

    # Accepted facts + actual prose tail + L2 volume summaries + fact_ledger for long-range continuity.
    snap = revision_state(j.store, j.head)
    ops = selected_operations(j.store, snap)
    raw_facts = [asdict(f) for f in replay(baseline_for(j.store, j.head.branch_id), ops)]
    try:
        from nw.context.memory_orchestrator import list_volume_summaries, rank_pov_facts
        ranked_facts, _ = rank_pov_facts(
            raw_facts,
            current_chapter=ch_idx,
            pov_holder='',
            scene_body={'characters': [c['card_id'] for c in chars]},
            active_promise_ids=tuple(c['card_id'] for c in promises),
            max_facts=40,
        )
        vol_summaries = list_volume_summaries(j.store, branch_id=j.head.branch_id, before_chapter=ch_idx, limit=10)
    except Exception:
        ranked_facts = raw_facts[-40:]
        vol_summaries = []
    try:
        from nw.fact_ledger import build_writer_fact_ledger_packet
        fact_ledger_pkt = build_writer_fact_ledger_packet(j.store, branch_id=j.head.branch_id, chapter_index=ch_idx, max_chars=900)
    except Exception:
        fact_ledger_pkt = None
    world_cursor_in = None
    world_cursor_prose = ''
    try:
        from nw.fact_ledger import format_world_cursor_prose, load_latest_world_cursor
        world_cursor_in = load_latest_world_cursor(j.store, branch_id=j.head.branch_id, before_chapter=ch_idx)
        if world_cursor_in is None and prev_chapters:
            prev_wc = prev_chapters[-1]['body'].get('world_cursor_out')
            if isinstance(prev_wc, dict) and prev_wc:
                world_cursor_in = dict(prev_wc)
        world_cursor_prose = format_world_cursor_prose(world_cursor_in) if world_cursor_in else ''
    except Exception:
        world_cursor_in = None
        world_cursor_prose = ''
    secret_locks: dict[str, Any] = {'locked_secrets': [], 'active_locks': [], 'forbidden_terms': [], 'prompt_block': ''}
    try:
        from nw.fact_ledger import collect_active_secret_locks
        secret_locks = collect_active_secret_locks([c['body'] for c in active if c['kind'] == 'volume'], ch_idx)
    except Exception:
        pass
    prev_tail = _previous_accepted_prose_tail(j.store, snap)
    prefs = _wizard_prefs(j)
    outline_length = (book_outline or {}).get('body', {}).get('length_plan', {})
    if prefs.get('length_mode') == 'tiered' and not prefs.get('target_words') and outline_length.get('target_words'):
        prefs = {**prefs, 'target_words': outline_length['target_words']}
    words_hint = _target_words_hint(prefs)
    vol_body = dict(volume_outline['body']) if volume_outline else {}

    from nw.substep_pipeline import (
        SUB3C_ROLLING_CHAPTERS_PROMPT,
        SUB3U_UNIT_CRAFT_PROMPT,
        SUB4A_DIRECTOR_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
        compile_sub4a_briefing,
        compile_sub4b_briefing,
        format_director_for_sub4b,
        merge_chapter_card_substeps,
        normalize_unit_blueprint,
        select_relevant_cards_for_chapter,
        should_use_substeps,
        validate_sub3c_rolling_chapters,
        validate_sub3u_unit_craft,
        validate_sub4a_director,
    )
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)

    # Fill chapter assignments only where the volume has none.
    raw_det_chapters = [
        r for r in (vol_body.get('detailed_chapters') or ())
        if isinstance(r, dict) and isinstance(r.get('chapter_index'), int)
    ]
    if (
        raw_det_chapters
        and volume_outline is not None
        and use_substeps
        and str(plan_calls.provider.name or '').strip().lower() not in ('', 'fake', 'mock')
    ):
        max_planned_ch = max(int(r['chapter_index']) for r in raw_det_chapters)
        from nw.volume_allocation import merge_allocations, unassigned_chapters, volume_last_chapter
        _m_vidx = re.search(r'(\d+)', str((volume_outline or {}).get('card_id') or ''))
        roll_vidx = int(_m_vidx.group(1)) if _m_vidx else 1
        _bo_roll_src = (book_outline or {}).get('body') if isinstance((book_outline or {}).get('body'), dict) else {}
        last_ch = volume_last_chapter(vol_body, _bo_roll_src, roll_vidx)
        if max_planned_ch < ch_idx + 2 and (not last_ch or max_planned_ch < last_ch):
            batch_start = max_planned_ch + 1
            batch_end = max(ch_idx + 4, batch_start + 4)
            if last_ch:
                batch_end = min(batch_end, last_ch)
            recent_summs = []
            for pc in prev_chapters[-6:]:
                rhythm_tag = _nonempty(pc['body'].get('chapter_rhythm_type'), '中章')
                payoff_tag = _nonempty(pc['body'].get('payoff_type') or pc['body'].get('chosen_craft'))
                tag_str = f'{rhythm_tag}/{payoff_tag}' if payoff_tag else rhythm_tag
                summ_txt = _nonempty(pc['body'].get('actual_summary') or pc['body'].get('consequence') or pc['body'].get('core_event'))[:160]
                recent_summs.append(
                    f"第{pc['body'].get('updated_at_chapter') or '?'}章《{_nonempty(pc['body'].get('title'))}》[{tag_str}]：{summ_txt}"
                )
            cast_lines = []
            for c in chars:
                loc_v = _nonempty(c['body'].get('last_known_location'))
                sit_v = _nonempty(c['body'].get('situation'))
                loc_part = f'当前位置:{loc_v[:80]}' if loc_v else (f'当前处境:{sit_v[:80]}' if sit_v else '')
                cast_lines.append(
                    f"- {c['card_id']}「{_nonempty(c['body'].get('name'))}」"
                    f"[{_nonempty(c['body'].get('lifecycle_status'), 'active')}]："
                    f"{_nonempty(c['body'].get('role'))}" + (f'｜{loc_part}' if loc_part else '')
                )
            from nw.narrative_paradigms import get_explicit_material_specs
            from nw.plot_pacing_specs import load_plot_pacing_spec
            from nw.substep_pipeline import chapter_planning_method
            roll_paradigm = _resolve_job_paradigm(j, prefs, (book_outline or {}).get('body'))
            roll_toolbox = _build_step3_adaptive_toolbox(j, prefs, roll_paradigm, limit=4)
            roll_accepted_facts = [
                f for f in raw_facts if isinstance(f, dict) and str(f.get('claim') or '') == 'fact'
            ][-18:]
            roll_npc_plans = [
                f"{f.get('holder', '')}·{f.get('entity_id', '')}·{f.get('predicate', '')} = {str(f.get('value') or '')[:120]}"
                for f in raw_facts if isinstance(f, dict) and str(f.get('claim') or '') == 'plan'
            ][-10:]
            roll_promises = [{'id': c['card_id'], **c['body']} for c in promises]

            missing_slots = unassigned_chapters(vol_body, batch_start, batch_end)
            remaining_planned = [
                row for row in raw_det_chapters if ch_idx <= row['chapter_index'] < batch_start
            ]
            compact_book_for_roll = {
                bk: _bo_roll_src[bk]
                for bk in (
                    'title', 'core_selling_point', 'reader_promise', 'protagonist_payoff_dna',
                    'protagonist_emotional_anchor', 'no_easy_exit', 'story_drive_mode',
                    'golden_finger', 'golden_finger_tree', 'escalation_ladder',
                    'combo_design_blueprint', 'long_lines', 'core_mystery_and_symbol', 'length_plan', 'world_macro_atlas',
                )
                if _bo_roll_src.get(bk)
            }
            if cur_vme_roll := _volume_master_event_for(_bo_roll_src, roll_vidx):
                compact_book_for_roll['current_volume_master_event'] = cur_vme_roll
            roll_unit_bp: dict[str, Any] | None = None
            if missing_slots and not j.store.test_mode:
                mats_3u_roll = _merge_explicit_materials(
                    j,
                    'volume_outline',
                    get_explicit_material_specs('3U'),
                    _step_materials(
                        j,
                        'volume_outline',
                        '122.8 章节推进量 详略取舍 分章 情节承接',
                        limit=3,
                        exclude_opening_only=True,
                    ),
                    limit=15,
                )
                roll_unit_payload = {
                'chapter_slots': vol_body.get('chapter_slots') or [], 'remaining_planned_chapters': remaining_planned,
                    'volume_index': roll_vidx,
                    'start_chapter': batch_start,
                    'end_chapter': batch_end,
                    **({'book_outline': compact_book_for_roll} if compact_book_for_roll else {}),
                    'volume_title': _nonempty(vol_body.get('title')),
                    'volume_goal': _nonempty(vol_body.get('goal')),
                    'volume_stages': vol_body.get('volume_stages') or vol_body.get('volume_arcs') or [],
                    **({'volume_sub_arcs': vol_body['sub_arcs']} if isinstance(vol_body.get('sub_arcs'), list) and vol_body['sub_arcs'] else {}),
                    **({'volume_l2_cast': vol_body['volume_l2_cast']} if isinstance(vol_body.get('volume_l2_cast'), list) and vol_body['volume_l2_cast'] else {}),
                    **({'previous_unit_blueprints': vol_body['unit_blueprints']} if isinstance(vol_body.get('unit_blueprints'), list) and vol_body['unit_blueprints'] else {}),
                    'world_cards': [{'id': c['card_id'], **c['body']} for c in worlds],
                    'character_cards': [{'id': c['card_id'], **c['body']} for c in chars],
                    'world_cursor_prose': world_cursor_prose,
                    'accepted_facts': roll_accepted_facts,
                    **({'fact_ledger': fact_ledger_pkt} if fact_ledger_pkt else {}),
                    **({'volume_summaries': vol_summaries} if vol_summaries else {}),
                    'recent_chapter_summaries': recent_summs,
                    'active_promises': roll_promises,
                    'active_npc_plans': roll_npc_plans,
                    **({'adaptive_craft_toolbox': roll_toolbox} if roll_toolbox else {}),
                    **({'wizard_preferences': prefs} if prefs else {}),
                    **({'target_words_hint': words_hint} if words_hint else {}),
                    **({'step_materials': mats_3u_roll} if mats_3u_roll else {}),
                }
                raw_roll_unit = _run_json_step(
                    plan_calls,
                    f"sixstep:volume_rolling:{volume_outline['card_id']}:{batch_start}_{batch_end}:unit",
                    SUB3U_UNIT_CRAFT_PROMPT,
                    roll_unit_payload,
                    lambda d: validate_sub3u_unit_craft(d, missing=missing_slots),
                    'sixstep-volume-rolling-3u-v1',
                    step_id='volume_outline',
                    max_kb_lookups=0,
                    briefing_compiler=lambda p, _vb=vol_body: compile_sub3u_unit_briefing(p, _vb),
                    include_corpus_refs=False,
                )
                roll_unit_bp = normalize_unit_blueprint(raw_roll_unit, start_chapter=batch_start, end_chapter=batch_end)
                if roll_unit_bp:
                    vol_body['unit_blueprints'] = list(vol_body.get('unit_blueprints') or ()) + [roll_unit_bp]
                    if roll_unit_bp.get('chapter_slots'):
                        vol_body['chapter_slots'] = merge_allocations(vol_body.get('chapter_slots'), roll_unit_bp['chapter_slots'])

            mats_3c = _merge_explicit_materials(
                j,
                'volume_outline',
                get_explicit_material_specs('3B'),
                _step_materials(
                    j,
                    'volume_outline',
                    '122.8 章节推进量 事件取舍 人物选择 变化与后果',
                    limit=3,
                    exclude_opening_only=True,
                ),
                limit=14,
            )
            roll_payload = {
                'volume_index': roll_vidx,
                'start_chapter': batch_start,
                'end_chapter': batch_end,
                **({'book_outline': compact_book_for_roll} if compact_book_for_roll else {}),
                **({'current_unit_blueprint': roll_unit_bp} if roll_unit_bp else {}),
                'chapter_planning_method': chapter_planning_method(load_plot_pacing_spec(j.store)),
                'chosen_craft': _nonempty(vol_body.get('chosen_craft')),
                'volume_title': _nonempty(vol_body.get('title')),
                'volume_goal': _nonempty(vol_body.get('goal')),
                'volume_text': _nonempty(vol_body.get('text')),
                'volume_stages': vol_body.get('volume_stages') or vol_body.get('volume_arcs') or [],
                **({'volume_sub_arcs': vol_body['sub_arcs']} if isinstance(vol_body.get('sub_arcs'), list) and vol_body['sub_arcs'] else {}),
                **({'chapter_slots': vol_body['chapter_slots']} if isinstance(vol_body.get('chapter_slots'), list) and vol_body['chapter_slots'] else {}),
                'world_cards': [{'id': c['card_id'], **c['body']} for c in worlds],
                'character_cards': [{'id': c['card_id'], **c['body']} for c in chars],
                'world_cursor_prose': world_cursor_prose,
                'accepted_facts': roll_accepted_facts,
                **({'fact_ledger': fact_ledger_pkt} if fact_ledger_pkt else {}),
                **({'volume_summaries': vol_summaries} if vol_summaries else {}),
                'recent_chapter_summaries': recent_summs,
                'active_promises': roll_promises,
                'active_npc_plans': roll_npc_plans,
                'remaining_planned_chapters': remaining_planned,
                'active_cast_lines': cast_lines,
                **({'adaptive_craft_toolbox': roll_toolbox} if roll_toolbox else {}),
                **({'wizard_preferences': prefs} if prefs else {}),
                **({'target_words_hint': words_hint} if words_hint else {}),
                **({'step_materials': mats_3c} if mats_3c else {}),
            }
            roll_out = _run_json_step(
                plan_calls,
                f"sixstep:volume_rolling:{volume_outline['card_id']}:{batch_start}_{batch_end}:v2",
                SUB3C_ROLLING_CHAPTERS_PROMPT,
                roll_payload,
                lambda data: validate_sub3c_rolling_chapters(data, start_chapter=batch_start, end_chapter=batch_end),
                'sixstep-volume-rolling-3c-v2',
                step_id='volume_outline',
                max_kb_lookups=0,
                briefing_compiler=compile_sub3c_rolling_briefing,
                include_corpus_refs=True,
            )
            by_idx = {int(r['chapter_index']): r for r in raw_det_chapters}
            for item in (roll_out.get('detailed_chapters') or ()):
                if isinstance(item, dict) and isinstance(item.get('chapter_index'), int):
                    by_idx[int(item['chapter_index'])] = item
            vol_body['detailed_chapters'] = [by_idx[k] for k in sorted(by_idx)]
            if isinstance(roll_out.get('new_secret_locks'), list) and roll_out['new_secret_locks']:
                vol_body['secret_unlock_ledger'] = list(vol_body.get('secret_unlock_ledger') or ()) + [
                    x for x in roll_out['new_secret_locks'] if isinstance(x, dict) and _nonempty(x.get('secret'))
                ]
            from nw.outline_refinement import note_planned_subplot_closures
            note_planned_subplot_closures(vol_body.get('sub_arcs'), roll_out.get('closed_sub_arc_ids'), batch_end)
            roll_specs: list[tuple[str, str, dict]] = [(volume_outline['card_id'], 'volume', vol_body)]
            if isinstance(roll_out.get('new_l2_cast'), list) and roll_out['new_l2_cast']:
                valid_new_l2 = [
                    x for x in roll_out['new_l2_cast'] if isinstance(x, dict) and _nonempty(x.get('name'))
                ]
                if valid_new_l2:
                    vol_body['volume_l2_cast'] = list(vol_body.get('volume_l2_cast') or ()) + valid_new_l2
                    existing_char_ids = {
                        str(c.get('card_id') or '').strip()
                        for c in chars
                        if isinstance(c, dict)
                    }
                    existing_char_names = {
                        str((c.get('body') or {}).get('name') or '').strip()
                        for c in chars
                        if isinstance(c, dict) and isinstance(c.get('body'), dict)
                    }
                    base_l2_idx = len(vol_body['volume_l2_cast']) - len(valid_new_l2)
                    for offset, l2_row in enumerate(valid_new_l2, 1):
                        l2_id = str(l2_row.get('id') or f'l2_v{roll_vidx}_{base_l2_idx + offset}').strip()
                        l2_name = str(l2_row.get('name') or '').strip()
                        if not l2_id or not l2_name or l2_id in existing_char_ids or l2_name in existing_char_names:
                            continue
                        row_for_card = dict(l2_row)
                        if not row_for_card.get('first_appear_chapter'):
                            row_for_card['first_appear_chapter'] = batch_start
                        l2_body = _volume_cast_character(row_for_card, roll_vidx)
                        if int(l2_body.get('first_appear_chapter') or batch_start) <= ch_idx:
                            l2_body['lifecycle_status'] = 'active'
                        existing_char_ids.add(l2_id)
                        existing_char_names.add(l2_name)
                        roll_specs.append((l2_id, 'character', l2_body))
                        new_char_card = {'card_id': l2_id, 'kind': 'character', 'body': l2_body}
                        chars.append(new_char_card)
                        active.append(new_char_card)
            if isinstance(roll_out.get('pacing_table_additions'), list) and roll_out['pacing_table_additions']:
                vol_body['pacing_table'] = list(vol_body.get('pacing_table') or ()) + _normalize_pacing_table(
                    roll_out['pacing_table_additions']
                )
            _commit_cards_to_branch(
                j, f'volume_rolling_{batch_start}_{batch_end}',
                roll_specs,
                f'六步流程 · 步骤3C滚动续批：补齐第{batch_start}-{batch_end}章逐章详纲',
                proposal_tag=f'sixstep-roll-{batch_start}',
            )
            raw_det_chapters = vol_body['detailed_chapters']
            try:
                from nw.fact_ledger import collect_active_secret_locks
                secret_locks = collect_active_secret_locks([vol_body], ch_idx)
            except Exception:
                pass

    # Extract current detailed chapter + Step-4-ONLY lookahead window (Ch N+1, Ch N+2)
    current_detailed_chapter: dict[str, Any] | None = None
    lookahead_chapters: list[dict[str, Any]] = []
    for row in raw_det_chapters:
        r_idx = int(row['chapter_index'])
        if r_idx == ch_idx:
            current_detailed_chapter = row
        elif ch_idx < r_idx <= ch_idx + 2:
            lookahead_chapters.append(row)

    # Lifecycle & relevance routing (Loopholes L6 & L7)
    _raw_dc_cast = current_detailed_chapter.get('present_cast_ids') if isinstance(current_detailed_chapter, dict) else ()
    dc_cast_ids = (
        [s.strip() for s in re.split(r'[、,，；;|｜]+', _raw_dc_cast) if s.strip()]
        if isinstance(_raw_dc_cast, str)
        else [str(x).strip() for x in (_raw_dc_cast or ()) if str(x or '').strip()]
    )
    _raw_dc_locs = current_detailed_chapter.get('locations') if isinstance(current_detailed_chapter, dict) else ()
    dc_locs = (
        [s.strip() for s in re.split(r'[、,，；;|｜/]+', _raw_dc_locs) if s.strip()]
        if isinstance(_raw_dc_locs, str)
        else [str(x).strip() for x in (_raw_dc_locs or ()) if str(x or '').strip()]
    )
    dc_q_blob = (
        f"{(current_detailed_chapter or {}).get('event_progression', '')} "
        f"{(current_detailed_chapter or {}).get('character_dynamics', '')} "
        f"{world_cursor_prose}"
    )
    routed = select_relevant_cards_for_chapter(
        active,
        chapter_index=ch_idx,
        chapter_cast_ids=dc_cast_ids,
        chapter_locations=dc_locs,
        query_blob=dc_q_blob,
        max_chars=16,
        max_worlds=8,
    )
    routed_chars = routed['character_cards'] or [{'id': c['card_id'], **c['body']} for c in chars]
    routed_worlds = routed['world_cards'] or [{'id': c['card_id'], **c['body']} for c in worlds]
    dead_or_retired_guard = routed['dead_or_retired_names']
    upcoming_unintroduced = routed['upcoming_unintroduced']
    dormant_cast_guard = routed.get('dormant_names') or []

    # Recent 5 chapters anti-repetition digest (Loophole L10)
    recent_chapter_patterns: list[str] = []
    for pc in prev_chapters[-5:]:
        pb_c = pc.get('body') or {}
        p_idx = pb_c.get('updated_at_chapter') or pc.get('card_id')
        recent_chapter_patterns.append(
            f"第{p_idx}章《{_nonempty(pb_c.get('title'))}》"
            f"｜档位:{_nonempty(pb_c.get('chapter_rhythm_type'), '中章')}"
            + (f"｜看点:{_nonempty(pb_c.get('payoff_type') or pb_c.get('chapter_payoff'))[:45]}" if _nonempty(pb_c.get('payoff_type') or pb_c.get('chapter_payoff')) else '')
            + (f"｜手法:{_nonempty(pb_c.get('chosen_craft'))[:45]}" if _nonempty(pb_c.get('chosen_craft')) else '')
            + (f"｜事件:{_nonempty(pb_c.get('core_event') or pb_c.get('goal'))[:65]}" if _nonempty(pb_c.get('core_event') or pb_c.get('goal')) else '')
        )

    pacing_window = _slice_pacing_table(vol_body.get('pacing_table'), ch_idx)
    vol_body_for_prompt = {
        k: v for k, v in vol_body.items()
        if k not in ('pacing_table', 'detailed_chapters', 'secret_unlock_ledger')
    } if vol_body else {}
    cast_recency = _cast_appearance_recency(chars, prev_chapters, ch_idx)
    active_arcs = _active_character_arcs(chars)

    tc = prefs.get('target_chapters')
    is_ending_chapter = (
        (isinstance(tc, int) and tc > 3 and ch_idx >= tc - 2)
        or any(
            any(tok in f"{r.get('beat_role', '')} {r.get('promise_slot', '')}" for tok in ('收束', '终局', '大结局', '尾声', '终章'))
            for r in (pacing_window.get('current') or ())
        )
    )
    q_terms = ' '.join([
        str(vol_body.get('goal') or ''),
        str((book_outline or {}).get('body', {}).get('conflict') or ''),
        '章节 视角 知情 角色分布',
        '终章 结尾 收束 呼应' if is_ending_chapter else '',
    ])
    from nw.narrative_paradigms import (
        build_stage_aware_gate_prompt,
        get_explicit_material_specs,
        infer_stage_engine,
        should_run_antagonist_engine,
    )
    ch_paradigm = _resolve_job_paradigm(j, prefs, book_outline['body'] if book_outline else None)
    cur_stage_dict: dict[str, Any] | None = None
    _stage_pool = (
        vol_body.get('volume_stages')
        if isinstance(vol_body.get('volume_stages'), list) and vol_body.get('volume_stages')
        else vol_body.get('volume_arcs')
    )
    if isinstance(_stage_pool, list):
        for _st in _stage_pool:
            if not isinstance(_st, dict):
                continue
            _nums = [int(m) for m in re.findall(r'\d+', str(_st.get('chapter_range') or ''))]
            if len(_nums) >= 2 and _nums[0] <= ch_idx <= max(_nums[0], _nums[1]):
                cur_stage_dict = _st
                break
            if len(_nums) == 1 and _nums[0] == ch_idx:
                cur_stage_dict = _st
                break
        if cur_stage_dict is None and ch_idx == 1 and _stage_pool and isinstance(_stage_pool[0], dict):
            cur_stage_dict = _stage_pool[0]
    stage_engine = infer_stage_engine(cur_stage_dict, chapter_index=ch_idx, paradigm=ch_paradigm)
    run_ant_sim, run_arc_bp = should_run_antagonist_engine(ch_paradigm, stage_engine)
    # Keep the arc running offstage. A volume's duelling stage does not make every conversation a duel.
    local_detail = current_detailed_chapter or {}
    chapter_planned = bool(local_detail.get('event_progression') or local_detail.get('event_chain'))
    director_engine = stage_engine
    if local_detail.get('stage_engine'):
        director_engine = infer_stage_engine(local_detail, chapter_index=ch_idx, paradigm=ch_paradigm)
    elif chapter_planned:
        director_engine = {**stage_engine, 'craft_modules': (), 'step4b_directive':
            f"本章戏型与经过依据逐章详纲。章节定位：{local_detail.get('pacing_role') or '见本章事件'}。"
            f"本卷所属阶段为{stage_engine.get('label', '')}，其对手与远期局面可在场外推进。",
            'gate_criteria': ['对照本章详纲，审人物行动的原由、视角所知和本章已经造成的结果。']}

    _step4a_pinned = list(get_explicit_material_specs('4A'))
    _step4b_pinned = list(get_explicit_material_specs('4B'))
    mats = _merge_explicit_materials(
        j, 'chapter_card', _step4a_pinned,
        _step_materials(
            j, 'chapter_card', q_terms, limit=4,
            exclude_opening_only=(ch_idx > 3),
            exclude_ending_only=(not is_ending_chapter),
        ),
        limit=6,
    )
    usage_rules = step_usage_rules('chapter_card')
    from nw.craft_specs import build_stage_craft_spec_packet
    from nw.momentum_ledger import build_momentum_advisory_packet
    from nw.world_specs import build_action_world_gate_packet
    craft_specs = _load_craft_specs(j)
    craft_pacing = build_stage_craft_spec_packet('chapter_card', 'chapter', craft_specs)
    craft_world_gate = build_action_world_gate_packet(craft_specs.get('world'), max_chars=260)
    _pacing_speed = str(ch_paradigm.get('pacing_speed') or 'standard')
    try:
        from nw.project_card import project_card_reference
        from nw.studio.combo_playbooks import resolve_runtime_combo_playbook
        _pb_mom = resolve_runtime_combo_playbook(project_card_reference(j.store), prefs)
        if isinstance(_pb_mom, dict) and isinstance(_pb_mom.get('product_dna'), dict):
            _pacing_speed = str(_pb_mom['product_dna'].get('pacing_speed') or _pacing_speed)
    except Exception:
        pass
    momentum_advisory = build_momentum_advisory_packet(
        j.store,
        branch_id=j.head.branch_id,
        current_chapter=ch_idx,
        book_outline={k: v for k, v in (book_outline or {}).get('body', {}).items()
                      if k != 'protagonist_payoff_dna' or not chapter_planned},
        active_cards=active,
        pacing_speed=_pacing_speed,
        paradigm_id=str(ch_paradigm.get('id') or ''),
        stage_engine_id=str(stage_engine.get('id') or ''),
    )
    # Actual cast and relationships belong here. Prose-style examples are
    # selected later by the writer for the confirmed participants only.
    cur_p_rows = (pacing_window.get('current') or ()) if isinstance(pacing_window, dict) else ()
    step3_chosen_craft = _nonempty(cur_p_rows[0].get('chosen_craft')) if (cur_p_rows and isinstance(cur_p_rows[0], dict)) else ''

    payload = {
        'chapter_index': ch_idx,
        'book_outline': book_outline['body'] if book_outline else {},
        'volume_outline': vol_body_for_prompt,
        **({'current_detailed_chapter': current_detailed_chapter} if current_detailed_chapter else {}),
        **({'lookahead_chapters': lookahead_chapters} if lookahead_chapters else {}),
        **({'world_cursor_in': world_cursor_in} if world_cursor_in else {}),
        **({'world_cursor_prose': world_cursor_prose} if world_cursor_prose else {}),
        **({'secret_locks': secret_locks} if secret_locks.get('active_locks') else {}),
        **({'dead_or_retired_guard': dead_or_retired_guard} if dead_or_retired_guard else {}),
        **({'upcoming_unintroduced': upcoming_unintroduced} if upcoming_unintroduced else {}),
        **({'dormant_cast_guard': dormant_cast_guard} if dormant_cast_guard else {}),
        **({'recent_chapter_patterns': recent_chapter_patterns} if recent_chapter_patterns else {}),
        **({'step3_chosen_craft': step3_chosen_craft} if step3_chosen_craft else {}),
        **({'momentum_advisory': momentum_advisory} if momentum_advisory else {}),
        **({'craft_pacing_spec': craft_pacing} if craft_pacing else {}),
        **({'craft_world_gate_spec': craft_world_gate} if craft_world_gate else {}),
        **({'volume_pacing_window': pacing_window} if pacing_window else {}),
        'world_cards': routed_worlds,
        'character_cards': routed_chars,
        **({'cast_appearance_recency': cast_recency} if cast_recency else {}),
        **({'active_character_arcs': active_arcs} if active_arcs else {}),
        'active_promises': [{'id': c['card_id'], **c['body']} for c in promises],
        'previous_chapters': [{'id': c['card_id'], **c['body']} for c in prev_chapters[-3:]],
        **({'volume_summaries': vol_summaries} if vol_summaries else {}),
        **({'fact_ledger': fact_ledger_pkt} if fact_ledger_pkt else {}),
        **({'previous_prose_tail': prev_tail} if prev_tail else {}),
        **({'target_words_hint': words_hint} if words_hint else {}),
        'accepted_facts': ranked_facts,
        **({'wizard_preferences': prefs} if prefs else {}),
        **_studio_signals(j, 'chapter_card'),
        **({'step_usage_rules': usage_rules} if usage_rules else {}),
        **({'step_materials': mats} if mats else {}),
    }
    def validate(data: dict) -> None:
        _validate_chapter_card(data)
        _chapter_cast(data, chars, ch_idx)

    def repair_chapter(candidate: dict, director: dict, feedback: dict, step_key: str) -> dict:
        from nw.arc_engine import chapter_review_source_evidence, compile_chapter_repair_briefing

        repair_payload = {
            'chapter_index': ch_idx, 'candidate_chapter_card': candidate, 'current_detailed_chapter': local_detail,
            'approved_world_cursor_in': world_cursor_in,
            'review_source_evidence': chapter_review_source_evidence(candidate, local_detail, payload.get('world_cards') or [],
                                                                   ranked_facts, prev_tail, payload.get('character_cards')),
            **feedback,
        }

        def validate_repair(response: dict) -> None:
            if candidate.get('chapter_script') and not response.get('chapter_script'):
                raise ValueError('返工须返回修订后的分场剧本')
            _validate_chapter_card_4b(response)

        response = _run_json_step(plan_calls, step_key, SUB4B_BASE_PROMPT + SUB4B_SYNOPSIS_ADDENDUM,
                                  repair_payload, validate_repair, 'sixstep-chapter-card-repair-v5', step_id='chapter_card',
                                  briefing_compiler=compile_chapter_repair_briefing, include_corpus_refs=False,
                                  stage_engine=director_engine)
        return merge_chapter_card_substeps(director, response)

    gov_in = j.request.get('governance_inputs') if isinstance(j.request.get('governance_inputs'), dict) else {}
    if 'chapter_card_editorial_feedback' in gov_in:
        editorial = gov_in['chapter_card_editorial_feedback']
        if not isinstance(editorial, dict) or editorial.get('chapter_index') != ch_idx:
            raise ValueError('人工导演返工需要与当前待编章号一致的来源章卡')
        ref = editorial.get('source_card_ref') or {}
        candidate = editorial.get('candidate_chapter_card')
        if (not isinstance(ref, dict) or ref.get('card_id') != f'chapter_{ch_idx}' or type(ref.get('version')) is not int
                or ref['version'] < 1 or not isinstance(candidate, dict) or not candidate.get('chapter_script')
                or content_sha256(candidate) != editorial.get('source_sha256') or not _nonempty(editorial.get('notes'))):
            raise ValueError('人工导演返工需要原章卡版本、内容指纹、完整原剧本及读稿意见')
        validate(candidate)
        receipt = {k: editorial[k] for k in ('notes', 'source_card_ref', 'source_sha256', 'source_task_id') if k in editorial}
        parsed = repair_chapter(candidate, candidate, {'editorial_feedback': receipt}, f'sixstep:chapter_card:{ch_idx}:editorial_repair')
        validate(parsed)
    elif use_substeps:
        enable_arc_engine = gov_in.get('enable_arc_engine', False) is True
        enable_reader_gate = gov_in.get('enable_reader_gate', False) is True

        # ── Step 3.5: Stage-Engine-Gated Antagonist Sim & Unit Duel Arc Blueprint ──
        # ONLY runs when active stage engine enables it (`SE_ANTAGONIST_DUEL` / `SE_FACTION_CHESS` / `SE_MYSTERY_CASE` sim-only).
        # Cleanly SKIPPED on `SE_LIFE_ENTRY`, `SE_GROWTH_EXPLORE`, `SE_RELATIONSHIP_PULL` (zero forced villain duels!).
        active_arc: dict[str, Any] | None = None
        active_arc_brief = ''
        if enable_arc_engine and (run_ant_sim or run_arc_bp):
            from nw.arc_engine import (
                ANTAGONIST_SIM_PROMPT,
                ARC_DUEL_BLUEPRINT_PROMPT,
                compile_antagonist_sim_briefing,
                compile_arc_blueprint_briefing,
                find_arc_for_chapter,
                format_arc_blueprint_for_chapter,
                list_story_arcs,
                mark_earlier_arcs_completed,
                pick_arc_antagonist,
                save_story_arc,
                select_volume_arc_seed,
                validate_antagonist_sim,
                validate_arc_blueprint,
            )
            mark_earlier_arcs_completed(j.store, branch_id=j.head.branch_id, before_chapter=ch_idx)
            active_arc = find_arc_for_chapter(j.store, branch_id=j.head.branch_id, chapter_index=ch_idx)
            if active_arc is None:
                vol_idx_num = 1
                if volume_outline and (vm := re.search(r'(\d+)$', str(volume_outline.get('card_id') or ''))):
                    vol_idx_num = int(vm.group(1))
                arc_idx, a_start, a_end, arc_seed = select_volume_arc_seed(vol_body, ch_idx)
                arc_id_str = f'vol{vol_idx_num}_arc{arc_idx}'
                ant_card = pick_arc_antagonist(arc_seed, chars, vol_body)
                ant_sim: dict[str, Any] = {}
                if run_ant_sim and ant_card is not None:
                    from nw.context.stage_briefings import _split_world_and_clock_cards
                    _ant_normal_worlds, _ = _split_world_and_clock_cards(
                        [{'id': c['card_id'], **c['body']} for c in worlds]
                    )
                    ant_payload = {
                        'antagonist_card': {'id': ant_card['card_id'], **ant_card['body']},
                        'arc_seed': arc_seed or {},
                        'world_cards': _ant_normal_worlds[:4],
                        'forbidden_spoiler_terms': list((secret_locks or {}).get('forbidden_terms') or ()),
                        'recent_story_state': (
                            str(prev_chapters[-1]['body'].get('actual_summary') or prev_chapters[-1]['body'].get('consequence') or '')
                            if prev_chapters else str(vol_body.get('opening_situation') or '')
                        )[:450],
                    }
                    ant_sim = _run_json_step(
                        plan_calls,
                        f'sixstep:arc:{vol_idx_num}:{arc_idx}:antagonist_sim',
                        ANTAGONIST_SIM_PROMPT,
                        ant_payload,
                        validate_antagonist_sim,
                        'sixstep-arc-antagonist-v1',
                        step_id='chapter_card',
                        max_kb_lookups=0,
                        briefing_compiler=compile_antagonist_sim_briefing,
                        include_corpus_refs=False,
                        stage_engine=stage_engine,
                    )
                    ant_sim.setdefault('antagonist_id', ant_card['card_id'])
                    ant_sim.setdefault('antagonist_name', str(ant_card['body'].get('name') or ant_card['card_id']))
                if run_arc_bp:
                    prev_arcs = [a for a in list_story_arcs(j.store, branch_id=j.head.branch_id) if a.get('status') == 'completed']
                    bp_payload = {
                        'chapter_index': ch_idx,
                        'chapter_start': a_start,
                        'chapter_end': a_end,
                        'book_outline': book_outline['body'] if book_outline else {},
                        'volume_outline': vol_body_for_prompt,
                        'arc_seed': arc_seed or {},
                        'momentum_advisory': momentum_advisory,
                        'antagonist_simulation': ant_sim,
                        'character_cards': [{'id': c['card_id'], **c['body']} for c in chars],
                        'world_cards': [{'id': c['card_id'], **c['body']} for c in worlds],
                        'previous_arcs': prev_arcs,
                    }
                    bp_out = _run_json_step(
                        plan_calls,
                        f'sixstep:arc:{vol_idx_num}:{arc_idx}:blueprint',
                        ARC_DUEL_BLUEPRINT_PROMPT,
                        bp_payload,
                        validate_arc_blueprint,
                        'sixstep-arc-blueprint-v1',
                        step_id='chapter_card',
                        max_kb_lookups=0,
                        briefing_compiler=compile_arc_blueprint_briefing,
                        include_corpus_refs=False,
                        stage_engine=stage_engine,
                    )
                    bp_start = int(bp_out.get('chapter_start')) if isinstance(bp_out.get('chapter_start'), int) and bp_out['chapter_start'] >= 1 else a_start
                    bp_end = int(bp_out.get('chapter_end')) if isinstance(bp_out.get('chapter_end'), int) and bp_out['chapter_end'] >= bp_start else a_end
                    bp_start = min(bp_start, ch_idx)
                    bp_end = max(bp_end, ch_idx)
                    active_arc = save_story_arc(
                        j.store,
                        branch_id=j.head.branch_id,
                        arc_id=arc_id_str,
                        volume_index=vol_idx_num,
                        arc_index=arc_idx,
                        title=_nonempty(bp_out.get('title'), (arc_seed or {}).get('title') or f'第{arc_idx}单元博弈弧'),
                        chapter_start=bp_start,
                        chapter_end=bp_end,
                        antagonist_id=str(ant_sim.get('antagonist_id') or (ant_card['card_id'] if ant_card else '')),
                        antagonist_name=str(ant_sim.get('antagonist_name') or (ant_card['body'].get('name') if ant_card else '')),
                        antagonist_plan=ant_sim,
                        duel_blueprint=bp_out,
                        status='active',
                    )
                elif ant_sim:
                    active_arc_brief = (
                        f"## 幕后对手/嫌疑人独立推演参考（{ant_sim.get('antagonist_name', '')}，严守知情盲区勿剧透）\n"
                        f"- 核心私欲：{ant_sim.get('private_agenda', '')}\n"
                        f"- 隐蔽先手：{ant_sim.get('opening_move', '')}\n"
                        f"- 反制后手：{ant_sim.get('escalation_trap', '')}"
                    )
            if active_arc is not None:
                active_arc_brief = format_arc_blueprint_for_chapter(active_arc, ch_idx)

        mats_4a_pov = _step_materials(
            j, 'chapter_card',
            q_terms + ' 109.1 叙述视角选择 113.1 叙事时序 120.12 多视角盲点设计 知情边界',
            limit=2,
            functional_hint='视角与知情边界',
            exclude_opening_only=(ch_idx > 3), exclude_ending_only=(not is_ending_chapter),
        )
        # Select extra references only for a relevant disclosure, never to invent one.
        mats_4a_prom = _step_materials(
            j, 'chapter_card', '116.6 信息释放时机控制 117.1 认知错位',
            limit=2, functional_hint='伏笔埋设与回收',
            exclude_opening_only=(ch_idx > 3), exclude_ending_only=(not is_ending_chapter),
        ) if local_detail.get('obstacle_and_info_gap') or payload.get('active_promises') else []
        payload_4a = {
            **payload,
            **({'active_arc_brief': active_arc_brief} if active_arc_brief else {}),
            'step_materials': _merge_explicit_materials(j, 'chapter_card', _step4a_pinned, [*mats_4a_pov, *mats_4a_prom], limit=8),
        }
        sub4a = _run_json_step(
            plan_calls, f'sixstep:chapter_card:{ch_idx}:sub1_director', SUB4A_DIRECTOR_PROMPT, payload_4a,
            validate_sub4a_director, 'sixstep-chapter-card-4a-v1', step_id='chapter_card',
            max_kb_lookups=1, briefing_compiler=compile_sub4a_briefing, include_corpus_refs=False,
            include_stage_handoff=False,
            stage_engine=director_engine,
        )
        cast_plan = {**sub4a, 'characters': sub4a.get('characters') or dc_cast_ids}
        _, chosen_ids, new_cast = _chapter_cast(cast_plan, chars, ch_idx)
        detail_blob_4b = json.dumps(local_detail, ensure_ascii=False) if isinstance(local_detail, dict) else ''
        focused_chars = [c for c in payload['character_cards'] if c.get('id') in chosen_ids]
        focused_ids = {c.get('id') for c in focused_chars}
        # Also keep any active character explicitly referenced by name/id in the approved chapter outline
        for c in payload['character_cards']:
            cid_extra = c.get('id')
            cname_extra = _nonempty(c.get('name'))
            if cid_extra not in focused_ids and detail_blob_4b and (
                (cid_extra and str(cid_extra) in detail_blob_4b) or (cname_extra and cname_extra in detail_blob_4b)
            ):
                focused_chars.append(c)
                focused_ids.add(cid_extra)
        focused_chars.extend({**body, 'id': cid} for cid, body in new_cast if cid in chosen_ids and cid not in focused_ids)
        mats_4b_q = ' '.join(filter(None, (
            '章节详略 事件经过 关键信息 结果与承接',
            _nonempty(local_detail.get('event_progression') or local_detail.get('event_chain'))[:400],
            _nonempty(local_detail.get('protagonist_solo_space')),
            '收束与呼应' if is_ending_chapter else '',
        )))
        mats_4b = _merge_explicit_materials(
            j, 'chapter_card', _step4b_pinned,
            _step_materials(
                j, 'chapter_card',
                mats_4b_q,
                limit=5,
                functional_hint='章节推进与转折',
                exclude_opening_only=(ch_idx > 3 or stage_engine.get('id') == 'SE_LIFE_ENTRY'),
                exclude_ending_only=(not is_ending_chapter),
            ),
            limit=12,
        )
        payload_4b = {
            **payload,
            'substep_4a_director': sub4a,
            **({'active_arc_brief': active_arc_brief} if active_arc_brief else {}),
            'character_cards': focused_chars,
            'step_materials': mats_4b,
        }
        # active_arc_brief is already rendered once inside compile_plan_briefing(payload_4b);
        # avoid injecting a duplicate 5KB arc block in prefix_4b!
        prefix_4b = format_director_for_sub4b(sub4a, local_detail)
        sub4b = _run_json_step(
            plan_calls, f'sixstep:chapter_card:{ch_idx}', SUB4B_BASE_PROMPT + SUB4B_SYNOPSIS_ADDENDUM, payload_4b,
            _validate_chapter_card_4b,
            'sixstep-chapter-card-4b-v1', step_id='chapter_card',
            briefing_prefix=prefix_4b, briefing_compiler=compile_sub4b_briefing, include_stage_handoff=False,
            stage_engine=director_engine,
        )
        parsed = merge_chapter_card_substeps(sub4a, sub4b)
        if active_arc and not parsed.get('arc_id'):
            parsed['arc_id'] = active_arc['arc_id']
        validate(parsed)

        # ── Step 4.5: Stage- & Paradigm-Aware Pre-Draft Script Health Gate (1 surgical upgrade if weak!) ──
        if enable_reader_gate:
            from nw.arc_engine import (
                chapter_review_source_evidence,
                compile_reader_stress_test_briefing,
                should_rework_from_stress_test,
                validate_reader_stress_test,
            )
            stage_gate_prompt = build_stage_aware_gate_prompt(ch_paradigm, director_engine)
            review_sources = chapter_review_source_evidence(parsed, local_detail, payload.get('world_cards') or [],
                                                           ranked_facts, prev_tail, payload.get('character_cards'))
            gate_payload = {
                'chapter_index': ch_idx,
                'paradigm_name': f"{ch_paradigm.get('id', '')}·{ch_paradigm.get('name', '')}",
                'stage_engine_label': f"{stage_engine.get('id', '')}·{stage_engine.get('label', '')}",
                'candidate_chapter_card': parsed,
                'current_detailed_chapter': current_detailed_chapter or {},
                'approved_world_cursor_in': world_cursor_in,
                'review_source_evidence': review_sources,
                'book_outline': book_outline['body'] if book_outline else {},
                'momentum_advisory': momentum_advisory,
                'active_arc_brief': active_arc_brief,
            }
            gate_report = _run_json_step(
                plan_calls,
                f'sixstep:chapter_card:{ch_idx}:reader_gate:v4',
                stage_gate_prompt,
                gate_payload,
                validate_reader_stress_test,
                'sixstep-chapter-reader-gate-v4',
                step_id='chapter_card',
                max_kb_lookups=0,
                briefing_compiler=compile_reader_stress_test_briefing,
                include_corpus_refs=False,
                include_stage_handoff=False,
                stage_engine=stage_engine,
            )
            if should_rework_from_stress_test(gate_report, chapter_index=ch_idx, stage_engine_id=str(stage_engine.get('id') or '')):
                parsed = repair_chapter(parsed, sub4a, {'gate_report': gate_report}, f'sixstep:chapter_card:{ch_idx}:upgrade1:v5')
                if active_arc and not parsed.get('arc_id'):
                    parsed['arc_id'] = active_arc['arc_id']
                validate(parsed)
    else:
        parsed = _run_json_step(
            plan_calls, f'sixstep:chapter_card:{ch_idx}', CHAPTER_CARD_PROMPT, payload,
            validate, 'sixstep-chapter-card-v1', step_id='chapter_card',
            briefing_compiler=compile_sub4b_briefing if chapter_planned else None,
        )

    if confirm_chapter_card and decide is not None:
        gate_key = f'sixstep:chapter_card:{ch_idx}:confirm'
        target = {
            'kind': 'chapter_card_approval',
            'chapter_index': ch_idx,
            'chapter_card': parsed,
        }
        choice = j.gate(gate_key, target, decide, {'approve': 'novel_confirm', 'reject': 'novel_reject'})
        if choice['action'] == 'reject':
            raise JobPaused('REJECTED', gate_key, 'CHAPTER_CARD_REJECTED: 已退回章节卡，可重新生成')

    from nw.substep_pipeline import normalize_chapter_card
    parsed = normalize_chapter_card(parsed)
    from nw.chapter_records import resolve_chapter_title
    parsed['title'] = resolve_chapter_title(parsed.get('title') or parsed.get('chapter_title'), ch_idx,
                                            (current_detailed_chapter or {}).get('title'))
    pov, scene_chars, new_cast = _chapter_cast(parsed, chars, ch_idx)
    card_specs: list[tuple[str, str, dict]] = []

    new_worlds = parsed.get('new_world_cards')
    for idx, w in enumerate(new_worlds if isinstance(new_worlds, list) else [], 1):
        if isinstance(w, dict) and _nonempty(w.get('title')) and _model_text(w, 'rule', 'limits'):
            wid = _nonempty(w.get('id'), f'world_ch{ch_idx}_{idx}')
            wbody = {'title': _nonempty(w['title']), 'visibility': 'public', 'updated_at_chapter': ch_idx}
            for opt in ('text', 'rule', 'limits', 'locations', 'travel_and_connections', 'exploration_hooks',
                        'scene_visuals', 'resources', 'permissions', 'factions_and_hierarchy',
                        'time_and_terminology', 'structural_tension', 'cost', 'lifecycle_status'):
                if _nonempty(w.get(opt)):
                    wbody[opt] = _nonempty(w.get(opt))
            if not {'rule', 'limits'} <= wbody.keys():
                wbody['text'] = _model_text(w, 'rule', 'limits')
            card_specs.append((wid, 'world', wbody))

    for cid, c in new_cast:
        cbody = {'name': _nonempty(c['name']), 'visibility': 'public', 'updated_at_chapter': ch_idx}
        for opt in ('text', 'role', 'want', 'character_tier', 'arc_type', 'golden_finger', 'identity_and_appearance',
                    'public_persona', 'life_background', 'character_depth', 'appellations', 'fear_and_bottom_line', 'personal_secret', 'decision_and_bias', 'moral_stance', 'physical_state',
                    'personality', 'emotional_traits', 'world_binding', 'story_function',
                    'cognitive_ceiling', 'cognitive_baseline', 'public_knowledge_scope', 'ongoing_affairs',
                    'operating_code', 'bound_atlas_id',
                    'situation', 'knowledge_scope', 'ability_limits', 'speech_and_habits', 'memory_anchor', 'ooc_redline',
                    'arc_start', 'arc_direction', 'current_state', 'current_mood', 'voice',
                    'lifecycle_status', 'first_appear_stage', 'last_known_location', 'attitudes_by_tier'):
            if _nonempty(c.get(opt)):
                cbody[opt] = _nonempty(c[opt])
        if c.get('first_appear_chapter') is not None:
            try:
                cbody['first_appear_chapter'] = int(c['first_appear_chapter'])
            except (TypeError, ValueError):
                pass
        if isinstance(c.get('bound_attitudes'), list):
            ba = [str(x).strip()[:60] for x in c['bound_attitudes'] if str(x or '').strip()][:4]
            if ba:
                cbody['bound_attitudes'] = ba
        if not {'role', 'want'} <= cbody.keys():
            cbody['text'] = _model_text(c, 'want', 'situation', 'personality', 'role', 'knowledge_scope', 'speech_and_habits')
        if _nonempty(c.get('speech_and_habits')) and 'voice' not in cbody:
            cbody['voice'] = _nonempty(c.get('speech_and_habits'))
        if arcs := _normalize_arc_milestones(c.get('arc_milestones')):
            cbody['arc_milestones'] = arcs
        if isinstance(c.get('asymmetric_relations'), list):
            relations = [r for r in c['asymmetric_relations'] if isinstance(r, dict)
                         and isinstance(r.get('target_id') or r.get('target_name'), str)
                         and (r.get('target_id') or r.get('target_name')).strip()]
            if relations:
                cbody['asymmetric_relations'] = relations
        card_specs.append((cid, 'character', cbody))

    new_promises = parsed.get('new_promises')
    for idx, p in enumerate(new_promises if isinstance(new_promises, list) else [], 1):
        if isinstance(p, dict) and _nonempty(p.get('title')) and _nonempty(p.get('setup')):
            pid = _nonempty(p.get('id'), f'promise_ch{ch_idx}_{idx}')
            pbody = {
                'title': _nonempty(p.get('title')),
                'setup': _nonempty(p.get('setup')),
                'payoff': _nonempty(p.get('payoff'), '待后续章节揭示与回收'),
                'introduced_at': f'第{ch_idx}章',
                'visibility': 'author_only',
            }
            if _nonempty(p.get('due')):
                pbody['due'] = _nonempty(p.get('due'))
            card_specs.append((pid, 'promise', pbody))

    ch_card_id = f'chapter_{ch_idx}'
    if isinstance(parsed.get('pov'), dict):
        pov_d = parsed['pov']
        if not _nonempty(parsed.get('knowledge_boundary')) and _nonempty(pov_d.get('boundary') or pov_d.get('pov_boundary')):
            parsed['knowledge_boundary'] = _nonempty(pov_d.get('boundary') or pov_d.get('pov_boundary'))
    if isinstance(parsed.get('spatiotemporal_anchors'), dict):
        sta = parsed['spatiotemporal_anchors']
        if not _nonempty(parsed.get('location')) and _nonempty(sta.get('location')):
            parsed['location'] = _nonempty(sta.get('location'))
        if not _nonempty(parsed.get('time_and_span')) and _nonempty(sta.get('timeline')):
            parsed['time_and_span'] = _nonempty(sta.get('timeline'))
        if not _nonempty(parsed.get('spatial_anchor')) and _nonempty(sta.get('spatial_layout')):
            parsed['spatial_anchor'] = _nonempty(sta.get('spatial_layout'))
    if not parsed.get('plot_beats') and isinstance(parsed.get('scene_beats'), list):
        parsed['plot_beats'] = parsed['scene_beats']
    # Bridge synonym keys for Stage-A/B adaptive craft, camera, realm locks, skip_fast, payoff & hook!
    for dst_k, aliases in (
        ('chosen_craft', ('technique_applied', 'craft_technique', 'writing_technique', 'lens_technique', 'narrative_method')),
        ('camera_plan', ('camera_schedule', 'viewpoint_plan', 'lens_plan', 'pov_switches')),
        ('locked_npc_realms', ('npc_realms', 'power_locks', 'combat_scale_lock', 'realm_locks')),
        ('chapter_payoff', ('payoff', 'payoff_point', 'hook_and_payoff', 'core_payoff')),
        ('chapter_hook', ('ending_hook', 'hook')),
        ('chapter_synopsis', ('synopsis', 'chapter_summary', 'summary', 'story_blueprint')),
    ):
        if not _nonempty(parsed.get(dst_k)):
            for ak in aliases:
                if _nonempty(parsed.get(ak)):
                    parsed[dst_k] = _nonempty(parsed[ak])
                    break
    if not parsed.get('skip_fast'):
        for sf_ak in ('skip_transitions', 'fast_skip', 'pruned_non_essentials'):
            if parsed.get(sf_ak):
                parsed['skip_fast'] = parsed[sf_ak]
                break
    script = parsed.get('chapter_script')
    if script:
        first_scene = script[0]
        chapter_text = _nonempty(parsed.get('goal') or local_detail.get('protagonist_active_task')
                                 or parsed.get('core_event') or parsed.get('chapter_synopsis')
                                 or first_scene.get('action_and_natural_turn') or first_scene.get('key_plot_actions')
                                 or first_scene.get('state_delta'))
    else:
        chapter_text = _model_text(parsed, 'chapter_synopsis', 'core_event', 'goal', 'plot_beats')
    narrative_person = _resolve_narrative_person(parsed, prefs, j.store)
    effective_words_hint = _target_words_hint(prefs, parsed_hint=_nonempty(parsed.get('target_words_hint')))
    ch_body: dict[str, Any] = {
        'title': _nonempty(parsed.get('title') or parsed.get('chapter_title'), f'第{ch_idx}章'),
        'goal': _nonempty(parsed.get('goal'), chapter_text),
        'pov': pov,
        'characters': scene_chars,
        'visibility': 'public',
        'updated_at_chapter': ch_idx,
        'paradigm_id': str(ch_paradigm.get('id') or 'P1'),
    }
    # A volume-wide duel can contain a private conversation. Only an explicit
    # chapter choice should give the prose writer a scene type for that chapter.
    if local_detail.get('stage_engine'):
        ch_body['stage_engine'] = director_engine['id']
    elif not chapter_planned:
        ch_body['stage_engine'] = str(stage_engine.get('id') or 'SE_LIFE_ENTRY')
    if narrative_person:
        ch_body['narrative_person'] = narrative_person
    if narrative_person != 'first' and isinstance(sp_beats := parsed.get('secondary_pov_beats'), list) and sp_beats:
        clean_sp = [
            {'pov': _nonempty(b.get('pov') or b.get('pov_id')), 'beat': _nonempty(b.get('beat') or b.get('purpose'))}
            if isinstance(b, dict) else {'pov': _nonempty(b), 'beat': ''}
            for b in sp_beats[:2] if b
        ]
        clean_sp = [x for x in clean_sp if x.get('pov')]
        if clean_sp:
            ch_body['secondary_pov_beats'] = clean_sp
    if isinstance(pm_beats := parsed.get('person_mix_beats'), list) and pm_beats:
        clean_pm = [
            {'mode': _nonempty(b.get('mode') or b.get('scene_pov_mode')), 'beat': _nonempty(b.get('beat') or b.get('purpose'))}
            if isinstance(b, dict) else {'mode': _nonempty(b), 'beat': ''}
            for b in pm_beats[:2] if b
        ]
        clean_pm = [x for x in clean_pm if x.get('mode')]
        if clean_pm:
            ch_body['person_mix_beats'] = clean_pm
    for opt in ('text', 'consequence', 'inherits_from', 'opening_static_state', 'time_and_span', 'location', 'spatial_anchor', 'core_event', 'chapter_synopsis',
                'chapter_causal_spine', 'zoom_mode',
                'obstacle_and_reversal', 'solo_thinking_and_prep', 'value_contrast_and_setup_chain',
                'protagonist_inner_shift', 'causal_order_note',
                'key_choice_and_cost', 'emotional_arc', 'arc_beat', 'protagonist_arc_shift',
                'arc_id', 'arc_beat_role', 'payoff_type', 'leverage_note',
                'chapter_rhythm_type', 'tension_level', 'beat_role', 'rhythm_gear_plan',
                'chosen_craft', 'camera_plan', 'locked_npc_realms',
                'chapter_payoff', 'knowledge_boundary', 'disclosure_order', 'lookahead_note',
                'reader_gains', 'chapter_hook', 'reader_promise', 'cast_notes', 'promise_plan',
                'subplot_progress', 'offscreen_clock_tick', 'track_focus', 'pruned_non_essentials'):
        if _nonempty(parsed.get(opt)):
            ch_body[opt] = _nonempty(parsed.get(opt))
    for _det_k in ('subplot_progress', 'offscreen_clock_tick'):
        if not ch_body.get(_det_k) and _nonempty(local_detail.get(_det_k)):
            ch_body[_det_k] = _nonempty(local_detail.get(_det_k))
    if isinstance(sds := parsed.get('state_delta_summary'), list) and sds:
        ch_body['state_delta_summary'] = sds
    if isinstance(cs_list := parsed.get('chapter_script'), list) and cs_list:
        ch_body['chapter_script'] = cs_list
    raw_csc = parsed.get('cast_stakes_and_cognition') or parsed.get('cast_stakes_and_hierarchy')
    if isinstance(raw_csc, list) and raw_csc:
        ch_body['cast_stakes_and_cognition'] = [x for x in raw_csc if isinstance(x, dict)][:10]
    wci = parsed.get('world_cursor_in')
    if not script and not wci:
        wci = world_cursor_in
    if isinstance(wci, dict) and wci:
        ch_body['world_cursor_in'] = wci
    if isinstance(wco := parsed.get('world_cursor_out'), dict) and wco:
        ch_body['world_cursor_out'] = wco
    if isinstance(tl3 := parsed.get('transient_l3_cast'), list) and tl3:
        ch_body['transient_l3_cast'] = [x for x in tl3 if isinstance(x, dict)]
    merged_spoiler_terms = list(dict.fromkeys(
        [str(x).strip() for x in (parsed.get('forbidden_spoiler_terms') or ()) if str(x or '').strip()]
        + [str(x).strip() for x in (secret_locks.get('forbidden_terms') or ()) if str(x or '').strip()]
    ))
    if merged_spoiler_terms:
        ch_body['forbidden_spoiler_terms'] = merged_spoiler_terms
    if isinstance(parsed.get('character_goals'), dict):
        cg_clean = _normalize_initial_moods(parsed.get('character_goals'), chars, new_cast)
        if cg_clean:
            ch_body['character_goals'] = cg_clean
    if isinstance(parsed.get('skip_fast'), list):
        sf_clean = [str(x).strip() for x in parsed['skip_fast'] if str(x or '').strip()]
        if sf_clean:
            ch_body['skip_fast'] = sf_clean
    elif _nonempty(parsed.get('skip_fast')):
        ch_body['skip_fast'] = [_nonempty(parsed.get('skip_fast'))[:180]]
    # Legacy prose-only cards used volume pacing defaults. A scripted card carries the choices its author made.
    cur_pacing = (pacing_window.get('current') or ()) if isinstance(pacing_window, dict) else ()
    if not script and cur_pacing and isinstance(cur_pacing[0], dict):
        p0 = cur_pacing[0]
        if not ch_body.get('chosen_craft') and _nonempty(p0.get('chosen_craft')):
            ch_body['chosen_craft'] = _nonempty(p0.get('chosen_craft'))
        if not ch_body.get('tension_level') and _nonempty(p0.get('tension_level')):
            ch_body['tension_level'] = _nonempty(p0.get('tension_level'))
        if not ch_body.get('beat_role') and _nonempty(p0.get('beat_role')):
            ch_body['beat_role'] = _nonempty(p0.get('beat_role'))
        if not ch_body.get('chapter_rhythm_type'):
            if _nonempty(p0.get('chapter_rhythm_type')):
                ch_body['chapter_rhythm_type'] = _nonempty(p0.get('chapter_rhythm_type'))
            else:
                tl = str(ch_body.get('tension_level') or '') + ' ' + str(ch_body.get('beat_role') or '')
                if any(w in tl for w in ('重章', '高潮', '高', '极高', '爆发')):
                    ch_body['chapter_rhythm_type'] = '重章'
                elif any(w in tl for w in ('空章', '极慢', '静默')):
                    ch_body['chapter_rhythm_type'] = '空章'
                elif any(w in tl for w in ('轻章', '低', '缓冲', '消化')):
                    ch_body['chapter_rhythm_type'] = '轻章'
                else:
                    ch_body['chapter_rhythm_type'] = '中章'
    if ev_closures := _normalize_event_closures(parsed.get('event_closures')):
        ch_body['event_closures'] = ev_closures
    if isinstance(parsed.get('scene_attitude_plan'), list):
        sap_clean = []
        for row in parsed['scene_attitude_plan'][:6]:
            if not isinstance(row, dict):
                continue
            item = {
                k: str(row.get(k) or '').strip()[:120]
                for k in ('actor', 'target', 'attitude', 'shift_to', 'trigger')
                if str(row.get(k) or '').strip()
            }
            if item.get('actor') or item.get('attitude'):
                sap_clean.append(item)
        if sap_clean:
            ch_body['scene_attitude_plan'] = sap_clean
    initial_moods = _normalize_initial_moods(parsed.get('character_initial_moods'), chars, new_cast)
    if initial_moods:
        ch_body['character_initial_moods'] = initial_moods
    if script and not ch_body.get('consequence') and _nonempty(local_detail.get('chapter_gain_or_shift')):
        ch_body['consequence'] = _nonempty(local_detail['chapter_gain_or_shift'])
    if not script and 'consequence' not in ch_body:
        ch_body['text'] = chapter_text
    if effective_words_hint:
        ch_body['target_words_hint'] = effective_words_hint
    beats: list[str] = []
    if isinstance(parsed.get('plot_beats'), list):
        for idx_b, b in enumerate(parsed['plot_beats'], 1):
            if isinstance(b, str) and b.strip():
                beats.append(b.strip())
            elif isinstance(b, dict):
                lbl = _nonempty(b.get('beat_type') or b.get('name') or b.get('title'), f'第{idx_b}拍')
                desc = _nonempty(b.get('summary') or b.get('action') or b.get('scene_goal'))
                if desc:
                    beats.append(f'{lbl}：{desc}')
    if beats:
        ch_body['plot_beats'] = beats
    splits = [s.strip() for s in parsed['scene_splits'] if isinstance(s, str) and s.strip()] if isinstance(parsed.get('scene_splits'), list) else []
    if len(splits) > 1:
        ch_body['scene_splits'] = splits
    card_specs.append((ch_card_id, 'chapter', ch_body))

    # Materialize 1 scene by default; only split when explicit scene_splits > 1.
    scene_entries_for_mat: list[dict] = []
    base_order = _next_story_order(j.store)
    effective_splits = splits if len(splits) > 1 else [ch_body.get('core_event') or ch_body['goal']]
    total_scenes = len(effective_splits)
    for s_idx, split_desc in enumerate(effective_splits, 1):
        sc_card_id = f'scene_ch{ch_idx}_{s_idx}'
        sc_title = f"{ch_body['title']}" if total_scenes == 1 else f"{ch_body['title']} · 场{s_idx}"
        sc_body: dict[str, Any] = {
            'title': sc_title,
            'goal': split_desc if total_scenes > 1 else ch_body['goal'],
            'pov': pov,
            'characters': scene_chars,
            'allowed_disclosure': ch_body.get('knowledge_boundary') or '仅限当前POV人物可知事实，不得越界剧透',
            'story_time': str(base_order + s_idx - 1),
            'visibility': 'public',
        }
        if ch_body.get('narrative_person'):
            sc_body['narrative_person'] = ch_body['narrative_person']
        if ch_body.get('secondary_pov_beats') and ch_body.get('narrative_person') != 'first':
            sc_body['secondary_pov_beats'] = list(ch_body['secondary_pov_beats'])
        if ch_body.get('person_mix_beats'):
            sc_body['person_mix_beats'] = list(ch_body['person_mix_beats'])
        if total_scenes > 1:
            if s_idx == 1:
                sc_body['function'] = f'本章第 1/{total_scenes} 场（开篇承接场，收尾自然过渡到下一场）'
            elif s_idx == total_scenes:
                sc_body['function'] = f'本章第 {s_idx}/{total_scenes} 场（转场收束场，承接前场并落稳章尾钩子）'
            else:
                sc_body['function'] = f'本章第 {s_idx}/{total_scenes} 场（中段转场推进场）'
        for key, chapter_key in (('entering_state', 'inherits_from'), ('opening_static_state', 'opening_static_state'),
                                 ('conflict', 'core_event'), ('choice', 'key_choice_and_cost'), ('planned_result', 'consequence')):
            if value := ch_body.get(chapter_key):
                sc_body[key] = value
        if total_scenes > 1 and s_idx > 1:
            prev_split = effective_splits[s_idx - 2][:80]
            sc_body['entering_state'] = (
                f'承接前一场（场{s_idx - 1}：「{prev_split}」）转场而来；'
                '直接跳过无效赶路过场，前两句自然落稳新时间跨度、新地点与人物站位，勿重复前场已写铺垫。'
            )
        if ch_body.get('time_and_span'):
            sc_body['time_and_span'] = ch_body['time_and_span']
        if ch_body.get('location'):
            sc_body['location'] = ch_body['location']
        if ch_body.get('spatial_anchor'):
            sc_body['spatial_anchor'] = ch_body['spatial_anchor']
        if ch_body.get('chosen_craft'):
            sc_body['chosen_craft'] = ch_body['chosen_craft']
        if ch_body.get('camera_plan'):
            sc_body['camera_plan'] = ch_body['camera_plan']
        if ch_body.get('locked_npc_realms'):
            sc_body['locked_npc_realms'] = ch_body['locked_npc_realms']
        if ch_body.get('skip_fast'):
            sc_body['skip_fast'] = list(ch_body['skip_fast'])
        if ch_body.get('disclosure_order'):
            sc_body['disclosure_order'] = ch_body['disclosure_order']
        synopsis = ch_body.get('chapter_synopsis') or ch_body.get('text')
        if total_scenes == 1:
            if synopsis:
                sc_body['chapter_synopsis'] = synopsis
                if sc_body.get('goal') == synopsis:
                    sc_body['goal'] = ch_body.get('core_event') or synopsis[:180]
            if ch_body.get('plot_beats'):
                sc_body['plot_beats'] = list(ch_body['plot_beats'])
        else:
            if synopsis:
                sc_body['chapter_synopsis'] = (
                    f'（本章共{total_scenes}场，本场只写第{s_idx}场「{split_desc[:100]}」，勿提前把后续场次写完）\n'
                    f'全章脉络参考：{synopsis[:400]}'
                )
            if ch_body.get('plot_beats'):
                all_beats = list(ch_body['plot_beats'])
                per = max(1, (len(all_beats) + total_scenes - 1) // total_scenes)
                slice_beats = all_beats[(s_idx - 1) * per: s_idx * per]
                if slice_beats:
                    sc_body['plot_beats'] = slice_beats
        if ch_body.get('emotional_arc'):
            sc_body['emotional_arc'] = ch_body['emotional_arc']
        if ch_body.get('arc_beat'):
            sc_body['arc_beat'] = ch_body['arc_beat']
        if ch_body.get('protagonist_arc_shift'):
            sc_body['protagonist_arc_shift'] = ch_body['protagonist_arc_shift']
        for rhythm_k in ('chapter_rhythm_type', 'tension_level', 'beat_role', 'rhythm_gear_plan',
                         'arc_id', 'arc_beat_role', 'payoff_type', 'leverage_note'):
            if ch_body.get(rhythm_k):
                sc_body[rhythm_k] = ch_body[rhythm_k]
        if ch_body.get('chapter_payoff'):
            sc_body['chapter_payoff'] = ch_body['chapter_payoff']
        if ch_body.get('reader_gains'):
            sc_body['reader_gains'] = ch_body['reader_gains']
        if ch_body.get('chapter_hook') and s_idx == total_scenes:
            sc_body['chapter_hook'] = ch_body['chapter_hook']
        if ch_body.get('character_initial_moods'):
            sc_body['character_initial_moods'] = dict(ch_body['character_initial_moods'])
        if ch_body.get('character_goals'):
            sc_body['character_goals'] = dict(ch_body['character_goals'])
        if ch_body.get('target_words_hint'):
            sc_body['target_words_hint'] = _scale_words_hint_for_scene(ch_body['target_words_hint'], total_scenes)
        if ch_body.get('track_focus'):
            sc_body['track_focus'] = ch_body['track_focus']
        if ch_body.get('pruned_non_essentials'):
            sc_body['pruned_non_essentials'] = ch_body['pruned_non_essentials']
        if ch_body.get('event_closures'):
            sc_body['event_closures'] = list(ch_body['event_closures'])
        if ch_body.get('scene_attitude_plan'):
            sc_body['scene_attitude_plan'] = list(ch_body['scene_attitude_plan'])
        if ch_body.get('chapter_script'):
            sc_body['chapter_script'] = list(ch_body['chapter_script'])
        if ch_body.get('chapter_causal_spine'):
            sc_body['chapter_causal_spine'] = ch_body['chapter_causal_spine']
        if ch_body.get('zoom_mode'):
            sc_body['zoom_mode'] = ch_body['zoom_mode']
        if ch_body.get('obstacle_and_reversal'):
            sc_body['obstacle_and_reversal'] = ch_body['obstacle_and_reversal']
        if ch_body.get('solo_thinking_and_prep'):
            sc_body['solo_thinking_and_prep'] = ch_body['solo_thinking_and_prep']
        if ch_body.get('value_contrast_and_setup_chain'):
            sc_body['value_contrast_and_setup_chain'] = ch_body['value_contrast_and_setup_chain']
        if ch_body.get('protagonist_inner_shift'):
            sc_body['protagonist_inner_shift'] = ch_body['protagonist_inner_shift']
        if ch_body.get('causal_order_note'):
            sc_body['causal_order_note'] = ch_body['causal_order_note']
        if ch_body.get('state_delta_summary'):
            sc_body['state_delta_summary'] = list(ch_body['state_delta_summary'])
        if ch_body.get('cast_stakes_and_cognition'):
            sc_body['cast_stakes_and_cognition'] = list(ch_body['cast_stakes_and_cognition'])
        if ch_body.get('world_cursor_in'):
            sc_body['world_cursor_in'] = dict(ch_body['world_cursor_in'])
        if ch_body.get('world_cursor_out'):
            sc_body['world_cursor_out'] = dict(ch_body['world_cursor_out'])
        if ch_body.get('transient_l3_cast'):
            sc_body['transient_l3_cast'] = list(ch_body['transient_l3_cast'])
        if ch_body.get('forbidden_spoiler_terms'):
            sc_body['forbidden_spoiler_terms'] = list(ch_body['forbidden_spoiler_terms'])
        if ch_body.get('stage_engine'):
            sc_body['stage_engine'] = ch_body['stage_engine']
        if ch_body.get('paradigm_id'):
            sc_body['paradigm_id'] = ch_body['paradigm_id']
        card_specs.append((sc_card_id, 'scene', sc_body))
        scene_entries_for_mat.append({
            'index': s_idx,
            'card_id': sc_card_id,
            'story_order': base_order + s_idx - 1,
        })

    # Determine next versions for scene cards before committing.
    for entry in scene_entries_for_mat:
        row = j.store.connection.execute(
            'SELECT MAX(version) FROM cards WHERE card_id=?', (entry['card_id'],)
        ).fetchone()
        entry['version'] = (row[0] or 0) + 1

    saved, chapters_out = _commit_cards_to_branch(
        j, 'chapter_card', card_specs,
        f'六步流程 · 步骤4：第{ch_idx}章章节卡定稿',
        chapter_materialization={
            'chapter_index': ch_idx,
            'chapter_title': ch_body['title'],
            'scenes': scene_entries_for_mat,
        },
        proposal_tag=f'sixstep-ch{ch_idx}',
    )
    # Auto-register newly introduced promises & world terms into fact_ledger for long-range tracking.
    try:
        from nw.fact_ledger import upsert_fact_entry
        for cid, kind, body in card_specs:
            if kind == 'promise':
                due_txt = str(body.get('due') or '')
                due_nums = [int(m) for m in re.findall(r'\d+', due_txt)]
                upsert_fact_entry(
                    j.store,
                    name=_nonempty(body.get('title'), cid),
                    category='foreshadow',
                    first_chapter=ch_idx,
                    reader_known=_nonempty(body.get('setup'))[:260],
                    full_truth=_nonempty(body.get('payoff'))[:360],
                    planned_reveal_chapter=due_nums[0] if due_nums else None,
                    branch_id=j.head.branch_id,
                )
            elif kind == 'world' and (_nonempty(body.get('time_and_terminology')) or _nonempty(body.get('title'))):
                upsert_fact_entry(
                    j.store,
                    name=_nonempty(body.get('title'), cid),
                    category='term',
                    first_chapter=ch_idx,
                    reader_known=_nonempty(body.get('time_and_terminology') or body.get('rule'))[:260],
                    full_truth=_nonempty(body.get('limits') or body.get('text'))[:360],
                    branch_id=j.head.branch_id,
                )
    except Exception:
        pass
    ch_card = next(c for c in saved if c['card_id'] == ch_card_id)
    return ch_card, chapters_out


def run_six_step_design(calls: JobCalls, decide: Callable) -> dict:
    """Execute the readable 6-step design flow for book, volume, or chapter scope.

    After the author chooses the book direction, automatically advances through:
      Step 1 (book_outline) -> Step 2 (story_cards) -> Step 3 (volume_outline) -> Step 4 (chapter_card for Ch 1)
    so the book is immediately ready to enter Step 5 (draft_chapter).
    """
    j = calls.journal
    scope = j.request.get('design_scope', 'book')
    direction_review = bool(j.request.get('direction_review', False))

    if scope == 'book':
        gov_in = j.request.get('governance_inputs') or {}
        raw_confirm_steps = j.request.get('confirm_steps') or gov_in.get('confirm_steps') or ()
        confirm_each = bool(j.request.get('confirm_each_step', False) or gov_in.get('confirm_each_step', False))
        confirm_steps = (
            {'book_outline', 'story_cards', 'volume_outline', 'chapter_card'}
            if confirm_each
            else {str(s).strip() for s in raw_confirm_steps if str(s or '').strip()}
        )
        if j.request.get('confirm_chapter_card') or gov_in.get('confirm_chapter_card'):
            confirm_steps.add('chapter_card')

        book_card = run_book_outline(calls, decide, direction_review=direction_review)
        if 'book_outline' in confirm_steps and decide is not None:
            choice = j.gate(
                'sixstep:book_outline:confirm',
                {'kind': 'book_outline_approval', 'book_outline': book_card},
                decide,
                {'approve': 'novel_confirm', 'reject': 'novel_reject'},
            )
            if choice['action'] == 'reject':
                raise JobPaused('REJECTED', 'sixstep:book_outline:confirm', 'BOOK_OUTLINE_REJECTED: 已退回书纲，可重新生成')

        story_cards = run_story_cards(calls, book_card)
        book_card = _latest_card_by_kind(_active_cards(j.store, j.head), 'plot') or book_card
        if 'story_cards' in confirm_steps and decide is not None:
            choice = j.gate(
                'sixstep:story_cards:confirm',
                {'kind': 'story_cards_approval', 'story_cards_count': len(story_cards),
                 'card_ids': [c['card_id'] for c in story_cards]},
                decide,
                {'approve': 'novel_confirm', 'reject': 'novel_reject'},
            )
            if choice['action'] == 'reject':
                raise JobPaused('REJECTED', 'sixstep:story_cards:confirm', 'STORY_CARDS_REJECTED: 已退回设定卡，可重新生成')

        vol_card = run_volume_outline(calls, book_card, volume_index=1)
        if 'volume_outline' in confirm_steps and decide is not None:
            choice = j.gate(
                'sixstep:volume_outline:1:confirm',
                {'kind': 'volume_outline_approval', 'volume_index': 1, 'volume_outline': vol_card},
                decide,
                {'approve': 'novel_confirm', 'reject': 'novel_reject'},
            )
            if choice['action'] == 'reject':
                raise JobPaused('REJECTED', 'sixstep:volume_outline:1:confirm', 'VOLUME_OUTLINE_REJECTED: 已退回卷纲，可重新生成')

        ch_card, chapters_out = run_chapter_card(
            calls, decide, chapter_index=1,
            confirm_chapter_card=('chapter_card' in confirm_steps),
        )
        return {
            'workflow': WORKFLOW_POLICY,
            'book_outline': book_card,
            'story_cards_count': len(story_cards),
            'volume_outline': vol_card,
            'chapter_card': ch_card,
            'chapters': chapters_out,
            'branch_head': asdict(j.head),
        }

    active = _active_cards(j.store, j.head)
    book_card = _latest_card_by_kind(active, 'plot')
    if book_card is None:
        book_card = run_book_outline(calls, decide, direction_review=direction_review)
        run_story_cards(calls, book_card)

    if scope == 'volume':
        existing_vols = [c for c in active if c['kind'] == 'volume']
        vol_card = run_volume_outline(calls, book_card, volume_index=len(existing_vols) + 1)
        return {
            'workflow': WORKFLOW_POLICY,
            'volume_outline': vol_card,
            'branch_head': asdict(j.head),
        }

    # scope == 'chapter' (or continuation to Chapter N+1)
    if _latest_card_by_kind(active, 'volume') is None:
        run_volume_outline(calls, book_card, volume_index=1)
    ch_card, chapters_out = run_chapter_card(
        calls, decide,
        confirm_chapter_card=bool(j.request.get('confirm_chapter_card', False)),
    )
    return {
        'workflow': WORKFLOW_POLICY,
        'chapter_card': ch_card,
        'chapters': chapters_out,
        'branch_head': asdict(j.head),
    }

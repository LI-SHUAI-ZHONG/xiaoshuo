"""Six-step readable-design-doc workflow engine.

The novel-writing path uses six readable, model-friendly steps:
  1. book_outline       - 立项、全书设计、世界、核心人物、初始关系、大纲
  2. story_cards        - 按大纲完成人物大纲、关系演变和世界发展
  3. volume_outline     - 写卷纲（单卷短篇大纲已完整时 0 调用直接沿用）
  4. chapter_card       - 写章节卡（默认整章单场，确有转场才分场；通过后直进写正文）
  5. draft_chapter      - 写正文（按需读取资料库，不强制动作回执）
  6. review_and_update  - 审稿、定稿后更新卡片、续写下一章
"""
from __future__ import annotations

from dataclasses import asdict
import json
import re
from typing import Any, Callable
from uuid import uuid4

from nw.book_direction_flow import choose_direction
from nw.call_budget import prepare_call
from nw.call_control import model_settings
from nw.length_settings import volume_length_hint
from nw.cast_continuity import normalize_transients, recall_transients
from nw.chapter_planning import BOOK_STORY, VOLUME_STORY, CHAPTER_ALLOCATION, CHAPTER_OUTLINE_FIELDS, CHAPTER_OUTLINE_WRITING
from nw.character_delivery import FORMAT_TITLE, card_format, character_method, validate_delivery
from nw.cards import _append, _body, card_input_ref, decide_card, read_card
from nw.models import Chapter, Scene
from nw.novel_calls import JobCalls, call_id
from nw.novel_store import JobPaused, Journal
from nw.story_threads import for_volume, for_window, inherit_arcs, normalize_sub_arcs as _normalize_sub_arcs
from nw.plot_review import (chapter_window, previous_volume_basis, revision_notes, select_book_basis,
                            validate_volume_review, volume_review_briefing)
from nw.store import Store, now
from nw.step_materials_reader import step_usage_rules
from nw.story_models import CardRef, StateHead
from nw.story_state import baseline_for, current_head, replay, revision_state, selected_operations, write_revision
from nw.task_models import InputManifest, TaskRequest, canonical, content_sha256
from nw import story_order, world_handoff
from nw.tasks import freeze_manifest, read_input_manifest

WORKFLOW_POLICY = 'readable-six-step-v1'

SIX_STEP_SPECS: tuple[dict[str, str], ...] = (
    {
        'id': 'book_outline',
        'order': '1',
        'title': '1. 大纲',
        'deliverable': '世界设定、核心人物、初始关系和大纲',
        'detail': '从立项和全书设计建立世界和人物起点，再按重大事件写出主角成长、人物与世界的变化、节奏和结局，标明各段所属卷。',
    },
    {
        'id': 'story_cards',
        'order': '2',
        'title': '2. 人物大纲与世界发展',
        'deliverable': '世界卡、人物卡及重要人物大纲',
        'detail': '沿用大纲前的世界和人物卡，按大纲补全个人经历、交集、出场与去向、关系演变和世界进程，补齐故事需要的新人物与设定。',
    },
    {
        'id': 'volume_outline',
        'order': '3',
        'title': '3. 写卷纲',
        'deliverable': '完整卷纲、卷内分章和近期章纲',
        'detail': '完成卷纲并分配近期剧情。依据每章分到的内容创作章纲，概述各方行动的前因后果、局势变化和后续发展。单卷短篇可沿用完整大纲。',
    },
    {
        'id': 'chapter_card',
        'order': '4',
        'title': '4. 写章节卡',
        'deliverable': '每章一份简明的剧情安排',
        'detail': '写本章承接什么、谁的视角、核心事件、关键选择与代价/权限边界、读者新知道什么、章末留下什么。确有转场才分场；通过后直接写正文。',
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
            '先完成立项和全书设计，再建立世界、核心人物和初始关系，写出大纲。随后补全人物经历与世界发展，编制卷纲与章纲。'
            '章纲通过后直接进入正文写作；写作模型按需取用资料库，审稿聚焦剧情、人物、知情边界与文字有效性，'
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
    '\n需要补查本步资料时，'
    '可先单独返回 JSON {{"kb_query":"检索关键词","hint":"可选功能分类名"}}（最多{limit}次）。'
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
    from nw.materials.phase_routes import NON_PROSE_BOUNDARY, NON_PROSE_ONLY, REFERENCE_READING

    j = calls.journal
    done = j.latest(step_key)
    if done and done['status'] == 'DONE' and isinstance(done.get('output'), dict) and 'parsed' in done['output']:
        if not _is_plan_kb_query(done['output']['parsed']):
            return done['output']['parsed']

    book_design = step_key == 'sixstep:book_outline:sub1_contract'
    volume_composition = step_id == 'volume_outline' and (
        step_key.endswith((':sub1_story', ':arrange')) or ':arc:' in step_key)
    volume_substep = step_id == 'volume_outline' and (
        volume_composition or step_key.endswith(':allocate') or 'volume_story_3a' in user_payload or step_key.startswith('sixstep:volume_rolling:')
    )
    base_manifest_id = f'sixstep:{call_id(j.id, step_key, 1)}'
    if j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (base_manifest_id,)).fetchone():
        manifest, user_payload = read_input_manifest(j.store, base_manifest_id)
        if book_design and manifest['settings']['prompt_version'] != prompt_version:
            # A paused pre-proposal call must still accept the document it asked for.
            from nw.substep_pipeline import validate_sub1a_contract
            validate = validate_sub1a_contract
            prompt_version = manifest['settings']['prompt_version']
    else:
        reference = project_card_reference(j.store)
        if reference:
            if volume_substep:
                from nw.substep_pipeline import chapter_outline_project_reference
                user_payload = {**user_payload, 'project_card_reference': chapter_outline_project_reference(reference)}
            else:
                user_payload = {**user_payload, 'project_card_reference': reference}
        # 1A reads the frozen project choices directly. Full genre packets and
        # automatic playbooks contain scene examples and opening prescriptions.
        if step_id and not book_design:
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
                    _brief_hint = str(_brs[-1].text or '')[:600]
            except Exception:
                _brief_hint = ''
            combo_playbook = resolve_runtime_combo_playbook(reference, prefs_now, brief_text=_brief_hint)
            if not combo_playbook:
                combo_playbook = reference_combo_playbook(reference) or (
                    prefs_now.get('combo_playbook') if isinstance(prefs_now.get('combo_playbook'), dict) else None
                )
            chapter_action = _current_chapter_action(user_payload.get('current_detailed_chapter')) if step_id == 'chapter_card' else ''
            _sub_tag = step_id
            if step_key in story_order.STAGES:
                _sub_tag = story_order.STAGES[step_key]
            elif step_id == 'book_outline':
                _sub_tag = '1B'
            elif ':sub1_world' in step_key:
                _sub_tag = '2A'
            elif ':sub2_cast' in step_key:
                _sub_tag = '2B'
            elif step_id == 'story_cards' and step_key == 'sixstep:story_cards':
                _sub_tag = '2C' if 'character_cards_2b' in user_payload else 'story_cards'
            elif volume_composition:
                _sub_tag = '3A'
            elif step_key.startswith('sixstep:volume_rolling:'):
                _sub_tag = '3C'
            elif step_id == 'volume_outline' and ':sub' not in step_key:
                _sub_tag = '3B'
            elif ':sub1_director' in step_key:
                _sub_tag = '4A'
            elif step_id == 'chapter_card' and ':sub' not in step_key:
                _sub_tag = '4B'
            project_card = reference.get('card') or {} if isinstance(reference, dict) else {}
            selection = project_card.get('combo_profile') or prefs_now.get('combo_profile')
            if not selection and combo_playbook:
                selection = (combo_playbook.get('product_dna') or {}).get('selection')
            if combo_playbook and not (_sub_tag == '1B' and reference_combo_playbook(reference)):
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
                _cp_kb = selection
                _gkb_pkt = build_step_genre_kb_packet(
                    j.store.directory.parent,
                    step_id,
                    genre_ids,
                    combo_profile=_cp_kb if isinstance(_cp_kb, dict) else None,
                    combo_id=combo_id,
                    brief_text=_brief_hint,
                    substep=_sub_tag,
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
                if step_key in story_order.STAGES:
                    _sub_p = story_order.STAGES[step_key]
                elif step_id == 'book_outline' and ':sub' not in step_key:
                    _sub_p = '1B'
                elif ':sub1_world' in step_key:
                    _sub_p = '2A'
                elif ':sub2_cast' in step_key:
                    _sub_p = '2B'
                elif step_id == 'story_cards' and step_key == 'sixstep:story_cards':
                    _sub_p = '2C' if 'character_cards_2b' in user_payload else ''
                elif volume_composition:
                    _sub_p = '3A'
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
            from nw.story_material_selection import CARD_OUTPUTS, select_story_materials
            if include_corpus_refs:
                from nw.production_methods.sources import step_deconstruct_references, step_method_references
                target = CARD_OUTPUTS.get(_sub_tag)
                methods = step_method_references(j.store.directory.parent, step_id, genre_ids,
                                                 combo_id=combo_id or None, output_field=target)
                if not methods and combo_id and genre_ids:
                    # L4 fix: if exact combo has 0 bound production_methods, fall back strictly within same genre_ids!
                    methods = step_method_references(j.store.directory.parent, step_id, genre_ids,
                                                     combo_id=None, limit=4, output_field=target)
                if methods:
                    user_payload = {**user_payload, 'corpus_method_references': methods}
                decon_refs = step_deconstruct_references(j.store.directory.parent, step_id, genre_ids,
                                                        combo_id=combo_id or None, query_text=chapter_action)
                if len(decon_refs) < 2 and combo_id and genre_ids:
                    extra_decon = step_deconstruct_references(j.store.directory.parent, step_id, genre_ids,
                                                             combo_id=None, limit=4, query_text=chapter_action)
                    seen_dk = {str(r.get('key') or '').strip() for r in decon_refs}
                    for er in extra_decon:
                        ek = str(er.get('key') or '').strip()
                        if ek and ek not in seen_dk:
                            decon_refs.append(er)
                            seen_dk.add(ek)
                            if len(decon_refs) >= 4:
                                break
                if decon_refs:
                    user_payload = {**user_payload, 'deconstruct_method_references': decon_refs}

            brief = user_payload.get('brief') or {}
            constraints = ' '.join(str(v or '') for v in (
                project_card.get('author_constraints'), project_card.get('author_idea'),
                brief.get('constraints') if isinstance(brief, dict) else '', _brief_hint,
            ))
            material_context = chapter_action
            if step_key in (story_order.SYNOPSIS, story_order.WORLD, story_order.CAST, story_order.RELATIONS):
                material_context = _nonempty(user_payload.get('substep_1a_contract'))
            user_payload = select_story_materials(
                user_payload, _sub_tag, profile=selection if isinstance(selection, dict) else None,
                constraints=constraints, context=material_context,
            )

    from nw.context.briefing_compiler import should_use_natural_briefing
    from nw.context.stage_briefings import compile_plan_briefing
    use_natural = (bool(step_id) or briefing_compiler is not None) and should_use_natural_briefing(
        calls.provider.name, calls.config, store=j.store,
    )
    collab_header = ''
    if use_natural and step_id and include_stage_handoff and not volume_substep:
        from nw.studio.combo_playbooks import format_pipeline_collab_header
        collab_header = format_pipeline_collab_header(step_id)
    if use_natural:
        compiled = briefing_compiler(user_payload) if briefing_compiler is not None else compile_plan_briefing(step_id, user_payload)
        user_content = (briefing_prefix.strip() + '\n\n' + compiled) if briefing_prefix.strip() else compiled
        if collab_header:
            user_content += (
                '\n\n【严格输出格式要求】请直接输出单个合法 JSON 对象（以 `{` 开头、以 `}` 结尾），'
                '严格沿用系统提示中指定的顶层字段名（勿擅自包裹外层壳键或改写键名），'
                '不输出 Markdown 标题、分节报告或额外解释文字。'
            )
    elif step_id == 'book_outline' and (book_design or 'substep_1a_contract' in user_payload):
        # Keep the JSON envelope with the same selected craft sources as the prose request.
        from nw.book_methods import development_notes, outline_reading
        from nw.project_intent import selected_tropes
        material = user_payload.get('project_card_reference') or user_payload.get('wizard_preferences')
        if book_design:
            selected_notes = development_notes(selected_tropes(material))
            user_content = canonical({**user_payload, **({'design_methods': selected_notes} if selected_notes else {})})
        else:
            packet = {k: v for k, v in user_payload.items() if k not in (
                'step_materials', 'deconstruct_method_references', 'corpus_method_references')}
            packet['story_methods'] = outline_reading(user_payload)
            user_content = canonical(packet)
    elif briefing_compiler and (volume_substep or (
        step_key.startswith('sixstep:volume_outline:') and step_key.endswith(':stage_edit')
    )):
        # Both transports use the same approved volume and the same window of chapters.
        user_content = canonical({**{k: user_payload[k] for k in ('volume_index', 'start_chapter', 'end_chapter')
                                     if k in user_payload}, 'volume_brief': briefing_compiler(user_payload)})
    elif (step_id == 'chapter_card' and step_key.endswith(':sub1_director') and briefing_compiler
          and isinstance(detail := user_payload.get('current_detailed_chapter'), dict) and detail.get('event_progression')):
        user_content = canonical({'chapter_index': user_payload['chapter_index'], 'chapter_brief': briefing_compiler(user_payload)})
    elif (step_id == 'chapter_card' and step_key == f"sixstep:chapter_card:{user_payload.get('chapter_index')}"
          and isinstance(detail := user_payload.get('current_detailed_chapter'), dict) and detail.get('event_progression')):
        # Keep the JSON transport for this mode, with the same approved chapter
        # scope. The full world cards stay server-side for an explicit lookup.
        from nw.substep_pipeline import compile_sub4b_briefing
        user_content = canonical({'chapter_index': user_payload['chapter_index'], 'director': briefing_prefix,
                                  'chapter_brief': compile_sub4b_briefing(user_payload)})
    elif step_key in story_order.STAGES and briefing_compiler:
        user_content = canonical({'design_brief': briefing_compiler(user_payload)})
    elif step_id == 'story_cards' and isinstance(user_payload.get('book_outline'), dict):
        from nw.book_design import outline_for_reader
        user_content = canonical({**user_payload, 'book_outline': outline_for_reader(user_payload['book_outline'])})
    else:
        user_content = canonical(user_payload)
    frozen_request = (done or {}).get('input', {}).get('request')
    before_outline = book_design or step_key in (story_order.SYNOPSIS, story_order.WORLD, story_order.CAST, story_order.RELATIONS)
    boundary = NON_PROSE_ONLY if before_outline else NON_PROSE_BOUNDARY
    sys_content = (
        (collab_header + '\n\n' if collab_header else '')
        + REFERENCE_READING + '\n' + boundary + '\n' + prompt
        + (_PLAN_KB_HINT.format(limit=max_kb_lookups) if step_id and max_kb_lookups else '')
    )
    messages: list[dict[str, str]] = frozen_request['payload']['messages'] if frozen_request else [
        {'role': 'system', 'content': sys_content},
        {'role': 'user', 'content': user_content},
    ]

    def task_calls(key: str) -> JobCalls:
        """Respect the former planning default only on its own already-frozen request."""
        from dataclasses import replace
        from nw.call_budget import output_cap

        configured = calls.config.params or {}
        if (not step_id or calls.provider.name in ('fake', 'mock')
                or configured.keys() & {'num_predict', 'max_tokens', 'max_completion_tokens'}):
            return calls
        manifest_id = f'sixstep:{call_id(j.id, key, 1)}'
        row = j.store.connection.execute('SELECT payload_json FROM input_manifests WHERE id=?', (manifest_id,)).fetchone()
        if row:
            limit_key, _ = output_cap(calls.provider.name, configured, 10240)
            if json.loads(row[0])['settings']['params'].get(limit_key) == 10240:
                cfg = replace(calls.config, params={**configured, limit_key: 10240})
                return JobCalls(j, calls.provider, cfg, calls.retry_failed)
        return calls

    for lookup_round in range(max_kb_lookups + 1):
        round_key = step_key if lookup_round == 0 else f'{step_key}:kb{lookup_round}'
        allow_lookup = bool(step_id) and lookup_round < max_kb_lookups

        original_cast: list[dict] = []

        def _round_validate(data: dict, _allow: bool = allow_lookup) -> None:
            if _allow and _is_plan_kb_query(data):
                return
            try:
                if original_cast:
                    from nw.character_delivery import apply_supplements
                    apply_supplements(original_cast, data)
                validate(data)
            except ValueError as exc:
                raise ValueError(f'MATERIAL_STAGE: {exc}') from exc

        def prepare(_msgs: list[dict[str, str]] = list(messages), _rkey: str = round_key, _r: int = lookup_round) -> TaskRequest:
            j.check_active(_rkey)
            # Use exactly the same provider settings as tasks._start_task. The
            # configured output parameter and this job's budget set the ceiling.
            params, _ = prepare_call(
                j.store, j.id, calls.provider.name, calls.config.params or {}, _msgs,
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
            result = task_calls(fix_key).task(fix_key, lambda _m=messages, _fk=fix_key, _r=lookup_round: prepare(_m, _fk, _r), _round_validate)
        else:
            try:
                result = task_calls(round_key).task(round_key, prepare, _round_validate)
            except JobPaused as pause_exc:
                reason_txt = str(pause_exc)
                can_json_repair = (
                    calls.provider.name != 'fake'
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
                            if step_id not in ('book_outline', 'story_cards', 'volume_outline', 'chapter_card'):
                                bad_out = bad_out[:1600]
                except Exception:
                    bad_out = ''
                # Never feed leaked English reasoning/CoT back as an `assistant` turn: it traps thinking models in a loop.
                if bad_out:
                    ascii_alpha = sum(1 for ch in bad_out if 'A' <= ch <= 'Z' or 'a' <= ch <= 'z')
                    if '{' not in bad_out and ascii_alpha > len(bad_out) * 0.45:
                        bad_out = ''
                failure = reason_txt if step_id == 'story_cards' else reason_txt[:220]
                fix_directive = (
                    f'上次输出未通过结构化校验（{failure}）。'
                    '请**直接输出单个合法 JSON 对象**'
                    '（必须以 `{` 开头、以 `}` 结尾，严禁输出英文思考过程、Markdown 标题、代码块外说明或多余文本），'
                    '并确保所有必填字段齐全且通过校验。'
                )
                if bad_out and '缺少' in failure and (
                    step_key == story_order.CAST or step_key.startswith('sixstep:story_cards:sub2_cast')
                ):
                    from nw.character_delivery import repairable_cast
                    original_cast = repairable_cast(bad_out)
                    if original_cast:
                        fix_directive += (
                            '仅缺栏目时可只补缺项，交付 {"character_supplements":[{"id":"原人物编号","缺少的字段":"补写内容"}]}。'
                            '每项只放需补字段，程序按编号并回原卡并重新验收。涉及修改已有内容时交付完整 character_cards。'
                        )
                if bad_out:
                    fix_msgs = [
                        *messages,
                        {'role': 'assistant', 'content': bad_out},
                        {'role': 'user', 'content': '请保留你刚才构思好的全部精彩内容，' + fix_directive},
                    ]
                else:
                    fix_msgs = [dict(m) for m in messages]
                    if fix_msgs and fix_msgs[-1].get('role') == 'user':
                        fix_msgs[-1]['content'] = str(fix_msgs[-1].get('content') or '') + '\n\n【严格 JSON 纠偏】' + fix_directive
                    else:
                        fix_msgs.append({'role': 'user', 'content': fix_directive})
                result = task_calls(fix_key).task(
                    fix_key,
                    lambda _m=fix_msgs, _fk=fix_key, _r=lookup_round: prepare(_m, _fk, _r),
                    _round_validate,
                )
        parsed = result.parsed
        if not (allow_lookup and _is_plan_kb_query(parsed)):
            return parsed

        messages = j.latest(round_key)['input']['request']['payload']['messages']
        q = str(parsed['kb_query']).strip()
        if (step_id == 'chapter_card' or volume_substep) and 'world_card' in parsed:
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


# ── Step 1: 定方向、写大纲 ─────────────────────────────────────────────────

BOOK_OUTLINE_PROMPT = (
    '你是这部小说的作者。本次一并交付全书设计和完整大纲。沿用作者构想和已选方向。' + BOOK_STORY +
    '交付 JSON 对象，title 为书名，按阶段写出从开端到结局的大纲。'
    'contract_summary 写独立的全书设计，提取核心卖点 core_selling_point、读者期待 reader_promise、所选流派的分工 combo_design_blueprint 和贯穿全书的主线 story_drive_mode。'
    '说明主角起点 protagonist_daily_life_base、追求 protagonist_want、本领与盲点 protagonist_payoff_dna、主要矛盾 conflict 和不能轻易如愿的原因 no_easy_exit。'
    '有特殊能力时写清用法与限制 golden_finger，随故事如何使用或拓展 golden_finger_tree。'
    '从故事中提取开篇 opening_hook、关键转折 key_turns、选择 choice 和结局 ending_direction。'
    'world_factions_and_stakes 交代各方立场与资源，world_and_cast_needs 写决定这些事能否发生的世界条件和人物需求。'
)


def _validate_book_outline(data: dict) -> None:
    from nw.book_design import outline_view
    if isinstance(data, dict):
        data = outline_view(data)
    if not isinstance(data, dict) or not _model_text(data, 'protagonist_want', 'conflict', 'key_turns',
                                                     'choice', 'cost', 'consequence', 'ending_direction'):
        raise ValueError('请在大纲 story_segments 中写出重大事件的经过、转折和结果。')
    # Pending role descriptions are resolved by stable ID in character design.
    pending = {str(row.get('name') or '').strip() for row in data.get('core_cast') or ()
               if isinstance(row, dict) and row.get('name_pending') is True}
    hero = data.get('protagonist')
    possible = (data.get('protagonist_name'), hero.get('name') if isinstance(hero, dict) else '')
    declared_names = [str(n).strip() for n in possible if n and str(n).strip() not in pending]
    for list_key in ('core_cast', 'characters', 'key_cast', 'antagonists', 'supporting_cast'):
        for row in (data.get(list_key) or ()):
            if isinstance(row, dict) and row.get('name') and row.get('name_pending') is not True:
                declared_names.append(str(row['name']).strip())
    if declared_names:
        from nw.genre_kb_bridge import detect_rare_obscure_chars
        bad_names: list[str] = []
        for nm in dict.fromkeys(n for n in declared_names if n):
            rep = detect_rare_obscure_chars(nm)
            if rep.get('rare_chars'):
                bad_names.append(f"「{nm}」含「{'、'.join(rep['rare_chars'])}」")
        if bad_names:
            raise ValueError(f"大纲角色命名含生僻/冷门字：{'；'.join(bad_names)}，请改用清亮顺口的一级常用汉字。")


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
    from nw.substep_pipeline import normalize_arc_milestones
    return normalize_arc_milestones(raw_arcs)


def _character_card_body(card: dict[str, Any], chapter_index: int) -> dict[str, Any]:
    """Build the same versioned body for a 2B cast member and a later chapter addition."""
    from nw.cards import CHARACTER_TEXT_FIELDS

    body = {key: text for key in CHARACTER_TEXT_FIELDS if (text := _nonempty(card.get(key)))}
    body.update(visibility='public', updated_at_chapter=chapter_index)
    if not {'role', 'want'} <= body.keys() and 'text' not in body:
        body['text'] = _model_text(card, 'want', 'situation', 'personality', 'role', 'knowledge_scope', 'speech_and_habits')
    chapter = card.get('first_appear_chapter')
    if type(chapter) is int and chapter >= 0:
        body['first_appear_chapter'] = chapter
    elif isinstance(chapter, str) and chapter.strip().isdecimal():
        body['first_appear_chapter'] = int(chapter)
    if isinstance(card.get('bound_attitudes'), list):
        body['bound_attitudes'] = card['bound_attitudes']
    if isinstance(card.get('arc_milestones'), list):
        body['arc_milestones'] = card['arc_milestones']
    if 'character_outline' in card:
        body['character_outline'] = card['character_outline']
    if isinstance(card.get('character_details'), dict):
        details = {key: val for key, val in card['character_details'].items() if key in body}
        if details:
            body['character_details'] = details
    return body


def _active_character_arcs(chars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in chars:
        body = c.get('body') or {}
        arcs = body.get('arc_milestones')
        if not isinstance(arcs, list) or not arcs:
            continue
        active_stage = next((a for a in arcs if isinstance(a, dict) and a.get('status') == 'active'), None)
        done_count = sum(1 for a in arcs if isinstance(a, dict) and a.get('status') == 'done')
        if active_stage is None and done_count != len(arcs):
            # Unscheduled legacy milestones may lack status. Explicit plans are not current.
            active_stage = next((a for a in arcs if isinstance(a, dict) and not a.get('status')), None)
            if active_stage is None:
                continue
        out.append({
            'id': c['card_id'],
            'name': str(body.get('name') or c['card_id']),
            'tier': str(body.get('character_tier') or 'core'),
            'arc_type': str(body.get('arc_type') or 'positive'),
            'progress': f'{done_count}/{len(arcs)}',
            'current_stage': active_stage.get('stage', '') if active_stage else '已完成全部弧光阶段',
            'trigger': active_stage.get('trigger', '') if active_stage else '',
            **{k: active_stage[k] for k in ('shift', 'change')
               if active_stage and active_stage.get(k) and active_stage[k] != active_stage.get('stage')},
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
            brief_text = str(brs[-1].text or '')[:800]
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
        # Stage 2 keeps the original definition alongside the application. The
        # outgoing selector removes incompatible examples and numeric exercises.
        purify=True, for_author=step_id != 'story_cards',
    )
    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    matches = list(existing_mats or ())
    # Reserve space for the actual chapter or volume when the generic list fills the packet.
    if step_id in ('volume_outline', 'chapter_card') and matches:
        matched_keys = {x.get('key') for x in pinned}
        specific = [x for x in matches if isinstance(x, dict) and x.get('key') not in matched_keys]
        cut = max(0, limit - min(len(specific), limit // 3))
        candidates = [*pinned[:cut], *specific, *pinned[cut:]]
    else:
        candidates = [*pinned, *matches]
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


def run_book_outline(calls: JobCalls, decide: Callable, *, direction_review: bool = False) -> dict:
    j = calls.journal
    if saved := _saved_design(j, 'book_outline'):
        return saved[0][0]
    plan_calls = calls.for_stage('plan')
    approved_direction = None
    if direction_review:
        approved_direction = choose_direction(plan_calls, decide)

    brief = j.store.briefs()[-1]
    prefs = _wizard_prefs(j)
    q_terms = ' '.join([
        brief.text[:240],
        ' '.join(str(x) for x in (prefs.get('genre_ids') or ())),
        ' '.join(str(x) for x in (prefs.get('structure_ids') or ())),
        '全书主线 人物追求 主要经历 关键转折',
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
                   '可随大纲附 length_plan，写入该档的 target_words，以及可选的 chapter_count（估计章数）和 reason。')
    from nw.substep_pipeline import (
        SUB1A_CONTRACT_PROMPT,
        SUB1A_PROPOSAL_PROMPT,
        SUB1B_OUTLINE_SYSTEM_PROMPT,
        compile_sub1a_briefing,
        merge_book_outline_with_contract,
        should_use_substeps,
        validate_sub1a_design,
        validate_sub1a_proposal,
    )
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)
    if j.latest(story_order.DESIGN):
        use_substeps = True
    elif j.latest('sixstep:book_outline'):
        use_substeps = False
    selected = (approved_direction or {}).get('candidate') or {}
    proposal = selected.get('text') if isinstance(selected, dict) else None
    # Reopen a previous Studio job with its original protocol. A fresh unattended
    # book still needs a proposal, but does not record a fictitious author approval.
    auto_input: dict[str, str] = {}
    if use_substeps and not approved_direction and j.store.require_project_card:
        from nw.book_directions import AUTO_PROPOSAL, automatic_proposal
        if j.latest(AUTO_PROPOSAL) or not j.latest('sixstep:book_outline:sub1_contract'):
            proposal = automatic_proposal(plan_calls)
            auto_input = {'project_proposal': proposal}
    from nw.book_design import DESIGN_OWNED, design_values, outline_view
    from nw.cast_outline_design import validate_book_timeline

    previous_outline = j.latest('sixstep:book_outline')
    require_timeline = use_substeps and plan_calls.provider.name != 'fake' and (
        not previous_outline or any(
            'protagonist_events' in msg.get('content', '')
            for msg in previous_outline['input']['request']['payload']['messages'] if msg.get('role') == 'system'
        )
    )

    opening_design = None

    def validate_story(data: dict) -> None:
        _validate_book_outline(data)
        normalized = outline_view(data) if opening_design else data
        validate_book_timeline(normalized, required=bool(opening_design) or require_timeline)
        if opening_design:
            story_order.match_opening_cast(normalized, opening_design)
            world_handoff.check_outline(normalized, opening_design)

    if use_substeps:
        from nw.project_card import project_card_reference

        def design_reference(step: str) -> dict:
            if prior := j.latest(step):
                _, package = read_input_manifest(j.store, prior['input']['request']['manifest_id'])
                return package.get('project_card_reference') or package.get('wizard_preferences') or {}
            return project_card_reference(j.store) or prefs

        premise = design_reference('sixstep:book_outline:sub1_contract')
        def validate_design(data: dict) -> None:
            check = validate_sub1a_design if approved_direction or auto_input else validate_sub1a_proposal
            check(data, reference=premise)

        plan_opening = story_order.starts_with_world(j)
        payload_1a = {
            **({'story_order': story_order.ORDER} if plan_opening else {}),
            'brief': {'text': brief.text, 'constraints': brief.constraints},
            'approved_direction': approved_direction,
            **auto_input,
            **({'wizard_preferences': prefs} if prefs else {}),
        }
        sub1a = _run_json_step(
            plan_calls, 'sixstep:book_outline:sub1_contract',
            SUB1A_CONTRACT_PROMPT if approved_direction or auto_input else SUB1A_PROPOSAL_PROMPT, payload_1a,
            validate_design, 'sixstep-book-outline-1a-v5', step_id='book_outline', include_stage_handoff=False,
            max_kb_lookups=0, briefing_compiler=compile_sub1a_briefing, include_corpus_refs=False,
        )
        if not approved_direction and not auto_input:
            proposal = sub1a.get('contract_summary')
        # Search with the premise actually chosen in 1A, not another opening-scene query.
        decisions = design_values(sub1a)
        central_story = ' '.join(_nonempty(decisions.get(key)) for key in (
            'protagonist_want', 'story_drive_mode', 'core_conflict_direction', 'core_selling_point',
            'golden_finger', 'antagonist_force_direction', 'world_factions_and_stakes', 'protagonist_payoff_dna',
        ))
        if plan_opening:
            opening_design = story_order.design_opening(plan_calls, payload_1a, sub1a, craft_specs, central_story)
        mats_1b = _merge_explicit_materials(
            j, 'book_outline', _step1_pinned,
            _step_materials(
                j, 'book_outline',
                f'{central_story} {q_terms} 主角追求 选择与成长 中段大事件 人物命运 主线与支线 转折 高潮 结局',
                limit=6,
                functional_hint='全书主线推进与阶段转折',
                exclude_filenames=('多类型组合与冲突.jsonl',),
            ),
            limit=8,
        )
        payload = {
            'brief': {'text': brief.text, 'constraints': brief.constraints},
            'approved_direction': approved_direction,
            **auto_input,
            'substep_1a_contract': sub1a,
            **({'opening_design': opening_design} if opening_design else {}),
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'length_context': length_context} if length_context else {}),
            **({'craft_specs_summary': craft_summary} if craft_summary else {}),
            **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
            **_studio_signals(j, 'book_outline'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats_1b} if mats_1b else {}),
        }
        _prompt_1b = SUB1B_OUTLINE_SYSTEM_PROMPT
        if opening_design:
            _prompt_1b += (
                '\n从所给世界和核心人物各自的处境出发。谁能调动什么资源，谁的利益会受到影响？'
                '据此创作足以改变主角经历和世界走向的大事，发展到结局。'
                '沿用已有身份、姓名、编号和初始关系。大纲中另需的重要人物可在 core_cast 新增，'
                '新地点、势力或资源在 world_and_cast_needs 标明，留给大纲后补卡。'
                + world_handoff.outline_task(opening_design)
            )
        if suggest_length:
            _prompt_1b += ('\n作者已将全书篇幅档位交给你提出。结合故事体量从 length_context.available_tiers 选一档，'
                           '随大纲附 length_plan，写入 target_words、chapter_count 与 reason。')
        parsed_1b = _run_json_step(
            plan_calls, 'sixstep:book_outline', _prompt_1b, payload,
            validate_story, 'sixstep-book-outline-1b-v9', step_id='book_outline', include_stage_handoff=False,
        )
        parsed = merge_book_outline_with_contract(sub1a, parsed_1b)
        # Step 1.5: zero-token substance check + optional editorial stress-test gate (1 surgical repair if weak)
        from nw.substep_pipeline import check_book_outline_substance
        _gov1 = j.request.get('governance_inputs') if isinstance(j.request.get('governance_inputs'), dict) else {}
        gate_setting = _gov1.get('enable_outline_gate')
        _enable_outline_gate = gate_setting is True or (isinstance(gate_setting, dict) and gate_setting.get('enabled') is True)
        current_format = not previous_outline or any(
            SUB1B_OUTLINE_SYSTEM_PROMPT in msg.get('content', '')
            for msg in previous_outline['input']['request']['payload']['messages'] if msg.get('role') == 'system'
        )
        outline_reference = design_reference('sixstep:book_outline') if current_format else None

        def handoff_issues(combined: dict) -> list[str]:
            from nw.book_design import stage_delivery_issues
            issues = check_book_outline_substance(
                combined, require_handoff=True, complete=current_format, reference=outline_reference,
            )
            if current_format and not combined.get('story_segments'):
                issues.extend(stage_delivery_issues(combined))
            return issues

        _sub1_issues = handoff_issues(parsed)
        _upgrade_notes_1: list[str] = list(_sub1_issues)
        if _enable_outline_gate:
            from nw.narrative_paradigms import build_outline_stress_test_prompt
            def validate_review(data: dict) -> None:
                if not isinstance(data, dict) or data.get('verdict') not in ('pass', 'rework_outline'):
                    raise ValueError('大纲复核需要明确给出 pass 或 rework_outline。')
                if data.get('verdict') == 'rework_outline' and not (
                    _nonempty(data.get('weaknesses')) or _nonempty(data.get('surgical_upgrade'))
                ):
                    raise ValueError('退回大纲请指出原稿中需要修订的具体情节。')

            _gate1 = _run_json_step(
                plan_calls,
                'sixstep:book_outline:stress_gate:v1',
                build_outline_stress_test_prompt(job_paradigm),
                {**payload, 'candidate_book_outline': parsed_1b, 'substance_issues': _sub1_issues},
                validate_review, 'sixstep-book-outline-gate-v3', include_stage_handoff=False,
                step_id='book_outline',
                max_kb_lookups=0,
                include_corpus_refs=False,
            )
            if isinstance(_gate1, dict) and str(_gate1.get('verdict') or '').strip() == 'rework_outline':
                weaknesses = _gate1.get('weaknesses') or []
                if not isinstance(weaknesses, list):
                    weaknesses = [weaknesses]
                _upgrade_notes_1.extend(str(x) for x in weaknesses if str(x or '').strip())
                if _su1 := _nonempty(_gate1.get('surgical_upgrade')):
                    _upgrade_notes_1.append(_su1)
        if _upgrade_notes_1:
            def validate_revision(data: dict) -> None:
                validate_story(data)
                remaining = handoff_issues(merge_book_outline_with_contract(sub1a, data))
                if remaining:
                    raise ValueError('修订稿仍无法交给第 2 步。' + ' '.join(remaining))

            _repaired_1b = _run_json_step(
                plan_calls, 'sixstep:book_outline:upgrade1', _prompt_1b,
                {**payload, 'candidate_book_outline': parsed_1b, 'outline_upgrade_issues': _upgrade_notes_1},
                validate_revision, 'sixstep-book-outline-1b-upgrade-v9', step_id='book_outline',
                include_stage_handoff=False, include_corpus_refs=False, max_kb_lookups=0,
            )
            parsed = merge_book_outline_with_contract(sub1a, _repaired_1b)
    else:
        from nw.cast_outline_design import BOOK_CAST_FORMAT
        from nw.substep_pipeline import BOOK_STAGE_FORMAT

        payload = {
            'brief': {'text': brief.text, 'constraints': brief.constraints},
            'approved_direction': approved_direction,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'length_context': length_context} if length_context else {}),
            **({'craft_specs_summary': craft_summary} if craft_summary else {}),
            **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
            **_studio_signals(j, 'book_outline'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats} if mats else {}),
        }
        parsed = _run_json_step(
            plan_calls, 'sixstep:book_outline', prompt + BOOK_STAGE_FORMAT + BOOK_CAST_FORMAT, payload,
            validate_story, 'sixstep-book-outline-v5', step_id='book_outline', include_stage_handoff=False,
        )
        parsed = outline_view(design_values(parsed))
    def _flatten_outline_val(val: Any, limit: int | None = 520) -> str:
        if isinstance(val, str):
            return val.strip()[:limit]
        if isinstance(val, dict):
            parts = []
            for sk, sv in val.items():
                txt = _flatten_outline_val(sv, 180 if limit is not None else None)
                if txt:
                    parts.append(f'{sk}：{txt}')
            return '；'.join(parts)[:limit]
        if isinstance(val, list):
            parts = [_flatten_outline_val(x, 160 if limit is not None else None)
                     for x in (val[:6] if limit is not None else val)]
            return '；'.join(p for p in parts if p)[:limit]
        if type(val) in (int, float, bool):
            return str(val)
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
            parsed.get('golden_finger_core')
            or parsed.get('system_and_cheat_design')
            or parsed.get('cheat_system')
            or parsed.get('power_and_cheat_system')
            or parsed.get('system')
            or parsed.get('cheat')
            or parsed.get('golden_finger_system')
        )
        if gf_txt := _flatten_outline_val(gf_raw, None):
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
        cf_txt = _flatten_outline_val(parsed.get('core_conflict_direction') or parsed.get('core_conflict') or parsed.get('main_conflict'), None)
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
        if wcn_txt := _nonempty(parsed.get('world_and_stages')):
            parsed = {**parsed, 'world_and_cast_needs': wcn_txt}
    if not _nonempty(parsed.get('key_turns')) and isinstance(vs := (parsed.get('volume_roadmap') or parsed.get('volume_structure')), list) and vs:
        kt_parts = []
        for v in vs:
            if isinstance(v, dict):
                vt = _nonempty(v.get('title'), f"第{v.get('volume_index', '')}卷")
                va = _nonempty(v.get('volume_climax') or v.get('protagonist_journey') or v.get('core_arc') or v.get('plot_progression'))
                if va:
                    kt_parts.append(f'{vt}：{va}')
        if kt_parts:
            parsed = {**parsed, 'key_turns': ' → '.join(kt_parts)}

    from nw.outline_handoff import outline_cast_rows, outline_protagonist_name
    body = {'title': _nonempty(parsed.get('title') or nested_title, j.store.project().name),
            'single_volume': parsed.get('single_volume') is True, 'visibility': 'public'}
    if opening_design:
        body['opening_design'] = opening_design
    # Retain the approved original, never a reconstruction by the plot writer.
    if isinstance(proposal, str) and proposal.strip():
        body['project_proposal'] = proposal
    if name := outline_protagonist_name(parsed):
        body['protagonist_name'] = name
    if cast := outline_cast_rows(parsed):
        body['core_cast'] = cast
    for key in ('protagonist_events', 'story_segments'):
        if key in parsed:
            body[key] = parsed[key]
    raw_text = parsed.get('text')
    if isinstance(raw_text, list):
        raw_text = '\n'.join(part for item in raw_text if (part := _nonempty(item)))
    if text := _nonempty(raw_text):
        body['text'] = text
    for field in ('contract_summary', 'reader_promise', 'protagonist_want', 'protagonist_payoff_dna', 'conflict', 'resistance', 'choice', 'key_turns',
                  'cost', 'consequence', 'ending_direction', 'ending_echo', 'core_selling_point',
                  'story_drive_mode', 'ending_tone', 'dual_climax_plan', 'combo_design_blueprint',
                  'no_easy_exit', 'first_30_payoff_ladder',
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
        elif isinstance(raw_val, (dict, list)) and (field in DESIGN_OWNED or field in (
            'golden_finger_tree', 'power_and_world_scale', 'opening_arc_promise', 'macro_events_and_schemes',
            'world_factions_and_stakes',
        )):
            flat_v = _flatten_outline_val(raw_val, None)
            if flat_v:
                body[field] = flat_v
        elif _nonempty(raw_val):
            body[field] = _nonempty(raw_val)
    if isinstance(vr := (parsed.get('volume_roadmap') or parsed.get('volume_structure')), list) and vr:
        clean_vr = [row for row in vr if isinstance(row, dict)]
        if clean_vr:
            body['volume_roadmap'] = clean_vr
    if 'text' not in body and not {'conflict', 'consequence'} <= body.keys():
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
        '六步流程 · 步骤1：大纲定稿', proposal_tag='sixstep-book',
    )
    return saved[0]


# ── Step 2: 人物大纲与世界发展 ───────────────────────────────────────────────

STORY_CARDS_PROMPT = (
    '读完整篇剧情、各阶段故事和各卷分配，设计书中人物生活的世界，补出令全书大事成立的条件。'
    '对照 world_and_cast_needs，写清各方靠什么生活、掌握哪些资源和机会，局面后来怎样变化。把能改变局面的人放回各自的身份和立场中。'
    '沿用大纲已有姓名和编号。待定名的人在 name 给出正式姓名，保留原 id，不另建人物。'
    '人物卡写会影响剧情的动机、处境、说话腔调与处事习惯、底线和变化可能。'
    '把关系和知情范围写在对应人物卡上。写清谁知道、谁不知道、谁误以为知道，以及信息可能怎样传递。'
    '有交集且彼此有往来的核心人物，分别在双方的 asymmetric_relations 写明 target_id、target_name、initial_status、'
    'shared_history 或 connection_event、perceived_tier、surface_attitude、true_attitude、trust、knows_about_target 和 knowledge_source。'
    '日后才相识的写 strangers_at_ch1，分阶段变化可列在 attitude_evolution_stages。各自在场外影响同一件事的，在各自交集写明 knowledge。'
    '需要跟进的独立行动可用 npc_autonomous_events，有对手布局再写 villain_schemes。人物自己的 P 事件可用 thread 关联场外行动的 id。'
    '独立经历可以只改变他们自己的生活。共同办事时写一份经过与结果，双方如何得知、如何理解、以后如何影响各自的选择分开写。\n'
    + card_format(combined=True)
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
    atlas_refs = story_order.cast_atlas(j, prefs, book_outline['body'])
    from nw.cast_outline_design import OUTLINE_FORMAT, OUTLINE_TASK, outline_revisions, validate_cast_outlines
    from nw.outline_handoff import inherit_outline_cast_fields
    from nw.substep_pipeline import (
        SUB2A_WORLD_PROMPT,
        SUB2C_RELATIONS_PROMPT,
        check_story_cards_consistency,
        compile_sub2a_briefing,
        compile_sub2c_briefing,
        merge_story_cards_substeps,
        should_use_substeps,
        validate_sub2a_world,
        validate_sub2c_relations,
    )
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)
    if j.latest('sixstep:story_cards:sub1_world'):
        use_substeps = True
    elif j.latest('sixstep:story_cards'):
        use_substeps = False
    # A pending request keeps the prompt it was issued with. Legacy fixtures and
    # old frozen responses may only have the roster. New-style data is always
    # checked, including during a replay with the offline provider.
    previous_cast = j.latest('sixstep:story_cards:sub2_cast' if use_substeps else 'sixstep:story_cards')
    modern_book = bool(book_outline['body'].get('protagonist_events') and book_outline['body'].get('core_cast'))
    complete_design = (modern_book or use_substeps and plan_calls.provider.name != 'fake') and (
        not previous_cast or any(
            FORMAT_TITLE in msg.get('content', '')
            for msg in previous_cast['input']['request']['payload']['messages'] if msg.get('role') == 'system'
        )
    )
    require_outlines = (use_substeps or bool(book_outline['body'].get('core_cast'))) and plan_calls.provider.name != 'fake' and (
        not previous_cast or any(
            'character_outline' in msg.get('content', '')
            for msg in previous_cast['input']['request']['payload']['messages'] if msg.get('role') == 'system'
        )
    )
    if book_outline['body'].get('opening_design'):
        parsed = story_order.develop_story(plan_calls, book_outline['body'], {
            'brief': {'text': brief.text, 'constraints': brief.constraints},
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'character_atlas_references': atlas_refs} if atlas_refs else {}),
            **({'craft_relations_spec': craft['relationships']} if craft.get('relationships') else {}),
        }, q_terms)
    elif use_substeps:
        from nw.narrative_paradigms import get_explicit_material_specs
        existing_ser = [{'card_id': c['card_id'], 'kind': c['kind'], 'body': c['body']} for c in existing]
        # Sub-step 2A: World map, stage visuals, lore exposition seeds, power ladder, resource circulation & permissions
        mats_2a = _merge_explicit_materials(
            j, 'story_cards', get_explicit_material_specs('2A'),
            _step_materials(
                j, 'story_cards',
                ' '.join(_nonempty(book_outline['body'].get(k)) for k in (
                    'world_and_cast_needs', 'golden_finger', 'world_factions_and_stakes', 'macro_events_and_schemes',
                )) + ' ' + q_terms + ' 世界地图 空间格局 势力阶层 力量体系 资源 权限 代价 世界演变',
                limit=5,
                functional_hint='世界规则与资源权限',
            ),
            limit=7,
        )
        payload_2a = {
            'brief': {'text': brief.text, 'constraints': brief.constraints},
            'book_outline': book_outline['body'],
            'existing_cards': existing_ser,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_world_spec': craft['world']} if 'world' in craft else {}),
            **_studio_signals(j, 'story_cards'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats_2a} if mats_2a else {}),
        }
        previous_world = j.latest('sixstep:story_cards:sub1_world')
        complete_world = not previous_world or any(
            SUB2A_WORLD_PROMPT in msg.get('content', '')
            for msg in previous_world['input']['request']['payload']['messages'] if msg.get('role') == 'system'
        )
        sub2a = _run_json_step(
            plan_calls, 'sixstep:story_cards:sub1_world', SUB2A_WORLD_PROMPT, payload_2a,
            lambda data: validate_sub2a_world(data, complete=complete_world),
            'sixstep-story-cards-2a-v2', step_id='story_cards', include_stage_handoff=False,
            max_kb_lookups=1, briefing_compiler=compile_sub2a_briefing, include_corpus_refs=True,
        )
        worlds_2a = list(sub2a.get('world_cards') or [])

        # Sub-step 2B: Character psyche, motivation, abilities & habits (explicitly pinned 1.1_ + 121.3_ + 121.13_!)
        mats_2b = _merge_explicit_materials(
            j, 'story_cards', get_explicit_material_specs('2B'),
            _step_materials(
                j, 'story_cards', q_terms + ' ' + _nonempty(book_outline['body'].get('world_and_cast_needs'))
                + ' 121.4_配角的登场时机 121.15_配角工具化检查 个人经历 欲望 认知偏差 习惯 成长弧光', limit=4,
                functional_hint='人物动机能力与习惯',
            ),
            limit=11,
        )
        payload_2b = {
            'brief': {'text': brief.text, 'constraints': brief.constraints},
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
        from nw.character_batches import design_characters
        sub2b = design_characters(plan_calls, payload_2b, existing=existing, complete=complete_design,
                                 require_outlines=require_outlines, run=_run_json_step)
        chars_2b = list(sub2b.get('character_cards') or [])

        # Sub-step 2C: Asymmetric relations & faction tensions (explicitly pinned 5.6_ / 5.7_ / 121.11_ / 板块150!)
        mats_2c = _merge_explicit_materials(
            j, 'story_cards', get_explicit_material_specs('2C'),
            _step_materials(
                j, 'story_cards', q_terms + ' ' + _nonempty(book_outline['body'].get('world_factions_and_stakes'))
                + ' 人物关系 权力不对称 信任 情感债务 势力互动 个人事务 场外动向', limit=4,
                functional_hint='人物非对称关系与势力',
            ),
            limit=7,
        )
        payload_2c = {
            'brief': payload_2b['brief'],
            'book_outline': book_outline['body'],
            'world_cards_2a': worlds_2a,
            'character_cards_2b': chars_2b,
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_relations_spec': craft['relationships']} if 'relationships' in craft else {}),
            **({'character_atlas_references': atlas_refs} if atlas_refs else {}),
            **_studio_signals(j, 'story_cards'),
            **({'step_materials': mats_2c} if mats_2c else {}),
        }
        previous_relations = j.latest('sixstep:story_cards')
        check_relations = (
            modern_book or plan_calls.provider.name != 'fake' or any(c.get('character_outline') for c in chars_2b)
        ) and (
            not previous_relations or any(
                'cast-relations-v2' in msg.get('content', '')
                for msg in previous_relations['input']['request']['payload']['messages'] if msg.get('role') == 'system'
            )
        )

        def _validate_2c(data: dict) -> None:
            validate_sub2c_relations(data, chars_2b, strict=check_relations)
            by_id = {_nonempty(c.get('id'), f'char_{i}'): c for i, c in enumerate(chars_2b, 1)}
            outline_revisions(by_id, data, existing=existing, book=book_outline['body'])

        sub2c = _run_json_step(
            plan_calls, 'sixstep:story_cards', SUB2C_RELATIONS_PROMPT, payload_2c,
            _validate_2c, 'sixstep-story-cards-2c-v5', step_id='story_cards', include_stage_handoff=False,
            max_kb_lookups=1,
            briefing_compiler=lambda p, _w=worlds_2a, _c=chars_2b: compile_sub2c_briefing(p, _w, _c),
            include_corpus_refs=True,
        )
        parsed = merge_story_cards_substeps(sub2a, sub2b, sub2c, book_outline=book_outline['body'])
        _validate_story_cards(parsed)
    else:
        payload = {
            'brief': {'text': brief.text, 'constraints': brief.constraints},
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
        payload['character_design_method'] = character_method(payload)

        def _validate_sc_full(data: dict) -> None:
            from nw.substep_pipeline import apply_combined_relations, validate_sub2b_cast
            validate_sub2b_cast(data, complete=complete_design)
            _validate_story_cards(data)
            inherit_outline_cast_fields(book_outline['body'], data['character_cards'])
            if complete_design:
                validate_delivery(data['character_cards'], book_outline['body'], atlas=atlas_refs)
            apply_combined_relations(data, book=book_outline['body'], existing=existing, strict=complete_design)
            validate_cast_outlines(book_outline['body'], data['character_cards'], required=require_outlines, existing=existing)
            errs = check_story_cards_consistency(
                book_outline['body'], data.get('world_cards'), data.get('character_cards')
            )
            if errs:
                raise ValueError('；'.join(errs))

        parsed = _run_json_step(
            plan_calls, 'sixstep:story_cards', OUTLINE_TASK + STORY_CARDS_PROMPT + OUTLINE_FORMAT, payload,
            _validate_sc_full, 'sixstep-story-cards-v5', step_id='story_cards',
        )
    from nw.substep_pipeline import independent_storylines, normalize_character_card, normalize_world_card

    specs: list[tuple[str, str, dict]] = []
    for idx, raw_w in enumerate(parsed.get('world_cards') or [], 1):
        w = normalize_world_card(raw_w) if isinstance(raw_w, dict) else {}
        cid = _nonempty(w.get('id'), f'world_{idx}')
        body = {'title': _nonempty(w.get('title'), f'世界规则 {idx}'), 'visibility': 'public', 'updated_at_chapter': 0}
        for opt in ('text', 'rule', 'limits', 'locations', 'travel_and_connections', 'exploration_hooks',
                    'professions_and_classes', 'physics_and_power_engine', 'advancement_paths',
                    'world_autonomous_events', 'public_crisis', 'world_development', 'opening_and_scene_world_anchors',
                    'lore_exposition_seeds', 'scene_visuals', 'resources', 'permissions', 'factions_and_hierarchy',
                    'time_and_terminology', 'structural_tension', 'cost', 'history', 'current_state', 'lifecycle_status'):
            if _nonempty(w.get(opt)):
                body[opt] = _nonempty(w.get(opt))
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
                    'npc_autonomous_events': raw_subplots,
                    'world_autonomous_events': '；'.join(sp_lines)[:2400],
                    'structural_tension': '；'.join(sp_lines)[:2400],
                    'text': '\n'.join(sp_lines)[:3200],
                    'visibility': 'author_only',
                    'updated_at_chapter': 0,
                },
            ))

    # Persist 2C villain_schemes as a dedicated active tension card so Steps 3 & 4 schedule villain schemes like clockwork!
    from nw.cast_relations import offscreen_rows
    raw_schemes = offscreen_rows(parsed, scheme=True)
    if isinstance(raw_schemes, list) and raw_schemes:
        sch_lines = []
        for sc in raw_schemes:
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
                    'villain_schemes': raw_schemes,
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
        body = _character_card_body(c, 0)
        if rels := c.get('asymmetric_relations'):
            # Already normalised. Preserve each side's evidence and ordered changes as authored.
            body['asymmetric_relations'] = [
                {**rel, 'updated_at_chapter': 0} for rel in rels if isinstance(rel, dict)
            ]
        specs.append((cid, 'character', body))

    saved, _ = _commit_cards_to_branch(
        j, 'story_cards', specs,
        '六步流程 · 步骤2：人物大纲与世界发展定稿', proposal_tag='sixstep-cards',
    )
    return saved


def _register_story_terms(j: Journal, cards: list[dict]) -> None:
    # Only confirmed settings should enter the fact ledger.
    specs = [(c['card_id'], c['kind'], c['body']) for c in cards]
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
                # U4 fix: never hardcode `first_chapter=1` when the golden finger explicitly unlocks later!
                gf_first_ch = 1
                gf_reveal_ch: int | None = None
                _m_gf_ch = re.search(r'第\s*(\d{1,3})\s*(?:[-–—至到]\s*\d{1,3}\s*)?章', gf_txt)
                if _m_gf_ch:
                    _parsed_gf_ch = int(_m_gf_ch.group(1))
                    if _parsed_gf_ch > 1:
                        gf_first_ch = _parsed_gf_ch
                        gf_reveal_ch = _parsed_gf_ch
                elif any(tok in gf_txt for tok in ('中段', '后期', '暂未', '尚未', '未出场', '不出场', '卷一中', '偶得')):
                    gf_first_ch = 5
                    gf_reveal_ch = 5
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


# ── Step 3: 写卷纲 ─────────────────────────────────────────────────────────

VOLUME_OUTLINE_PROMPT = (
    VOLUME_STORY + '按自然阶段写出从卷首到卷末的完整故事。'
    '再从同稿分出近期各章 chapter_splits。' + CHAPTER_ALLOCATION + '\n'
    + CHAPTER_OUTLINE_WRITING
    + '返回 JSON，title 写卷名，text 写整卷故事，分章和章纲分别保存。' + CHAPTER_OUTLINE_FIELDS
)


def _validate_volume_outline(data: dict) -> None:
    if not isinstance(data, dict) or not _model_text(data, 'goal', 'turn', 'opening_situation',
                                                     'chapter_outline_summary', 'chapter_roadmap', 'ending_shift'):
        raise ValueError('请补出卷内各段事件的实际发展与结果，可用 text 交付。')


def _volume_cast_character(row: dict, volume_index: int) -> dict:
    from nw.cast_continuity import volume_character
    return volume_character(row, volume_index)


def _review_chapter_batch(
    calls: JobCalls, key: str, candidate: dict, batch: dict, payload: dict, prompt: str,
    validate: Callable[[dict], None], compile_batch: Callable[[dict], str], *,
    paradigm: dict | None = None, rolling: bool = False,
) -> dict:
    """Check the first and later batches identically, with one bounded repair of this batch."""
    from nw.narrative_paradigms import build_volume_blueprint_stress_test_prompt
    from nw.substep_pipeline import check_volume_chapters_substance

    gov = calls.journal.request.get('governance_inputs') or {}
    gate = gov.get('enable_volume_gate') if isinstance(gov, dict) else None
    enabled = gate is True or isinstance(gate, dict) and gate.get('enabled') is True
    rows = candidate.get('detailed_chapters') or []
    issues = list(check_volume_chapters_substance(rows))
    if enabled:
        report = _run_json_step(
            calls, f'{key}:stress_gate:v1', build_volume_blueprint_stress_test_prompt(paradigm),
            {'candidate_volume_outline': candidate, 'substance_issues': issues,
             'book_outline': payload.get('book_outline') or {},
             'protagonist_events': payload.get('protagonist_events') or []},
            validate_volume_review, 'sixstep-volume-blueprint-gate-v2',
            max_kb_lookups=0, briefing_compiler=volume_review_briefing,
            include_corpus_refs=False, include_stage_handoff=False,
        )
        issues.extend(revision_notes(report))
    if not issues or (calls.journal.store.test_mode and not enabled):
        return batch

    def check_revision(value: dict) -> None:
        validate(value)
        revised = value.get('detailed_chapters') or []
        if rows and not revised:
            raise ValueError('退修时请交回本批完整的逐章详纲。')
        if revised and revised == rows:
            raise ValueError('本批详纲尚未修订，请核对退回意见。')
        if remaining := check_volume_chapters_substance(revised):
            raise ValueError('请补齐本批逐章详纲中的问题。' + '\n'.join(remaining))

    result = _run_json_step(
        calls, f'{key}:upgrade1', prompt,
        {**payload, 'candidate_detailed_chapters': rows, 'volume_upgrade_issues': issues},
        check_revision, 'sixstep-volume-rolling-3c-upgrade-v1' if rolling else 'sixstep-volume-outline-3b-upgrade-v2',
        step_id='volume_outline', max_kb_lookups=0 if rolling else 1,
        briefing_compiler=compile_batch, include_corpus_refs=False,
    )
    return {**batch, **result}


def run_volume_outline(calls: JobCalls, book_outline: dict, *, volume_index: int = 1) -> dict:
    from nw.volume_handoff import chapter_allocations, last_chapter, validate_allocations, volume_passages, allocate_window

    j = calls.journal
    if saved := _saved_design(j, 'volume_outline'):
        return saved[0][0]
    book_body = story_order.current_outline(book_outline['body'])
    vol_id = f'volume_{volume_index}'
    author_revision = (j.request.get('governance_inputs') or {}).get('author_volume_stage_revision')

    # A single volume can still span many chapters. Retain the direct path for legacy short works.
    from nw.substep_pipeline import should_use_substeps
    plan_calls = calls.for_stage('plan')
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)
    assigned = volume_passages(book_body, volume_index)
    needs_staging = bool(
        assigned or book_body.get('opening_design') or (use_substeps and (
            for_volume(book_body.get('sub_arcs'), volume_index)
            or (book_body.get('core_cast') and len(book_body.get('protagonist_events') or []) > 1)
        ))
    )
    if volume_index == 1 and book_body.get('single_volume') is True and not needs_staging:
        if author_revision is not None:
            raise ValueError('短篇直接沿用大纲，没有可供修改后重新分章的卷级阶段')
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
            '六步流程 · 步骤3：单卷直接沿用大纲', proposal_tag='sixstep-vol-reuse',
        )
        return saved[0]

    active = _active_cards(j.store, j.head)
    # Auto-compress previous volume into L2 volume_summaries when advancing to Volume N > 1.
    previous_summary = ''
    if volume_index > 1:
        try:
            from nw.context.memory_orchestrator import list_volume_summaries, save_volume_summary
            existing_vs = {vs['volume_index']: vs for vs in list_volume_summaries(
                j.store, branch_id=j.head.branch_id, limit=volume_index)}
            prev_vol_idx = volume_index - 1
            previous_summary = existing_vs.get(prev_vol_idx, {}).get('summary_text', '')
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
                    previous_summary = '｜'.join(x for x in sum_parts if x)[:500]
                    save_volume_summary(
                        j.store,
                        branch_id=j.head.branch_id,
                        volume_index=prev_vol_idx,
                        title=str(vb.get('title') or f'第{prev_vol_idx}卷'),
                        chapter_start=c_start,
                        chapter_end=max(c_start, c_end),
                        summary_text=previous_summary,
                        open_promises=open_p[:12],
                    )
        except Exception:
            pass
    prefs = _wizard_prefs(j)
    vol_q = ' '.join(str(book_body.get(k) or '') for k in (
        'combo_design_blueprint', 'core_selling_point', 'protagonist_want', 'conflict'))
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
        build_adaptive_craft_toolbox,
        chapter_planning_method,
        compile_sub3a_briefing,
        compile_sub3b_briefing,
        merge_volume_outline_substeps,
        validate_sub3a_volume_story,
        validate_sub3b_volume_pacing,
        volume_stage_display_text,
        volume_story_card_reference,
    )
    from nw.narrative_paradigms import get_explicit_material_specs
    vol_paradigm = _resolve_job_paradigm(j, prefs, book_body)
    from nw.cast_events import validate_stages, validate_chapter_events
    from nw.cast_planning import CHAPTER_GUIDE, batch_contacts, batch_roster, cast_handoff, event_lines
    from nw.cast_profiles import profile_rows
    from nw.materials.cast_appearances import accepted_presence_history

    from nw.volume_handoff import planned_end
    prior_chapters = [planned_end(c['body']) for c in active if c['kind'] == 'volume'
                      and (match := re.fullmatch(r'volume_(\d+)', c['card_id'])) and int(match[1]) < volume_index]
    opening = max(_next_chapter_index(j.store, j.head), max(prior_chapters, default=0) + 1)
    carry = cast_handoff(active, accepted_presence_history(j.store, j.head), before=opening)
    from nw.protagonist_schedule import MainSchedule, scope_profiles, volume_book
    main_schedule = MainSchedule(active)
    volume_events = main_schedule.brief(volume_index)
    author_world = world_handoff.for_volume(book_outline['body'], volume_index, volume_events)
    if author_revision is not None and not use_substeps:
        raise ValueError('作者修改卷级阶段需要启用分章制作流程')
    if use_substeps:
        volume_key = f'sixstep:volume_outline:{volume_index}'
        first_key = volume_key + ':sub1_story'
        # Use the frozen protocol, including a pending call that has not reached the journal yet.
        first_manifest_id = f'sixstep:{call_id(j.id, first_key, 1)}'
        frozen_plan = j.store.connection.execute(
            'SELECT payload_json FROM input_manifests WHERE id=?', (first_manifest_id,)).fetchone()
        protocol = (json.loads(frozen_plan[0])['settings']['prompt_version'] if frozen_plan
                    else 'sixstep-volume-outline-3a-v3')
        expand_arcs = protocol == 'sixstep-volume-outline-3a-v3'
        from nw.volume_composition import compose_volume, continuing_arcs, include_continuations
        open_arcs = continuing_arcs(active, volume_index, opening) if volume_index > 1 and expand_arcs else []
        arc_book = include_continuations(book_body, open_arcs)
        mats_3a = _merge_explicit_materials(
            j, 'volume_outline', get_explicit_material_specs('3A'),
            _step_materials(
                j, 'volume_outline',
                vol_q + ' 人物选择 情节详略 转折与收束',
                limit=4,
                exclude_opening_only=(volume_index > 1),
            ),
            limit=14,
        )
        from nw.momentum_ledger import build_momentum_advisory_packet
        vol_momentum = build_momentum_advisory_packet(
            j.store,
            branch_id=j.head.branch_id,
            current_chapter=_next_chapter_index(j.store, j.head),
            book_outline=book_body,
            active_cards=active,
            pacing_speed=str(vol_paradigm.get('pacing_speed') or 'standard'),
            paradigm_id=str(vol_paradigm.get('id') or ''),
            stage_engine_id=str(vol_paradigm.get('default_stage_engine_ch1') or ''),
        )
        def check_story(data: dict) -> None:
            validate_sub3a_volume_story(data, start_chapter=opening, require_allocations=bool(assigned))
            validate_stages(data, active, volume_index=volume_index)
            world_handoff.validate_splits(data, author_world, active)
            if assigned or any(s.get('cast_events') for s in data.get('volume_stages', []) if isinstance(s, dict)):
                bounds = [_parse_chapter_bounds(s, 0)[0] for s in data['volume_stages'] if isinstance(s, dict)]
                if bounds and all(bounds) and min(bounds) != opening:
                    raise ValueError(f'本卷应从全书第{opening}章开始，核对 chapter_range')

        def check_overview(data: dict) -> None:
            if not expand_arcs or not isinstance(data, dict):
                check_story(data)
                return
            if data.get('sub_arcs') and not isinstance(data['sub_arcs'], list):
                raise ValueError('请把本卷各条支线放在 sub_arcs 数组中。')
            for arc in data.get('sub_arcs') or ():
                if not (isinstance(arc, str) and arc.strip() or isinstance(arc, dict)
                        and (_nonempty(arc.get('title')) or _nonempty(arc.get('id')))):
                    raise ValueError('每条支线请给出标题或大纲里已有的编号。')
            chosen = inherit_arcs(arc_book, data, volume_index).get('sub_arcs') or []
            if len({a['id'] for a in chosen}) != len(chosen):
                raise ValueError('本卷目录里同一支线编号只需交一条，全文可分成多段。')
            if not chosen:
                check_story(data)
                return
            validate_sub3a_volume_story(data, start_chapter=opening)
            if not data.get('volume_stages') or not _nonempty(data.get('ending_shift')):
                raise ValueError('逐条制作支线前请先交本卷的 volume_stages 与 ending_shift。')

        payload_3a = {
            'prior_transients': recall_transients(active, [assigned, volume_events], before=opening),
            'author_world': author_world,
            'volume_index': volume_index,
            'start_chapter': opening,
            'cast_handoff': carry,
            'protagonist_events': volume_events,
            'book_outline': volume_book(book_body, volume_events),
            **({'previous_volume_summary': previous_volume_basis(active, volume_index - 1, previous_summary, before=opening)}
               if volume_index > 1 else {}),
            'world_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'world'],
            'character_cards': profile_rows(scope_profiles([
                volume_story_card_reference({'id': c['card_id'], **c['body']}, character=True)
                for c in active if c['kind'] == 'character'], volume_events, volume=volume_index), 'volume', []),
            'chapter_planning_method': chapter_planning_method(craft_specs.get('plot_pacing')),
            **({'momentum_advisory': {'recent_history': vol_momentum['recent_history']}}
               if vol_momentum.get('recent_history') else {}),
            **{k: v for k, v in _studio_signals(j, 'volume_outline').items()
               if k in ('foreshadowing_opportunities', 'signal_vs_spoiler_guard')},
            **({'step_materials': mats_3a} if mats_3a else {}),
        }
        if open_arcs:
            payload_3a['previous_arc_notes'] = open_arcs
        if book_body.get('sub_arcs'):
            payload_3a['book_outline'] = {**payload_3a['book_outline'],
                                          'sub_arcs': for_volume(book_body['sub_arcs'], volume_index)}
        source = author_revision.get('source') if author_revision is not None else None
        if source is not None:
            from nw.volume_editing import read_volume_revision_source

            sub3a = read_volume_revision_source(j, volume_index, source)
        else:
            sub3a = _run_json_step(
                plan_calls, first_key, SUB3A_VOLUME_STORY_PROMPT
                + (world_handoff.REVEAL_TASK if author_world.get('world_secrets') else ''), payload_3a,
                check_overview, protocol, step_id='volume_outline',
                max_kb_lookups=1, briefing_compiler=compile_sub3a_briefing,
            )
        edit_key = volume_key + ':stage_edit'
        stages = sub3a.get('volume_stages') or []
        stage_rows = [
            {'stage': n, 'journey': stage['protagonist_journey'],
             **{key: stage[key] for key in ('title', 'chapter_range', 'key_encounters_and_turns', 'caused_by_prev',
                                            'cost_and_shift', 'consequence_ripples', 'cast_events') if stage.get(key)}}
            for n, stage in enumerate(stages, 1)
            if isinstance(stage, dict) and isinstance(stage.get('protagonist_journey'), str) and stage['protagonist_journey'].strip()
        ]
        # Resuming a volume with a previously frozen chapter plan keeps its original handoff.
        if source is None and stage_rows and plan_calls.provider.name != 'fake' and (j.latest(edit_key) or not j.latest(volume_key)):
            from nw.context.stage_briefings import format_project_card_prose
            from nw.volume_editing import VOLUME_EDITOR_PROMPT, apply_volume_edits

            def _compile_stage_edit_briefing(p: dict[str, Any]) -> str:
                lines = [f"## 本卷标题：{p.get('volume_title') or f'第{volume_index}卷'}"]
                bs = p.get('book_story') if isinstance(p.get('book_story'), dict) else {}
                if volume_index == 1 and bs.get('opening_arc_promise'):
                    lines.append(f"- 开篇承诺：{bs['opening_arc_promise']}")
                if source_lines := volume_passages(bs, volume_index):
                    lines.extend(source_lines)
                elif bs.get('text'):
                    lines.append(f"- 全书大纲：{bs['text']}")
                if previous := p.get('previous_volume_summary'):
                    lines.append('上卷交接（以定稿为准）\n' + previous)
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
                    if st.get('caused_by_prev'):
                        lines.append(f"- 承接：{st['caused_by_prev']}")
                    lines.append(f"- 经过：{st.get('journey', '')}")
                    lines.extend(event_lines(st))
                    if st.get('key_encounters_and_turns'):
                        lines.append(f"- 关键转折：{st['key_encounters_and_turns']}")
                    if cost := st.get('cost_and_shift') or st.get('consequence_ripples'):
                        lines.append(f"- 结果与变化：{cost}")
                    if st.get('consequence_ripples') and st['consequence_ripples'] != cost:
                        lines.append(f"- 余波：{st['consequence_ripples']}")
                if p.get('ending'):
                    lines.append(f"\n## 本卷卷末抵达变化\n{p['ending']}")
                if proj := format_project_card_prose(p.get('project_card_reference'), compact_concept_guide=True):
                    lines.append('\n' + proj)
                return '\n'.join(lines)

            edit_result = _run_json_step(
                calls.for_stage('review'), edit_key, VOLUME_EDITOR_PROMPT,
                {'book_story': {key: book_body[key] for key in ('text', 'opening_arc_promise', 'volume_roadmap', 'story_segments')
                                if book_body.get(key)},
                 'previous_volume_summary': payload_3a.get('previous_volume_summary'),
                 'volume_title': sub3a.get('title'),
                 'stages': stage_rows, 'ending': sub3a.get('ending_shift')},
                lambda result: apply_volume_edits(sub3a, result), 'sixstep-volume-stage-edit-v2',
                max_kb_lookups=0, briefing_compiler=_compile_stage_edit_briefing,
                include_corpus_refs=False, include_stage_handoff=False,
            )
            sub3a = apply_volume_edits(sub3a, edit_result)
        if author_revision is not None:
            from nw.volume_editing import apply_author_volume_revision

            sub3a = apply_author_volume_revision(sub3a, author_revision, volume_index)
        sub3a = inherit_arcs(arc_book, sub3a, volume_index)
        if expand_arcs and sub3a.get('sub_arcs'):
            sub3a = compose_volume(plan_calls, payload_3a, sub3a, check_story)
        validate_stages(sub3a, active, volume_index=volume_index)
        world_handoff.validate_splits(sub3a, author_world, active)
        world_handoff.carry_refs(sub3a, volume_events)
        batch_end = min(opening + 7, last_chapter(sub3a.get('volume_stages')) or opening + 7)
        # A shorter contiguous delivery already defines the intended end of this first batch.
        allocated = {row['chapter_index'] for row in chapter_allocations(sub3a, opening, batch_end)}
        if opening in allocated:
            batch_end = min(set(range(opening, batch_end + 1)) - allocated, default=batch_end + 1) - 1
        sub3a = allocate_window(plan_calls, sub3a, volume_index, opening, batch_end, downstream=volume_key, cards=active)
        world_handoff.inherit_conditions(sub3a, sub3a.get('chapter_splits') or [])
        batch_events = main_schedule.brief(volume_index, sub3a.get('volume_stages'), start=opening,
                                           end=batch_end, background=sub3a.get('background_event_ids'))
        char_arc_roster = batch_roster(active, batch_events, sub3a.get('volume_stages'), opening, batch_end,
                                       volume=volume_index)

        def check_pacing(data: dict) -> None:
            validate_sub3b_volume_pacing(data)
            validate_chapter_events(data, sub3a, active)
            world_handoff.check_chapter_refs(data.get('detailed_chapters') or [], book_outline['body'], active)
            chapters = data.get('detailed_chapters') or []
            if chapters and any(row.get('chapter_index') != opening + i for i, row in enumerate(chapters)):
                raise ValueError(f'首批逐章详纲应从全书第{opening}章开始连续安排')
            expected = chapter_allocations(sub3a, opening, batch_end)
            delivered = {row['chapter_index'] for row in chapters}
            if any(row['chapter_index'] not in delivered for row in expected) or any(n > batch_end for n in delivered):
                raise ValueError(f'首批请在第{opening}至{batch_end}章内逐章展开已分配的故事。')

        mats_3b = _merge_explicit_materials(
            j,
            'volume_outline',
            get_explicit_material_specs('3B'),
            _step_materials(
                j,
                'volume_outline',
                f"{sub3a.get('goal', '')} {sub3a.get('key_choices', '')} {vol_q} 详略 章节切分",
                limit=4,
                exclude_opening_only=(volume_index > 1),
            ),
            limit=12,
        )
        batch_story = dict(sub3a)
        if 'chapter_splits' in batch_story:
            batch_story['chapter_splits'] = chapter_allocations(sub3a, opening, batch_end)
            batch_story.pop('text', None)
            batch_story.pop('volume_arcs', None)
        if sub3a.get('sub_arcs'):
            batch_story['sub_arcs'] = for_window(sub3a['sub_arcs'], volume=volume_index, start=opening, end=batch_end)
        payload_3b = {
            'volume_length_hint': volume_length_hint(book_body, volume_index),
            'prior_transients': batch_contacts(
                active, batch_story, batch_story.get('chapter_splits') or [], opening, batch_end),
            'world_knowledge': world_handoff.knowledge_window(
                book_outline['body'], active, sub3a, batch_story.get('chapter_splits') or []),
            'volume_index': volume_index,
            'volume_story_3a': batch_story,
            **({'previous_volume_summary': payload_3a['previous_volume_summary']}
               if payload_3a.get('previous_volume_summary') else {}),
            'book_outline': select_book_basis(book_body),
            'protagonist_events': batch_events,
            'start_chapter': opening, 'end_chapter': batch_end,
            'cast_handoff': carry,
            **({'author_volume_stage_receipt': {
                'base_sha256': author_revision['base_sha256'], 'adopted_sha256': content_sha256(sub3a),
                'reason': author_revision['reason'], 'source': source,
            }} if author_revision is not None else {}),
            'world_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'world'],
            **({'character_arcs': char_arc_roster} if char_arc_roster else {}),
            **({'wizard_preferences': prefs} if prefs else {}),
            'chapter_planning_method': chapter_planning_method(craft_specs.get('plot_pacing')),
            **({'step_materials': mats_3b} if mats_3b else {}),
        }
        sub3b = _run_json_step(
            plan_calls, f'sixstep:volume_outline:{volume_index}', SUB3B_VOLUME_PACING_PROMPT, payload_3b,
            check_pacing, 'sixstep-volume-outline-3b-v2', step_id='volume_outline',
            max_kb_lookups=1,
            briefing_compiler=lambda p: compile_sub3b_briefing(p, p['volume_story_3a']),
            include_corpus_refs=False,
        )
        parsed = merge_volume_outline_substeps(sub3a, sub3b)
        _validate_volume_outline(parsed)
        reviewed = _review_chapter_batch(
            plan_calls, volume_key, parsed, sub3b, payload_3b, SUB3B_VOLUME_PACING_PROMPT,
            check_pacing, lambda p: compile_sub3b_briefing(p, p['volume_story_3a']), paradigm=vol_paradigm,
        )
        if reviewed is not sub3b:
            parsed = merge_volume_outline_substeps(sub3a, reviewed)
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
            'book_outline': volume_book(book_body, volume_events),
            'start_chapter': opening, 'cast_handoff': carry, 'protagonist_events': volume_events,
            'prior_transients': recall_transients(active, [assigned, volume_events], before=opening),
            **({'previous_volume_summary': previous_volume_basis(active, volume_index - 1, previous_summary, before=opening)}
               if volume_index > 1 else {}),
            'world_cards': [c['body'] for c in active if c['kind'] == 'world'],
            'character_cards': profile_rows(scope_profiles([{'id': c['card_id'], **c['body']} for c in active
                                               if c['kind'] == 'character'], volume_events, volume=volume_index), 'volume', []),
            **({'wizard_preferences': prefs} if prefs else {}),
            **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
            **({'adaptive_craft_toolbox': adaptive_toolbox} if adaptive_toolbox else {}),
            **_studio_signals(j, 'volume_outline'),
            **({'step_usage_rules': usage_rules} if usage_rules else {}),
            **({'step_materials': mats} if mats else {}),
        }
        def check_combined_volume(data: dict) -> None:
            _validate_volume_outline(data)
            if 'chapter_splits' in data:
                validate_allocations(data['chapter_splits'], start=opening, end=last_chapter(data.get('volume_stages')))
            if data.get('volume_stages'):
                validate_stages(data, active, volume_index=volume_index)
            validate_chapter_events(data, data, active)

        combined_prompt = VOLUME_OUTLINE_PROMPT
        if any(c.get('character_outline') for c in payload['character_cards']):
            combined_prompt += '\n' + CHAPTER_GUIDE
        parsed = _run_json_step(
            plan_calls, f'sixstep:volume_outline:{volume_index}', combined_prompt, payload,
            check_combined_volume, 'sixstep-volume-outline-v2', step_id='volume_outline',
        )
    from nw.substep_pipeline import normalize_volume_outline
    parsed = normalize_volume_outline(parsed)
    if not any(isinstance(a, dict) and a.get('passages') for a in parsed.get('sub_arcs') or ()):
        parsed = inherit_arcs(book_body, parsed, volume_index)
    if parsed.get('new_l2_cast') and not use_substeps:
        parsed['volume_l2_cast'] = [*(parsed.get('volume_l2_cast') or []), *parsed['new_l2_cast']]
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
            if ('text' not in body or 'chapter_splits' in parsed) and (display := volume_stage_display_text(clean_vs)):
                body['text'] = display
    if parsed.get('chapter_splits'):
        body['chapter_splits'] = parsed['chapter_splits']
    if parsed.get('background_event_ids'):
        body['background_event_ids'] = parsed['background_event_ids']
    if isinstance(l2_cast := parsed.get('volume_l2_cast'), list) and l2_cast:
        clean_l2 = [row for row in l2_cast if isinstance(row, dict) and _nonempty(row.get('name'))]
        if clean_l2:
            body['volume_l2_cast'] = clean_l2
    if isinstance(det_chs := parsed.get('detailed_chapters'), list) and det_chs:
        clean_dc = [row for row in det_chs if isinstance(row, dict) and row.get('chapter_index') is not None]
        if clean_dc:
            world_handoff.inherit_conditions(body, clean_dc)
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

    from nw.cast_events import volume_card_specs
    vol_specs = volume_card_specs(active, vol_id, body, volume_index)
    saved, _ = _commit_cards_to_branch(
        j, 'volume_outline', vol_specs,
        f'六步流程 · 步骤3：第{volume_index}卷卷纲定稿', proposal_tag='sixstep-vol',
    )
    return saved[0]


# ── Step 4: 写章节卡（通过后直进写正文） ──────────────────────────────────

CHAPTER_CARD_PROMPT = (
    '依据已确认的本章详纲和前文，按既定视角安排事件经过与信息披露。'
    '保留促成转折的行动和条件，交代前一件的结果如何影响下一件。'
    '输出 JSON，title 为章名，pov 为已有的视角人物，chapter_synopsis 为本章分场设计。'
)


SUB4B_BASE_PROMPT = (
    '接过已确认的章纲和上章定稿，按 4A 的视角、人称和知情时机写分场细纲。pov 沿用已有的视角人物。'
)


def _validate_chapter_card(data: dict) -> None:
    if isinstance(data, dict) and 'chapter_script' in data:
        from nw.substep_pipeline import validate_chapter_script_valve
        if errors := validate_chapter_script_valve(data):
            raise ValueError('；'.join(errors))
        return
    if not isinstance(data, dict) or not _model_text(data, 'chapter_synopsis', 'core_event', 'goal', 'plot_beats'):
        raise ValueError('请补齐本章实际的事件经过与前后关联，可用 chapter_synopsis 交付。')


def _validate_chapter_card_4b(data: dict) -> None:
    """Validate the actual 4B delivery before merging in the director's metadata."""
    if isinstance(data, dict):
        for key in ('chapter_script', 'scenes', 'scene_script'):
            if key in data:
                # Validate the author's original list before normalizing it can discard an empty scene.
                _validate_chapter_card({'chapter_script': data[key]})
                return
    # Older responses can express the chapter through a synopsis or beats alone.
    from nw.substep_pipeline import normalize_chapter_card
    legacy = normalize_chapter_card(data)
    if legacy.get('chapter_script'):
        _validate_chapter_card(legacy)
    elif not any(_nonempty(legacy.get(key)) for key in ('text', 'chapter_synopsis', 'core_event', 'plot_beats', 'goal')):
        raise ValueError('4B 需要交付本章发生的事件')


def _chapter_cast(data: dict, cards: list[dict], chapter_index: int, *,
                  plan: dict | None = None) -> tuple[str, list[str], list[tuple[str, dict]]]:
    from nw.cast_events import chapter_cast_ids, event_rows
    events = event_rows(plan or {}) or event_rows(data)
    expected = chapter_cast_ids({'cast_events': events}) if events else []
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

    proposed_cast = data.get('characters') or expected
    resolved = [resolve(item) for item in proposed_cast] if isinstance(proposed_cast, list) else []
    if events and (not expected or not all(resolved)):
        raise ValueError('请逐项核对实际在场的人物编号，场外人物和提及对象不可代替在场者。')
    cast = list(dict.fromkeys(filter(None, resolved)))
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
    if events and set(cast) != set(expected):
        raise ValueError('本章在场名单须与各事件中在场的人一致，请核对视角和名单　' + '、'.join(expected))
    for card in cards:
        if card['card_id'] not in cast:
            continue
        body = card['body']
        status = str(body.get('lifecycle_status') or '').strip().lower()
        if status in ('dead', 'retired'):
            raise ValueError(f"{card['card_id']} 已故或永久退场，只能被提及。")
        first = str(body.get('first_appear_chapter') or '')
        if status == 'unintroduced' and first.isdecimal() and int(first) > chapter_index:
            raise ValueError(f"{card['card_id']} 约定第{first}章才登场，请先核对章纲。")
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


def _previous_accepted_prose_tail(store: Store, snap: dict[str, Any], *, max_chars: int = 800,
                                  before_chapter: int | None = None) -> str:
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
            if before_chapter is not None and ch.index >= before_chapter:
                continue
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
    from nw.director_lens import normalize_narrative_person
    return normalize_narrative_person(raw)


def _resolve_narrative_person(
    parsed: dict[str, Any],
    prefs: dict[str, Any],
    store: Store | None = None,
) -> str:
    from nw.director_lens import project_narrative_person
    ref = {}
    if store is not None:
        from nw.project_card import project_card_reference
        ref = project_card_reference(store) or {}
    return project_narrative_person(ref, prefs) or _normalize_narrative_person(parsed.get('narrative_person'))


def _scale_words_hint_for_scene(hint: str, total_scenes: int) -> str:
    """Scale a chapter-level word-count hint proportionally when materialized into >1 scenes."""
    text = str(hint or '').strip()
    if not text or total_scenes <= 1:
        return text
    nums = [int(n) for n in re.findall(r'\d{3,5}', text)]
    if len(nums) >= 2:
        lo = max(500, round(nums[0] / total_scenes / 100) * 100)
        hi = max(lo + 200, round(nums[1] / total_scenes / 100) * 100)
        return f'约 {lo}–{hi} 字（本章共 {total_scenes} 场）'
    if len(nums) == 1:
        est = max(600, round(nums[0] / total_scenes / 100) * 100)
        return f'约 {est} 字（本章共 {total_scenes} 场）'
    return text


def _target_words_hint(prefs: dict[str, Any], *, parsed_hint: str = '') -> str:
    tw = prefs.get('target_words')
    tc = prefs.get('chapter_count') or prefs.get('target_chapters')
    lm = prefs.get('length_mode')
    chapter_words = prefs.get('chapter_target_words')
    if (lm == 'tiered' or (type(chapter_words) is int and chapter_words > 0)
            or (isinstance(tw, int) and isinstance(tc, int) and tw > 0 and tc > 0)):
        from nw.length_settings import resolve_chapter_word_budget
        return resolve_chapter_word_budget(prefs)['label']
    if parsed_hint and parsed_hint.strip():
        return parsed_hint.strip()[:120]
    if (isinstance(tw, int) and tw > 0) or (isinstance(tc, int) and tc > 0):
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
    from nw.story_threads import chapter_number
    prev_chapters = sorted((c for c in active if c['kind'] == 'chapter' and 0 < (chapter_number(c) or 0) < ch_idx),
                           key=chapter_number)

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
        from nw.context.world_visibility import writer_ledger
        fact_ledger_pkt = writer_ledger(build_writer_fact_ledger_packet(
            j.store, branch_id=j.head.branch_id, chapter_index=ch_idx, max_chars=900) or {})
    except Exception:
        fact_ledger_pkt = None
    world_cursor_in = None
    world_cursor_prose = ''
    try:
        from nw.fact_ledger import format_world_cursor_prose, load_latest_world_cursor
        world_cursor_in = load_latest_world_cursor(j.store, branch_id=j.head.branch_id, before_chapter=ch_idx)
        # A planned chapter exit is not evidence of the state reached in accepted prose.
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
    prev_tail = _previous_accepted_prose_tail(j.store, snap, before_chapter=ch_idx)
    prefs = _wizard_prefs(j)
    outline_length = (book_outline or {}).get('body', {}).get('length_plan', {})
    if prefs.get('length_mode') == 'tiered' and not prefs.get('target_words') and outline_length.get('target_words'):
        prefs = {**prefs, 'target_words': outline_length['target_words']}
    words_hint = _target_words_hint(prefs)
    vol_body = dict(volume_outline['body']) if volume_outline else {}

    from nw.substep_pipeline import (
        SUB3C_ROLLING_CHAPTERS_PROMPT,
        SUB4A_DIRECTOR_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
        compile_sub3c_rolling_briefing,
        compile_sub4a_briefing,
        compile_sub4b_briefing,
        format_director_for_sub4b,
        merge_chapter_card_substeps,
        select_relevant_cards_for_chapter,
        should_use_substeps,
        validate_sub3c_rolling_chapters,
        validate_sub4a_director,
    )
    use_substeps = should_use_substeps(plan_calls.provider.name, plan_calls.config, store=j.store, request=j.request)

    # ── Step 3C Rolling Batch Expansion (Loophole L3): auto-expand next 6 detailed chapters when lookahead runs dry ──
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
        from nw.volume_handoff import add_allocations, allocate_window, chapter_allocations, last_chapter

        last_ch = last_chapter(vol_body.get('volume_stages'))
        if window := chapter_window(raw_det_chapters, ch_idx, last_ch):
            batch_start, batch_end = window
            from nw.chapter_planning import recent_chapter_history
            from nw.story_threads import actual_arc_history
            recent_summs = recent_chapter_history(prev_chapters, before=ch_idx)
            from nw.narrative_paradigms import get_explicit_material_specs
            from nw.plot_pacing_specs import load_plot_pacing_spec
            from nw.substep_pipeline import apply_chapter_rhythm, chapter_planning_method
            mats_3c = _merge_explicit_materials(
                j,
                'volume_outline',
                get_explicit_material_specs('3B'),
                _step_materials(
                    j,
                    'volume_outline',
                    f"{vol_body.get('goal', '')} {vol_body.get('key_choices', '')} 详略 章节切分",
                    limit=3,
                    exclude_opening_only=True,
                ),
                limit=11,
            )
            from nw.cast_events import validate_chapter_events, volume_card_specs
            from nw.cast_planning import batch_contacts, batch_roster, cast_handoff
            from nw.materials.cast_appearances import accepted_presence_history

            opening_book = book_outline['body'] if book_outline else {}

            def check_rolling(data: dict) -> None:
                validate_sub3c_rolling_chapters(data, start_chapter=batch_start, end_chapter=batch_end)
                world_handoff.check_chapter_refs(data['detailed_chapters'], opening_book, active)
                apply_chapter_rhythm(data['detailed_chapters'], roll_payload['pacing_table'])
                earlier = [r for r in raw_det_chapters if r['chapter_index'] < batch_start]
                validate_chapter_events(data, {**vol_body, 'detailed_chapters': earlier}, active, rolling=True)
                # When repairing a gap, recheck the existing successor against the new exits.
                later = sorted((r for r in raw_det_chapters if r['chapter_index'] > batch_end),
                               key=lambda r: r['chapter_index'])
                if later:
                    from copy import deepcopy
                    joined = {**vol_body, 'detailed_chapters': [*earlier, *data['detailed_chapters']]}
                    validate_chapter_events({'detailed_chapters': [deepcopy(later[0])]}, joined, active, rolling=True)

            from nw.protagonist_schedule import MainSchedule
            rolling_key = f"sixstep:volume_rolling:{volume_outline['card_id']}:{batch_start}_{batch_end}:v2"
            volume_id = volume_outline['card_id']
            vol_number = re.search(r'(\d+)$', volume_id)
            current_volume = int(vol_number[1]) if vol_number else vol_body.get('volume_index') or 1
            vol_body = allocate_window(plan_calls, vol_body, current_volume, batch_start, batch_end,
                                       downstream=rolling_key, cards=active, recent=recent_summs)
            roll_stages = vol_body.get('volume_stages') or vol_body.get('volume_arcs') or []
            roll_events = MainSchedule(active).brief(current_volume, roll_stages, start=batch_start,
                                                      end=batch_end, background=vol_body.get('background_event_ids'))
            allocations = chapter_allocations(vol_body, batch_start, batch_end)
            world_handoff.inherit_conditions(vol_body, allocations)
            roll_payload = {
                'volume_length_hint': volume_length_hint(book_outline['body'] if book_outline else {}, current_volume),
                'prior_transients': batch_contacts(active, vol_body, allocations, batch_start, batch_end),
                'world_knowledge': world_handoff.knowledge_window(opening_book, active, vol_body, allocations),
                'protagonist_events': roll_events,
                'book_outline': select_book_basis(book_outline['body'] if book_outline else {}),
                'world_cards': [{'id': c['card_id'], **c['body']} for c in worlds],
                'volume_index': current_volume,
                'volume_l2_cast': vol_body.get('volume_l2_cast') or [],
                'character_arcs': batch_roster(active, roll_events, roll_stages, batch_start, batch_end, volume=current_volume),
                'cast_handoff': cast_handoff(active, accepted_presence_history(j.store, j.head), before=batch_start),
                'start_chapter': batch_start,
                'end_chapter': batch_end,
                'chapter_planning_method': chapter_planning_method(load_plot_pacing_spec(j.store)),
                'chosen_craft': _nonempty(vol_body.get('chosen_craft')),
                'volume_title': _nonempty(vol_body.get('title')),
                'volume_goal': _nonempty(vol_body.get('goal')),
                'pacing_table': [row for row in vol_body.get('pacing_table') or ()
                                 if isinstance(row, dict) and (bounds := _parse_chapter_bounds(row, 0))[0] <= batch_end
                                 and bounds[1] >= batch_start],
                'sub_arcs': for_window(vol_body.get('sub_arcs'), volume=current_volume, start=batch_start, end=batch_end),
                'volume_stages': roll_stages,
                'chapter_splits': allocations,
                'world_cursor_prose': world_cursor_prose,
                'recent_chapter_summaries': recent_summs,
                'sub_arc_history': actual_arc_history(active, vol_body.get('sub_arcs'), before=ch_idx,
                                                      start=batch_start, end=batch_end, shown=recent_summs),
                'active_promises': [{'id': c['card_id'], **c['body']} for c in promises],
                'active_npc_plans': [
                    f"{f.get('holder', '')}·{f.get('entity_id', '')}·{f.get('predicate', '')} = {str(f.get('value') or '')[:120]}"
                    for f in raw_facts if isinstance(f, dict) and str(f.get('claim') or '') == 'plan'
                ][-10:],
                'remaining_planned_chapters': [
                    row for row in raw_det_chapters if ch_idx <= row['chapter_index'] < batch_start
                ],
                'next_planned_chapter': next((row for row in raw_det_chapters
                                              if row['chapter_index'] == batch_end + 1), None),
                **({'step_materials': mats_3c} if mats_3c else {}),
            }
            roll_out = _run_json_step(
                plan_calls,
                rolling_key,
                SUB3C_ROLLING_CHAPTERS_PROMPT,
                roll_payload,
                check_rolling,
                'sixstep-volume-rolling-3c-v3',
                step_id='volume_outline',
                max_kb_lookups=0,
                briefing_compiler=compile_sub3c_rolling_briefing,
                include_corpus_refs=False,
            )
            review_source = {k: roll_payload[k] for k in ('volume_title', 'volume_goal', 'volume_stages',
                                                          'remaining_planned_chapters', 'next_planned_chapter',
                                                          'recent_chapter_summaries')}
            review_source['chapter_splits'] = add_allocations(roll_payload, roll_out)
            roll_out = _review_chapter_batch(
                plan_calls, rolling_key, {**roll_out, **review_source},
                roll_out, roll_payload, SUB3C_ROLLING_CHAPTERS_PROMPT, check_rolling,
                compile_sub3c_rolling_briefing, rolling=True,
            )
            world_handoff.inherit_conditions(vol_body, roll_out.get('detailed_chapters') or [])
            by_idx = {int(r['chapter_index']): r for r in raw_det_chapters}
            for item in (roll_out.get('detailed_chapters') or ()):
                if isinstance(item, dict) and isinstance(item.get('chapter_index'), int):
                    by_idx[int(item['chapter_index'])] = item
            vol_body['detailed_chapters'] = [by_idx[k] for k in sorted(by_idx)]
            if splits := add_allocations(vol_body, roll_out):
                vol_body['chapter_splits'] = splits
            if isinstance(roll_out.get('new_secret_locks'), list) and roll_out['new_secret_locks']:
                vol_body['secret_unlock_ledger'] = list(vol_body.get('secret_unlock_ledger') or ()) + [
                    x for x in roll_out['new_secret_locks'] if isinstance(x, dict) and _nonempty(x.get('secret'))
                ]
            if isinstance(roll_out.get('new_l2_cast'), list) and roll_out['new_l2_cast']:
                vol_body['volume_l2_cast'] = list(vol_body.get('volume_l2_cast') or ()) + [
                    x for x in roll_out['new_l2_cast'] if isinstance(x, dict) and _nonempty(x.get('name'))
                ]
            if isinstance(roll_out.get('pacing_table_additions'), list) and roll_out['pacing_table_additions']:
                vol_body['pacing_table'] = list(vol_body.get('pacing_table') or ()) + _normalize_pacing_table(
                    roll_out['pacing_table_additions']
                )
            specs = volume_card_specs(active, volume_id, vol_body, current_volume)
            _commit_cards_to_branch(
                j, f'volume_rolling_{batch_start}_{batch_end}',
                specs,
                f'六步流程 · 步骤3C滚动续批：补齐第{batch_start}-{batch_end}章逐章详纲',
                proposal_tag=f'sixstep-roll-{batch_start}',
            )
            active = _active_cards(j.store, j.head)
            chars = [c for c in active if c['kind'] == 'character']
            volume_outline = next(c for c in active if c['card_id'] == volume_id)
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
    from nw.cast_events import chapter_cast_ids, event_rows, validate_chapter_events
    from nw.cast_scene import bind_scene_events, chapter_actor, materialize_cast, scope_mainline
    from nw.context.transient_cast import assign_scene_cast
    from nw.protagonist_schedule import MainSchedule
    main_schedule = MainSchedule(active)
    if current_detailed_chapter and current_detailed_chapter.get('transient_l3_cast'):
        current_detailed_chapter = {**current_detailed_chapter, 'transient_l3_cast': normalize_transients(
            current_detailed_chapter['transient_l3_cast'], ch_idx, active)}
    dc_cast_ids = chapter_cast_ids(current_detailed_chapter or {})
    if dc_cast_ids:
        # Private beliefs held by absent people cannot support this chapter's point of view.
        holders = {'WORLD', 'READER', *dc_cast_ids}
        holders.update(c['body'].get('name') for c in chars if c['card_id'] in dc_cast_ids)
        ranked_facts = [f for f in ranked_facts if not f.get('holder') or f['holder'] in holders]
    cast_events = event_rows(current_detailed_chapter or {})
    if cast_events:
        current_detailed_chapter = {**current_detailed_chapter, 'present_cast_ids': dc_cast_ids, 'cast_events': cast_events}
    _raw_dc_locs = current_detailed_chapter.get('locations') if isinstance(current_detailed_chapter, dict) else ()
    dc_locs = (
        [s.strip() for s in re.split(r'[、,，；;|｜/]+', _raw_dc_locs) if s.strip()]
        if isinstance(_raw_dc_locs, str)
        else [str(x).strip() for x in (_raw_dc_locs or ()) if str(x or '').strip()]
    )
    dc_q_blob = (
        f"{(current_detailed_chapter or {}).get('event_progression', '')} "
        f"{(current_detailed_chapter or {}).get('character_dynamics', '')} "
        f"{(current_detailed_chapter or {}).get('event_conditions', '')} "
        f"{world_cursor_prose}"
    )
    routed = select_relevant_cards_for_chapter(
        active,
        chapter_index=ch_idx,
        chapter_cast_ids=dc_cast_ids,
        chapter_locations=dc_locs,
        query_blob=dc_q_blob,
        max_chars=len(chars) if vol_body.get('reused_from_book') and main_schedule.events else 16,
        max_worlds=8,
    )
    routed_chars = [chapter_actor(c, scheduled=bool(cast_events)) for c in routed['character_cards']]
    if cast_events:
        routed_chars = [c for c in routed_chars if c['id'] in dc_cast_ids]
        if unavailable := set(dc_cast_ids) - {c['id'] for c in routed_chars}:
            raise ValueError('本章计划中的在场人物无可用人物卡或尚未到场，请核对章纲　' + '、'.join(sorted(unavailable)))
    routed_worlds = routed['world_cards'] or [{'id': c['card_id'], **c['body']} for c in worlds]
    local_refs = (current_detailed_chapter or {}).get('world_refs') or []
    refs = {ref['world_card'] for ref in local_refs if isinstance(ref, dict)
            and isinstance(ref.get('world_card'), str)}
    if refs:
        present = {w.get('id') for w in routed_worlds}
        routed_worlds.extend({'id': c['card_id'], **c['body']} for c in worlds if c['card_id'] not in present
                             and (c['card_id'] in refs or c['body'].get('title') in refs))
    dead_or_retired_guard = routed['dead_or_retired_names']
    upcoming_unintroduced = routed['upcoming_unintroduced']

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
        if k not in ('pacing_table', 'chapter_splits', 'detailed_chapters', 'secret_unlock_ledger')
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
        '章节 视角 知情 伏笔 钩子 角色分布',
        '黄金三章 开篇 第一页' if ch_idx <= 3 else '',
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
    chapter_planned = bool(local_detail.get('event_progression'))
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
    # Channel 1 (Material Valve): dynamic upstream atlas & attitude references (read-only on library.db, zero deletion)
    channel1_atlas: list[dict[str, Any]] = []
    channel1_attitudes: list[dict[str, Any]] = []
    try:
        from nw.project_paths import resolve_library_db_path
        from nw.studio.character_atlas import select_atlas_for_planning, select_attitudes_for_scene
        lib_db_c1 = resolve_library_db_path(j.store)
        if lib_db_c1 is not None and lib_db_c1.is_file():
            import sqlite3
            c1_conn = sqlite3.connect(f'file:{lib_db_c1}?mode=ro', uri=True, timeout=5)
            c1_conn.row_factory = sqlite3.Row
            try:
                from nw.project_card import project_card_reference, reference_combo_id
                _ref_c1 = project_card_reference(j.store)
                _c1_combo = reference_combo_id(_ref_c1) or str(prefs.get('combo_id') or '').strip()
                raw_atlas = select_atlas_for_planning(
                    c1_conn,
                    prefs.get('genre_ids') or (),
                    combo_id=_c1_combo or None,
                    limit=3,
                )
                channel1_atlas = [
                    {
                        'role': a.get('role_function_name') or a.get('role_function') or '',
                        'title': a.get('title') or '',
                        'self_tier': a.get('self_tier') or '',
                        'vs_superior': str(a.get('vs_superior') or '')[:90],
                        'vs_peer': str(a.get('vs_peer') or '')[:90],
                        'vs_subordinate': str(a.get('vs_subordinate') or '')[:90],
                    }
                    for a in raw_atlas
                    if isinstance(a, dict) and a.get('title')
                ]
                local_action = _current_chapter_action(current_detailed_chapter)
                present_ids = set(dc_cast_ids)
                chapter_actors = [c for c in chars if c['card_id'] in present_ids or c['body'].get('name') in present_ids]
                raw_atts = select_attitudes_for_scene(
                    c1_conn,
                    genre_ids=prefs.get('genre_ids') or (),
                    combo_id=_c1_combo or None,
                    scene_body={'conflict': local_action},
                    char_cards=chapter_actors,
                    limit_base=2,
                    # The chapter outline owns changes in relationships. A proposed
                    # genre example must not introduce an unassigned reversal here.
                    limit_shift=0,
                )
                channel1_attitudes = [
                    {
                        'name': a.get('name'),
                        'scope': a.get('perceived_tier_scope'),
                        'bound_pair': a.get('bound_pair') or '',
                        'dialogue_channel': str(a.get('dialogue_channel') or '')[:120],
                        'action_channel': str(a.get('action_channel') or '')[:120],
                        'behavior_channel': str(a.get('behavior_channel') or '')[:120],
                    }
                    for a in raw_atts
                    if isinstance(a, dict) and a.get('name')
                ]
            finally:
                c1_conn.close()
    except Exception:
        channel1_atlas = []
        channel1_attitudes = []
    cur_p_rows = (pacing_window.get('current') or ()) if isinstance(pacing_window, dict) else ()
    step3_chosen_craft = _nonempty(cur_p_rows[0].get('chosen_craft')) if (cur_p_rows and isinstance(cur_p_rows[0], dict)) else ''

    payload = {
        'chapter_index': ch_idx,
        'book_outline': story_order.current_outline(book_outline['body']) if book_outline else {},
        'volume_outline': vol_body_for_prompt,
        **({'current_detailed_chapter': current_detailed_chapter} if current_detailed_chapter else {}),
        **({'lookahead_chapters': lookahead_chapters} if lookahead_chapters else {}),
        **({'world_cursor_in': world_cursor_in} if world_cursor_in else {}),
        **({'world_cursor_prose': world_cursor_prose} if world_cursor_prose else {}),
        **({'secret_locks': secret_locks} if secret_locks.get('active_locks') else {}),
        **({'dead_or_retired_guard': dead_or_retired_guard} if dead_or_retired_guard else {}),
        **({'upcoming_unintroduced': upcoming_unintroduced} if upcoming_unintroduced else {}),
        **({'recent_chapter_patterns': recent_chapter_patterns} if recent_chapter_patterns else {}),
        **({'step3_chosen_craft': step3_chosen_craft} if step3_chosen_craft else {}),
        **({'channel1_atlas_refs': channel1_atlas} if channel1_atlas else {}),
        **({'channel1_attitude_refs': channel1_attitudes} if channel1_attitudes else {}),
        **({'momentum_advisory': momentum_advisory} if momentum_advisory else {}),
        **({'craft_pacing_spec': craft_pacing} if craft_pacing else {}),
        **({'craft_world_gate_spec': craft_world_gate} if craft_world_gate else {}),
        **({'volume_pacing_window': pacing_window} if pacing_window else {}),
        'world_cards': world_handoff.public_worlds(routed_worlds),
        'world_knowledge': world_handoff.knowledge_window(
            book_outline['body'] if book_outline else {}, active, vol_body,
            [current_detailed_chapter] if current_detailed_chapter else [], chapter=True),
        'character_cards': routed_chars,
        **({'cast_appearance_recency': cast_recency} if cast_recency else {}),
        **({'active_character_arcs': active_arcs} if active_arcs else {}),
        'active_promises': [{'id': c['card_id'], **c['body']} for c in promises],
        'previous_chapters': [{'id': c['card_id'], **{k: v for k, v in c['body'].items() if k in (
            'title', 'characters', 'cast_notes', 'pov', 'narrative_person', 'actual_summary', 'main_event_ids', 'time_id',
        )}} for c in prev_chapters[-3:]],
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
    from nw.director_handoff import (
        align_chapter_delivery, chapter_promise_scope, promise_reveal_chapter, split_legacy_script, visible_chapter_hook,
    )
    payload = chapter_promise_scope(payload)
    if chapter_planned:
        # The chapter owns its subplot links. A structured 4A call needs no later installments.
        payload.pop('lookahead_chapters', None)
        for field in ('book_outline', 'volume_outline'):
            payload[field] = {k: v for k, v in payload[field].items()
                              if k not in ('sub_arcs', 'chapter_roadmap', 'chapter_splits')}
    visible_payoffs = {pr.get('payoff') for pr in payload.get('active_promises') or ()}
    withheld_payoffs = [value for c in promises if (value := _nonempty(c['body'].get('payoff')))
                        and value not in visible_payoffs]

    def validate(data: dict) -> None:
        _validate_chapter_card(data)
        check_cast(data, script=True)

    director_choices: set[str] | None = None

    def check_cast(data: dict, *, script: bool = False) -> None:
        if not cast_events and data.get('cast_events'):
            validate_chapter_events(
                {'detailed_chapters': [{'chapter_index': ch_idx, 'cast_events': data['cast_events']}],
                 'new_l2_cast': data.get('new_character_cards') or []},
                {'detailed_chapters': [{'chapter_index': c['body'].get('updated_at_chapter'),
                                        'cast_events': c['body']['cast_events']}
                                       for c in prev_chapters if c['body'].get('cast_events')]},
                chars, rolling=True)
            main_schedule.assign(data, candidates=director_choices)
        pov_id, _, _ = _chapter_cast(data, chars, ch_idx, plan=local_detail)
        if script and (plan := cast_events or event_rows(data)):
            bind_scene_events(data, plan, pov_id)

    def repair_chapter(candidate: dict, director: dict, feedback: dict, step_key: str) -> dict:
        from nw.arc_engine import chapter_review_source_evidence, compile_chapter_repair_briefing

        repair_payload = {
            'chapter_index': ch_idx, 'candidate_chapter_card': candidate,
            'current_detailed_chapter': payload.get('current_detailed_chapter') or {},
            'active_promises': payload['active_promises'],
            'approved_world_cursor_in': world_cursor_in,
            'review_source_evidence': chapter_review_source_evidence(candidate, local_detail, payload.get('world_cards') or [],
                                                                   ranked_facts, prev_tail, payload.get('character_cards')),
            **feedback,
        }

        def validate_repair(response: dict) -> None:
            if candidate.get('chapter_script') and not response.get('chapter_script'):
                raise ValueError('返工须返回修订后的分场剧本')
            _validate_chapter_card_4b(response)
            check_cast(merge_chapter_card_substeps(director, response), script=True)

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
        default_adv = (
            str(plan_calls.provider.name or '').strip().lower() not in ('', 'fake', 'mock')
            and not bool(getattr(j.store, 'test_mode', False))
        )
        enable_arc_engine = gov_in.get('enable_arc_engine', default_adv) is True
        # New jobs accept governance settings as stage mappings. Older journals used flat flags.
        chapter_options = gov_in.get('chapter_card') or {}
        enable_reader_gate = chapter_options.get('enable_reader_gate', gov_in.get('enable_reader_gate', default_adv)) is True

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
                            str(prev_chapters[-1]['body'].get('actual_summary') or prev_tail)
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
                        'book_outline': story_order.current_outline(book_outline['body']) if book_outline else {},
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
        mats_4a_prom = _step_materials(
            j, 'chapter_card',
            '板块130 核心悬念与核心谜题 121.4 配角的登场时机 122.16 推进的反转效应 116.6 信息释放时机控制',
            limit=5,
            functional_hint='伏笔埋设与回收',
            exclude_opening_only=(ch_idx > 3), exclude_ending_only=(not is_ending_chapter),
        )
        payload_4a = {
            **payload,
            **({'active_arc_brief': active_arc_brief} if active_arc_brief else {}),
            'step_materials': _merge_explicit_materials(j, 'chapter_card', _step4a_pinned, [*mats_4a_pov, *mats_4a_prom], limit=8),
        }
        payload_4a = scope_mainline(payload_4a, director=True)
        if not cast_events and vol_body.get('reused_from_book') and main_schedule.events:
            director_choices = {m['event_id'] for m in payload_4a['book_outline']['protagonist_events']}

        def validate_director(data: dict) -> None:
            validate_sub4a_director(data)
            if (vol_body.get('reused_from_book') and not cast_events and not data.get('cast_events')
                    and (main_schedule.events or any(c.get('character_outline') for c in routed_chars))):
                raise ValueError('单卷沿用大纲时，请在本章补齐人物交会依据及分工 cast_events。')
            if cast_events or data.get('cast_events'):
                check_cast(data)

        sub4a = _run_json_step(
            plan_calls, f'sixstep:chapter_card:{ch_idx}:sub1_director', SUB4A_DIRECTOR_PROMPT, payload_4a,
            validate_director, 'sixstep-chapter-card-4a-v1', step_id='chapter_card',
            max_kb_lookups=1, briefing_compiler=compile_sub4a_briefing, include_corpus_refs=False,
            include_stage_handoff=False,
            stage_engine=director_engine,
        )
        if person := _resolve_narrative_person(sub4a, prefs, j.store):
            sub4a = {**sub4a, 'narrative_person': person}
            if person in ('first', 'second'):
                sub4a.pop('secondary_pov_beats', None)
                sub4a.pop('person_mix_beats', None)
        if cast_events:
            # Keep the approved chapter's links through 4B and any editorial repair.
            sub4a = {**sub4a, 'cast_events': cast_events}
            for key in ('main_event_ids', 'time_id'):
                if key in local_detail:
                    sub4a[key] = local_detail[key]
        elif sub4a.get('cast_events'):
            main_schedule.assign(sub4a)
        # The approved chapter owns the contact. 4A need not rewrite an identity or its disclosure.
        if locals_4a := local_detail.get('transient_l3_cast') or sub4a.get('transient_l3_cast'):
            sub4a['transient_l3_cast'] = normalize_transients(locals_4a, ch_idx, active)
        cast_plan = {**sub4a, 'characters': sub4a.get('characters') or dc_cast_ids}
        _, chosen_ids, new_cast = _chapter_cast(cast_plan, chars, ch_idx, plan=local_detail)
        focused_chars = [c for c in payload['character_cards'] if c.get('id') in chosen_ids]
        focused_chars.extend({**body, 'id': cid} for cid, body in new_cast if cid in chosen_ids)
        mats_4b_q = (
            '115.2 地理空间与剧情关系 122.8 推进单位 122.21 推进停滞诊断 121.4 配角的登场时机 117.1 认知错位 42.7 配角发起转折'
            + (' 112.4 开篇承诺 112.3 开篇场景选择' if (ch_idx <= 3 and stage_engine.get('id') not in ('SE_LIFE_ENTRY', 'SE_GROWTH_EXPLORE')) else '')
        )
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
            limit=8,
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
        if sub4a.get('transient_l3_cast'):
            payload_4b['current_detailed_chapter'] = {
                **local_detail, 'transient_l3_cast': sub4a['transient_l3_cast']}
        payload_4b = scope_mainline(payload_4b, director=False)
        prefix_4b = format_director_for_sub4b(sub4a, local_detail)
        if chapter_planned:
            # The prefix already carries the full authorization, including the POV restrictions.
            payload_4b['substep_4a_director'] = {k: v for k, v in sub4a.items()
                                                if k not in ('secondary_pov_beats', 'person_mix_beats')}
        def validate_script(data: dict) -> None:
            _validate_chapter_card_4b(data)
            local_ids = {p['id'] for p in sub4a.get('transient_l3_cast') or ()}
            for segment in data.get('chapter_script') or ():
                if isinstance(segment, dict) and (refs := segment.get('transient_cast_ids')):
                    if not isinstance(refs, list) or any(not isinstance(r, str) or r not in local_ids for r in refs):
                        raise ValueError('分场请在 transient_cast_ids 中沿用本章临时人物编号。')
            if cast_events or sub4a.get('cast_events'):
                for key in ('pov', 'secondary_pov_beats', 'person_mix_beats'):
                    if data.get(key) and data[key] != sub4a.get(key):
                        raise ValueError(f'4B 请沿用 4A 已定的视角与授权，核对 {key}。')
                check_cast(merge_chapter_card_substeps(sub4a, data), script=True)

        sub4b = _run_json_step(
            plan_calls, f'sixstep:chapter_card:{ch_idx}', SUB4B_BASE_PROMPT + SUB4B_SYNOPSIS_ADDENDUM, payload_4b,
            validate_script,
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
                'stage_engine_label': f"{director_engine.get('id', '')}·{director_engine.get('label', '')}",
                'candidate_chapter_card': parsed,
                'current_detailed_chapter': payload.get('current_detailed_chapter') or {},
                'active_promises': payload['active_promises'],
                'approved_world_cursor_in': world_cursor_in,
                'review_source_evidence': review_sources,
                'book_outline': payload['book_outline'],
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
                stage_engine=director_engine,
            )
            if should_rework_from_stress_test(gate_report, chapter_index=ch_idx, stage_engine_id=str(director_engine.get('id') or '')):
                parsed = repair_chapter(parsed, sub4a, {'gate_report': gate_report}, f'sixstep:chapter_card:{ch_idx}:upgrade1:v5')
                if active_arc and not parsed.get('arc_id'):
                    parsed['arc_id'] = active_arc['arc_id']
                validate(parsed)
    else:
        parsed = _run_json_step(
            plan_calls, f'sixstep:chapter_card:{ch_idx}', CHAPTER_CARD_PROMPT, scope_mainline(payload, director=True),
            validate, 'sixstep-chapter-card-v1', step_id='chapter_card',
            briefing_compiler=compile_sub4b_briefing if chapter_planned else None,
        )

    if cast_events:
        parsed['cast_events'] = cast_events
        for key in ('main_event_ids', 'time_id'):
            if key in local_detail:
                parsed[key] = local_detail[key]
    elif parsed.get('cast_events'):
        main_schedule.assign(parsed)
    from nw.substep_pipeline import normalize_chapter_card
    parsed = align_chapter_delivery(
        normalize_chapter_card(parsed), approved_result=_nonempty(local_detail.get('chapter_gain_or_shift')),
    )
    if not visible_chapter_hook(_nonempty(parsed.get('chapter_hook') or parsed.get('ending_hook') or parsed.get('hook')),
                                local_detail, payload, [*withheld_payoffs, *(secret_locks.get('forbidden_terms') or ()),
                                                       *(parsed.get('forbidden_spoiler_terms') or ())]):
        for field in ('chapter_hook', 'ending_hook', 'hook'):
            parsed.pop(field, None)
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

    from nw.chapter_records import resolve_chapter_title
    parsed['title'] = resolve_chapter_title(parsed.get('title') or parsed.get('chapter_title'), ch_idx,
                                            (current_detailed_chapter or {}).get('title'))
    pov, scene_chars, new_cast = _chapter_cast(parsed, chars, ch_idx, plan=local_detail)
    cast_events = cast_events or event_rows(parsed)
    event_groups = bind_scene_events(parsed, cast_events, pov) if cast_events else []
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
        from nw.substep_pipeline import normalize_character_card
        cbody = _character_card_body(normalize_character_card(c), ch_idx)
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
            from nw.story_threads import ids
            for key in ('cast_ids', 'event_ids'):
                if links := ids(p.get(key)):
                    pbody[key] = links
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
        chapter_text = _nonempty(parsed.get('goal') or first_scene.get('action_and_natural_turn')
                                 or first_scene.get('key_plot_actions') or first_scene.get('state_delta')
                                 or local_detail.get('protagonist_active_task'))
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
    if narrative_person not in ('first', 'second') and isinstance(sp_beats := parsed.get('secondary_pov_beats'), list) and sp_beats:
        clean_sp = [
            {'pov': _nonempty(b.get('pov') or b.get('pov_id')), 'beat': _nonempty(b.get('beat') or b.get('purpose'))}
            if isinstance(b, dict) else {'pov': _nonempty(b), 'beat': ''}
            for b in sp_beats[:2] if b
        ]
        clean_sp = [x for x in clean_sp if x.get('pov')]
        if clean_sp:
            ch_body['secondary_pov_beats'] = clean_sp
    if narrative_person not in ('first', 'second') and isinstance(pm_beats := parsed.get('person_mix_beats'), list) and pm_beats:
        clean_pm = [
            {'mode': _nonempty(b.get('mode') or b.get('scene_pov_mode')), 'beat': _nonempty(b.get('beat') or b.get('purpose'))}
            if isinstance(b, dict) else {'mode': _nonempty(b), 'beat': ''}
            for b in pm_beats[:2] if b
        ]
        clean_pm = [x for x in clean_pm if x.get('mode')]
        if clean_pm:
            ch_body['person_mix_beats'] = clean_pm
    for opt in ('text', 'consequence', 'inherits_from', 'time_and_span', 'location', 'spatial_anchor', 'core_event', 'chapter_synopsis',
                'chapter_causal_spine', 'zoom_mode',
                'obstacle_and_reversal', 'solo_thinking_and_prep', 'value_contrast_and_setup_chain',
                'protagonist_inner_shift', 'causal_order_note',
                'key_choice_and_cost', 'emotional_arc', 'arc_beat', 'protagonist_arc_shift',
                'arc_id', 'arc_beat_role', 'payoff_type', 'leverage_note',
                'chapter_rhythm_type', 'tension_level', 'beat_role', 'rhythm_gear_plan',
                'chosen_craft', 'camera_plan', 'locked_npc_realms',
                'chapter_payoff', 'knowledge_boundary', 'disclosure_order', 'lookahead_note',
                'reader_gains', 'chapter_hook', 'reader_promise', 'cast_notes', 'promise_plan', 'track_focus', 'pruned_non_essentials'):
        if _nonempty(parsed.get(opt)):
            ch_body[opt] = _nonempty(parsed.get(opt))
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
    if tl3 := local_detail.get('transient_l3_cast') or parsed.get('transient_l3_cast'):
        ch_body['transient_l3_cast'] = normalize_transients(tl3, ch_idx, active)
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
        sf_clean = [str(x).strip()[:120] for x in parsed['skip_fast'] if str(x or '').strip()][:6]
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
    closures = parsed.get('event_closures')
    # Preserve a chapter-wide legacy note without guessing which viewpoint saw it.
    if not closures and (aftermath := parsed.get('event_closure_and_aftermath')):
        if not any(sc.get('event_closure_and_aftermath') == aftermath for sc in script or ()):
            closures = [aftermath] if isinstance(aftermath, dict) and aftermath.get('event') else [_nonempty(aftermath)]
    if ev_closures := _normalize_event_closures(closures):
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
    if cast_events:
        ch_body['cast_events'] = cast_events
    for key in ('sub_arc_ids', 'arc_passage_ids', 'phase', 'pace'):
        if local_detail.get(key):
            ch_body[key] = local_detail[key]
    for key in ('main_event_ids', 'time_id'):
        if key in parsed:
            ch_body[key] = parsed[key]
    if len(splits) > 1:
        ch_body['scene_splits'] = splits
    card_specs.append((ch_card_id, 'chapter', ch_body))

    # Materialize 1 scene by default; only split when explicit scene_splits > 1.
    scene_entries_for_mat: list[dict] = []
    base_order = _next_story_order(j.store)
    # Unnumbered legacy notes may divide the story differently from the completed script.
    # In that case dispatch the whole script once, never repeat it for each note.
    split_calls = len(splits) > 1 and (not script or len(splits) == len(script))
    effective_splits = splits if split_calls else [ch_body.get('core_event') or ch_body['goal']]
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
            sc_body['function'] = f'本章第 {s_idx}/{total_scenes} 场'
        for key, chapter_key in (('entering_state', 'inherits_from'), ('conflict', 'core_event'),
                                 ('choice', 'key_choice_and_cost'), ('planned_result', 'consequence')):
            if key == 'planned_result' and s_idx != total_scenes:
                continue
            if value := ch_body.get(chapter_key):
                sc_body[key] = value
        if total_scenes > 1 and s_idx > 1:
            prev_split = effective_splits[s_idx - 2][:80]
            sc_body['entering_state'] = f'前一场安排（场{s_idx - 1}）：{prev_split}'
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
        if ch_body.get('forbidden_spoiler_terms'):
            sc_body['forbidden_spoiler_terms'] = list(ch_body['forbidden_spoiler_terms'])
        if ch_body.get('stage_engine'):
            sc_body['stage_engine'] = ch_body['stage_engine']
        if ch_body.get('paradigm_id'):
            sc_body['paradigm_id'] = ch_body['paradigm_id']
        for key in ('main_event_ids', 'time_id'):
            if key in ch_body:
                sc_body[key] = ch_body[key]
        if event_groups:
            sc_body = materialize_cast(sc_body, event_groups, s_idx, total_scenes)
        elif script and total_scenes > 1:
            sc_body = split_legacy_script(sc_body, s_idx)
        assign_scene_cast(sc_body, ch_body, s_idx, total_scenes)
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
                upsert_fact_entry(
                    j.store,
                    name=_nonempty(body.get('title'), cid),
                    category='foreshadow',
                    first_chapter=ch_idx,
                    reader_known=_nonempty(body.get('setup'))[:260],
                    full_truth=_nonempty(body.get('payoff'))[:360],
                    planned_reveal_chapter=promise_reveal_chapter(body.get('due')),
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


def _restore_before_rejection(j: Journal, phase: str, before: StateHead) -> None:
    """Deactivate this candidate through a new revision without deleting any history."""
    if before == j.head:
        return
    key = f'sixstep:{phase}:confirm'
    branch = j.head.branch_id
    ident = f'sixstep-reject-{phase}:{j.id}'
    with j.store.connection:
        j.store.connection.execute('BEGIN IMMEDIATE')
        if row := j.store.connection.execute(
            'SELECT revision FROM story_commits WHERE id=? AND branch_id=?', (ident, branch),
        ).fetchone():
            j.head = StateHead(branch, row[0])
            return
        j.check_active(key)
        previous = revision_state(j.store, before)
        restored = StateHead(branch, j.head.revision + 1)
        write_revision(j.store, restored, j.head.revision, ident, content_sha256({
            'decision': f'{j.id}:{key}', 'before': asdict(before),
        }), previous)
    j.head = restored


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

        prior_head = j.head
        retry_settings = gov_in.get('resume_approved_outline') or {}
        resume_approved = isinstance(retry_settings, dict) and retry_settings.get('enabled') is True
        if resume_approved:
            book_card = _latest_card_by_kind(_active_cards(j.store, prior_head), 'plot')
            if not book_card or not book_card['body'].get('opening_design'):
                raise JobPaused('BLOCKED', 'sixstep:story_cards', '请先确认包含世界和人物起点的大纲。')
        else:
            book_card = run_book_outline(calls, decide, direction_review=direction_review)
        if not resume_approved and 'book_outline' in confirm_steps and decide is not None:
            choice = j.gate(
                'sixstep:book_outline:confirm',
                {'kind': 'book_outline_approval', 'book_outline': book_card},
                decide,
                {'approve': 'novel_confirm', 'reject': 'novel_reject'},
            )
            if choice['action'] == 'reject':
                if book_card['body'].get('opening_design'):
                    _restore_before_rejection(j, 'book_outline', prior_head)
                raise JobPaused('REJECTED', 'sixstep:book_outline:confirm', 'BOOK_OUTLINE_REJECTED: 已退回大纲，可重新生成')

        before_cards = j.head
        story_cards = run_story_cards(calls, book_card)
        if 'story_cards' in confirm_steps and decide is not None:
            choice = j.gate(
                'sixstep:story_cards:confirm',
                {'kind': 'story_cards_approval', 'story_cards_count': len(story_cards),
                 'card_ids': [c['card_id'] for c in story_cards]},
                decide,
                {'approve': 'novel_confirm', 'reject': 'novel_reject'},
            )
            if choice['action'] == 'reject':
                if book_card['body'].get('opening_design'):
                    _restore_before_rejection(j, 'story_cards', before_cards)
                raise JobPaused('REJECTED', 'sixstep:story_cards:confirm', 'STORY_CARDS_REJECTED: 已退回设定卡，可重新生成')

        if not j.latest('sixstep_saved:volume_outline'):
            _register_story_terms(j, story_cards)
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
        _register_story_terms(j, run_story_cards(calls, book_card))
    elif opening := book_card['body'].get('opening_design'):
        # A volume/chapter task must not silently bypass a pending or rejected approval.
        available = {c['card_id'] for c in active if c['kind'] in ('world', 'character')}
        if any(item['id'] not in available for item in opening['world_cards'] + opening['character_cards']):
            raise JobPaused('BLOCKED', 'sixstep:story_cards', '请先完成本书的人物大纲与世界发展，再续写卷章。')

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

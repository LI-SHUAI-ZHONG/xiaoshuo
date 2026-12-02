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
import json
import re
from typing import Any, Callable
from uuid import uuid4

from nw.book_direction_flow import choose_direction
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
from nw.task_models import InputManifest, TaskRequest, canonical, content_sha256
from nw.tasks import freeze_manifest, read_input_manifest

WORKFLOW_POLICY = 'readable-six-step-v1'

SIX_STEP_SPECS: tuple[dict[str, str], ...] = (
    {
        'id': 'book_outline',
        'order': '1',
        'title': '1. 定方向、写书纲',
        'deliverable': '一份可直接阅读的书纲',
        'detail': '写清主角想得到什么、主要冲突、关键转折、要付的代价，以及结尾要回应什么。作者选定方向后，客户端自动往下走。',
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
        'title': '3. 写卷纲',
        'deliverable': '一份本卷剧情',
        'detail': '写本卷从什么局面起，经过哪些关键选择，到卷末局面怎样改变。单卷短篇如果书纲已经交代完整，直接沿用。',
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
            '前面逐步交付能直接阅读的小说设计稿（书纲 → 世界卡/人物卡 → 卷纲 → 章节卡），'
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


def _next_chapter_index(store: Store) -> int:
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


def _nonempty(val: Any, fallback: str = '') -> str:
    text = str(val).strip() if val is not None else ''
    return text or fallback


def _model_text(data: dict, *fields: str) -> str:
    for field in ('text', *fields):
        value = data.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list) and (lines := [part.strip() for part in value if isinstance(part, str) and part.strip()]):
            return '\n'.join(lines)
    return ''


MAX_PLAN_KB_LOOKUPS = 2

_PLAN_KB_HINT = (
    '\n【按需查库权限】如当前输入里的 step_materials 不够，你需要从本步资料库补查特定规则、人设、结构或伏笔做法，'
    '可先只输出一行 JSON {"kb_query": "检索关键词", "hint": "可选功能分类名"}（最多2次，无需回执）；'
    '否则请直接输出本步最终 JSON 产物。'
)


def _is_plan_kb_query(data: Any) -> bool:
    return isinstance(data, dict) and isinstance(data.get('kb_query'), str) and bool(data['kb_query'].strip())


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
) -> dict:
    from nw.project_card import project_card_reference, reference_combo_id, reference_combo_playbook, reference_genre_ids
    from nw.materials.phase_routes import REFERENCE_READING

    j = calls.journal
    done = j.latest(step_key)
    if done and done['status'] == 'DONE' and isinstance(done.get('output'), dict) and 'parsed' in done['output']:
        if not _is_plan_kb_query(done['output']['parsed']):
            return done['output']['parsed']

    base_manifest_id = f'sixstep:{call_id(j.id, step_key, 1)}'
    if j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (base_manifest_id,)).fetchone():
        _, user_payload = read_input_manifest(j.store, base_manifest_id)
    else:
        reference = project_card_reference(j.store)
        if reference:
            user_payload = {**user_payload, 'project_card_reference': reference}
        prefs_now = _wizard_prefs(j)
        genre_ids = reference_genre_ids(reference) if reference else []
        if not genre_ids:
            genre_ids = list(prefs_now.get('genre_ids') or ())
        combo_id = reference_combo_id(reference) or str(prefs_now.get('combo_id') or '').strip()
        combo_playbook = reference_combo_playbook(reference) or (
            prefs_now.get('combo_playbook') if isinstance(prefs_now.get('combo_playbook'), dict) else None
        )
        if step_id:
            if combo_playbook:
                from nw.studio.combo_playbooks import format_playbook_for_step
                if pb_txt := format_playbook_for_step(combo_playbook, step_id):
                    user_payload = {**user_payload, 'combo_playbook_guidance': pb_txt}
            from nw.production_methods.sources import step_deconstruct_references, step_method_references
            if methods := step_method_references(j.store.directory.parent, step_id, genre_ids, combo_id=combo_id or None):
                user_payload = {**user_payload, 'corpus_method_references': methods}
            if decon_refs := step_deconstruct_references(j.store.directory.parent, step_id, genre_ids, combo_id=combo_id or None):
                user_payload = {**user_payload, 'deconstruct_method_references': decon_refs}

    from nw.context.briefing_compiler import should_use_natural_briefing
    from nw.context.stage_briefings import compile_plan_briefing
    use_natural = bool(step_id) and should_use_natural_briefing(calls.provider.name, calls.config, store=j.store)
    user_content = compile_plan_briefing(step_id, user_payload) if use_natural else canonical(user_payload)
    frozen_request = (done or {}).get('input', {}).get('request')
    messages: list[dict[str, str]] = frozen_request['payload']['messages'] if frozen_request else [
        {'role': 'system', 'content': REFERENCE_READING + '\n' + prompt + _PLAN_KB_HINT},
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
            params, _ = prepare_call(
                j.store, j.id, calls.provider.name, calls.config.params, _msgs,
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

        result = calls.task(round_key, prepare, _round_validate)
        parsed = result.parsed
        if not (allow_lookup and _is_plan_kb_query(parsed)):
            return parsed

        messages = j.latest(round_key)['input']['request']['payload']['messages']
        q = str(parsed['kb_query']).strip()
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
            purify=True,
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
    ci = row.get('chapter_index')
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
        row: dict[str, Any] = {
            'chapter_range': ch_range,
            'chapter_start': start,
            'chapter_end': end,
            'tension_level': _nonempty(item.get('tension_level'), '中'),
            'beat_role': _nonempty(item.get('beat_role'), '推进'),
            'status': _nonempty(item.get('status'), 'planned'),
        }
        if _nonempty(item.get('promise_slot')):
            row['promise_slot'] = _nonempty(item.get('promise_slot'))
        if _nonempty(item.get('hook_direction')):
            row['hook_direction'] = _nonempty(item.get('hook_direction'))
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
    if not isinstance(raw_arcs, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw_arcs:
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
    if out and not any(r['status'] in ('active', 'done') for r in out):
        out[0]['status'] = 'active'
    return out


def _active_character_arcs(chars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in chars:
        body = c.get('body') or {}
        arcs = body.get('arc_milestones')
        if not isinstance(arcs, list) or not arcs:
            continue
        active_stage = next((a for a in arcs if isinstance(a, dict) and a.get('status') == 'active'), None)
        if active_stage is None:
            active_stage = next((a for a in arcs if isinstance(a, dict) and a.get('status') != 'done'), None)
        done_count = sum(1 for a in arcs if isinstance(a, dict) and a.get('status') == 'done')
        out.append({
            'id': c['card_id'],
            'name': str(body.get('name') or c['card_id']),
            'tier': str(body.get('character_tier') or 'core'),
            'arc_type': str(body.get('arc_type') or 'positive'),
            'progress': f'{done_count}/{len(arcs)}',
            'current_stage': active_stage.get('stage', '') if active_stage else '已完成全部弧光阶段',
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
        exclude_filenames=exclude_filenames,
        limit=limit + extra,
        test_mode=journal.store.test_mode,
        purify=True,
        genre_ids=genre_ids,
        combo_profile=combo_prof if isinstance(combo_prof, dict) else None,
    )
    if exclude_opening_only:
        items = [it for it in items if not _is_opening_only_material(it)]
    if exclude_ending_only:
        items = [it for it in items if not _is_ending_only_material(it)]
    return items[:limit]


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
        '黄金三章 开篇 读者承诺',
    ])
    single_genre = len(prefs.get('genre_ids') or ()) <= 1
    mats = _step_materials(
        j, 'book_outline', q_terms, limit=5,
        exclude_filenames=('多类型组合与冲突.jsonl',) if single_genre else (),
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
        plan_calls, 'sixstep:book_outline', prompt, payload,
        _validate_book_outline, 'sixstep-book-outline-v1', step_id='book_outline',
    )
    body = {'title': _nonempty(parsed.get('title'), j.store.project().name),
            'single_volume': parsed.get('single_volume') is True, 'visibility': 'public'}
    for field in ('text', 'reader_promise', 'protagonist_want', 'conflict', 'resistance', 'choice', 'key_turns',
                  'cost', 'consequence', 'ending_direction', 'ending_echo', 'core_selling_point',
                  'antagonist_force', 'opening_hook', 'world_and_cast_needs', 'golden_finger'):
        if _nonempty(parsed.get(field)):
            body[field] = _nonempty(parsed[field])
    if not {'conflict', 'consequence'} <= body.keys():
        body['text'] = _model_text(parsed, 'protagonist_want', 'conflict', 'key_turns', 'choice',
                                   'cost', 'consequence', 'ending_direction')
    if suggest_length and isinstance(plan := parsed.get('length_plan'), dict):
        target = plan.get('target_words')
        if type(target) is int and target in WORD_TIERS:
            body['length_plan'] = {'target_words': target}
            if type(count := plan.get('chapter_count')) is int and count > 0:
                body['length_plan']['chapter_count'] = count
            if reason := _nonempty(plan.get('reason')):
                body['length_plan']['reason'] = reason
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
    'ooc_redline（一致性红线：此人绝不会怎么说话、绝不会做什么）及 public_persona（公开面具），避免把配角可观察特征全塞进 text。'
    '为主角（及关键成长配角）附 3–5 步清晰可感的成长阶梯 arc_milestones（[{"stage":"从起点困境/盲区到新阶段的能力、心境或地位跃迁","trigger":"触发此次成长的压力或两难抉择"}]），让读者一路能真切看到其成长。'
    '每位人物按实际剧情需要写，人物关系和状态随定稿发展更新。临时出场的人可留在当章安排里。'
    '以 JSON 对象交付，例如 {"character_cards":[{"name":"人物名","role":"身份","speech_and_habits":"腔调与处事习惯","memory_anchor":"核心反差或辨识细节","ooc_redline":"绝不OOC红线","arc_milestones":[{"stage":"阶段成长","trigger":"触发压力"}],"text":"人物设定"}],'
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
        from nw.studio.character_atlas import select_atlas_for_planning
        lib_db = j.store.directory.parent / 'library' / 'library.db'
        aconn = None
        if lib_db.is_file():
            import sqlite3
            aconn = sqlite3.connect(f'file:{lib_db}?mode=ro', uri=True, timeout=5)
            aconn.row_factory = sqlite3.Row
        try:
            from nw.project_card import project_card_reference, reference_combo_id
            _ref_sc = project_card_reference(j.store)
            _sc_combo = reference_combo_id(_ref_sc) or str(prefs.get('combo_id') or '').strip()
            atlas_refs = select_atlas_for_planning(
                aconn, prefs.get('genre_ids') or (), combo_id=_sc_combo or None, limit=4,
            )
        finally:
            if aconn is not None:
                aconn.close()
    except Exception:
        atlas_refs = []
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
    parsed = _run_json_step(
        plan_calls, 'sixstep:story_cards', STORY_CARDS_PROMPT, payload,
        _validate_story_cards, 'sixstep-story-cards-v1', step_id='story_cards',
    )
    specs: list[tuple[str, str, dict]] = []
    for idx, w in enumerate(parsed.get('world_cards') or [], 1):
        cid = _nonempty(w.get('id'), f'world_{idx}')
        body = {'title': _nonempty(w.get('title'), f'世界规则 {idx}'), 'visibility': 'public', 'updated_at_chapter': 0}
        for opt in ('text', 'rule', 'limits', 'locations', 'resources', 'permissions', 'factions_and_hierarchy',
                    'time_and_terminology', 'structural_tension', 'cost', 'history'):
            if _nonempty(w.get(opt)):
                body[opt] = _nonempty(w.get(opt))
        if not {'rule', 'limits'} <= body.keys():
            body['text'] = _model_text(w, 'rule', 'limits', 'locations', 'resources', 'permissions', 'structural_tension')
        specs.append((cid, 'world', body))

    for idx, c in enumerate(parsed.get('character_cards') or [], 1):
        cid = _nonempty(c.get('id'), f'char_{idx}')
        body: dict[str, Any] = {
            'name': _nonempty(c.get('name')),
            'visibility': 'public',
            'updated_at_chapter': 0,
        }
        for opt in ('text', 'role', 'want', 'character_tier', 'arc_type', 'golden_finger', 'identity_and_appearance', 'public_persona', 'appellations', 'fear_and_bottom_line',
                    'world_binding', 'story_function',
                    'decision_and_bias', 'moral_stance', 'physical_state',
                    'personality', 'emotional_traits', 'situation', 'knowledge_scope', 'ability_limits',
                    'speech_and_habits', 'memory_anchor', 'ooc_redline',
                    'arc_start', 'arc_direction', 'current_state', 'current_mood',
                    'voice', 'behavior', 'boundaries'):
            if _nonempty(c.get(opt)):
                body[opt] = _nonempty(c.get(opt))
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
                        **({'perceived_tier': _nonempty(r.get('perceived_tier'))} if _nonempty(r.get('perceived_tier')) else {}),
                        **({'surface_attitude': _nonempty(r.get('surface_attitude'))} if _nonempty(r.get('surface_attitude')) else {}),
                        **({'true_attitude': _nonempty(r.get('true_attitude'))} if _nonempty(r.get('true_attitude')) else {}),
                        'attitude': _nonempty(r.get('attitude'), r.get('surface_attitude')),
                        'trust': _nonempty(r.get('trust')),
                        **({'shared_history': _nonempty(r.get('shared_history'))} if _nonempty(r.get('shared_history')) else {}),
                        'knows_about_target': _nonempty(r.get('knows_about_target')),
                        'updated_at_chapter': 0,
                    })
            if cleaned_rels:
                body['asymmetric_relations'] = cleaned_rels
        specs.append((cid, 'character', body))

    saved, _ = _commit_cards_to_branch(
        j, 'story_cards', specs,
        '六步流程 · 步骤2：世界卡与人物卡定稿', proposal_tag='sixstep-cards',
    )
    # Auto-register world terminology & rules into fact_ledger for long-range consistency.
    try:
        from nw.fact_ledger import upsert_fact_entry
        for cid, kind, body in specs:
            if kind == 'world' and (_nonempty(body.get('time_and_terminology')) or _nonempty(body.get('title'))):
                upsert_fact_entry(
                    j.store,
                    name=_nonempty(body.get('title'), cid),
                    category='term',
                    first_chapter=1,
                    reader_known=_nonempty(body.get('time_and_terminology') or body.get('rule'))[:260],
                    full_truth=_nonempty(body.get('limits') or body.get('structural_tension') or body.get('text'))[:360],
                    branch_id=j.head.branch_id,
                )
            elif kind == 'character' and _nonempty(body.get('golden_finger')):
                upsert_fact_entry(
                    j.store,
                    name=f"{_nonempty(body.get('name'), cid)}金手指",
                    category='term',
                    first_chapter=1,
                    reader_known=_nonempty(body.get('golden_finger'))[:260],
                    full_truth=_nonempty(body.get('ability_limits') or body.get('golden_finger'))[:360],
                    branch_id=j.head.branch_id,
                )
    except Exception:
        pass
    return saved


# ── Step 3: 写卷纲 ─────────────────────────────────────────────────────────

VOLUME_OUTLINE_PROMPT = (
    '沿书纲和已有设定写本卷剧情。讲清本卷从什么局面开始、关键选择怎么改变局势、卷末抵达哪里。'
    '按本卷需要写节奏起伏、阶段目标和伏笔。可在正文里列关键剧情如何分布到前后章节。'
    '已有前卷定稿时，承接实际结果。给后续具体写章留下调整空间。'
    '以 JSON 对象交付，可直接用 {"title":"卷名","text":"本卷剧情"}。'
)


def _validate_volume_outline(data: dict) -> None:
    if not isinstance(data, dict) or not _model_text(data, 'goal', 'turn', 'opening_situation',
                                                     'chapter_outline_summary', 'chapter_roadmap', 'ending_shift'):
        raise ValueError('请交付有实际推进安排的卷纲，可用正文式 text 描述')


def run_volume_outline(calls: JobCalls, book_outline: dict, *, volume_index: int = 1) -> dict:
    j = calls.journal
    if saved := _saved_design(j, 'volume_outline'):
        return saved[0][0]
    book_body = book_outline['body']
    vol_id = f'volume_{volume_index}'

    # Single-volume short works whose book outline is already complete reuse it directly (0 LLM calls).
    if volume_index == 1 and book_body.get('single_volume') is True:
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
    payload = {
        'volume_index': volume_index,
        'book_outline': book_body,
        'world_cards': [c['body'] for c in active if c['kind'] == 'world'],
        'character_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'character'],
        **({'wizard_preferences': prefs} if prefs else {}),
        **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
        **_studio_signals(j, 'volume_outline'),
        **({'step_usage_rules': usage_rules} if usage_rules else {}),
        **({'step_materials': mats} if mats else {}),
    }
    parsed = _run_json_step(
        plan_calls, f'sixstep:volume_outline:{volume_index}', VOLUME_OUTLINE_PROMPT, payload,
        _validate_volume_outline, 'sixstep-volume-outline-v1', step_id='volume_outline',
    )
    body = {
        'title': _nonempty(parsed.get('title'), f'第{volume_index}卷'),
        'visibility': 'public',
    }
    for opt in ('text', 'goal', 'turn', 'opening_situation', 'volume_antagonist', 'key_choices', 'ending_shift',
                'volume_promises', 'chapter_outline_summary', 'ending_direction'):
        if _nonempty(parsed.get(opt)):
            body[opt] = _nonempty(parsed.get(opt))
    if not {'goal', 'turn'} <= body.keys():
        body['text'] = _model_text(parsed, 'goal', 'turn', 'opening_situation',
                                   'chapter_outline_summary', 'chapter_roadmap', 'ending_shift')
    if isinstance(parsed.get('chapter_roadmap'), list):
        rm = [str(x).strip() for x in parsed['chapter_roadmap'] if str(x).strip()]
        if rm:
            body['chapter_roadmap'] = rm
    pt = _normalize_pacing_table(parsed.get('pacing_table'))
    if pt:
        body['pacing_table'] = pt
    saved, _ = _commit_cards_to_branch(
        j, 'volume_outline', [(vol_id, 'volume', body)],
        f'六步流程 · 步骤3：第{volume_index}卷卷纲定稿', proposal_tag='sixstep-vol',
    )
    return saved[0]


# ── Step 4: 写章节卡（通过后直进写正文） ──────────────────────────────────

CHAPTER_CARD_PROMPT = (
    '沿书纲、本卷、相关设定、前文定稿和已确认事实，交付一张正文写手可以照着写的章节卡。'
    '写清这一章发生什么，怎样承接前情，人物遇到的选择和后果，以及读者通过当前视角新知道什么。'
    '同时写清本章核心看点与情绪兑现落点（chapter_payoff：严格对齐本书专属组合模板的核心看点公式——如情感拉扯糖点、喜剧反差、解谜反转、博弈破局或处境跃升，须由主角主动抉择或互动挣得，绝不靠机械降神、配角抢戏代打或对手降智）、章尾钩子（chapter_hook），'
    '当本章推进主角或核心人物的成长、心境转变、关系破冰或处境跃升时写清 arc_beat（本章可见的成长/弧光落点，注明具体比从前变化在何处、通过何种局面或他人态度变化体现），'
    '以及主要出场人物在本章开场时的初始心情与心绪状态（character_initial_moods，对象映射 {"人物ID或姓名":"承接前文后的入场心情、心绪与当下认知执念"}，需衔接人物卡里的最新心情状态）。'
    '按剧情需要交代时间、地点、伏笔、权限、信息差和章末去向；若本章有悬念逐层揭示或反转可附 disclosure_order（信息释放与悬置顺序），若强依赖空间遮挡/近远感官边界可附 spatial_anchor（空间站位与感知边界）。动作和对白让正文写手现场组织。'
    '以 JSON 对象交付，可直接用 {"title":"章名","pov":"已有的人物卡 ID 或姓名","text":"本章安排","chapter_payoff":"对齐本书类型看点的核心兑现落点","arc_beat":"本章可见成长/弧光落点（可选）","chapter_hook":"章尾钩子","character_initial_moods":{"人物ID":"入场心情"}}。'
    '视角必须能对应一张人物卡。本章确有同一视角下的时间或空间转场时，可用 scene_splits 文本列表交代各场新时空与推进（单场直推则无需拆场）。'
    '故事确实需要新增人物或世界规则时，可附 new_character_cards 或 new_world_cards，并沿用短设定卡的写法。'
)


def _validate_chapter_card(data: dict) -> None:
    if not isinstance(data, dict) or not _model_text(data, 'chapter_synopsis', 'core_event', 'goal', 'plot_beats'):
        raise ValueError('请交付本章可写的推进内容，可用正文式 text 描述')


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
        name = _nonempty(value)
        if name in names:
            return name
        matches = [ident for ident, label in names.items() if label == name]
        return matches[0] if len(matches) == 1 else ''

    proposed_cast = data.get('characters')
    cast = list(dict.fromkeys(filter(None, map(resolve, proposed_cast)))) if isinstance(proposed_cast, list) else []
    requested_pov = _nonempty(data.get('pov'))
    pov = resolve(requested_pov)
    if not requested_pov and len(cast or names) == 1:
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


def _target_words_hint(prefs: dict[str, Any]) -> str:
    tw = prefs.get('target_words')
    tc = prefs.get('target_chapters')
    if isinstance(tw, int) and isinstance(tc, int) and tw > 0 and tc > 0:
        avg = max(800, round(tw / tc / 100) * 100)
        lo = max(600, round(avg * 0.8 / 100) * 100)
        hi = round(avg * 1.2 / 100) * 100
        return f'约 {lo}–{hi} 字（全书均章约 {avg} 字）'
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
    ch_idx = chapter_index if chapter_index is not None else _next_chapter_index(j.store)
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
    prev_tail = _previous_accepted_prose_tail(j.store, snap)
    prefs = _wizard_prefs(j)
    outline_length = (book_outline or {}).get('body', {}).get('length_plan', {})
    if prefs.get('length_mode') == 'tiered' and not prefs.get('target_words') and outline_length.get('target_words'):
        prefs = {**prefs, 'target_words': outline_length['target_words']}
    words_hint = _target_words_hint(prefs)
    vol_body = volume_outline['body'] if volume_outline else {}
    pacing_window = _slice_pacing_table(vol_body.get('pacing_table'), ch_idx)
    vol_body_for_prompt = {k: v for k, v in vol_body.items() if k != 'pacing_table'} if vol_body else {}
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
    mats = _step_materials(
        j, 'chapter_card', q_terms, limit=4,
        exclude_opening_only=(ch_idx > 3),
        exclude_ending_only=(not is_ending_chapter),
    )
    usage_rules = step_usage_rules('chapter_card')
    from nw.craft_specs import build_stage_craft_spec_packet
    from nw.world_specs import build_action_world_gate_packet
    craft_specs = _load_craft_specs(j)
    craft_pacing = build_stage_craft_spec_packet('chapter_card', 'chapter', craft_specs)
    craft_world_gate = build_action_world_gate_packet(craft_specs.get('world'), max_chars=260)

    payload = {
        'chapter_index': ch_idx,
        'book_outline': book_outline['body'] if book_outline else {},
        'volume_outline': vol_body_for_prompt,
        **({'craft_pacing_spec': craft_pacing} if craft_pacing else {}),
        **({'craft_world_gate_spec': craft_world_gate} if craft_world_gate else {}),
        **({'volume_pacing_window': pacing_window} if pacing_window else {}),
        'world_cards': [{'id': c['card_id'], **c['body']} for c in worlds],
        'character_cards': [{'id': c['card_id'], **c['body']} for c in chars],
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

    parsed = _run_json_step(
        plan_calls, f'sixstep:chapter_card:{ch_idx}', CHAPTER_CARD_PROMPT, payload,
        validate, 'sixstep-chapter-card-v1', step_id='chapter_card',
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

    pov, scene_chars, new_cast = _chapter_cast(parsed, chars, ch_idx)
    card_specs: list[tuple[str, str, dict]] = []

    new_worlds = parsed.get('new_world_cards')
    for idx, w in enumerate(new_worlds if isinstance(new_worlds, list) else [], 1):
        if isinstance(w, dict) and _nonempty(w.get('title')) and _model_text(w, 'rule', 'limits'):
            wid = _nonempty(w.get('id'), f'world_ch{ch_idx}_{idx}')
            wbody = {'title': _nonempty(w['title']), 'visibility': 'public', 'updated_at_chapter': ch_idx}
            for opt in ('text', 'rule', 'limits', 'locations', 'resources', 'permissions', 'factions_and_hierarchy',
                        'time_and_terminology', 'structural_tension', 'cost'):
                if _nonempty(w.get(opt)):
                    wbody[opt] = _nonempty(w.get(opt))
            if not {'rule', 'limits'} <= wbody.keys():
                wbody['text'] = _model_text(w, 'rule', 'limits')
            card_specs.append((wid, 'world', wbody))

    for cid, c in new_cast:
        cbody = {'name': _nonempty(c['name']), 'visibility': 'public', 'updated_at_chapter': ch_idx}
        for opt in ('text', 'role', 'want', 'character_tier', 'arc_type', 'golden_finger', 'identity_and_appearance',
                    'public_persona', 'appellations', 'fear_and_bottom_line', 'decision_and_bias', 'moral_stance', 'physical_state',
                    'personality', 'emotional_traits', 'world_binding', 'story_function',
                    'situation', 'knowledge_scope', 'ability_limits', 'speech_and_habits', 'memory_anchor', 'ooc_redline',
                    'arc_start', 'arc_direction', 'current_state', 'current_mood', 'voice'):
            if _nonempty(c.get(opt)):
                cbody[opt] = _nonempty(c[opt])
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
    chapter_text = _model_text(parsed, 'chapter_synopsis', 'core_event', 'goal', 'plot_beats')
    ch_body: dict[str, Any] = {
        'title': _nonempty(parsed.get('title'), f'第{ch_idx}章'),
        'goal': _nonempty(parsed.get('goal'), chapter_text),
        'pov': pov,
        'characters': scene_chars,
        'visibility': 'public',
        'updated_at_chapter': ch_idx,
    }
    for opt in ('text', 'consequence', 'inherits_from', 'time_and_span', 'location', 'spatial_anchor', 'core_event', 'chapter_synopsis',
                'key_choice_and_cost', 'emotional_arc', 'arc_beat', 'chapter_payoff', 'knowledge_boundary', 'disclosure_order',
                'reader_gains', 'chapter_hook', 'reader_promise', 'cast_notes'):
        if _nonempty(parsed.get(opt)):
            ch_body[opt] = _nonempty(parsed.get(opt))
    initial_moods = _normalize_initial_moods(parsed.get('character_initial_moods'), chars, new_cast)
    if initial_moods:
        ch_body['character_initial_moods'] = initial_moods
    if 'consequence' not in ch_body:
        ch_body['text'] = chapter_text
    if words_hint:
        ch_body['target_words_hint'] = words_hint
    beats = [b.strip() for b in parsed['plot_beats'] if isinstance(b, str) and b.strip()] if isinstance(parsed.get('plot_beats'), list) else []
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
        if total_scenes > 1:
            if s_idx == 1:
                sc_body['function'] = f'本章第 1/{total_scenes} 场（开篇承接场，收尾自然过渡到下一场）'
            elif s_idx == total_scenes:
                sc_body['function'] = f'本章第 {s_idx}/{total_scenes} 场（转场收束场，承接前场并落稳章尾钩子）'
            else:
                sc_body['function'] = f'本章第 {s_idx}/{total_scenes} 场（中段转场推进场）'
        for key, chapter_key in (('entering_state', 'inherits_from'), ('conflict', 'core_event'),
                                 ('choice', 'key_choice_and_cost'), ('planned_result', 'consequence')):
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
        if ch_body.get('disclosure_order'):
            sc_body['disclosure_order'] = ch_body['disclosure_order']
        synopsis = ch_body.get('chapter_synopsis') or ch_body.get('text')
        if synopsis and synopsis != sc_body['goal']:
            sc_body['chapter_synopsis'] = synopsis
        if ch_body.get('plot_beats'):
            sc_body['plot_beats'] = list(ch_body['plot_beats'])
        if ch_body.get('emotional_arc'):
            sc_body['emotional_arc'] = ch_body['emotional_arc']
        if ch_body.get('arc_beat'):
            sc_body['arc_beat'] = ch_body['arc_beat']
        if ch_body.get('chapter_payoff'):
            sc_body['chapter_payoff'] = ch_body['chapter_payoff']
        if ch_body.get('reader_gains'):
            sc_body['reader_gains'] = ch_body['reader_gains']
        if ch_body.get('chapter_hook') and s_idx == total_scenes:
            sc_body['chapter_hook'] = ch_body['chapter_hook']
        if ch_body.get('character_initial_moods'):
            sc_body['character_initial_moods'] = dict(ch_body['character_initial_moods'])
        if ch_body.get('target_words_hint'):
            sc_body['target_words_hint'] = ch_body['target_words_hint']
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
        book_card = run_book_outline(calls, decide, direction_review=direction_review)
        story_cards = run_story_cards(calls, book_card)
        vol_card = run_volume_outline(calls, book_card, volume_index=1)
        ch_card, chapters_out = run_chapter_card(calls, decide, chapter_index=1, confirm_chapter_card=False)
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

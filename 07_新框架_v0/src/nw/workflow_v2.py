"""Six-step readable-design-doc workflow engine.

Replaces the mandatory 14-stage action-design / action-selection / receipt-proof
pipeline on the normal novel-writing path with six readable, model-friendly steps:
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
from nw.story_models import CardRef, StateHead
from nw.story_state import baseline_for, current_head, replay, revision_state, selected_operations, write_revision
from nw.task_models import InputManifest, TaskRequest, canonical, content_sha256
from nw.tasks import freeze_manifest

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


def _active_cards(store: Store, branch: str) -> list[dict]:
    head = current_head(store, branch) if store.managed_story() else None
    if head is None:
        return []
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
    j = calls.journal
    done = j.latest(step_key)
    if done and done['status'] == 'DONE' and isinstance(done.get('output'), dict) and 'parsed' in done['output']:
        if not _is_plan_kb_query(done['output']['parsed']):
            return done['output']['parsed']

    messages: list[dict[str, str]] = [
        {'role': 'system', 'content': prompt + _PLAN_KB_HINT},
        {'role': 'user', 'content': canonical(user_payload)},
    ]

    for lookup_round in range(max_kb_lookups + 1):
        round_key = step_key if lookup_round == 0 else f'{step_key}:kb{lookup_round}'
        allow_lookup = bool(step_id) and lookup_round < max_kb_lookups

        def _round_validate(data: dict, _allow: bool = allow_lookup) -> None:
            if _allow and _is_plan_kb_query(data):
                return
            validate(data)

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

        q = str(parsed['kb_query']).strip()
        hint = str(parsed.get('hint') or '').strip()
        from nw.step_materials_reader import retrieve_step_materials
        items = retrieve_step_materials(
            j.store.directory.parent,
            step_id,
            q,
            functional_hint=hint,
            limit=4,
            test_mode=j.store.test_mode,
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


def _commit_cards_to_branch(
    store: Store,
    branch: str,
    card_specs: list[tuple[str, str, dict]],
    reason: str,
    *,
    chapter_materialization: dict | None = None,
    proposal_tag: str = 'sixstep',
) -> tuple[StateHead, list[dict], list[dict]]:
    """Persist new/updated readable cards and advance the branch revision atomically."""
    head = current_head(store, branch)
    snap = revision_state(store, head)
    settings = list(snap['settings'])
    approvals: list[dict] = []
    saved_cards: list[dict] = []
    chapters_out: list[dict] = []

    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        for card_id, kind, raw_body in card_specs:
            body = _body(kind, raw_body)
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

        snap['settings'] = settings
        next_head = StateHead(head.branch_id, head.revision + 1)
        commit_id = f'{proposal_tag}:{uuid4().hex[:12]}'
        payload = {'approvals': approvals, 'chapters': chapters_out, 'workflow': WORKFLOW_POLICY}
        write_revision(store, next_head, head.revision, commit_id, content_sha256(payload), snap)

    return next_head, saved_cards, chapters_out


# ── Step 1: 定方向、写书纲 ─────────────────────────────────────────────────

BOOK_OUTLINE_PROMPT = (
    '你是资深小说总策划。根据作者构想、硬约束与已选方向（如有），写一份可直接阅读的《书纲》。'
    '只输出 JSON 对象，包含字段：'
    'title（书名）、core_selling_point（核心卖点与差异化看点）、reader_promise（读者核心期待）、'
    'protagonist_want（主角想得到什么）、conflict（主要冲突）、antagonist_force（核心对立面/反派或制度阻力及其合理动机）、'
    'resistance（主要阻力）、opening_hook（开篇切入点与前几章如何立住矛盾；坚持“由小及大”且降低阅读门槛：严禁开局上帝视角铺宏大背景、神仙下棋或堆说明书式设定，一次只让读者消化一个核心困境，最快建立第一次期待）、choice（核心抉择，须符合大众基本生存与人性逻辑，杜绝强行降智或莫名装清高）、'
    'key_turns（关键转折）、cost（主角要付的代价）、consequence（后果）、'
    'ending_direction（结局走向）、ending_echo（结尾要回应什么）、'
    'world_and_cast_needs（给第2步的设计前提：为了让本故事成立，世界观必须具备哪几条硬规则、必须设计哪些关键人物）、'
    'golden_finger（可选，仅网文有金手指/系统/异能/先知/随身法宝时填写：核心作用、触发条件、硬限制/冷却/代价与防滥用边界；无金手指题材留空）、'
    'single_volume（布尔值：若是单卷短篇且本纲已交代完整则为 true，多卷长篇为 false）。'
    '如输入含 wizard_preferences 或 step_materials（本步绑定的题材/结构参考资料），请结合本作实际需要吸收适用要点，'
    '不要照搬无关模板，也不要在书纲正文里出现资料编号或内部术语。用清晰、克制、可读的中文写作。'
)


def _validate_book_outline(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError('书纲必须是 JSON 对象')
    for k in ('title', 'protagonist_want', 'conflict', 'cost', 'ending_direction'):
        if not _nonempty(data.get(k)):
            raise ValueError(f'书纲缺少必填字段：{k}')


def _wizard_prefs(journal: Journal) -> dict[str, Any]:
    gov = journal.request.get('governance_inputs') or {}
    prefs = gov.get('wizard_preferences')
    return dict(prefs) if isinstance(prefs, dict) else {}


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
    from nw.step_materials_reader import retrieve_step_materials
    extra = (4 if exclude_opening_only else 0) + (4 if exclude_ending_only else 0)
    items = retrieve_step_materials(
        journal.store.directory.parent,
        step_id,
        query_text,
        exclude_filenames=exclude_filenames,
        limit=limit + extra,
        test_mode=journal.store.test_mode,
    )
    if exclude_opening_only:
        items = [it for it in items if not _is_opening_only_material(it)]
    if exclude_ending_only:
        items = [it for it in items if not _is_ending_only_material(it)]
    return items[:limit]


def _step_usage_rules(journal: Journal, step_id: str) -> list[str]:
    from nw.step_materials_reader import read_step_manifest
    from nw.materials.step_organizer import load_rules
    manifest = read_step_manifest(journal.store.directory.parent, step_id, test_mode=journal.store.test_mode)
    if manifest and manifest.get('usage_rules'):
        return list(manifest['usage_rules'])
    try:
        rules = load_rules()
        step = next((s for s in rules.get('steps', []) if s.get('step_id') == step_id), None)
        if step and step.get('usage_rules'):
            return list(step['usage_rules'])
    except Exception:
        pass
    return []


def run_book_outline(calls: JobCalls, decide: Callable, *, direction_review: bool = False) -> dict:
    j = calls.journal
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
    usage_rules = _step_usage_rules(j, 'book_outline')
    from nw.craft_specs import build_direction_specs_summary, build_stage_craft_spec_packet
    craft_specs = _load_craft_specs(j)
    craft_plot = build_stage_craft_spec_packet('plot_design', 'book', craft_specs)
    craft_summary = build_direction_specs_summary(craft_specs)
    payload = {
        'brief': {'text': brief.text, 'constraints': brief.constraints},
        'approved_direction': approved_direction,
        **({'wizard_preferences': prefs} if prefs else {}),
        **({'craft_specs_summary': craft_summary} if craft_summary else {}),
        **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
        **({'step_usage_rules': usage_rules} if usage_rules else {}),
        **({'step_materials': mats} if mats else {}),
    }
    parsed = _run_json_step(
        plan_calls, 'sixstep:book_outline', BOOK_OUTLINE_PROMPT, payload,
        _validate_book_outline, 'sixstep-book-outline-v1', step_id='book_outline',
    )
    body = {
        'title': _nonempty(parsed.get('title'), j.store.project().name),
        'reader_promise': _nonempty(parsed.get('reader_promise'), '清晰兑现核心冲突与代价'),
        'protagonist_want': _nonempty(parsed.get('protagonist_want')),
        'conflict': _nonempty(parsed.get('conflict')),
        'resistance': _nonempty(parsed.get('resistance'), parsed.get('antagonist_force') or parsed.get('conflict')),
        'choice': _nonempty(parsed.get('choice'), '主角必须作出不可逆抉择'),
        'key_turns': _nonempty(parsed.get('key_turns'), parsed.get('choice')),
        'cost': _nonempty(parsed.get('cost')),
        'consequence': _nonempty(parsed.get('consequence'), parsed.get('cost')),
        'ending_direction': _nonempty(parsed.get('ending_direction')),
        'ending_echo': _nonempty(parsed.get('ending_echo'), parsed.get('ending_direction')),
        'single_volume': bool(parsed.get('single_volume', False)),
        'visibility': 'public',
    }
    for opt in ('core_selling_point', 'antagonist_force', 'opening_hook', 'world_and_cast_needs', 'golden_finger'):
        if _nonempty(parsed.get(opt)):
            body[opt] = _nonempty(parsed.get(opt))
    next_head, saved, _ = _commit_cards_to_branch(
        j.store, j.head.branch_id, [('book_outline', 'plot', body)],
        '六步流程 · 步骤1：书纲定稿', proposal_tag='sixstep-book',
    )
    j.head = next_head
    return saved[0]


# ── Step 2: 建世界卡和人物卡 ───────────────────────────────────────────────

STORY_CARDS_PROMPT = (
    '你是资深小说设定与人设策划。严格围绕《书纲》及其 world_and_cast_needs，建立简短、立体、可直接给写作模型阅读的世界卡和人物卡。\n'
    '规则：\n'
    '1. 世界卡只收会影响故事选择的规则（rule：玄幻/仙侠/武侠/科幻/异能等超凡题材须写清力量体系的等级划分、战力上限、获取/晋升方式与使用代价防战力崩坏；现实题材写制度与生活硬规则）、硬限制（limits）、'
    '地点（locations）、资源与交易/关键道具限制（resources）、权限（permissions）、'
    '势力格局与阶层划分（factions_and_hierarchy）、时代历法/昼夜节律与专有术语（time_and_terminology）'
    '与结构性矛盾（structural_tension：无主角时仍在运转的制度或利益矛盾），不要写无关百科。\n'
    '2. 人物卡按 A/B/C 三级分层建卡（C级一次性路人如店小二/门卫严禁建卡，只在章节卡 cast_notes 一句话带过）：\n'
    '   - character_tier：A级核心人物填 "core"（主角/核心反派/核心情感线与宿敌，通常2–5人：全量立体塑造 + 必须配 3–5 阶段 arc_milestones 活弧光进度）；'
    'B级常驻配角填 "supporting"（1个鲜明记忆点 + 1处小反差 + 利益立场与不对称关系，不强求复杂弧光表）。\n'
    '   - 严禁用“病娇/疯批/高冷/美强惨/腹黑”等扁平标签敷衍人设；核心人物需在外在面具与内在性格/习惯之间做出真实反差，设计1个能与后续剧情呼应的记忆点（标志小动作/物件/口头禅），并保留适度留白不把全部身世一次写死。\n'
    '   - identity_and_appearance（年龄、职业/社会身份、辨识度外貌或标志细节）\n'
    '   - public_persona（外在人设/面具：别人眼里的他是什么样）\n'
    '   - want（核心欲望）与 fear_and_bottom_line（内在软肋、最怕失去什么与底线）\n'
    '   - personality（性格特点）与 emotional_traits（情绪特点与应激反应）\n'
    '   - decision_and_bias（认知偏差与决策风格：惯性误判与作选择的方式）\n'
    '   - moral_stance（道德立场与破戒妥协条件）与 physical_state（当前身体/伤病/精力状态及日常节律）\n'
    '   - world_binding（与世界卡的绑定：处在什么规则/权限/资源位置、受哪条世界限制）\n'
    '   - story_function（剧情功能绑定：为本书哪条冲突、阻力、信息或镜像服务；无剧情功能不建卡）\n'
    '   - situation（当前处境）、knowledge_scope（知情范围）、ability_limits（能力与权限限制）、golden_finger（可选：若该角色持有金手指，写清作用、触发条件、硬限制/冷却/代价与防滥用边界；无则留空）、'
    'speech_and_habits（说话与行为习惯——写这个人的特点，不写具体某场动作脚本）、'
    'arc_start（弧光起点与内在矛盾）、arc_direction（可能走向）、'
    'arc_type（仅 core 核心人物必填，须对照角色设计选择：positive[正向成长弧：适合初始带认知执念/创伤的主角或关键成长配角]、'
    'negative[负向堕落弧：适合有合理苦衷的核心反派、渐行渐远的挚友或悲剧宿敌，道德底线逐步失守]、'
    'flat[平坦坚守弧：适合信念已成型的宗师/老刑警/复仇者/杀伐果断主角，高压代价下死守真相X并反向改变他人与世界]）、'
    'arc_milestones（仅 core 核心人物填 3–5 阶段递进弧光数组，严禁写空泛的“懦弱变勇敢/我要变强”，必须落到实操链条：'
    '正向/负向弧遵循「初始信念X → 具体欲望Y → 封死退路的递进压力W → 反复选A → 怀疑A → 两难中选B并付出不可逆代价C → 最终坚信Z」；'
    '平坦弧遵循「坚守真相X → 递进高压与两难诱惑 → 宁付不可逆代价也不背叛X → 反向改变他人/规则」；每项含 stage、trigger[压力与两难触发条件]、status[首项 active，其余 planned]）、'
    'asymmetric_relations（人物关系数组，每项含 target_id、target_name、attitude、trust、knows_about_target，显式保留双向不对称认知）。\n'
    '只输出 JSON 对象：{"world_cards": [{"id": "w_...", "title": "...", "rule": "...", "limits": "...", '
    '"locations": "...", "resources": "...", "permissions": "...", "factions_and_hierarchy": "...", '
    '"time_and_terminology": "...", "structural_tension": "..."}], '
    '"character_cards": [{"id": "c_...", "character_tier": "core或supporting", "arc_type": "positive或negative或flat", "name": "...", "role": "...", "identity_and_appearance": "...", '
    '"public_persona": "...", "want": "...", "fear_and_bottom_line": "...", "personality": "...", '
    '"emotional_traits": "...", "decision_and_bias": "...", "moral_stance": "...", "physical_state": "...", '
    '"world_binding": "...", "story_function": "...", "situation": "...", '
    '"knowledge_scope": "...", "ability_limits": "...", "speech_and_habits": "...", '
    '"arc_start": "...", "arc_direction": "...", '
    '"arc_milestones": [{"stage": "起点执念", "trigger": "...", "status": "active"}], "asymmetric_relations": [...]}]}。'
)


def _validate_story_cards(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError('设定卡输出必须是 JSON 对象')
    chars = data.get('character_cards')
    if not isinstance(chars, list) or not chars:
        raise ValueError('至少需要建立一张人物卡')
    for c in chars:
        if not isinstance(c, dict) or not _nonempty(c.get('name')) or not _nonempty(c.get('want')):
            raise ValueError('每张人物卡必须包含 name 和 want')


def run_story_cards(calls: JobCalls, book_outline: dict) -> list[dict]:
    j = calls.journal
    plan_calls = calls.for_stage('plan')
    brief = j.store.briefs()[-1]
    existing = _active_cards(j.store, j.head.branch_id)
    prefs = _wizard_prefs(j)
    q_terms = ' '.join([
        str(book_outline['body'].get('conflict') or ''),
        str(book_outline['body'].get('protagonist_want') or ''),
        ' '.join(str(x) for x in (prefs.get('world_ids') or ())),
        ' '.join(str(x) for x in (prefs.get('character_ids') or ())),
    ])
    mats = _step_materials(j, 'story_cards', q_terms, limit=5)
    usage_rules = _step_usage_rules(j, 'story_cards')
    from nw.craft_specs import build_stage_craft_spec_packet
    craft_specs = _load_craft_specs(j)
    craft_world = build_stage_craft_spec_packet('world_design', 'book', craft_specs)
    craft_cast = build_stage_craft_spec_packet('character_design', 'book', craft_specs)
    craft_rels = build_stage_craft_spec_packet('static_relations', 'book', craft_specs)
    payload = {
        'brief': {'text': brief.text, 'constraints': brief.constraints},
        'book_outline': book_outline['body'],
        'existing_cards': [{'card_id': c['card_id'], 'kind': c['kind'], 'body': c['body']} for c in existing],
        **({'wizard_preferences': prefs} if prefs else {}),
        **({'craft_world_spec': craft_world} if craft_world else {}),
        **({'craft_cast_spec': craft_cast} if craft_cast else {}),
        **({'craft_relations_spec': craft_rels} if craft_rels else {}),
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
        body = {
            'title': _nonempty(w.get('title'), f'世界规则 {idx}'),
            'rule': _nonempty(w.get('rule'), '见具体规则'),
            'limits': _nonempty(w.get('limits'), '不得越过既有权限与资源边界'),
            'visibility': 'public',
            'updated_at_chapter': 0,
        }
        for opt in ('locations', 'resources', 'permissions', 'factions_and_hierarchy',
                    'time_and_terminology', 'structural_tension', 'cost', 'history'):
            if _nonempty(w.get(opt)):
                body[opt] = _nonempty(w.get(opt))
        specs.append((cid, 'world', body))

    for idx, c in enumerate(parsed.get('character_cards') or [], 1):
        cid = _nonempty(c.get('id'), f'char_{idx}')
        body: dict[str, Any] = {
            'name': _nonempty(c.get('name')),
            'role': _nonempty(c.get('role'), '主要人物'),
            'want': _nonempty(c.get('want')),
            'visibility': 'public',
            'updated_at_chapter': 0,
        }
        for opt in ('character_tier', 'arc_type', 'golden_finger', 'identity_and_appearance', 'public_persona', 'fear_and_bottom_line',
                    'world_binding', 'story_function',
                    'decision_and_bias', 'moral_stance', 'physical_state',
                    'personality', 'emotional_traits', 'situation', 'knowledge_scope', 'ability_limits',
                    'speech_and_habits', 'arc_start', 'arc_direction', 'voice', 'behavior', 'boundaries'):
            if _nonempty(c.get(opt)):
                body[opt] = _nonempty(c.get(opt))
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
                        'attitude': _nonempty(r.get('attitude')),
                        'trust': _nonempty(r.get('trust')),
                        'knows_about_target': _nonempty(r.get('knows_about_target')),
                        'updated_at_chapter': 0,
                    })
            if cleaned_rels:
                body['asymmetric_relations'] = cleaned_rels
        specs.append((cid, 'character', body))

    next_head, saved, _ = _commit_cards_to_branch(
        j.store, j.head.branch_id, specs,
        '六步流程 · 步骤2：世界卡与人物卡定稿', proposal_tag='sixstep-cards',
    )
    j.head = next_head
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
                    full_truth=_nonempty(body.get('limits') or body.get('structural_tension'))[:360],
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
    '你是资深小说分卷策划。根据《书纲》、已有世界卡/人物卡与剧情节奏基座（craft_plot_pacing_spec，如有），写一份可直接阅读的本卷《卷纲》。'
    '写清：本卷起手局面（opening_situation，第1卷须坚持“由小及大”，从身边具体困境切入禁宏大说教）、本卷目标（goal）、本卷核心对手/阻力（volume_antagonist）、'
    '经过哪些关键选择（key_choices，须符合大众基本生存与人性逻辑，杜绝强行降智；并安排由前期利己/现实逻辑认同向中后期双向情感回报递进的关系线）、核心转折（turn）、到卷末局面怎样改变（ending_shift，须体现主角显性资产/势力/地位/人脉/物证或情感羁绊的持续累积，严禁每卷打完清零重置）、'
    '本卷埋设/推进/回收的伏笔安排（volume_promises）、本卷总体推进概要（chapter_outline_summary）、'
    '可供第4步逐章领取的粗纲推进列表（chapter_roadmap：字符串数组，每项简述一章的核心推进任务），'
    '以及持久化保存的《卷级节奏表》（pacing_table：数组，按单章或2–3章区间编排结构性节奏槽位，每项含 '
    'chapter_range、tension_level[轻/中/重/爆发，保持刺激强度时高时低防麻木]、beat_role[如破局/蓄势/升级/代价反转/喘息埋钩/卷末高潮]、'
    'promise_slot[伏笔埋收位与超预期衍生收获位，避免“发工资式”千篇一律的机械回报]、hook_direction[章末钩子方向]；只定节奏波峰波谷与功能槽位，不写死具体对白细节）。'
    '只输出 JSON 对象：{"title": "...", "opening_situation": "...", "goal": "...", "volume_antagonist": "...", '
    '"key_choices": "...", "turn": "...", "ending_shift": "...", "volume_promises": "...", '
    '"chapter_outline_summary": "...", "chapter_roadmap": ["第1章：...", "第2章：..."], '
    '"pacing_table": [{"chapter_range": "第1章", "tension_level": "中", "beat_role": "破局立矛盾", '
    '"promise_slot": "...", "hook_direction": "..."}]}。'
)


def _validate_volume_outline(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError('卷纲必须是 JSON 对象')
    for k in ('title', 'goal', 'turn'):
        if not _nonempty(data.get(k)):
            raise ValueError(f'卷纲缺少必填字段：{k}')


def run_volume_outline(calls: JobCalls, book_outline: dict, *, volume_index: int = 1) -> dict:
    j = calls.journal
    book_body = book_outline['body']
    vol_id = f'volume_{volume_index}'

    # Single-volume short works whose book outline is already complete reuse it directly (0 LLM calls).
    if volume_index == 1 and book_body.get('single_volume') is True:
        roadmap = [x for x in (
            f"开篇：{book_body.get('opening_hook')}" if book_body.get('opening_hook') else '',
            f"转折：{book_body.get('key_turns')}" if book_body.get('key_turns') else '',
            f"收束：{book_body.get('ending_direction')}" if book_body.get('ending_direction') else '',
        ) if x]
        default_pacing = _normalize_pacing_table([
            {
                'chapter_range': '第1章',
                'tension_level': '中',
                'beat_role': '开篇破局',
                'promise_slot': _nonempty(book_body.get('opening_hook'), '立住核心冲突与疑点'),
                'hook_direction': '章末留出推进疑点或迫近代价',
            },
            {
                'chapter_range': '第2章',
                'tension_level': '重',
                'beat_role': '升级与关键抉择',
                'promise_slot': _nonempty(book_body.get('key_turns'), '推进核心矛盾并付出代价'),
                'hook_direction': '抉择后果显现，逼近终局摊牌',
            },
            {
                'chapter_range': '第3章',
                'tension_level': '爆发',
                'beat_role': '收束与回应',
                'promise_slot': _nonempty(book_body.get('ending_echo'), '回收前文伏笔并回应主题'),
                'hook_direction': '落定余韵',
            },
        ])
        body: dict[str, Any] = {
            'title': f"第一卷 · {book_body.get('title', '全卷')}",
            'opening_situation': _nonempty(book_body.get('opening_hook') or book_body.get('conflict'), '沿用书纲开局'),
            'goal': _nonempty(book_body.get('protagonist_want'), '沿用书纲主目标'),
            'key_choices': _nonempty(book_body.get('choice'), '沿用书纲核心抉择'),
            'turn': _nonempty(book_body.get('key_turns'), book_body.get('choice', '沿用书纲转折')),
            'ending_shift': _nonempty(book_body.get('ending_direction'), '沿用书纲结局'),
            'reused_from_book': True,
            'pacing_table': default_pacing,
            'visibility': 'public',
        }
        if _nonempty(book_body.get('antagonist_force')):
            body['volume_antagonist'] = _nonempty(book_body.get('antagonist_force'))
        if roadmap:
            body['chapter_roadmap'] = roadmap
        next_head, saved, _ = _commit_cards_to_branch(
            j.store, j.head.branch_id, [(vol_id, 'volume', body)],
            '六步流程 · 步骤3：单卷直接沿用书纲', proposal_tag='sixstep-vol-reuse',
        )
        j.head = next_head
        return saved[0]

    plan_calls = calls.for_stage('plan')
    active = _active_cards(j.store, j.head.branch_id)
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
    usage_rules = _step_usage_rules(j, 'volume_outline')
    from nw.craft_specs import build_stage_craft_spec_packet
    craft_specs = _load_craft_specs(j)
    craft_plot = build_stage_craft_spec_packet('plot_design', 'volume', craft_specs)
    payload = {
        'volume_index': volume_index,
        'book_outline': book_body,
        'world_cards': [c['body'] for c in active if c['kind'] == 'world'],
        'character_cards': [{'id': c['card_id'], **c['body']} for c in active if c['kind'] == 'character'],
        **({'wizard_preferences': prefs} if prefs else {}),
        **({'craft_plot_pacing_spec': craft_plot} if craft_plot else {}),
        **({'step_usage_rules': usage_rules} if usage_rules else {}),
        **({'step_materials': mats} if mats else {}),
    }
    parsed = _run_json_step(
        plan_calls, f'sixstep:volume_outline:{volume_index}', VOLUME_OUTLINE_PROMPT, payload,
        _validate_volume_outline, 'sixstep-volume-outline-v1', step_id='volume_outline',
    )
    body = {
        'title': _nonempty(parsed.get('title'), f'第{volume_index}卷'),
        'goal': _nonempty(parsed.get('goal')),
        'turn': _nonempty(parsed.get('turn')),
        'visibility': 'public',
    }
    for opt in ('opening_situation', 'volume_antagonist', 'key_choices', 'ending_shift',
                'volume_promises', 'chapter_outline_summary', 'ending_direction'):
        if _nonempty(parsed.get(opt)):
            body[opt] = _nonempty(parsed.get(opt))
    if isinstance(parsed.get('chapter_roadmap'), list):
        rm = [str(x).strip() for x in parsed['chapter_roadmap'] if str(x).strip()]
        if rm:
            body['chapter_roadmap'] = rm
    pt = _normalize_pacing_table(parsed.get('pacing_table'))
    if pt:
        body['pacing_table'] = pt
    next_head, saved, _ = _commit_cards_to_branch(
        j.store, j.head.branch_id, [(vol_id, 'volume', body)],
        f'六步流程 · 步骤3：第{volume_index}卷卷纲定稿', proposal_tag='sixstep-vol',
    )
    j.head = next_head
    return saved[0]


# ── Step 4: 写章节卡（通过后直进写正文） ──────────────────────────────────

CHAPTER_CARD_PROMPT = (
    '你是资深小说章节策划。根据书纲、卷纲、最新人物卡/世界卡、待回收伏笔和上一章实际定稿进展，为本章写一份简明、可直接指导写手的《章节卡（章细纲）》。\n'
    '必填与核心要素：\n'
    '- title（章名）、inherits_from（承接上章实际后果与开场局面）、time_and_span（本章故事时间：昼夜/日期/距上章经过多久，保持真实时间流逝与作息）、'
    'location（本章主场景地点与空间约束）、pov（视角人物 ID）、characters（出场人物 ID 列表）、cast_notes（本章人物分工）\n'
    '- core_event（一句话核心事件）、chapter_synopsis（本章模糊剧情梗概：100–200字写清整章来龙去脉）\n'
    '- plot_beats（3–5 条简明推进脉络数组：开场承接 → 遇阻升级 → 博弈/转折 → 抉择与代价 → 章末收束留钩；只定因果走势，不定死具体动作与对白）\n'
    '- goal（本章目标）、key_choice_and_cost（关键选择、权限与代价）、consequence（后果）、'
    'emotional_arc（本章整体情绪节奏走向）、arc_beat（可选：若本章触发 active_character_arcs 中某核心人物的当前弧光阶段，写清角色名/ID与具体动摇或转折落点；必须由逐步封死退路的压力、两难选择与不可逆代价驱动，严禁廉价嘴遁或突然洗白，否则留空）、'
    'knowledge_boundary（知情边界：此刻谁知道什么、不知道什么）、'
    'reader_gains（读者新知）、chapter_hook（章末留下什么）。\n'
    '重要原则：\n'
    '1. 普通动作、对白、句式和具体情绪表演留给正文写手落笔决定，不要写逐动作剧本。\n'
    '2. 角色分布控制：每章控制合适的出场人数（通常 2–5 位有戏份角色），优先复用已有角色；只有承担明确剧情/阻力/信息/见证功能时才引入新角色，并在 cast_notes 中简述本章人物分工。\n'
    '3. 默认整章单场（scene_splits 为空数组）；确有明显时空或视角切换时，才在 scene_splits 中列出每场简短说明。\n'
    '4. 逻辑认同、反差呼应与开局切口：主角在绝境、饥寒、生死或利益抉择时必须符合大众基本生存逻辑，杜绝莫名装清高或强行降智；'
    '在 plot_beats 中自然呼应人物卡的反差与记忆点，新增配角（new_character_cards）同样严禁扁平标签并保留留白；第 1–3 章坚持“由小及大”，从身边具体困境直接入戏，禁宏大背景说教。\n'
    '5. 视角占比、追读粘性与情感递进：单章以主人物视角为核心（≥70%），情绪渲染须在人物视角内完成，禁频繁切上帝视角斩断代入；'
    '前3章禁说明书式堆设定，让读者零费力入戏；reader_gains 追求超预期/多变收获（拒绝“发工资式”机械固定回报）并体现主角资产、地位、人脉、物证或情感羁绊的持续累积（不重置）；关键关系线逐步铺垫真实双向情感回报。\n'
    '只输出 JSON 对象：{"title": "...", "inherits_from": "...", "time_and_span": "...", "location": "...", '
    '"pov": "char_id", "characters": ["char_id", ...], '
    '"cast_notes": "...", "core_event": "...", "chapter_synopsis": "...", "plot_beats": ["1. ...", "2. ...", "3. ..."], '
    '"goal": "...", "key_choice_and_cost": "...", "consequence": "...", "emotional_arc": "...", "arc_beat": "", '
    '"knowledge_boundary": "...", "reader_gains": "...", "chapter_hook": "...", '
    '"scene_splits": [], "new_world_cards": [], "new_character_cards": [], "new_promises": []}。'
    '如输入含 craft_pacing_spec（单章节奏基座）、volume_pacing_window（卷级节奏表切片：前两章实际进展、本章目标张力与节奏槽位、后两章衔接预告）、'
    'cast_appearance_recency（各重要人物上次出场章号，防冷落配角）、step_materials（本步参考资料）、'
    'previous_prose_tail（上章实际定稿尾段）或 active_promises（待回收伏笔），请精准贴合并自然承接，不要照搬资料编号。'
)


def _validate_chapter_card(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError('章节卡必须是 JSON 对象')
    for k in ('title', 'pov', 'core_event', 'goal', 'consequence'):
        if not _nonempty(data.get(k)):
            raise ValueError(f'章节卡缺少必填字段：{k}')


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
    plan_calls = calls.for_stage('plan')
    ch_idx = chapter_index if chapter_index is not None else _next_chapter_index(j.store)
    active = _active_cards(j.store, j.head.branch_id)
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
    usage_rules = _step_usage_rules(j, 'chapter_card')
    from nw.craft_specs import build_stage_craft_spec_packet
    craft_specs = _load_craft_specs(j)
    craft_pacing = build_stage_craft_spec_packet('scene_design', 'chapter', craft_specs)

    payload = {
        'chapter_index': ch_idx,
        'book_outline': book_outline['body'] if book_outline else {},
        'volume_outline': vol_body_for_prompt,
        **({'craft_pacing_spec': craft_pacing} if craft_pacing else {}),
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
        **({'step_usage_rules': usage_rules} if usage_rules else {}),
        **({'step_materials': mats} if mats else {}),
    }
    parsed = _run_json_step(
        plan_calls, f'sixstep:chapter_card:{ch_idx}', CHAPTER_CARD_PROMPT, payload,
        _validate_chapter_card, 'sixstep-chapter-card-v1', step_id='chapter_card',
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

    # Resolve POV and characters safely against existing + newly introduced characters.
    known_char_ids = {c['card_id'] for c in chars}
    card_specs: list[tuple[str, str, dict]] = []

    for idx, w in enumerate(parsed.get('new_world_cards') or [], 1):
        if isinstance(w, dict) and _nonempty(w.get('title')) and _nonempty(w.get('rule')):
            wid = _nonempty(w.get('id'), f'world_ch{ch_idx}_{idx}')
            wbody = {
                'title': _nonempty(w.get('title')),
                'rule': _nonempty(w.get('rule')),
                'limits': _nonempty(w.get('limits'), '不得违背既有设定'),
                'visibility': 'public',
                'updated_at_chapter': ch_idx,
            }
            for opt in ('locations', 'resources', 'permissions', 'factions_and_hierarchy',
                        'time_and_terminology', 'structural_tension', 'cost'):
                if _nonempty(w.get(opt)):
                    wbody[opt] = _nonempty(w.get(opt))
            card_specs.append((wid, 'world', wbody))

    for idx, c in enumerate(parsed.get('new_character_cards') or [], 1):
        if isinstance(c, dict) and _nonempty(c.get('name')) and _nonempty(c.get('want')):
            cid = _nonempty(c.get('id'), f'char_ch{ch_idx}_{idx}')
            cbody = {
                'name': _nonempty(c.get('name')),
                'role': _nonempty(c.get('role'), '出场人物'),
                'want': _nonempty(c.get('want')),
                'visibility': 'public',
                'updated_at_chapter': ch_idx,
            }
            for opt in ('character_tier', 'arc_type', 'golden_finger', 'identity_and_appearance', 'public_persona', 'fear_and_bottom_line',
                        'decision_and_bias', 'moral_stance', 'physical_state',
                        'personality', 'emotional_traits', 'world_binding', 'story_function',
                        'situation', 'knowledge_scope', 'ability_limits', 'speech_and_habits',
                        'arc_start', 'arc_direction', 'voice'):
                if _nonempty(c.get(opt)):
                    cbody[opt] = _nonempty(c.get(opt))
            arcs = _normalize_arc_milestones(c.get('arc_milestones'))
            if arcs:
                cbody['arc_milestones'] = arcs
            card_specs.append((cid, 'character', cbody))
            known_char_ids.add(cid)

    for idx, p in enumerate(parsed.get('new_promises') or [], 1):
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

    pov = _nonempty(parsed.get('pov'))
    if pov not in known_char_ids and known_char_ids:
        # Fallback to matching by character name, or first character card.
        by_name = {c['body'].get('name'): c['card_id'] for c in chars}
        pov = by_name.get(pov, next(iter(sorted(known_char_ids))))

    raw_chars = parsed.get('characters') if isinstance(parsed.get('characters'), list) else []
    scene_chars = [cid for cid in raw_chars if isinstance(cid, str) and cid in known_char_ids]
    if pov and pov not in scene_chars:
        scene_chars.insert(0, pov)
    if not scene_chars and known_char_ids:
        scene_chars = [next(iter(sorted(known_char_ids)))]

    ch_card_id = f'chapter_{ch_idx}'
    ch_body: dict[str, Any] = {
        'title': _nonempty(parsed.get('title'), f'第{ch_idx}章'),
        'goal': _nonempty(parsed.get('goal')),
        'consequence': _nonempty(parsed.get('consequence')),
        'pov': pov,
        'characters': scene_chars,
        'visibility': 'public',
        'updated_at_chapter': ch_idx,
    }
    for opt in ('inherits_from', 'time_and_span', 'location', 'core_event', 'chapter_synopsis',
                'key_choice_and_cost', 'emotional_arc', 'arc_beat', 'knowledge_boundary', 'reader_gains',
                'chapter_hook', 'reader_promise', 'cast_notes'):
        if _nonempty(parsed.get(opt)):
            ch_body[opt] = _nonempty(parsed.get(opt))
    if words_hint:
        ch_body['target_words_hint'] = words_hint
    beats = [str(b).strip() for b in (parsed.get('plot_beats') or []) if str(b).strip()]
    if beats:
        ch_body['plot_beats'] = beats
    splits = [str(s).strip() for s in (parsed.get('scene_splits') or []) if str(s).strip()]
    if len(splits) > 1:
        ch_body['scene_splits'] = splits
    card_specs.append((ch_card_id, 'chapter', ch_body))

    # Materialize 1 scene by default; only split when explicit scene_splits > 1.
    scene_entries_for_mat: list[dict] = []
    base_order = _next_story_order(j.store)
    effective_splits = splits if len(splits) > 1 else [ch_body.get('core_event') or ch_body['goal']]
    for s_idx, split_desc in enumerate(effective_splits, 1):
        sc_card_id = f'scene_ch{ch_idx}_{s_idx}'
        sc_title = f"{ch_body['title']}" if len(effective_splits) == 1 else f"{ch_body['title']} · 场{s_idx}"
        sc_body: dict[str, Any] = {
            'title': sc_title,
            'goal': split_desc if len(effective_splits) > 1 else ch_body['goal'],
            'pov': pov,
            'characters': scene_chars,
            'character_goals': {cid: (ch_body['goal'] if cid == pov else '按人物卡动机与现场自然应对') for cid in scene_chars},
            'entering_state': ch_body.get('inherits_from') or '承接前情自然进入本章',
            'conflict': ch_body.get('core_event') or ch_body['goal'],
            'choice': ch_body.get('key_choice_and_cost') or ch_body['goal'],
            'planned_result': ch_body['consequence'],
            'allowed_disclosure': ch_body.get('knowledge_boundary') or '仅限当前POV人物可知事实，不得越界剧透',
            'story_time': str(base_order + s_idx - 1),
            'visibility': 'public',
        }
        if ch_body.get('time_and_span'):
            sc_body['time_and_span'] = ch_body['time_and_span']
        if ch_body.get('location'):
            sc_body['location'] = ch_body['location']
        if ch_body.get('chapter_synopsis'):
            sc_body['chapter_synopsis'] = ch_body['chapter_synopsis']
        if ch_body.get('plot_beats'):
            sc_body['plot_beats'] = list(ch_body['plot_beats'])
        if ch_body.get('emotional_arc'):
            sc_body['emotional_arc'] = ch_body['emotional_arc']
        if ch_body.get('arc_beat'):
            sc_body['arc_beat'] = ch_body['arc_beat']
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

    next_head, saved, chapters_out = _commit_cards_to_branch(
        j.store, j.head.branch_id, card_specs,
        f'六步流程 · 步骤4：第{ch_idx}章章节卡定稿',
        chapter_materialization={
            'chapter_index': ch_idx,
            'chapter_title': ch_body['title'],
            'scenes': scene_entries_for_mat,
        },
        proposal_tag=f'sixstep-ch{ch_idx}',
    )
    j.head = next_head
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
                    full_truth=_nonempty(body.get('limits'))[:360],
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

    active = _active_cards(j.store, j.head.branch_id)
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

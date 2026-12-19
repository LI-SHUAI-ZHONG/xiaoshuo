
"""Scene work packages from explicit card and branch versions."""
from collections.abc import Callable
from dataclasses import asdict, dataclass
import json
import re

from nw.call_budget import BudgetExceeded
from nw.cards import card_input_ref, read_card, read_links
from nw.chapter_records import resolve_chapter_title
from nw.context.base import ContextItem, ContextPackage, package
from nw.context.prior_prose import prior_prose
from nw.context.world_visibility import public_design, writer_character, writer_design, writer_ledger, writer_world
from nw.materials.binding import verify_materials
from nw.materials.evidence import comparison_draft, scene_checks, scene_materials, verify_preconditions, writer_checks
from nw.materials.phase_routes import POLICY, REFERENCE_READING
from nw.materials.stage_input import check_source_keys, step_material_prompt
from nw.materials.steps.writing import MATERIAL as WRITING_MATERIAL
from nw.selection import select_rules
from nw.sources import read_span
from nw.step_materials_reader import step_reading_prompt
from nw.store import Store
from nw.story_delta import candidate_snapshot, draft_ref
from nw.story_dependencies import check_inputs_current, legacy_ref
from nw.story_models import CardRef, Fact, SourceRef, StateHead
from nw.story_state import baseline_for, current_head, position, revision_state, state_at
from nw.task_models import Ref, canonical, content_sha256

WRITE_PROMPT = (
    '你是小说正文写手。请依据章节卡、出场人物卡、世界卡、前文与当前POV可知信息，写出一章完整、自然的小说正文。\n'
    + REFERENCE_READING + '\n'
    '创作原则：\n'
    '1. 严格守住章节卡定的决定、权限、代价与知情边界；人物只凭当前视角可知信息判断，误信可能有误。\n'
    '2. 普通动作、对白、句式、情绪、节奏与描写方法由你落笔时自行组织，无需按逐项清单或动作剧本机械照抄。\n'
    '3. 简报中附带的资料库条目仅供按需参考，可自由取用或忽略，无需填写引用路径或使用回执。\n'
    '4. 写到具体段落时，如果确实需要从资料库补查动作、对白、句式、情绪、节奏或描写范例，'
    '可先单独输出一行 JSON {"kb_query": "检索关键词", "category": "action|dialogue|emotion|pacing|description"}（最多3次）；'
    '否则请直接输出完整小说正文，不要输出解释或元话语。'
)

# These scoped sources also have direct uses written into the prose step.
_WRITING_SCOPE_KEYS = frozenset({
    '板块52 感官描写#五感规则',
    '板块52 感官描写#触觉描写',
    '板块52 感官描写#嗅觉描写',
    '板块52 感官描写#味觉描写',
    '板块53 叙述距离#距离变化规则',
    '126.11_多视角切换模板调用',
})


@dataclass(frozen=True)
class StoryScope:
    branch_id: str
    revision: int
    story_order: int
    scene_ref: dict


@dataclass(frozen=True)
class StoryWork:
    scope: StoryScope
    disclosure: tuple[int, int, int]
    package: dict
    brief_ref: Ref | None
    card_refs: tuple[dict, ...]
    source_refs: tuple[dict, ...]
    predecessor_drafts: tuple[Ref, ...]
    dependency_refs: tuple[Ref, ...]
    selection: dict
    material_design_sha256: str | None = None
    prompt: str = WRITE_PROMPT
    writing_source_keys: tuple[str, ...] = ()
    omitted_optional_groups: tuple[str, ...] = ()


def _pov_goals(body: dict, pov: str) -> dict:
    from nw.context.chapter_handoff import has_scene_story, onstage
    body = writer_design(body, scene=True)
    private = {'sub_arcs', 'sub_arc_ids', 'offscreen_clock_tick', 'author_only', 'sub_arc_history'}
    result = {key: value for key, value in body.items() if key not in private}
    single_holder = body.get('narrative_person') in ('first', 'second')
    if single_holder:
        result.pop('secondary_pov_beats', None)
        result.pop('person_mix_beats', None)
    if has_scene_story(body):
        # Both the JSON request and the prose briefing must use the same final script.
        for key in ('approved_event', 'chapter_synopsis', 'plot_beats', 'scenes', 'scene_script'):
            result.pop(key, None)
        if isinstance(spine := body.get('story_spine'), dict):
            result['story_spine'] = {k: v for k, v in spine.items() if k != 'chapter_roadmap_slot'}
    if isinstance(outcome := result.get('planned_result'), str):
        result['planned_result'] = onstage(outcome, result.get('forbidden_spoiler_terms') or ())
    # A setup can be visible now even when the author has already planned the
    # answer. Only pass the approved surface, not the payoff as a fallback.
    if isinstance(body.get('new_promises'), list):
        result['new_promises'] = [
            {'setup': onstage(p.get('setup'))} if isinstance(p, dict) else p
            for p in body['new_promises'] if isinstance(p, str) or (isinstance(p, dict) and p.get('setup'))
        ]
    if isinstance(goals := body.get('character_goals'), dict):
        result['character_goals'] = {actor: goal for actor, goal in goals.items() if actor == pov}
    # A labelled backstage paragraph is a note for the director. Retain the
    # approved card verbatim in storage and pass its onstage paragraphs to prose.
    if isinstance(script := body.get('chapter_script'), list):
        scenes = []
        for scene in script:
            if isinstance(scene, dict):
                scene = {k: onstage(v) if isinstance(v, str) and '【' in v else v
                         for k, v in scene.items() if k not in private}
                if scene.get('action_and_natural_turn'):
                    for alias in ('action_and_drama_flow', 'drama_flow', 'events', 'action_flow', 'story_flow', 'plot'):
                        scene.pop(alias, None)
                if single_holder:
                    for key in ('scene_pov', 'pov_char', 'viewpoint_char', 'scene_pov_id',
                                'scene_pov_mode', 'pov_mode', 'perspective_mode', 'scene_narrative_person'):
                        scene.pop(key, None)
            scenes.append(scene)
        result['chapter_script'] = scenes
    if result.get('cast_events') or 'main_event_ids' in result or 'time_id' in result:
        from nw.cast_scene import project_writer_scene
        result = project_writer_scene(result, pov)
    return result


def _filter_settings_for_pov(settings: list[dict], scene_body: dict, pov: str) -> list[dict]:
    from nw.length_plan import model_approved_cards
    from nw.cast_profiles import writer_actor
    from nw.context.chapter_handoff import is_opening_scene
    opening = is_opening_scene(scene_body)
    present_set = {pov, *(str(x).strip() for x in (scene_body.get('characters') or ()) if str(x or '').strip())}
    names = {c['card_id']: c['body'].get('name', '') for c in settings if c.get('kind') == 'character'}
    filtered: list[dict] = []
    for card in model_approved_cards(settings):
        if (card['kind'] == 'promise' or card['body'].get('visibility') == 'author_only'
                or card['body'].get('author_only') is True):
            # Planned setups and payoffs reach prose through the authorized scene checks.
            continue
        if card['kind'] == 'world':
            body = writer_world(card['card_id'], card['body'], opening=opening, holder=pov)
            if not body:
                continue
        else:
            body = public_design(card['body'])
        if card['kind'] == 'character' and card['card_id'] not in present_set:
            if scene_body.get('cast_events'):
                continue
            lc = str(body.get('lifecycle_status') or 'active').strip().lower()
            if lc in ('dead', 'retired', 'unintroduced'):
                continue
        if card['kind'] == 'character' and 'casting' in body:
            from nw.materials.cast_design import writer_card
            body = writer_card(body, own=card['card_id'] == pov)
        elif card['kind'] == 'character' and (scene_body.get('cast_events') or body.get('character_details')
                                            or body.get('character_outline')):
            body = writer_actor(body, card['card_id'], scene_body, pov, names)
        elif card['kind'] == 'character' and card['card_id'] != pov and (
                body.get('visibility') == 'public' or scene_body.get('narrative_person') and body.get('visibility') == 'holders'):
            # Non-POV characters expose their observable traits, life background, faction/moral stance,
            # tiered relationship register, observable cognitive baseline, ongoing affairs, and public situation
            # without leaking hidden author-only secrets (`knowledge_scope`) or private thoughts (`true_attitude`).
            body = {key: body[key] for key in ('name', 'role', 'character_tier', 'identity_and_appearance', 'public_persona',
                                               'life_background', 'daily_life_and_routine', 'personal_key_events', 'character_depth',
                                               'moral_stance', 'attitudes_by_tier',
                                               'initial_distance_to_protagonist', 'interaction_etiquette_and_tactics',
                                               'values_and_worldview_scale', 'high_value_pursuit', 'disdained_and_despised', 'obsession_or_distortion',
                                               'world_cognition', 'advancement_cognition', 'resource_cognition', 'identity_expertise',
                                               'cognitive_ceiling', 'cognitive_baseline', 'public_knowledge_scope',
                                               'ongoing_affairs',
                                               'appellations', 'voice', 'personality', 'emotional_traits', 'decision_and_bias',
                                               'operating_code', 'bound_attitudes',
                                               'world_binding', 'speech_and_habits', 'memory_anchor', 'ooc_redline',
                                               'situation', 'physical_state', 'ability_limits',
                                               'arc_type', 'arc_milestones',
                                               'current_state', 'current_mood') if key in body}
            # Expose observable outward demeanor (`perceived_tier`, `surface_attitude`, `attitude`)
            # plus mutually-lived public shared history (`shared_history`, `connection_event`, `trust`)
            # ONLY when the bond is explicitly established/public — never leaking unilateral secrets
            # or private `true_attitude`!
            _MUTUAL_BOND_STATES = frozenset({
                'existing_bond', 'existing_grudge', 'kin', 'family', 'friend', 'lover', 'acquaintance',
            })
            raw_rels = card['body'].get('asymmetric_relations')
            if isinstance(raw_rels, list) and raw_rels:
                obs_rels = []
                for rel in raw_rels[:6]:
                    if not isinstance(rel, dict):
                        continue
                    obs = {
                        k: rel[k] for k in ('target_id', 'target_name', 'counterparty_camp', 'initial_status', 'perceived_tier', 'surface_attitude')
                        if rel.get(k)
                    }
                    init_st = str(rel.get('initial_status') or '').strip().lower()
                    is_mutual_bond = init_st in _MUTUAL_BOND_STATES
                    if rel.get('public_shared_history'):
                        obs['shared_history'] = rel['public_shared_history']
                    elif is_mutual_bond and rel.get('shared_history'):
                        obs['shared_history'] = rel['shared_history']
                    if is_mutual_bond or rel.get('public_shared_history'):
                        if rel.get('connection_event'):
                            obs['connection_event'] = rel['connection_event']
                        if rel.get('trust'):
                            obs['trust'] = rel['trust']
                    if obs.get('target_id') or obs.get('target_name'):
                        obs_rels.append(obs)
                if obs_rels:
                    body['asymmetric_relations'] = obs_rels
        elif card['kind'] == 'scene':
            body = _pov_goals(body, pov)
        if card['kind'] == 'character':
            body = writer_character(body, own=card['card_id'] == pov)
        else:
            body = writer_design(body)
        filtered.append({**card, 'body': body})
    return filtered


class StoryProvider:
    name = 'story'

    def build(self, project: dict, scene: dict) -> ContextPackage:
        items = []
        if project['brief'] is not None:
            items.append(ContextItem('brief', canonical(project['brief']), '作者需求与硬约束'))
        if reference := project.get('project_card_reference'):
            items.append(ContextItem('project_card_reference', canonical(writer_design(reference)), '本书项目卡参考'))
        pov = project['holder']
        scene_body = dict(scene['body'])
        if title := project.get('resolved_scene_title'):
            scene_body['title'] = title
        if chapter_fields := project.get('approved_chapter_fields'):
            scene_body.update(chapter_fields)
        # Resolve approved titles before removing planning references. They can
        # carry the same event labels as the scene itself.
        spine = project.get('story_spine')
        if spine and (scene_body.get('cast_events') or any(
                c.get('kind') == 'character' and (c['body'].get('character_outline') or c['body'].get('character_details'))
                for c in project['settings'])):
            from nw.cast_profiles import writer_spine
            spine = writer_spine(spine)
        scene_body['story_spine'] = spine
        scene_body = _pov_goals(scene_body, pov)
        if spine := scene_body.pop('story_spine'):
            items.append(ContextItem('story-spine', canonical(spine), '全书主线、本卷局面与本章推进定位（严格POV安全）'))
        if 'chapter_word_budget' in scene_body or 'length_policy' in scene_body or 'lookahead_note' in scene_body:
            # Strip author-only chapter rationale and Step-4-only lookahead notes so Step 5 never sees future plot!
            scene_body = {
                key: value for key, value in scene_body.items()
                if key not in ('chapter_word_budget', 'length_policy', 'lookahead_note')
            }
        progress = project.get('chapter_length_progress')
        if progress and progress.get('length_mode') == 'tiered':
            estimate = scene_body['word_budget']
            scene_body = {k: v for k, v in scene_body.items() if k != 'word_budget'}
            scene_body['scene_length_estimate'] = {'estimated_words': estimate['target_words'], 'reason': estimate['reason']}
        items.append(ContextItem('scene:' + scene['card_id'], canonical(scene_body), '本场任务'))
        if progress:
            items.append(ContextItem('chapter:length', canonical(progress), '按已接受稿与其余场景分配的本场可写字数'))
        for card in _filter_settings_for_pov(project['settings'], scene_body, pov):
            reason = '本场确认世界设定' if card['kind'] == 'world' else '本场确认设定'
            items.append(ContextItem('card:' + card['card_id'], canonical(card['body']), reason))
        items.append(ContextItem('pov:' + project['holder'], canonical(project['facts']), '此时POV所知与误信'))
        if project.get('situation_card'):
            items.append(ContextItem('situation:' + scene['card_id'], canonical(project['situation_card']),
                                     '本场写前处境卡（按处境自然推进，不照剧本报账）'))
        if project.get('combo_playbook'):
            items.append(ContextItem('combo-playbook', canonical(project['combo_playbook']),
                                     '本产品专属写作模板（Combo Playbook · 绑定本精准组合看点与防偏红线）'))
        if project.get('voice_spec'):
            items.append(ContextItem('voice-spec', canonical(project['voice_spec']),
                                     '本书语感规范卡（6维可执行语言指令 + 防漂移红线 + 本场正反微对照）'))
        if project.get('expression_craft'):
            items.append(ContextItem('expression-craft', canonical(project['expression_craft']),
                                     '本场精选灵动用词与表达正反对照（2–3条，按题材/身份/场景匹配，只学手法严禁照搬原句）'))
        if project.get('attitude_matrix'):
            items.append(ContextItem('attitude-matrix', canonical(project['attitude_matrix']),
                                     '本场精准角色态度四通道表达组合（按各角色自身主观认知位阶触发，含动作外化态度骤转）'))
        if project.get('scene_beat'):
            items.append(ContextItem('scene-beat', canonical(project['scene_beat']),
                                     '本场节奏节拍与章末钩子提示（精简2-3行，不塞宏观大纲）'))
        if project.get('style_reference'):
            items.append(ContextItem('style-reference', canonical(project['style_reference']),
                                     '写前语感参照（只学行文呼吸、对白脾气与节奏，严禁照搬人名设定）'))
        if project.get('calibration_anchor'):
            items.append(ContextItem('calibration-anchor', canonical(project['calibration_anchor']),
                                     '本书第1章文风自校准锚段（保持全书自身叙事声线不漂移）'))
        if project.get('fact_ledger'):
            items.append(ContextItem('fact-ledger', canonical(writer_ledger(project['fact_ledger'])),
                                     '设定名词与硬数字事实词典（先登记后引用、新名词首现给线索、到期必兑）'))
        if project.get('author_memory'):
            items.append(ContextItem('author-memory', canonical(project['author_memory']),
                                     '作者跨书与本书显式创作偏好（2KB预算截断透明提示）'))
        if project.get('verified_excerpts'):
            items.append(ContextItem('verified-excerpts', canonical(project['verified_excerpts']),
                                     '三检零预警匿名真人实文范例（仅学语流与节奏，严禁照搬）'))
        if project.get('previous'):
            prev = project['previous']
            items.append(ContextItem('previous:' + prev['scene_id'], prev['tail_text'], '同视角紧邻前场正文衔接'))
        if project.get('memory_layers'):
            items.append(ContextItem('memory-layers', canonical(project['memory_layers']),
                                     '分层长程记忆（近章工作摘要 + 前卷情节压缩，严格 POV 隔离）'))
        if project.get('continuity'):
            items.append(ContextItem('prior-evidence', canonical(project['continuity']),
                                     '前文中支持本场人物所知的段落定位'))
        if project.get('reader'):
            items.append(ContextItem('reader', canonical(project['reader']),
                                     '读者此前也已得知的本场可用信息'))
        if project.get('kb_references'):
            items.append(ContextItem('kb-references', canonical(project['kb_references']),
                                     '按需参考资料（动作/对白/句式/情绪/节奏与范例，自由取用，无需回执）'))
        for mapping in project.get('mappings', []):
            items.append(ContextItem('rule:' + mapping['ref']['card_id'], canonical(mapping), '场景问题与写法检验'))
        return package(items)


def _ref(raw: dict) -> CardRef:
    try:
        return CardRef(**raw)
    except TypeError as exc:
        raise ValueError('Expected a versioned scene CardRef') from exc


def scene_scope(store: Store, scene_id: str, branch: str = 'main') -> StoryScope:
    scene = store.get('scene', scene_id)
    binding = json.loads(scene.card_json).get('story')
    if not isinstance(binding, dict) or set(binding) != {'scene_ref', 'story_order'}:
        raise ValueError('CONTEXT_PROVIDER_REQUIRED: provide an approved scene CardRef and story time')
    head = current_head(store, branch)
    return StoryScope(branch, head.revision, binding['story_order'], binding['scene_ref'])


def _check_scene(scene: dict, ref: CardRef, scope: StoryScope, snapshot: dict) -> None:
    selected = {(row['card_id'], row['version']) for row in snapshot['settings']}
    if scene['kind'] != 'scene' or (ref.card_id, ref.version) not in selected:
        raise ValueError('CONTEXT_PROVIDER_REQUIRED: scene version must be approved on this branch')
    if scene['body'].get('story_time') not in (None, str(scope.story_order)):
        raise ValueError('Scene card story time does not match the work package')
    if scene['body'].get('unknowns'):
        raise ValueError('OPEN_DESIGN_QUESTIONS: ' + '；'.join(scene['body']['unknowns']))
    if scene['body']['pov'] in ('AUTHOR', 'WORLD', 'READER'):
        raise ValueError('Scene POV requires a character ID')


def _settings(store: Store, scene: dict, ref: CardRef, visible: list[dict]) -> list[dict]:
    body = scene['body']
    people = {body['pov'], *body.get('characters', [])}
    cards = {(c['card_id'], c['version']): c for c in visible}
    pending = [ref]
    mandatory = set()
    while pending:
        for link in read_links(store, pending.pop()):
            target = (link.target.card_id, link.target.version)
            if link.relation != 'depends_on' or target in mandatory:
                continue
            if target not in cards:
                raise ValueError('MISSING_MANDATORY_INPUT: a required card is unavailable to this POV or branch')
            mandatory.add(target)
            pending.append(link.target)
    if people - {c['card_id'] for c in visible if c['kind'] == 'character'}:
        raise ValueError('MISSING_MANDATORY_INPUT: a scene character ID is unavailable')
    result = [c for key, c in sorted(cards.items())
              if key in mandatory or c['kind'] in ('world', 'style', 'taboo') or c['card_id'] in people]
    if any(card['body'].get('unknowns') and
           (card['kind'] in ('world', 'taboo') or (card['card_id'], card['version']) in mandatory) for card in result):
        raise ValueError('OPEN_DESIGN_QUESTIONS: a mandatory story card has unresolved fields')
    return result


def _previous_refs(store: Store, snapshot: dict, facts: list[Fact],
                   disclosure: tuple[int, int, int]) -> tuple[tuple[Ref, ...], tuple[Ref, ...]]:
    """Pin adjacent prose and all fact evidence, including earlier events disclosed later."""
    earlier = []
    evidence_ids = {item['draft_id'] for fact in facts for item in fact.evidence if 'draft_id' in item}
    for scene_id, slot in snapshot['slots'].items():
        scene = store.get('scene', scene_id)
        order = (store.get('chapter', scene.chapter_id).index, scene.index)
        if order < disclosure[:2]:
            earlier.append((order, slot['draft_id']))
    previous_ids = {ident for _, ident in earlier if ident in evidence_ids}
    if earlier:
        previous_ids.add(max(earlier)[1])
    predecessors = tuple(draft_ref(store.get('draft', ident)) for ident in sorted(previous_ids))
    other_evidence = tuple(draft_ref(store.get('draft', ident)) for ident in sorted(evidence_ids - previous_ids))
    return predecessors, other_evidence


def build_story_context(store: Store, scene_id: str, scope: StoryScope, char_limit: int, *,
                        candidate_refs: tuple[tuple[str, str], ...] = (), base_prompt: str = WRITE_PROMPT,
                        validate_capacity: Callable[[str, dict, set[str]], object] | None = None,
                        library_conn: object | None = None) -> StoryWork:
    """Freeze the same versioned information the model receives, with source receipts."""
    if type(char_limit) is not int or char_limit < 1:
        raise ValueError('Context character limit must be a positive integer')
    scene = store.get('scene', scene_id)
    chapter = store.get('chapter', scene.chapter_id)
    disclosure = position((chapter.index, scene.index, 0))
    scene_data = json.loads(scene.card_json)
    six_step = store.require_project_card or scene_data.get('workflow') == POLICY
    binding = scene_data.get('story')
    if binding is not None and binding != {'scene_ref': scope.scene_ref, 'story_order': scope.story_order}:
        raise ValueError('Story scope does not match the materialized scene')
    scene_ref = _ref(scope.scene_ref)
    card = read_card(store, scene_ref)
    head = StateHead(scope.branch_id, scope.revision)
    snapshot = (candidate_snapshot(store, head, candidate_refs, scene_id, include_later=True) if candidate_refs
                else revision_state(store, head))
    if scene.id in snapshot.get('stale_plan_scenes', []):
        raise ValueError('STALE_PLAN: this scene was retired by a revised plan on this branch')
    _check_scene(card, scene_ref, scope, snapshot)
    view = state_at(store, scope.branch_id, scope.revision, scope.story_order, card['body']['pov'],
                    disclosure, before_scene=scene_id, snapshot=snapshot)
    visible_ids = {c['card_id'] for c in view.settings}
    cast_guards = [row for row in view.settings if 'casting' in row['body']]
    for ref in snapshot['settings']:
        if ref['card_id'] in visible_ids:
            continue
        hidden_card = read_card(store, CardRef(ref['card_id'], ref['version']))
        if hidden_card['kind'] == 'taboo':
            raise ValueError('MISSING_MANDATORY_INPUT: an approved taboo is unavailable to this POV')
        if card['body'].get('narrative_person') and hidden_card['body'].get('casting', {}).get('entry') == 'withheld':
            cast_guards.append(hidden_card)
    settings = _settings(store, card, scene_ref, view.settings)
    briefs = store.briefs()
    brief = briefs[-1] if briefs else None
    facts = [{key: value for key, value in asdict(f).items() if key != 'evidence'} for f in view.facts]
    from nw.context.memory_orchestrator import orchestrate_scene_memory
    active_promise_ids = tuple(
        ref['card_id'] for ref in snapshot.get('settings', ())
        if ref.get('card_id') and 'promise' in str(ref.get('card_id', '')).lower()
    )
    mem_pack = orchestrate_scene_memory(
        store,
        branch_id=scope.branch_id,
        current_chapter=chapter.index,
        pov_holder=view.holder,
        scene_body=card['body'],
        pov_facts=facts,
        active_promise_ids=active_promise_ids,
    )
    facts = mem_pack['selected_facts']
    memory_layers_payload = (
        {
            'recent_chapter_summaries': mem_pack['recent_chapter_summaries'],
            'volume_summaries': mem_pack['volume_summaries'],
            'omitted_distant_facts_count': mem_pack['omitted_distant_facts_count'],
        }
        if mem_pack['has_episodic_layers'] else None
    )
    visible_brief = asdict(brief) if brief else None
    if visible_brief and 'length_policy' in card['body']:
        from nw.length_settings import effective_brief_text
        visible_brief['text'] = effective_brief_text(visible_brief['text'], card['body']['length_policy'])
    if visible_brief and card['body'].get('narrative_person'):
        from nw.materials.cast_design import writer_brief
        visible_brief = writer_brief(visible_brief, cast_guards)
    from nw.card_updater import card_context_at
    model_cards = card_context_at(store, settings, snapshot, scope.story_order, disclosure)
    inputs = {'brief': visible_brief, 'settings': model_cards, 'holder': view.holder, 'facts': facts}
    # Repair the display of old materialized placeholders without rewriting a versioned card.
    chapter_rows = [(vol, row) for vol in view.settings if vol.get('kind') == 'volume'
                    for row in (vol['body'].get('detailed_chapters') or ())
                    if isinstance(row, dict) and str(row.get('chapter_index')) == str(chapter.index)]
    title_sources = [(vol, row['title'].strip()) for vol, row in chapter_rows
                     if isinstance(row.get('title'), str) and row['title'].strip()]
    outline_titles = {title for _, title in title_sources}
    outline_title = outline_titles.pop() if len(outline_titles) == 1 else ''
    chapter_title = resolve_chapter_title(chapter.title, chapter.index, outline_title)
    scene_title = resolve_chapter_title(card['body'].get('title'), chapter.index, chapter_title)
    if scene_title != card['body'].get('title'):
        inputs['resolved_scene_title'] = scene_title
    from nw.context.chapter_handoff import approved_experience, chapter_scene_indices, has_scene_story
    directed = has_scene_story(card['body'])
    chapter_field_sources = []
    ch_scene_indices = chapter_scene_indices(store, scene, snapshot['settings'])
    if card['body'].get('chapter_script'):
        inputs['approved_chapter_fields'] = {'chapter_index': chapter.index}
    if chapter_rows and scene.index == max(ch_scene_indices):
        projections = [approved_experience(card['body'], row) for _, row in chapter_rows]
        if len(ch_scene_indices) > 1:
            # Older materialized split cards may have lost the result during cast selection.
            projections = [{'planned_result': p['planned_result']} if p.get('planned_result') else {}
                           for p in projections]
        elif not card['body'].get('chapter_script'):
            projections = [{k: v for k, v in p.items() if k in ('planned_result', 'narrative_speed_mix')}
                           for p in projections]
        for key, value in projections[0].items():
            if all(row.get(key) == value for row in projections):
                inputs.setdefault('approved_chapter_fields', {})[key] = value
                chapter_field_sources.extend(vol for vol, _ in chapter_rows)
    # Surface POV-safe Book Mainline (Step 1 plot) & Current Volume Stage (Step 3 volume) to Step 5 writer
    # U4 fix: strictly strip clauses colliding with locked `forbidden_spoiler_terms` so early chapters NEVER
    # get fed late-book artifacts/mentors/realms (e.g. `青石药臼`, `百草园`, `孙老药师`) with one hand while banning them!
    _spine_forbid = [
        str(ft).strip()
        for ft in (card['body'].get('forbidden_spoiler_terms') or ())
        if len(str(ft or '').strip()) >= 2
    ]

    def _scrub_spine_text(raw_txt: str) -> str:
        s = str(raw_txt or '').strip()
        if not s or not _spine_forbid:
            return s
        if not any(ft in s for ft in _spine_forbid):
            return s
        kept: list[str] = []
        for seg in re.split(r'[；;。！？\n]+', s):
            seg_c = seg.strip(' ；;，,。')
            if not seg_c or any(ft in seg_c for ft in _spine_forbid):
                continue
            kept.append(seg_c)
        if kept:
            return '；'.join(kept)
        # Fallback: split on commas to preserve mortal-safe half of a compound sentence
        kept_c = [c.strip(' ，,。') for c in re.split(r'[，,]+', s) if c.strip() and not any(ft in c for ft in _spine_forbid)]
        return '，'.join(kept_c)

    try:
        plot_cards = [c for c in view.settings if c.get('kind') == 'plot']
        vol_cards = [c for c in view.settings if c.get('kind') == 'volume']
        timed_book = bool(plot_cards and plot_cards[-1]['body'].get('protagonist_events'))
        spine: dict[str, object] = {'chapter_index': chapter.index, 'chapter_title': chapter_title}
        if plot_cards:
            pb = writer_design(plot_cards[-1].get('body') or {})
            if pb.get('protagonist_want'):
                if pw_clean := _scrub_spine_text(str(pb['protagonist_want']).strip()[:320]):
                    spine['protagonist_predicament'] = pw_clean
            script = card['body'].get('chapter_script')
            directed_chapter = isinstance(script, list) and script and all(
                isinstance(scene, dict) and scene.get('action_and_natural_turn') for scene in script
            )
            if pb.get('protagonist_payoff_dna') and not directed_chapter:
                if dna_clean := _scrub_spine_text(str(pb['protagonist_payoff_dna']).strip()[:360]):
                    spine['protagonist_payoff_dna'] = dna_clean
            book_bits = [
                f"核心诉求：{pw_b}" if (pw_b := _scrub_spine_text(str(pb.get('protagonist_want') or '').strip()[:200])) else '',
                f"核心矛盾：{cf_b}" if (cf_b := _scrub_spine_text(str(pb.get('conflict') or pb.get('core_conflict_direction') or '').strip()[:220])) else '',
                f"核心卖点：{sp_b}" if (sp_b := _scrub_spine_text(str(pb.get('core_selling_point') or '').strip()[:180])) else '',
            ]
            book_line = '；'.join(b for b in book_bits if b)
            # With a timeline, the approved scene already supplies today's action.
            # A synopsis (also copied to short volumes) can reveal the ending.
            if not book_line and not timed_book and not directed_chapter:
                book_line = _scrub_spine_text(' '.join(str(pb.get('text') or '').split())[:360])
            if book_line:
                spine['book_mainline'] = book_line
            if sp_only := _scrub_spine_text(str(pb.get('core_selling_point') or '').strip()[:180]):
                spine['core_selling_point'] = sp_only
            if gf_only := _scrub_spine_text(str(pb.get('golden_finger') or '').strip()[:200]):
                spine['golden_finger'] = gf_only
            # POV-safe surface mystery question + unlocked core plot-item symbols (strictly strip endgame hidden_truth & locked items!)
            raw_ms = pb.get('core_mystery_and_symbol')
            if isinstance(raw_ms, dict):
                ms_parts: list[str] = []
                surf = str(raw_ms.get('surface_mystery') or raw_ms.get('mystery') or '').strip()
                if surf:
                    surf = re.split(r'(?:拟定真相|底层真相|终卷|终局揭晓|真实真相)', surf, maxsplit=1)[0].strip(' ；;，,。')
                    surf = _scrub_spine_text(surf)
                    if surf:
                        ms_parts.append(f'表层主线谜题：{surf[:130]}')
                raw_items = raw_ms.get('core_plot_items') or raw_ms.get('symbol')
                items_txt = ''
                if isinstance(raw_items, list):
                    formatted_items = []
                    for it in raw_items[:4]:
                        if isinstance(it, dict):
                            nm = str(it.get('name') or it.get('title') or '').strip()
                            rl = str(it.get('role') or it.get('desc') or it.get('meaning') or '').strip()
                            cand = f'「{nm}」（{rl[:90]}）' if nm and rl else (nm or rl[:90])
                        elif str(it or '').strip():
                            cand = str(it).strip()[:90]
                        else:
                            cand = ''
                        if cand and not (_spine_forbid and any(ft in cand for ft in _spine_forbid)):
                            formatted_items.append(cand)
                    items_txt = '；'.join(x for x in formatted_items if x)
                elif isinstance(raw_items, dict):
                    nm = str(raw_items.get('name') or raw_items.get('title') or '').strip()
                    rl = str(raw_items.get('role') or raw_items.get('desc') or '').strip()
                    cand = f'「{nm}」（{rl[:140]}）' if nm and rl else str(raw_items)[:180]
                    if not (_spine_forbid and any(ft in cand for ft in _spine_forbid)):
                        items_txt = cand
                elif isinstance(raw_items, str) and raw_items.strip():
                    # Clean up stringified python dicts like "{'name': 'X', 'role': 'Y'}；{'name': 'Z', 'role': 'W'}"
                    dict_chunks = re.findall(r"\{'name':\s*'([^']+)'[^}]*?'role':\s*'([^']+)'[^}]*\}", raw_items)
                    if dict_chunks:
                        safe_chunks = [
                            f'「{nm}」（{rl[:95]}）' for nm, rl in dict_chunks[:4]
                            if not (_spine_forbid and any(ft in (nm + ' ' + rl) for ft in _spine_forbid))
                        ]
                        items_txt = '；'.join(safe_chunks)
                    else:
                        raw_i_str = raw_items.strip()
                        if not (_spine_forbid and any(ft in raw_i_str for ft in _spine_forbid)):
                            items_txt = raw_i_str
                if items_txt:
                    items_txt = re.split(r'(?:终卷|终局)', items_txt, maxsplit=1)[0].strip(' ；;，,。')
                    if items_txt:
                        ms_parts.append(f'核心剧情道具/象征物：{items_txt[:260]}')
                if ms_parts:
                    spine['core_mystery_hook'] = '；'.join(ms_parts)
            elif isinstance(raw_ms, str) and raw_ms.strip():
                safe_ms = re.split(r'(?:拟定真相|底层真相|终卷|终局揭晓)', raw_ms.strip(), maxsplit=1)[0].strip(' ；;，,。')
                safe_ms = _scrub_spine_text(safe_ms)
                if safe_ms:
                    spine['core_mystery_hook'] = safe_ms[:220]
        if vol_cards:
            source_volume = chapter_rows[-1][0] if chapter_rows else vol_cards[-1]
            vb = source_volume.get('body') or {}
            if vb.get('title'):
                spine['volume_title'] = str(vb['title']).strip()[:60]
            vol_bits = [
                f"开局处境：{vs_o}" if (vs_o := _scrub_spine_text(str(vb.get('opening_situation') or '').strip()[:110])) else '',
                f"本卷目标：{vs_g}" if (vs_g := _scrub_spine_text(str(vb.get('goal') or '').strip()[:110])) else '',
            ]
            vol_line = '；'.join(b for b in vol_bits if b)
            if not vol_line and not timed_book and not card['body'].get('chapter_script'):
                vol_line = _scrub_spine_text(' '.join(str(vb.get('text') or '').split())[:220])
            if vol_line:
                spine['volume_stage'] = vol_line
            roadmap = vb.get('chapter_roadmap')
            if (not card['body'].get('chapter_script') and not card['body'].get('cast_events')
                    and isinstance(roadmap, list) and 1 <= chapter.index <= len(roadmap)):
                cur_rm = _scrub_spine_text(str(roadmap[chapter.index - 1] or '').strip()[:160])
                if cur_rm:
                    spine['chapter_roadmap_slot'] = cur_rm
        if spine.get('book_mainline') or spine.get('volume_stage'):
            inputs['story_spine'] = spine
    except Exception:
        pass
    from nw.project_card import project_card_reference, reference_combo_id, reference_combo_playbook, reference_genre_ids
    reference = project_card_reference(store)
    draft_playbook = reference_combo_playbook(reference)
    if not directed and not draft_playbook and reference:
        from nw.studio.combo_playbooks import resolve_runtime_combo_playbook
        draft_playbook = resolve_runtime_combo_playbook(reference, brief_text=brief.text if brief else '')
    if reference:
        if cast_guards and card['body'].get('narrative_person'):
            from nw.materials.cast_design import writer_brief
            book = reference['card']
            visible = writer_brief({'text': book.get('author_idea', ''), 'constraints': book.get('author_constraints', '')},
                                    cast_guards)
            reference = {**reference, 'card': {**book, 'author_idea': visible['text'],
                                              'author_constraints': visible['constraints']}}
        # Keep existing books' Step 5 context lean: strip 15KB+ legacy `combo_profile.assets` dump
        # and redundant raw `combo_playbook` blob (already delivered compactly via `inputs['combo_playbook']`),
        # while keeping non-combo `project_card_reference` byte-for-byte identical for legacy contract tests.
        ref_card = reference.get('card') if isinstance(reference, dict) else None
        if isinstance(ref_card, dict) and (
            (isinstance(ref_card.get('combo_profile'), dict) and 'assets' in ref_card['combo_profile'])
            or (draft_playbook and 'combo_playbook' in ref_card)
        ):
            trimmed_card = dict(ref_card)
            if isinstance(trimmed_card.get('combo_profile'), dict) and 'assets' in trimmed_card['combo_profile']:
                trimmed_card['combo_profile'] = {
                    k: v for k, v in trimmed_card['combo_profile'].items() if k != 'assets'
                }
            if draft_playbook and 'combo_playbook' in trimmed_card:
                trimmed_card.pop('combo_playbook', None)
            reference_for_inputs = {**reference, 'card': trimmed_card}
        else:
            reference_for_inputs = reference
        inputs['project_card_reference'] = reference_for_inputs
    scene_body_filtered = _pov_goals({**card['body'], **inputs.get('approved_chapter_fields', {})}, view.holder)
    if draft_playbook and not (directed and str(draft_playbook.get('combo_id') or '').startswith('auto:')):
        from nw.narrative_paradigms import STAGE_ENGINES
        from nw.studio.combo_playbooks import format_playbook_for_step
        _sc_se_id = str(card['body'].get('stage_engine') or '').strip().upper()
        _sc_se = STAGE_ENGINES.get(_sc_se_id) if _sc_se_id else None
        _sc_ch_idx = int(getattr(chapter, 'index', 1) or 1)
        _sc_ctx_parts: list[str] = [
            str(scene_body_filtered.get(k) or '')[:320]
            for k in ('title', 'chapter_causal_spine', 'chapter_synopsis', 'core_event', 'chapter_hook', 'emotional_arc')
            if scene_body_filtered.get(k)
        ]
        if isinstance(scene_body_filtered.get('chapter_script'), list):
            for _sc_item in scene_body_filtered['chapter_script'][:5]:
                if isinstance(_sc_item, dict):
                    _sc_scene_bits = [
                        str(_sc_item.get(fk) or '')
                        for fk in (
                            'bridge_in', 'action_and_natural_turn', 'action_and_drama_flow',
                            'protagonist_inner_shift', 'causal_order_note',
                            'cast_alive_state', 'present_and_intent', 'dialogue_filter_result',
                            'dialogue_register_and_subtext', 'turn_lens_and_foreshadow',
                        )
                        if isinstance(_sc_item.get(fk), str) and _sc_item.get(fk)
                    ]
                    if _sc_scene_bits:
                        _sc_ctx_parts.append(' '.join(_sc_scene_bits)[:520])
                    else:
                        _sc_ctx_parts.append(' '.join(str(v) for v in _sc_item.values() if isinstance(v, str))[:520])
        _sc_ctx_blob = ' '.join(_sc_ctx_parts)[:2600]
        pb_draft_txt = format_playbook_for_step(
            draft_playbook,
            'draft_chapter',
            stage_engine=_sc_se,
            context_text=_sc_ctx_blob,
            chapter_index=_sc_ch_idx,
        )
        if pb_draft_txt:
            inputs['combo_playbook'] = {
                'combo_id': str(draft_playbook.get('combo_id') or ''),
                'version': int(draft_playbook.get('version') or 1),
                'locked': bool(draft_playbook.get('locked')),
                'guidance': pb_draft_txt,
            }
    if six_step:
        base_prompt += step_reading_prompt('draft_chapter')
    from nw.writer_kb import pre_draft_reference_pack
    from nw.production_methods.sources import step_deconstruct_references, step_method_references
    draft_genre_ids = reference_genre_ids(reference) if reference else []
    draft_combo_id = reference_combo_id(reference) if reference else ''
    draft_combo_profile = (reference.get('card') or {}).get('combo_profile') if isinstance(reference, dict) else None
    has_chapter_script = isinstance(card['body'].get('chapter_script'), list) and bool(card['body']['chapter_script'])
    if has_chapter_script:
        # Lean Step 5 pure-literature mode (L1/L4/L5): inject crisp explicit `5B` cadence/distance/short-sentence/action
        # rules + up to 2 spoiler-safe same-genre craft_technique_cards (`library.db`, same-genre fallback when combo has 0)
        # + `verified_excerpts` + `combo_playbook` + `fact_ledger` + `previous` prose!
        kb_refs = []
        try:
            from nw.narrative_paradigms import select_5b_specs_for_scene
            from nw.step_materials_reader import retrieve_explicit_materials
            pinned_5b = retrieve_explicit_materials(
                store.directory.parent,
                'draft_chapter',
                select_5b_specs_for_scene(scene_body_filtered, limit=3),
                max_chars=180,
                test_mode=store.test_mode,
                purify=True, for_author=True,
            )
            kb_refs.extend({**r, 'layer': 'pinned_5b'} for r in pinned_5b)
        except Exception:
            pass
        try:
            _sc_q_bits = [
                str(scene_body_filtered.get(k) or '')[:120]
                for k in ('title', 'chapter_payoff', 'chapter_causal_spine', 'camera_plan')
                if scene_body_filtered.get(k)
            ]
            for _sc_row in (scene_body_filtered.get('chapter_script') or ())[:3]:
                if isinstance(_sc_row, dict):
                    _sc_q_bits.append(str(_sc_row.get('action_and_natural_turn') or _sc_row.get('action_and_drama_flow') or '')[:120])
            _sc_q = ' '.join(_sc_q_bits).strip()
            decon_5b = step_deconstruct_references(
                store.directory.parent,
                'draft_chapter',
                draft_genre_ids,
                combo_id=draft_combo_id or None,
                limit=2,
                query_text=_sc_q,
            )
            if not decon_5b and draft_combo_id and draft_genre_ids:
                decon_5b = step_deconstruct_references(
                    store.directory.parent,
                    'draft_chapter',
                    draft_genre_ids,
                    combo_id=None,
                    limit=2,
                    query_text=_sc_q,
                )
            _forbid_5b = [str(x).strip() for x in (card['body'].get('forbidden_spoiler_terms') or ()) if len(str(x or '').strip()) >= 2]
            meth_5b = step_method_references(
                store.directory.parent,
                'draft_chapter',
                draft_genre_ids,
                combo_id=draft_combo_id or None,
                limit=1,
            )
            if not meth_5b and draft_combo_id and draft_genre_ids:
                meth_5b = step_method_references(
                    store.directory.parent,
                    'draft_chapter',
                    draft_genre_ids,
                    combo_id=None,
                    limit=1,
                )
            for mr in (meth_5b or ())[:1]:
                mex_s = str(mr.get('excerpt') or '')
                if _forbid_5b and any(ft in mex_s for ft in _forbid_5b):
                    continue
                kb_refs.append({**mr, 'layer': 'corpus_library'})
            for r in (decon_5b or ())[:2]:
                ex_s = str(r.get('excerpt') or '')
                if _forbid_5b and any(ft in ex_s for ft in _forbid_5b):
                    continue
                kb_refs.append({**r, 'layer': 'corpus_library'})
        except Exception:
            pass
    else:
        static_kb_refs = pre_draft_reference_pack(
            store.directory.parent, card['body'], limit=5, test_mode=store.test_mode,
            genre_ids=draft_genre_ids,
            combo_profile=draft_combo_profile if isinstance(draft_combo_profile, dict) else None,
        )
        beats_q = (
            ' '.join(str(b)[:80] for b in (card['body'].get('plot_beats') or ()) if b)
            if isinstance(card['body'].get('plot_beats'), list) else ''
        )
        scene_query = ' '.join(
            str(card['body'].get(k) or '')[:140]
            for k in ('chapter_synopsis', 'goal', 'conflict', 'turn', 'summary', 'beat_role', 'scene_function', 'text')
            if card['body'].get(k)
        ) + (' ' + beats_q if beats_q else '')
        methods = step_method_references(
            store.directory.parent, 'draft_chapter', draft_genre_ids, combo_id=draft_combo_id or None, limit=2,
        )
        decon_mods = step_deconstruct_references(
            store.directory.parent, 'draft_chapter', draft_genre_ids, combo_id=draft_combo_id or None, limit=3, query_text=scene_query,
        )
        # Explicit dual-layer division: NEVER let library.db silently crowd out 05_写正文/ static craft & 板块127!
        dyn_candidates = [*methods[:1], *decon_mods[:2]]
        if draft_combo_id:
            is_action_scene = any(
                tok in scene_query
                for tok in ('斗法', '出剑', '交手', '打斗', '拼杀', '破阵', '厮杀', '出手', '镇压', '杀意', '一拳', '剑气', '决斗', '死战')
            )
            if not is_action_scene:
                combat_ref_tokens = ('实力差', '无伤化解', '震退', '打斗', '斗法', '出剑', '杀招', '交手', '一招制敌', '护卫')
                dyn_candidates = [
                    r for r in dyn_candidates
                    if not any(tok in (str(r.get('key') or '') + ' ' + str(r.get('excerpt') or '')) for tok in combat_ref_tokens)
                ]
        static_tagged = [{**r, 'layer': 'static_craft'} for r in static_kb_refs]
        dynamic_tagged = [{**r, 'layer': 'corpus_library'} for r in dyn_candidates]
        if dynamic_tagged:
            kb_refs = [*static_tagged[:5], *dynamic_tagged[:2]][:7]
        else:
            kb_refs = static_tagged[:5]
    if 'chapter_word_budget' in card['body'] and 'word_budget' in card['body']:
        from nw.length_plan import approved_length_budgets, chapter_progress
        progress = chapter_progress(store, scene_id, snapshot, approved_length_budgets(store, snapshot))
        if progress and 'feasible_min_words' in progress:
            if progress['feasible_min_words'] > progress['feasible_max_words']:
                raise ValueError('WORD_BUDGET: 其余场的已接受和待写篇幅使本场无法同时满足批准的章、场区间，'
                                 '请修订已接受的相关场，或调整章场篇幅方案')
            inputs['chapter_length_progress'] = progress
    design = scene_materials(store, scene_id, scope.scene_ref)
    source_keys = set()
    narration_evidence = []
    if design:
        verify_materials(store.directory.parent, design['materials'])
        checks = scene_checks(design)
        if any(check['profile'] == 'editor' for check in checks) and comparison_draft(store, scene_id, snapshot) is None:
            raise ValueError('MATERIAL_PRECONDITION: cross-chapter review requires a prior chapter draft')
        legacy_preconditions=any(check['profile'] in ('static_binding', 'dynamic_binding', 'static_relation', 'dynamic_relation',
                                   'anchor', 'character_editor') or check['profile']!='method_work' and check['binding'].get('state') for check in checks)
        from nw.materials.chapter_progress import verify_current, writing_preconditions
        progress_preconditions = writing_preconditions(checks, design.get('work_session', {}), design['material_key'])
        narration_states = {c['narration_state_sha256'] for c in checks if 'narration_state_sha256' in c}
        narration_states.update(sha for check in checks for sha in check.get('narration_state_refs', ()))
        narration_states.update(c['situated_known_sha256'] for c in checks if c.get('situated_known_sha256'))
        if legacy_preconditions or progress_preconditions or narration_states:
            author = state_at(store, scope.branch_id, scope.revision, scope.story_order, 'AUTHOR',
                              disclosure, before_scene=scene_id, snapshot=snapshot)
            if narration_states:
                from nw.materials.narration import verify_scene_facts
                narration_evidence = verify_scene_facts(narration_states, author.facts)
            if progress_preconditions:
                operations = None
                if any((check.get('chapter_progress_prior') or {}).get('removal_source')
                       for check in progress_preconditions):
                    from nw.story_state import selected_operations
                    operations = selected_operations(store, snapshot)
                verify_current(progress_preconditions, author.facts, snapshot['slots'], disclosure,
                               operations=operations, story_order=scope.story_order)
            if legacy_preconditions:
                legacy_design={key:value for key,value in design.items() if key!='work_session'}
                verify_preconditions(legacy_design, author.facts, {item['card_id'] for item in snapshot['settings']})
        inputs['ai_world_checks'] = {c['id'] for c in checks if c.get('selection_origin') == 'ai_world'}
        inputs['material_checks'] = writer_checks(design)
        ids = {row['id'] for row in inputs['material_checks']}
        source_keys.update(check_source_keys(check for check in checks if check['id'] in ids))
        source_keys.update(row['source']['key'] for row in design['materials'] if row['source']['id'] in ids)
        source_keys.update(check_source_keys(scene_checks(design, scoped=True)) & _WRITING_SCOPE_KEYS)
    from nw.context.registry import get_provider
    from nw.plot_pacing_specs import build_writer_scene_beat_hint, load_plot_pacing_spec
    from nw.voice_specs import build_writer_voice_packet, infer_scene_function, load_book_voice_spec
    from nw.writing_craft import (
        CHANNEL2_VALVE_WRITER_PROMPT,
        PRE_WRITE_CRAFT_GUIDE,
        build_situation_card,
        load_style_reference,
        resolve_style_reference_item,
    )

    filtered_settings = _filter_settings_for_pov(model_cards, scene_body_filtered, view.holder)
    from nw.director_lens import scene_performer_refs
    performer_refs = scene_performer_refs(scene_body_filtered)
    performing_cards = [c for c in filtered_settings if c.get('kind') == 'character'
                        and (c['card_id'] in performer_refs or c['body'].get('name') in performer_refs)]
    # Keep offstage knowledge and history in the package. Only the performance
    # selectors need currently participating characters' moods and personas.
    for c in performing_cards:
        performer_refs.update((c['card_id'], c['body'].get('name') or ''))
    performance_scene = scene_body_filtered
    if isinstance(scene_body_filtered.get('character_initial_moods'), dict):
        performance_scene = {**scene_body_filtered, 'character_initial_moods': {
            ref: mood for ref, mood in scene_body_filtered['character_initial_moods'].items() if ref in performer_refs}}
    situation_card = build_situation_card(
        scene_body_filtered, view.holder, filtered_settings, facts, has_design=bool(design),
    )
    style_cfg = load_style_reference(store)
    book_voice_spec = load_book_voice_spec(store)
    voice_scene_function = infer_scene_function(
        scene_body_filtered, chapter_index=chapter.index, scene_index=scene.index,
    )
    voice_packet = (
        build_writer_voice_packet(
            book_voice_spec,
            scene_function=voice_scene_function,
        )
        if book_voice_spec else None
    )
    if directed and voice_packet:
        # Share the author's voice and a matching example without turning the
        # default genre's example sentences into forbidden wording for this scene.
        voice_packet = {key: voice_packet[key] for key in (
            'voice_name', 'author_voice_notes', 'micro_contrasts', 'decomposed_voice_fingerprints',
        ) if voice_packet.get(key)}
    # The script has already chosen what to expand and where to stop. Automatic
    # genre pacing guesses would prescribe a second opening or a new chapter hook.
    book_plot_spec = None if directed else load_plot_pacing_spec(store)
    is_ch_end = bool((inputs.get('chapter_length_progress') or {}).get('chapter_end'))
    if not is_ch_end and ch_scene_indices:
        is_ch_end = scene.index == max(ch_scene_indices)
    scene_beat_hint = (
        build_writer_scene_beat_hint(
            book_plot_spec, scene_body_filtered,
            chapter_index=chapter.index, scene_index=scene.index, is_chapter_end=is_ch_end,
        )
        if book_plot_spec else None
    )

    if has_chapter_script and not design:
        # Channel 2 (material_valve): unshackled lean writer system prompt (3 plain principles, 0 rule walls!)
        prompt = CHANNEL2_VALVE_WRITER_PROMPT
        if inputs.get('chapter_length_progress', {}).get('length_mode') == 'tiered':
            from nw.chapter_break import WRITING
            prompt += '\n' + WRITING
    else:
        if inputs.get('chapter_length_progress', {}).get('length_mode') == 'tiered':
            from nw.chapter_break import WRITING
            base_prompt += ' ' + WRITING
        craft_guide_added = False
        from nw.studio.craft_materials import design_genre_ids, writing_genre_guidance
        active_genre_ids = (design_genre_ids(design) if design else []) or draft_genre_ids
        explicit_combo_pb = bool(draft_playbook and not str(draft_playbook.get('combo_id') or '').startswith('auto:'))
        _proj_ref_story = inputs.get('project_card_reference') if isinstance(inputs, dict) else None
        _proj_card_story = (_proj_ref_story.get('card') or _proj_ref_story) if isinstance(_proj_ref_story, dict) else {}
        has_precise_combo = isinstance(_proj_card_story.get('combo_profile'), dict) and bool(_proj_card_story['combo_profile'].get('main_type'))
        if not explicit_combo_pb and not has_precise_combo and (genre_note := writing_genre_guidance(active_genre_ids)):
            base_prompt += ' ' + genre_note
        if design:
            session_stages = (design.get('work_session') or {}).get('stages') or ()
            if session_stages:
                from nw.materials.step_guard import build_continuity_ledger, format_writing_continuity_prompt
                products_map = {row['stage']: row for row in session_stages if isinstance(row, dict) and row.get('stage')}
                ledger = build_continuity_ledger('writing', products_map, [], {
                    'approved_cards': filtered_settings,
                    'current_scene': design.get('material_key') or '',
                    'accepted_state': [asdict(f) for f in view.facts],
                })
                if guard_note := format_writing_continuity_prompt(ledger):
                    base_prompt += ' ' + guard_note
                base_prompt += ' ' + PRE_WRITE_CRAFT_GUIDE
                craft_guide_added = True
        if not craft_guide_added and (design or situation_card is not None or voice_packet is not None or style_cfg['enabled']):
            base_prompt += ' ' + PRE_WRITE_CRAFT_GUIDE
        prompt = base_prompt if six_step else step_material_prompt(base_prompt, WRITING_MATERIAL, source_keys)
    provider = get_provider('story')
    assembled = asdict(provider.build(inputs, card))
    def fits(candidate: dict, *, mandatory: bool = False) -> bool:
        try:
            if validate_capacity is not None:
                validate_capacity(prompt, candidate, source_keys)
            if len(prompt) + len(canonical(candidate)) > char_limit:
                raise BudgetExceeded('CONTEXT_TOO_LARGE: mandatory story inputs exceed the budget')
            return True
        except BudgetExceeded:
            if mandatory:
                raise
            return False

    fits(assembled, mandatory=True)
    dependency_facts = [*view.facts, *narration_evidence]
    predecessors, other_evidence = _previous_refs(store, snapshot, dependency_facts, disclosure)
    earlier = {ref.id for ref in predecessors}
    prior_slots_by_draft = {slot['draft_id']: slot for slot in snapshot['slots'].values()}
    prior_texts: dict[str, tuple[str, list[tuple[int, int]]]] = {}

    def excerpt_source(ident: str) -> tuple[str, list[tuple[int, int]]]:
        if ident not in prior_texts:
            prior_texts[ident] = prior_prose(store, store.get('draft', ident), prior_slots_by_draft[ident], view.holder,
                                             at_story_order=scope.story_order)
        return prior_texts[ident]

    def _enrich_span(span: dict) -> dict:
        did = span.get('draft_id')
        start, end = span.get('start'), span.get('end')
        if isinstance(did, str) and did in earlier and type(start) is int and type(end) is int and 0 <= start < end:
            text, hidden = excerpt_source(did)
            snippet = text[start:end]
            if snippet and len(snippet) <= 240 and not any(start < b and a < end for a, b in hidden):
                return {**span, 'quote': snippet}
        return span

    continuity = [{'entity_id': fact.entity_id, 'predicate': fact.predicate,
                   'spans': [_enrich_span(item) for item in fact.evidence if item.get('draft_id') in earlier]}
                  for fact in view.facts if any(item.get('draft_id') in earlier for item in fact.evidence)]
    adjacent_previous = None
    prior_slots = []
    for cand_scene_id, slot in snapshot['slots'].items():
        cand_scene = store.get('scene', cand_scene_id)
        cand_order = (store.get('chapter', cand_scene.chapter_id).index, cand_scene.index)
        if cand_order < disclosure[:2]:
            prior_slots.append((cand_order, cand_scene_id, slot['draft_id']))
    if prior_slots:
        _, prev_scene_id, prev_draft_id = max(prior_slots, key=lambda row: row[0])
        prev_text, hidden = excerpt_source(prev_draft_id)
        safe_tail = prev_text[max((b for _, b in hidden), default=0):][-1200:]
        if safe_tail.strip():
            adjacent_previous = {'scene_id': prev_scene_id, 'draft_id': prev_draft_id, 'tail_text': safe_tail}
    shared = []
    if disclosure > position(baseline_for(store, scope.branch_id)['disclosure_order']):
        reader = state_at(store, scope.branch_id, scope.revision, scope.story_order, 'READER', disclosure,
                          before_scene=scene_id, snapshot=snapshot)
        known = {(fact.entity_id, fact.predicate, canonical(fact.value)) for fact in view.facts if fact.claim == 'fact'}
        shared = [fact for fact in reader.facts if fact.claim == 'fact' and fact.disclosure_order < disclosure
                  and (fact.entity_id, fact.predicate, canonical(fact.value)) in known]
    already_disclosed = [{'entity_id': fact.entity_id, 'predicate': fact.predicate, 'value': fact.value}
                         for fact in shared]
    style_ref = (
        resolve_style_reference_item(
            store, snapshot, pov=view.holder, story_order=scope.story_order, disclosure=disclosure,
            adjacent_scene_id=adjacent_previous['scene_id'] if adjacent_previous else None,
            excerpt_loader=excerpt_source,
        )
        if style_cfg['enabled'] else None
    )
    optional_parts: list[tuple[str, Any]] = [('continuity', continuity), ('reader', already_disclosed)]
    if kb_refs:
        optional_parts.append(('kb_references', kb_refs))
    if style_ref is not None:
        optional_parts.insert(0, ('style_reference', style_ref))
    try:
        from nw.craft_evolution import load_book_calibration_anchor, monitor_style_drift
        cal_anchor = load_book_calibration_anchor(store)
        if cal_anchor and chapter.index > int(cal_anchor.get('chapter_index') or 1):
            cal_payload = dict(cal_anchor)
            if chapter.index >= 4:
                try:
                    drift_rep = monitor_style_drift(store, scope.branch_id)
                    cur_m = ((drift_rep.get('current_window') or {}).get('metrics') or {})
                    para_drifted = any(
                        isinstance(d, dict) and d.get('metric') == 'avg_paragraph_chars' and float(d.get('delta_pct') or 0) >= 28.0
                        for d in (drift_rep.get('drifts') or ())
                    ) or float(cur_m.get('avg_paragraph_chars') or 0) > 125.0
                    if para_drifted:
                        cal_payload['paragraph_drift_pullback'] = (
                            '近期章节自然段有变长粘连趋势，本章请主动回拉分段呼吸：'
                            '换场地点单立短段定场、一镜一段、换主体与说话人立即换行、关键硬结果独句成段留白。'
                        )
                except Exception:
                    pass
            optional_parts.insert(0, ('calibration_anchor', cal_payload))
    except Exception:
        pass
    try:
        from nw.fact_ledger import build_writer_fact_ledger_packet
        _sc_txt = ' '.join(
            str(scene_body_filtered.get(k) or '')
            for k in ('title', 'chapter_synopsis', 'goal', 'conflict', 'choice', 'entering_state', 'planned_result')
            if scene_body_filtered.get(k)
        )
        scenes = scene_body_filtered.get('chapter_script') or []
        directed_scene = bool(scenes) and all(
            isinstance(sc, dict) and sc.get('action_and_natural_turn')
            for sc in scenes
        )
        if directed_scene:
            _sc_txt += ' ' + ' '.join(
                str(sc.get(k) or '') for sc in scenes
                for k in ('action_and_natural_turn', 'rule_in_action', 'protagonist_inner_shift')
            )
        fl_packet = build_writer_fact_ledger_packet(
            store,
            branch_id=scope.branch_id,
            chapter_index=chapter.index,
            scene_text=_sc_txt,
            forbidden_terms=scene_body_filtered.get('forbidden_spoiler_terms'),
            directed_scene=directed_scene,
        )
        if fl_packet:
            optional_parts.insert(0, ('fact_ledger', fl_packet))
    except Exception:
        pass
    auto_lib_conn = None
    eff_library_conn = library_conn
    if eff_library_conn is None:
        from nw.project_paths import resolve_library_db_path
        lib_db_path = resolve_library_db_path(store)
        if lib_db_path is not None:
            try:
                import sqlite3
                auto_lib_conn = sqlite3.connect(f'file:{lib_db_path}?mode=ro', uri=True, timeout=5)
                auto_lib_conn.row_factory = sqlite3.Row
                eff_library_conn = auto_lib_conn
            except Exception:
                auto_lib_conn = None
    try:
        # Don't pick a conversation example just because there is a script.
        _eff_vex_sf = voice_scene_function or (
            'opening_hook' if (chapter.index == 1 and scene.index == 1) else
            ('' if has_chapter_script else 'dialogue_daily')
        )
        if eff_library_conn is not None and _eff_vex_sf:
            try:
                from nw.verified_excerpts import build_writer_verified_excerpts_packet
                g_ids = list((book_voice_spec or {}).get('genre_ids') or ()) or draft_genre_ids
                sf = _eff_vex_sf
                vex_lim = 1 if has_chapter_script else 2
                vex_packet = build_writer_verified_excerpts_packet(
                    eff_library_conn,
                    type_tags=g_ids or None,
                    combo_id=draft_combo_id or None,
                    scene_function=sf,
                    limit=vex_lim,
                    forbidden_terms=scene_body_filtered.get('forbidden_spoiler_terms'),
                )
                if not vex_packet and draft_combo_id and g_ids:
                    vex_packet = build_writer_verified_excerpts_packet(
                        eff_library_conn,
                        type_tags=g_ids or None,
                        combo_id=None,
                        scene_function=sf,
                        limit=vex_lim,
                        forbidden_terms=scene_body_filtered.get('forbidden_spoiler_terms'),
                    )
                if vex_packet:
                    optional_parts.insert(0, ('verified_excerpts', vex_packet))
            except Exception:
                pass
        # Expression craft cards score directly against the active scene beats & performing cast,
        # so multi-scene directed chapters also receive matched genre/combo expression cards.
        if eff_library_conn is not None:
            try:
                from nw.studio.expression_craft import select_expression_craft_for_scene
                g_ids = list((book_voice_spec or {}).get('genre_ids') or ()) or draft_genre_ids
                _ec_forbid = [str(x).strip() for x in (scene_body_filtered.get('forbidden_spoiler_terms') or ()) if len(str(x or '').strip()) >= 2]
                expr_cards = select_expression_craft_for_scene(
                    eff_library_conn,
                    genre_ids=g_ids or (),
                    combo_id=draft_combo_id or None,
                    scene_body=performance_scene,
                    char_cards=performing_cards,
                    limit=2 if has_chapter_script else 3,
                )
                if _ec_forbid and expr_cards:
                    expr_cards = [
                        ec for ec in expr_cards
                        if not any(
                            ft in f"{ec.get('title', '')} {ec.get('before_ai', '')} {ec.get('after_craft', '')}"
                            for ft in _ec_forbid
                        )
                    ]
                if expr_cards:
                    optional_parts.insert(0, ('expression_craft', [
                        {
                            'id': ec['id'],
                            'category': ec['category'],
                            'category_name': ec['category_name'],
                            'title': ec['title'],
                            'persona_tags': ec.get('persona_tags') or [],
                            'before_ai': ec['before_ai'],
                            'after_craft': ec['after_craft'],
                            'why_better': ec['why_better'],
                        }
                        for ec in expr_cards
                    ]))
            except Exception:
                pass
        # Attitude expression cards are retired to cold storage by default (preventing
        # stereotyped side-character templates); only attach if explicitly requested via `scene_attitude_plan`.
        if eff_library_conn is not None and bool(performance_scene.get('scene_attitude_plan')):
            try:
                from nw.studio.character_atlas import select_attitudes_for_scene
                g_ids = list((book_voice_spec or {}).get('genre_ids') or ()) or draft_genre_ids
                att_cards = select_attitudes_for_scene(
                    eff_library_conn,
                    genre_ids=g_ids or None,
                    combo_id=draft_combo_id or None,
                    scene_body=performance_scene,
                    char_cards=performing_cards,
                    limit_base=1 if has_chapter_script else 2,
                    limit_shift=1,
                )
                if att_cards:
                    optional_parts.insert(0, ('attitude_matrix', [
                        {
                            'id': ac['id'],
                            'lineage': ac['lineage'],
                            'lineage_name': ac['lineage_name'],
                            'name': ac['name'],
                            'trigger_cognition': ac.get('trigger_cognition', ''),
                            'perceived_tier_scope': ac.get('perceived_tier_scope', ''),
                            'dialogue_channel': ac.get('dialogue_channel', ''),
                            'action_channel': ac.get('action_channel', ''),
                            'behavior_channel': ac.get('behavior_channel', ''),
                            'inner_channel': ac.get('inner_channel', ''),
                            **({'bound_pair': ac['bound_pair']} if ac.get('bound_pair') else {}),
                            **({'bound_trigger': ac['bound_trigger']} if ac.get('bound_trigger') else {}),
                        }
                        for ac in att_cards
                    ]))
            except Exception:
                pass
        try:
            from nw.author_memory import query_merged_author_memory
            g_ids = list((book_voice_spec or {}).get('genre_ids') or ()) or draft_genre_ids
            book_mem = query_merged_author_memory(
                eff_library_conn, store, genre_ids=g_ids or None, workflow_stage='writing',
            )
            if book_mem.get('lines'):
                optional_parts.insert(0, ('author_memory', {
                    'lines': book_mem['lines'],
                    'bytes_used': book_mem['bytes_used'],
                    'byte_budget': book_mem['byte_budget'],
                    'omitted_ids': book_mem['omitted_ids'],
                    'omission_notice': book_mem['omission_notice'],
                }))
        except Exception:
            pass
    finally:
        if auto_lib_conn is not None:
            try:
                auto_lib_conn.close()
            except Exception:
                pass
    if scene_beat_hint is not None:
        optional_parts.insert(0, ('scene_beat', scene_beat_hint))
    if voice_packet is not None:
        optional_parts.insert(0, ('voice_spec', voice_packet))
    if situation_card is not None:
        optional_parts.insert(0, ('situation_card', situation_card))
    if memory_layers_payload is not None:
        optional_parts.insert(0, ('memory_layers', memory_layers_payload))
    if adjacent_previous is not None:
        optional_parts.insert(0, ('previous', adjacent_previous))
    omitted = []
    for name, optional in optional_parts:
        trial = asdict(provider.build({**inputs, name: optional}, card))
        if fits(trial):
            inputs[name] = optional
            assembled = trial
        elif optional:
            omitted.append(name)
    if inputs.get('reader'):
        predecessors, other_evidence = _previous_refs(store, snapshot, [*dependency_facts, *shared], disclosure)
    selection = select_rules(store, scene_ref, view)
    selected = []
    for mapping in selection.mappings:
        trial = asdict(provider.build({**inputs, 'mappings': [*selected, mapping]}, card))
        if not fits(trial):
            selection.excluded_reasons.append({'ref': mapping['ref'], 'reason': 'OPTIONAL_CONTEXT_BUDGET'})
        else:
            selected.append(mapping)
            assembled = trial
    selection.mappings = selected
    selection.selected_refs = [_ref(m['ref']) for m in selected]
    cards = [card, *settings, *(read_card(store, _ref(m['ref'])) for m in selected)]
    cards.extend(chapter_field_sources)
    if outline_title and (chapter_title != chapter.title or inputs.get('resolved_scene_title')):
        cards.extend(vol for vol, _ in title_sources)
    receipts = {}
    for item in cards:
        for raw in item['source_refs']:
            source = SourceRef(**raw)
            read_span(store, source)
            receipts[source] = raw
    # Keep audit data outside the model-visible package so omissions cannot leak context.
    refs = tuple(dict.fromkeys(card_input_ref(item) for item in cards))
    check_inputs_current(store, list(refs))
    if cast_guards:
        from nw.materials.cast_design import guard_writer_package
        guard_writer_package(cast_guards, facts, inputs.get('material_checks', []), assembled)
    return StoryWork(scope, disclosure, assembled,
                     legacy_ref('brief', store.project().id, brief) if brief else None,
                     tuple({'card_id': ref.id, 'version': ref.version} for ref in refs),
                     tuple(receipts.values()), predecessors, (*refs, *other_evidence), asdict(selection),
                     content_sha256(design) if design else None, prompt, tuple(sorted(source_keys)), tuple(omitted))

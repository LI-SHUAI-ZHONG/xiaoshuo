"""Compose the same reviewer and reviser messages for capacity checks and execution."""
from collections.abc import Iterable
from dataclasses import asdict

from nw.materials.evidence import PROMPT as MATERIAL_REVIEW_PROMPT
from nw.materials.network_layers import POLICY as NETWORK_LAYER_POLICY, REVIEW_INSTRUCTION as NETWORK_LAYER_REVIEW
from nw.materials import narration_review
from nw.materials.phase_routes import REFERENCE_READING
from nw.materials.stage_input import check_source_keys, step_material_prompt
from nw.models import Draft
from nw.task_models import canonical
from nw.xingyue_core import format_xingyue_step_guide

ACTION_ORDER_REASON = ''
ACTION_REVIEW_PROMPT = ''


REVIEW_PROMPT = (
    '你是小说审稿编辑。先像读者一样读前文和本章，再核对章纲、细纲、角色与世界事实。'
    '按正文实际读感判断，独自试错、犹豫、相处或安静收尾都可能值得读。\n'
    + REFERENCE_READING + '\n'
    '先按正文独立还原转折。换了办法或有人退出后，原先的约定、开销和代价哪些还成立？如果必须借助大纲才能说通，指出读者缺的依据。若关键经过被跳过、旁枝抢走成因，或与人物当时的处境相冲，'
    '用 speaker_or_logic_error 或 causal_or_spoiler_error 指出缺失或相冲的依据。\n'
    '核对本章人称、知情范围与披露顺序。区分人物猜测、读者所知和确实发生的事。已授权的独立副视角按当段核对。'
    '越界或失去视角用 pov_or_sensory_leak 或 missing_lens_or_pov_shift。\n'
    '看人物的做法和对话是否符合处境、关系和能力。无关人物挤掉主角经历、人物为解释已知事实反常行事，'
    '用 hierarchy_or_protagonist_drift 或 low_iq_action_or_dialogue。\n'
    '重复解说、琐碎拖延或关键转折只剩结论，用 flat_cognition_or_ai_tone。判重复要对照前后两处，'
    '有新判断、立场或情感分量时保留。读者能从行动看懂的事无需补解释。\n'
    '仅报告有原文依据的问题与影响，健康段落一字不动。无问题返回 pass、PASS_UNTOUCHED 和空 issues。'
    '审稿不代写正文。\n'
    + format_xingyue_step_guide('review_and_update', '6') + '\n'
    '只输出单个合法 JSON：{"recommendation":"pass或revise","verdict":"PASS_UNTOUCHED或NEEDS_SURGICAL_FIX","notes":"编辑结论","core_changes":[],"repair_scope":"local|structural|chapter_card","target_paragraphs":[0基段落号],"issues":[{"flaw_type":"","excerpt_anchor":"待改正文原句","reader_evidence":"判重复时引用另一处正文，可省略","diagnosis":""}]}。'
    '若下游场景卡偏离已批准的逐章详纲，引用两级原文，指出正文应恢复的事实及其在后文的影响。'
    '若只改局部会令其余段落仍沿错误前提发展，将 repair_scope 设为 structural。'
    '只有影响核心人物目标、世界规则、重要生死、视角形式或终局承诺的变化才填入 core_changes。'
)
REVISE_PROMPT = (
    '根据审稿证据和原稿修订完整正文。保持已确认的故事结果、人称、披露边界和原稿口吻。'
    '若决定成败的经过被省略，让读者从人物经历中读懂那次选择。若事件已写清，收掉重复解释。'
    '只改受影响的句段，留住人物独有的判断和话里分寸，连读前后确认承接。只输出完整修订正文。\n'
    + REFERENCE_READING
)


def draft_messages(package: dict, purpose: str, draft: Draft, review: dict | None, contract: dict | None,
                   material: str, writing_keys: Iterable[str], length_feedback: list[str] | None = None,
                   *, genre_ids: list[str] | tuple[str, ...] | None = None,
                   craft_specs: dict | None = None,
                   pre_review_note: str = '',
                   revision_diff_note: str = '',
                   use_natural_briefing: bool = False) -> tuple[list[dict], str]:
    data = {'context': package, 'draft': asdict(draft)}
    if review is not None:
        checks = review.get('material_checks', ())
        # The independent reviewer can see author-only design and earlier chapter prose.
        if checks and purpose == 'revise':
            ordered_actions_failed = any(check.get('reason') == ACTION_ORDER_REASON for check in checks)
            visible_checks = []
            for check in checks:
                status = check['status']
                if status == 'pass' and check['id'].startswith('work:layer:'):
                    status = check['layer_check']['status']
                visible = {'id': check['id'], 'status': status}
                if status != 'pass' and check['id'].startswith(narration_review.PREFIX):
                    visible.update(narration_review.revision_feedback(check, draft))
                if status != 'pass' and check['id'].startswith('work:cast-presence:'):
                    visible['fix'] = '按本场批准的角色与任务写出他们实际在场的言语或动作。仅被谈起的人仍保留在转述中。'
                visible_checks.append(visible)
            data['review'] = {
                'recommendation': review.get('recommendation'),
                'notes': (ACTION_ORDER_REASON if ordered_actions_failed else
                          '在现有披露范围内，复核写作包中的检查点和场景叙述。'),
                'material_checks': visible_checks,
            }
            from nw.context.stage_briefings import prose_issues_for_revision
            if prose_issues := prose_issues_for_revision(review):
                data['review']['issues'] = prose_issues
        else:
            data['review'] = {key: value for key, value in review.items() if key != 'length_feedback'}
    if length_feedback:
        data['length_feedback'] = length_feedback
    prompt, version = (REVIEW_PROMPT, 'novel-review-v1') if purpose == 'review' else (REVISE_PROMPT, 'novel-revise-v1')
    appended = ''
    if purpose == 'review':
        try:
            import json as _json_sm
            from nw.platform_channels import DEFAULT_PLATFORM_CHANNEL, format_platform_step_guidance, normalize_platform_channel
            _rev_plat = DEFAULT_PLATFORM_CHANNEL
            if isinstance(package, dict):
                if package.get('platform_channel'):
                    _rev_plat = normalize_platform_channel(package.get('platform_channel'))
                else:
                    for _it in (package.get('items') or ()):
                        if isinstance(_it, dict) and _it.get('source') == 'project_card_reference':
                            _parsed_pc = _json_sm.loads(str(_it.get('text') or '{}'))
                            _pc_body = _parsed_pc.get('card') if isinstance(_parsed_pc.get('card'), dict) else _parsed_pc
                            if isinstance(_pc_body, dict) and _pc_body.get('platform_channel'):
                                _rev_plat = normalize_platform_channel(_pc_body.get('platform_channel'))
                                break
            if _rev_plat_txt := format_platform_step_guidance(_rev_plat, 'review'):
                appended += '\n' + _rev_plat_txt
        except Exception:
            pass
    if purpose == 'revise' and length_feedback and any(k in ' '.join(length_feedback) for k in ('不足', '低于', '偏短', '少')):
        from nw.expansion_advisor import diagnose_and_advise_expansion
        exp = diagnose_and_advise_expansion(draft.text)
        appended += '\n' + exp['prompt_block']
    if contract is not None:
        data['material_review'] = contract
        appended = ' ' + MATERIAL_REVIEW_PROMPT
        if any(check.get('profile') == 'cast_presence_review' for check in contract['checks']):
            from nw.materials.cast_appearances import PROMPT as CAST_REVIEW
            appended += ' ' + CAST_REVIEW
        if any('action_order' in check for check in contract['checks']):
            appended += ' ' + ACTION_REVIEW_PROMPT
        if any(check['id'].startswith(narration_review.PREFIX) for check in contract['checks']):
            current = any('narrative_person' in check for check in contract['checks'])
            appended += ' ' + (narration_review.PROMPT if current else narration_review.LEGACY_PROMPT)
        from nw.materials.passage_review import review_prompt as passage_prompt
        if passage := passage_prompt(contract['checks']):
            appended += ' ' + passage
        from nw.materials.passage_craft import review_prompt as craft_prompt
        if craft := craft_prompt(contract['checks']):
            appended += ' ' + craft
        if any(check.get('layer_contract', {}).get('policy') == NETWORK_LAYER_POLICY for check in contract['checks']):
            appended += ' ' + NETWORK_LAYER_REVIEW
    from nw.chapter_break import REVIEW as BREAK_REVIEW, WRITING as BREAK_WRITING, chapter_end
    if chapter_end(package):
        appended += ' ' + (BREAK_REVIEW if purpose == 'review' else BREAK_WRITING)
        if purpose == 'revise' and review and review.get('chapter_break'):
            data['chapter_break_revision'] = '补完末段动作或对话，在自然节拍换章。'
    has_explicit_combo_playbook = any(
        isinstance(it, dict)
        and it.get('source') == 'combo-playbook'
        and '"combo_id":"auto:' not in str(it.get('text') or '').replace(' ', '')
        for it in (package.get('items') or ())
    )
    has_precise_combo_profile = bool(
        isinstance(package.get('combo_profile'), dict) and package['combo_profile'].get('main_type')
    ) or any(
        isinstance(it, dict)
        and (
            (isinstance(it.get('combo_profile'), dict) and it['combo_profile'].get('main_type'))
            or (
                it.get('source') == 'project_card_reference'
                and '"combo_profile"' in str(it.get('text') or '')
                and '"main_type"' in str(it.get('text') or '')
            )
        )
        for it in (package.get('items') or ())
    )
    if genre_ids and not has_explicit_combo_playbook and not (purpose in ('write', 'revise') and has_precise_combo_profile):
        from nw.studio.craft_materials import review_genre_guidance, writing_genre_guidance
        note = review_genre_guidance(genre_ids) if purpose == 'review' else writing_genre_guidance(genre_ids)
        if note:
            appended += ' ' + note
    from nw.craft_specs import build_review_craft_guards
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, ANTI_AI_REVISE_GUIDE, package_uses_craft_layers
    # In natural-briefing review mode, REVIEW_PROMPT already unifies all surgical review checks cleanly;
    # avoid stacking duplicate ANTI_AI_REVIEW_GUIDE walls (preserve for legacy raw-JSON review tests & revise mode).
    if (contract is not None or bool(genre_ids) or package_uses_craft_layers(package)) and not (purpose == 'review' and use_natural_briefing):
        appended += ' ' + (ANTI_AI_REVIEW_GUIDE if purpose == 'review' else ANTI_AI_REVISE_GUIDE)
    if craft_guard := build_review_craft_guards(package, specs=craft_specs, max_chars=240 if (purpose == 'review' and use_natural_briefing) else 450):
        appended += ' ' + craft_guard
    if purpose == 'review' and pre_review_note:
        appended += ' ' + pre_review_note + ' 只依据正文证据、机检线索与已确认规范核验，且必须优先保住小说直接演出的现场感——严禁为了证明合规逼写手往正文塞规则科普、动机解释或“看不清/不知情”自证句。'
    if purpose == 'review' and revision_diff_note:
        appended += '\n' + revision_diff_note + ' 对照旧问题核实本次改动，再连读改动前后的正文，检查修补是否带来新的解释、复述、因果或身份错位。'
    keys = check_source_keys(contract['checks']) if contract else writing_keys
    from nw.context.stage_briefings import EDITOR_FACT_RELEVANCE
    appended += '\n' + EDITOR_FACT_RELEVANCE
    if use_natural_briefing:
        from nw.context.stage_briefings import compile_review_or_revise_briefing
        body = compile_review_or_revise_briefing(
            package,
            purpose,
            draft.text,
            data.get('review'),
            length_feedback=length_feedback,
            chapter_break_revision=str(data.get('chapter_break_revision') or ''),
            material_review=contract,
        )
    else:
        body = canonical(data)
    prompt = step_material_prompt(prompt, material, keys)
    messages = [{'role': 'system', 'content': prompt+appended}, {'role': 'user', 'content': body}]
    return messages, version

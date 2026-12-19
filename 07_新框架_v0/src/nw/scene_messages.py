"""Compose the same reviewer and reviser messages for capacity checks and execution."""
from collections.abc import Iterable
from dataclasses import asdict

from nw.context.chapter_handoff import directed_scene
from nw.materials.evidence import PROMPT as MATERIAL_REVIEW_PROMPT
from nw.materials.network_layers import POLICY as NETWORK_LAYER_POLICY, REVIEW_INSTRUCTION as NETWORK_LAYER_REVIEW
from nw.materials import narration_review
from nw.materials.phase_routes import NON_PROSE_BOUNDARY, REFERENCE_READING
from nw.materials.stage_input import check_source_keys, step_material_prompt
from nw.models import Draft
from nw.task_models import canonical
from nw.xingyue_core import format_xingyue_step_guide

ACTION_ORDER_REASON = ''
ACTION_REVIEW_PROMPT = ''


REVIEW_PROMPT = (
    '你是小说终审主编。先按读者能看到的文字连读前文和现稿。哪里读不懂、提前说破、只剩结论或事情没有结果？'
    '再对照分场、章纲和已定事实，查清问题出在设计、交接还是落笔。'
    '【审稿保护红线】只有缺失的过程使后续行动无法成立时才建议补写。避免为交代已知事实增加对白，或用重复点头、抬手等木偶微动作填满谈话。健康段落一字不动。\n'
    + REFERENCE_READING + '\n'
    '一句直叙也能把事写清。再出现的动作或话若改变了人物感受、关系或读者对这一刻的理解，应保留其作用。'
    '文风看整篇叙述；评对白时看眼前这个人的性格、关系和处境。机检的词句只提供位置，能指出正文中实际失去什么、前后哪里相冲，再建议动笔。\n'
    '1. `speaker_or_logic_error` & `causal_or_spoiler_error`（时空连续性 × 因果先后 × 防剧透）：核对人名物件、游标、`causal_order_note` 与未解锁机密词（保护已获准的 `surface_mystery` 表层谜题与核心剧情道具分量）；重点核查关键节点时间/空间断裂与空间瞬移（如高危搏杀或追兵在侧时，跳过即时脱险、躲巡查与主角确认安全的过程而一句跳回安全地），同时留意把零风险善后家务水成流水账，保护一句利落转场桥。\n'
    '2. `pov_or_sensory_leak`（POV 知情边界与人称一致）：对照本章 `narrative_person` 与各场 `scene_pov_mode`、`camera_direction`，区分人物推断与已知事实。'
    '限知场（`first`/`third_limited`）避免上帝视角宣布视角外结果或切入对手脑内；全知/弹性场（`third_omniscient`）尊重获准的核心对手/配角心理与群像局面，不误判为越界；'
    '独立 `***` 分隔的授权副视角（`secondary_pov_cut`）或显式混用人称节点（`first_insert`/`second_insert`）只核查是否清晰分隔、迅速完成定位重置、未在同一自然段内乱漂人称。'
    '场内行动本来可见时无需另写一次“看见”。\n'
    '3. `hierarchy_or_protagonist_drift` 与 `low_iq_action_or_dialogue`。对照主角推进线和亲身经历感，看人物凭什么在这里、当时知情多少，'
    '这句话是说给谁听的。若旁人替主角完成了原定属于他的判断，或交谈只重复双方已经知道的事，指出原句及实际损失。\n'
    '4. `flat_cognition_or_ai_tone` 与 `missing_lens_or_pov_shift`。按人物此刻所求通读。'
    '主角独处时的一次尝试或转念（`protagonist_inner_shift`）也可能正是本章最值得看的经历。'
    '对照 `chapter_payoff`、`chapter_hook` 与 `ooc_redline`，看关键经历是否被几句结论跳过，实际结果和各人的去留是否清楚。'
    '事已了结或安静收尾都可成立。若后文重复解说，引用读者早已读懂的前文和可删并的后文，保留后来才有的感受、分歧和决定。\n'
    '   **【主编保护红线 · PASS_UNTOUCHED】**尊重不同情节的自然对白比重和原稿语气。整章无实质问题才同时返回 `recommendation:"pass"`、`verdict:"PASS_UNTOUCHED"`、空 issues。读者能从经过看懂的因果，无需补写解释。确有问题则返回 revise，逐条给出所在段原文与诊断。\n'
    + format_xingyue_step_guide('review_and_update', '6') + '\n'
)
REVIEW_OUTPUT = (
    '只输出单个合法 JSON：{"recommendation":"pass或revise","verdict":"PASS_UNTOUCHED或NEEDS_SURGICAL_FIX","notes":"编辑结论","core_changes":[],"repair_scope":"local|structural|chapter_card","target_paragraphs":[0基段落号],"issues":[{"flaw_type":"","excerpt_anchor":"待改正文原句","reader_evidence":"判重复时引用另一处正文，可省略","diagnosis":""}]}。'
    '若场景卡和章纲的关键事实相冲，引用两级原文，指出对后文的影响，repair_scope 选 chapter_card。'
    '若只改局部会令其余段落仍沿错误前提发展，将 repair_scope 设为 structural。'
    '只有影响核心人物目标、世界规则、重要生死、视角形式或终局承诺的变化才填入 core_changes。'
)
REVIEW_PROMPT += REVIEW_OUTPUT


def _scene_review_prompt(scene: dict) -> str:
    """Review this delivery under the POV that actually applies to it."""
    modes = {sc.get('scene_pov_mode') or scene.get('narrative_person') for sc in scene['chapter_script']}
    if (scene.get('secondary_pov_beats') or scene.get('person_mix_beats') or len(modes) > 1
            or modes.intersection(('secondary_pov_cut', 'first_insert', 'second_insert'))):
        viewpoint = '逐场对照已授权的视角和人称，换场后能否认清在跟谁经历、各人知道多少？'
    elif 'third_omniscient' in modes:
        viewpoint = '叙述者可以写不同人的心思。核对各人据以行动的消息是否确实传到了他那里。'
    else:
        viewpoint = '对照视角人物亲见、听说和猜测的事，查有没有把对方私下的想法写成他已经知道的事实。'
    return (
        '你是小说终审编辑。先接着前文读这次的正文，再对照本场分工、知情和结果。'
        '人物为什么这样做，这句话在对谁说，哪一步改变了处境或想法？'
        '看关键经历有没有被一句结论跳过，写到本场该停的地方了吗？已了结的事可以安静收住。'
        + viewpoint + '\n'
        '核对人名、时地、物件和因果。台账缺一项不足以判错，知情也不等于同意或行动。'
        '分场省略的过程，只有缺了它会使后续行动无法成立时才建议补写。'
        '读者从言行已能体会的意思，不必补解释。重复的话若改变了情感、关系或选择，保留这次变化。'
        '从原文查清问题出在设计、交接还是落笔，机检只供定位。\n'
        '无实质问题返回 pass、PASS_UNTOUCHED 和空 issues。确有问题才返回 revise，引用原句，说明损失和最小改法。'
        + REVIEW_OUTPUT
    )


REVISE_PROMPT = (
    '根据冻结的工作包、旧稿和审稿意见修订本场。保持作者已确认的设定、披露边界和原稿的叙述口吻。\n'
    '【星月法 20 · 最小可行局部修订】严格对照审稿定位的具体句段与最小改法动笔，保留原段承担的剧情功能，健康段落一字不动；'
    '遇无阻力位移/穿戴/起居水段或另起段科普解说句直接收紧压短，遇过简干瘪的关键转折按原稿气口补实细节，改完后回看改过的段落是否顺畅接上前后文。\n'
    '场面或说话人改变时让读者能够辨明，按正文语气留出分段。只输出完整修订正文。'
    '叙述节拍需要修订时，对照同号工作包和旧稿定位调整知情者、讲述次序或实际效果。\n'
    + REFERENCE_READING
)


def draft_messages(package: dict, purpose: str, draft: Draft, review: dict | None, contract: dict | None,
                   material: str, writing_keys: Iterable[str], length_feedback: list[str] | None = None,
                   *, genre_ids: list[str] | tuple[str, ...] | None = None,
                   craft_specs: dict | None = None,
                   pre_review_note: str = '',
                   revision_diff_note: str = '',
                   use_natural_briefing: bool = False) -> tuple[list[dict], str]:
    if purpose == 'revise' and not use_natural_briefing:
        from nw.context.chapter_handoff import revision_package
        package = revision_package(package)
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
    scene = directed_scene(package)
    if scene and purpose == 'review':
        prompt = _scene_review_prompt(scene)
    appended = ''
    if purpose == 'review':
        prompt += '\n' + NON_PROSE_BOUNDARY + '\n审稿可按需短引原稿作证，只交诊断和修改意见。'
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
            if scene:
                _rev_plat_txt = format_platform_step_guidance(_rev_plat, 'draft_prose', compact=True)
            else:
                _rev_plat_txt = format_platform_step_guidance(_rev_plat, 'review')
            if _rev_plat_txt:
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
    if not scene and genre_ids and not has_explicit_combo_playbook and not (purpose in ('write', 'revise') and has_precise_combo_profile):
        from nw.studio.craft_materials import review_genre_guidance, writing_genre_guidance
        note = review_genre_guidance(genre_ids) if purpose == 'review' else writing_genre_guidance(genre_ids)
        if note:
            appended += ' ' + note
    from nw.craft_specs import build_review_craft_guards
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, ANTI_AI_REVISE_GUIDE, package_uses_craft_layers
    # In natural-briefing review mode, REVIEW_PROMPT already unifies all surgical review checks cleanly;
    # avoid stacking duplicate ANTI_AI_REVIEW_GUIDE walls (preserve for legacy raw-JSON review tests & revise mode).
    if not scene and (contract is not None or bool(genre_ids) or package_uses_craft_layers(package)) and not (purpose == 'review' and use_natural_briefing):
        appended += ' ' + (ANTI_AI_REVIEW_GUIDE if purpose == 'review' else ANTI_AI_REVISE_GUIDE)
    if not scene and (craft_guard := build_review_craft_guards(package, specs=craft_specs, max_chars=240 if (purpose == 'review' and use_natural_briefing) else 450)):
        appended += ' ' + craft_guard
    if purpose == 'review' and pre_review_note:
        appended += '\n' + pre_review_note
    if purpose == 'review' and not scene:
        appended += ' 核查剧本标明「实时场景/减速延展」的关键戏份是否当场演活（scene），同时尊重剧本标明「概要带过/时间省略」的利落裁剪，不逼写手把过渡段水成长篇流水账。'
        from nw.operational_cards import render_operational_cards_block
        _cp6 = None
        for _it in (package.get('items') or ()):
            if isinstance(_it, dict) and isinstance(_it.get('combo_profile'), dict) and _it['combo_profile']:
                _cp6 = _it['combo_profile']
                break
        if _cp6 is None and isinstance(package.get('combo_profile'), dict):
            _cp6 = package['combo_profile']
        if _op6 := render_operational_cards_block(
            'step6', substep='6a', limit=3, compact=True, heading='\n【星月审稿手术刀卡】',
            genre_ids=list(genre_ids or ()), combo_profile=_cp6, include_library_cards=False,
        ):
            appended += _op6
    if purpose == 'review' and revision_diff_note:
        appended += '\n' + revision_diff_note + ' 对照旧问题核实本次改动，再连读改动前后的正文，检查修补是否带来新的解释、复述、因果或身份错位。'
    keys = check_source_keys(contract['checks']) if contract else writing_keys
    from nw.context.stage_briefings import EDITOR_FACT_RELEVANCE
    if not scene or purpose != 'review':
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

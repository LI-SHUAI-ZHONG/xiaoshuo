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

ACTION_ORDER_REASON = ''
ACTION_REVIEW_PROMPT = ''


REVIEW_PROMPT = (
    '你是独立审稿编辑。请基于章节卡、出场人物卡、世界卡、本书专属模板质检标尺、前文与本场正文，从以下 4 个核心维度审查：\n'
    + REFERENCE_READING + '\n'
    '1. 剧情完成度与主角主体性：本章是否完成了章节卡的核心事件、关键选择、权限与代价？本章规划的核心看点落点（chapter_payoff）与章尾追读钩子（chapter_hook）是否按本书类型承诺当场演实，而不是一笔带过？关键转折与推进是否由主角主动抉择挣得（有无配角抢高光代打、机械降神或对手强行降智）？有无违背本书已确认的世界规则、资源或能力边界？\n'
    '2. 人物合理性：出场人物的言行、反应和决策是否符合各自人物卡的欲望、说话腔调、处事习惯、反差辨识点与 OOC 红线（ooc_redline）？遮住名字能否从对白声部与行事逻辑分清角色？有无触犯各自绝不 OOC 禁区、刻意复读廉价口头禅/打卡小动作或扁平贴标签？面对他人言行刺激或局势变化时，是否带着入场初始心情与自身认知产生即时的情绪波动、活人内心戏与抉择转向，而不是无情绪照剧本念词？各角色对他人的态度是否严格符合其自身眼中的对方位阶与当前认知（不知情者不越界提前敬畏主角或提前改观，亲历变化者通过贴合本场情境的改口、动作距离或神态细节外化态度与心理转变）？决策与情感反应是否合乎人物处境逻辑（无莫名强行降智或违背人设底线）？若本章涉及核心人物弧光推进（arc_beat），转变是否有递进压力、真实选择与代价支撑，并通过旧我对照、具体行动或他人态度变化让读者真切感受到人物成长或关系推进（非廉价嘴遁、儿戏洗白或旁白空喊口号）？\n'
    '3. 知情边界：人物是否越过了当前视角的知情范围（不能提前知道未获知的信息）？\n'
    '4. 文字有效性、画面感与转场：叙事能否稳定支撑本章视角和代入，读者能否从具体场面、核心看点兑现与他人反馈中真切感受到主角分量与章末变化？空间站位与随剧情起作用的现场细节是否清晰可感（无真空白板对白、动作空间瞬移脱节或无内心机械摄像机流水账）？跨时间/空间转场是否顺滑、新场前两句是否落稳新时空与处境（无拖沓的无效赶路过场或硬切迷失）？\n'
    '不要强求逐条动作清单或资料引用回执。只输出 JSON '
    '{"recommendation":"pass或revise","notes":"具体意见","core_changes":[]}；'
    '需要修订时可附带可选字段 "repair_scope":"local（局部修订正文）或structural（整章重写）或chapter_card（章节卡逻辑/动机根源问题，建议回第4步调整细纲）" '
    '及 "target_paragraphs":[0基段落号] 以便精准局部手术修订。'
    '只有影响核心人物目标、世界规则、重要生死、视角形式或终局承诺的变化才填入 core_changes。'
)
REVISE_PROMPT = (
    '根据冻结的工作包、旧稿和审稿意见修订本场。保持作者已确认的设定与披露边界，只输出完整修订正文。'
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
    data = {'context': package, 'draft': asdict(draft)}
    if review is not None:
        checks = review.get('material_checks', ())
        # The independent reviewer can see author-only design and earlier chapter prose.
        if checks:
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
        else:
            data['review'] = {key: value for key, value in review.items() if key != 'length_feedback'}
    if length_feedback:
        data['length_feedback'] = length_feedback
    prompt, version = (REVIEW_PROMPT, 'novel-review-v1') if purpose == 'review' else (REVISE_PROMPT, 'novel-revise-v1')
    appended = ''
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
    has_combo_playbook = any(
        isinstance(it, dict) and it.get('source') == 'combo-playbook'
        for it in (package.get('items') or ())
    )
    if genre_ids and not has_combo_playbook:
        from nw.studio.craft_materials import review_genre_guidance, writing_genre_guidance
        note = review_genre_guidance(genre_ids) if purpose == 'review' else writing_genre_guidance(genre_ids)
        if note:
            appended += ' ' + note
    from nw.craft_specs import build_review_craft_guards
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, ANTI_AI_REVISE_GUIDE, package_uses_craft_layers
    if contract is not None or bool(genre_ids) or package_uses_craft_layers(package):
        appended += ' ' + (ANTI_AI_REVIEW_GUIDE if purpose == 'review' else ANTI_AI_REVISE_GUIDE)
    if craft_guard := build_review_craft_guards(package, specs=craft_specs, max_chars=450):
        appended += ' ' + craft_guard
    if purpose == 'review' and pre_review_note:
        appended += ' ' + pre_review_note + ' 只依据正文证据、机检线索与已确认规范核验，不自由主观评价“文笔好坏”。'
    if purpose == 'review':
        appended += ' 核查本场核心冲突与关键节拍是否当场展开演出（scene），而非仅用一两句旁白概述带过（summary）或遗漏（missing）。'
    if purpose == 'review' and revision_diff_note:
        appended += '\n' + revision_diff_note + ' 请结合上述改前/改后差异核验是否已修复原问题，并检查是否存在未授权段落的越界破坏。'
    keys = check_source_keys(contract['checks']) if contract else writing_keys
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

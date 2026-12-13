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
    '你是小说终审主编。先通读前文节选和本章，再用批准的因果主线、人物卡、章节卡与世界游标核对。'
    '区分事情在故事里发生过与文本必须让读者目睹：若批准的叙事另有明示，或正文写出相反事实，或省去这一因果让后续行动无法成立，'
    '指出具体依据再要求补写；可由前后文读出的日常过程允许略过。动作或对白已经能让人明白的取舍，无需再补内心自证。健康段落一字不动。\n'
    + REFERENCE_READING + '\n'
    '一句直叙也能把事写清。再出现的动作或话若改变了人物感受、关系或读者对这一刻的理解，应保留其作用。'
    '文风看整篇叙述；评对白时看眼前这个人的性格、关系和处境。机检的词句只提供位置，能指出正文中实际失去什么、前后哪里相冲，再建议动笔。\n'
    '1. `speaker_or_logic_error` & `causal_or_spoiler_error`（时空连续性 × 因果先后 × 防剧透）：核对人名物件、游标、`causal_order_note` 与未解锁机密词（保护已获准的 `surface_mystery` 表层谜题与核心剧情道具分量）；**严查关键节点时间/空间断裂与空间瞬移**（如高危搏杀或追兵在侧时，跳过即时死里逃生、屏息躲巡查与主角眼耳确认安全的过程而一句瞬移跳回安全地），同时严查把零风险善后家务（洗工具、换衣沉石、插门闩拉窗布）水成流水账，保护一句利落转场桥。\n'
    '2. `pov_or_sensory_leak`（POV 知情边界）：对照本章 `narrative_person` 与 `camera_direction`，区分人物推断与已知事实。单视角严禁上帝视角宣布视角外结果或切入对手脑内；场内行动本来可见时无需另写一次“看见”。弹性视角尊重本章获准的焦点转换。\n'
    '3. `hierarchy_or_protagonist_drift` & `low_iq_action_or_dialogue`（角色常识智商 × 主角光彩、主角推进线、性格绑定爽感与亲身经历感）：严查降智“边说边做”与逻辑失真（如边搏杀边喊战术解说台词、当着外人面边处理刀伤或藏匿重宝边闲聊、每句台词机械硬绑木偶微动作）；核对出场角色是否贴合各自身份、生活前置与利益自然行事，杜绝无故凑人排班对话或配角喧宾夺主。\n'
    '4. `flat_cognition_or_ai_tone` & `missing_lens_or_pov_shift`：若旁白重复解释已经演明的动机或结果，指出可省的原句。保护主角独处时判断未知与拿定主意的自主思考（`protagonist_inner_shift`）。人物沉默或省去内心说明也能成戏；按 `chapter_payoff`、`chapter_hook` 与 `ooc_redline` 判断实际选择和后果。\n'
    '顺着事件读：前文或本章已演清的过程，后一次演到哪里才有新的阻碍、代价、决定或关系变化？核对相邻段、来回对白和章末最后几段。若删掉后一次讲述，读者仍知道同一件事、人物仍作同一选择，指出最早已写清的原句和后文可合并之处。角色试探、隐瞒、改口、付代价、用新信息推翻旧打算，或因关系不同而必须向另一个人说起，均可能值得再写；内心判断带来的取舍要保留。不要因名词复现或安静收尾判错。章节卡规定的事写到了，也要看它在正文中怎样发生。\n'
    '   **【审稿保护红线 · PASS_UNTOUCHED】**尊重不同戏型的自然对白比重与句式呼吸；整章无实质问题才同时返回 `recommendation:"pass"`、`verdict:"PASS_UNTOUCHED"`、空 issues，不逼写手补“因为/所以”自证解释。确有问题则返回 revise，逐条给出所在段原文与诊断。\n'
    '只输出单个合法 JSON：{"recommendation":"pass或revise","verdict":"PASS_UNTOUCHED或NEEDS_SURGICAL_FIX","notes":"编辑结论","core_changes":[],"repair_scope":"local|structural|chapter_card","target_paragraphs":[0基段落号],"issues":[{"flaw_type":"","excerpt_anchor":"待改正文原句","reader_evidence":"判重复时引用另一处正文，可省略","diagnosis":""}]}。'
    '若下游场景卡偏离已批准的逐章详纲，引用两级原文，指出正文应恢复的事实及其在后文的影响。'
    '若只改局部会令其余段落仍沿错误前提发展，将 repair_scope 设为 structural。'
    '只有影响核心人物目标、世界规则、重要生死、视角形式或终局承诺的变化才填入 core_changes。'
)
REVISE_PROMPT = (
    '根据冻结的工作包、旧稿和审稿意见修订本场。保持作者已确认的设定、披露边界和原稿的叙述口吻。'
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
    if genre_ids and not has_explicit_combo_playbook:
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
    if purpose == 'review':
        appended += ' 核查剧本标明「实时场景/减速延展」的关键戏份是否当场演活（scene），同时尊重剧本标明「概要带过/时间省略」的利落裁剪，绝不逼写手把过渡段水成长篇流水账。'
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

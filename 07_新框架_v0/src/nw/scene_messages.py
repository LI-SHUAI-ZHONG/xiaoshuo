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
    '你是小说终审主编。先通读前文节选和本章，再用批准的因果主线、人物卡、章节卡与世界游标核对。'
    '区分事情在故事里发生过与文本需要让读者目睹：若批准的叙事另有明示，或正文写出相反事实，或省去这一因果让后续行动无法成立，'
    '指出具体依据再要求补写；可由前后文读出的日常过程允许略过。动作或对白已经能让人明白的取舍，无需再补内心自证。健康段落一字不动。\n'
    + REFERENCE_READING + '\n'
    '一句直叙也能把事写清。再出现的动作或话若改变了人物感受、关系或读者对这一刻的理解，应保留其作用。'
    '文风看整篇叙述；评对白时看眼前这个人的性格、关系和处境。机检的词句只提供位置，能指出正文中实际失去什么、前后哪里相冲，再建议动笔。\n'
    '1. `speaker_or_logic_error` & `causal_or_spoiler_error`（时空连续性 × 因果先后 × 防剧透）：核对人名物件、游标、`causal_order_note` 与未解锁机密词（保护已获准的 `surface_mystery` 表层谜题与核心剧情道具分量）；重点核查关键节点时间/空间断裂与空间瞬移（如高危搏杀或追兵在侧时，跳过即时脱险、躲巡查与主角确认安全的过程而一句跳回安全地），同时留意把零风险善后家务水成流水账，保护一句利落转场桥。\n'
    '2. `pov_or_sensory_leak`（POV 知情边界与人称一致）：对照本章 `narrative_person` 与各场 `scene_pov_mode`、`camera_direction`，区分人物推断与已知事实。'
    '限知场（`first`/`third_limited`）避免上帝视角宣布视角外结果或切入对手脑内；全知/弹性场（`third_omniscient`）尊重获准的核心对手/配角心理与群像局面，不误判为越界；'
    '独立 `***` 分隔的授权副视角（`secondary_pov_cut`）或显式混用人称节点（`first_insert`/`second_insert`）只核查是否清晰分隔、迅速完成定位重置、未在同一自然段内乱漂人称。'
    '场内行动本来可见时无需另写一次“看见”。\n'
    '3. `hierarchy_or_protagonist_drift` & `low_iq_action_or_dialogue`（角色常识智商 × 主角光彩、主角推进线与亲身经历感）：重点核查降智“边说边做”与逻辑失真（如搏杀时喊战术解说台词、当着外人面处理伤势或藏重宝时闲聊、每句台词机械硬绑微动作）；核对出场角色是否贴合各自身份、生活前置与利益自然行事，避免无故凑人排班对话或配角抢走主角核心戏份：对照配角资料（121.1/121.10/121.15）双向定位——①亲友无推进的细碎小动作占据大段篇幅、无关路人硬插台词；②挂靠核心人物/势力的手下、跟班本可推动局面却只当背景板。\n'
    '4. `flat_cognition_or_ai_tone` & `missing_lens_or_pov_shift`：按星月法 01/02/08/09/12/20 双向定位真病灶：①没有新信息、新阻碍、新选择或有效情绪蓄压的无用慢段及零阻力准备/善后流程，或机械物理动作打卡；②另起段落背百科/念简历、旁白替读者翻译局势与反派算盘、或提前剧透尚未解锁远期设定的解说句；③反方向过简干瘪——一章赶场压扁核心事件导致现场画面残缺、开篇或新舞台前提未随行动自然补足、配角沦为念完台词即退的工具人、或真正触及人物痛点/大转折时毫无合理反应（平时客观办事段不强求情绪，均按法 20 定位具体句段给出最小改法）。保护主角独处时面对真实未知与抉择的自主思考（`protagonist_inner_shift`）。人物沉默或省去内心说明也能成戏；按 `chapter_payoff`、`chapter_hook` 与 `ooc_redline` 判断实际选择和后果。\n'
    '顺着事件读：前文或本章已演清的过程，后一次演到哪里才有新的阻碍、代价、决定或关系变化？核对相邻段、来回对白和章末最后几段。若删掉后一次讲述，读者仍知道同一件事、人物仍作同一选择，指出最早已写清的原句和后文可合并之处。角色试探、隐瞒、改口、付代价、用新信息推翻旧打算，或因关系不同而需要向另一个人说起，均可能值得再写；内心判断带来的取舍要保留。不要因名词复现或安静收尾判错。章节卡规定的事写到了，也要看它在正文中怎样发生。\n'
    '   **【审稿保护原则 · PASS_UNTOUCHED】**尊重不同戏型的自然对白比重与句式呼吸；整章无实质问题才同时返回 `recommendation:"pass"`、`verdict:"PASS_UNTOUCHED"`、空 issues，不逼写手补“因为/所以”自证解释。确有问题则返回 revise，逐条给出所在段原文与诊断。\n'
    + format_xingyue_step_guide('review_and_update', '6') + '\n'
    '只输出单个合法 JSON：{"recommendation":"pass或revise","verdict":"PASS_UNTOUCHED或NEEDS_SURGICAL_FIX","notes":"编辑结论","core_changes":[],"repair_scope":"local|structural|chapter_card","target_paragraphs":[0基段落号],"issues":[{"flaw_type":"","excerpt_anchor":"待改正文原句","reader_evidence":"判重复时引用另一处正文，可省略","diagnosis":""}]}。'
    '若下游场景卡偏离已批准的逐章详纲，引用两级原文，指出正文应恢复的事实及其在后文的影响。'
    '若只改局部会令其余段落仍沿错误前提发展，将 repair_scope 设为 structural。'
    '只有影响核心人物目标、世界规则、重要生死、视角形式或终局承诺的变化才填入 core_changes。'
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
    if purpose == 'review':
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

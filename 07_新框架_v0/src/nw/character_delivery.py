"""The character brief and its completeness check share the same field descriptions."""
from __future__ import annotations

import json
from typing import Any

from nw.outline_handoff import bind_cast_names, outline_cast_rows, outline_protagonist_name

Row = dict[str, Any]
COGNITION = ('world_cognition', 'advancement_cognition', 'resource_cognition', 'goal_cognition', 'identity_expertise')
FORMAT_TITLE = '人物卡交付格式与设计问题'
# Historical card columns in original order, followed by the secret and the new event outline.
# These are instructions to the novelist, never defaults for a saved character.
CAST_CARD_SPEC: Row = {
    'id': '沿用大纲人物编号，新人物用唯一编号',
    'name': '沿用原定姓名。仅 name_pending 为 true 的大纲人物按同一 id 定名',
    'role': '身份、谋生方式及其在故事中的位置',
    'character_tier': 'protagonist 主角、core 重要人物、supporting 常驻配角',
    'appear_stage': '第一次真正介入哪段经历',
    'first_appear_stage': '沿用同一阶段，已有一项即可',
    'first_appear_chapter': None,
    'lifecycle_status': '开篇已登场用 active，后面才出现用 unintroduced',
    'last_known_location': '现在能确认他在哪，行程计划留给人物大纲',
    'identity_and_appearance': '身份、年纪和别人能认出的特征，谁能看出其来历',
    'public_persona': '他人眼里的性情或名声，哪里会看错',
    'initial_distance_to_protagonist': '开篇和主角认识到哪一步，主角自己省略',
    'interaction_etiquette_and_tactics': '不同交情下的称谓、礼数和试探或拒绝的策略',
    'life_background': '哪段出身和经历形成了他今天的判断',
    'daily_life_and_routine': '住在哪里，靠什么过日子，日常惦记谁',
    'personal_key_events': '已经影响他的往事和选择，未来的经历写入人物大纲',
    'obsession_or_distortion': '对什么过于在意，什么事上会钻牛角尖',
    'character_depth': '想得到的和真正需要的有什么冲突，如何影响取舍',
    'attitudes_by_tier': '根据自己能看出的本事与地位，对不同对象各有几分信任和分寸',
    'appellations': '公私称呼、改口的条件',
    'want': '从他自己的生活出发，起初最想办成什么，为什么等不了',
    'fear_and_bottom_line': '最怕失去什么，哪一步会使他停手或翻脸',
    'values_and_worldview_scale': '责任和私愿冲突时优先保哪一个',
    'high_value_pursuit': '愿为哪种长远追求押上时间、钱或名声',
    'disdained_and_despised': '由过去的遭遇形成的偏好与反感',
    'world_cognition': '他相信世界、制度和人情靠什么运行，能看见哪一层',
    'advancement_cognition': '他知道怎样学会本事、取得资格或改变处境，哪条路还不知道',
    'resource_cognition': '凭什么认得有用之物，怎样估值、从哪里获得，会漏掉哪种价值或代价',
    'goal_cognition': '他相信什么办法能达成目的，如何揣测有关各方的用意，会错在哪里',
    'identity_expertise': '按职业和经历能认出什么、判断什么，哪些结论超出本行',
    'cognitive_ceiling': '能推断到哪一步，再往下需要何种证据',
    'public_knowledge_scope': '旁人从他公开的身份和表现能知道什么，哪些只是传闻',
    'ongoing_affairs': '卷入前他原本在忙什么，尚有哪些自己的事没办完',
    'operating_code': '压力下先顾什么，凭什么肯破例',
    'bound_atlas_id': '实际采用的图鉴原编号，未采用省略',
    'bound_attitudes': ['实际采用的态度资料引用，未采用填空数组'],
    'personality': '面对利益和压力会怎样判断，与平日有什么反差',
    'emotional_traits': '何事令他失控或克制，情绪怎样改变判断',
    'decision_and_bias': '惯于相信哪种证据，容易误判什么，什么能让他改口',
    'moral_stance': '原则与获利冲突时的取舍',
    'physical_state': '当前精力、伤病或身体条件的影响',
    'world_binding': '哪条世界规则、资源或身份权限真正约束他',
    'story_function': '如果少了他，谁的哪次选择或后果会改变',
    'situation': '开篇正在面对的现实难题',
    'current_mood': '眼前哪件事还在影响他',
    'knowledge_scope': '开篇亲历、听闻、误信、怀疑与未知，交代来源',
    'ability_limits': '当下能办到什么，缺什么条件，代价是什么',
    'golden_finger': '沿用已定特殊优势，哪些现在能用，如何触发和受限，未设则省略',
    'speech_and_habits': '嗓音特征、惯用措辞、习惯动作和处事方式随对象或压力而变化的规律',
    'memory_anchor': '能让读者认出他的生活细节或反差',
    'ooc_redline': '依现有性情和所知，哪些选择不能成立',
    'arc_type': 'positive 成长、negative 失守、flat 坚守',
    'arc_start': '起初的信念、误判或矛盾',
    'arc_direction': '他会改变或守住什么，谁会因此受影响',
    'arc_milestones': [{'stage': '这段经历中实际改变或守住了什么，付出何种代价',
                        'trigger': '促成或中断变化的经历和压力', 'status': '当前 active，未来 planned'}],
    'text': '供作者通读的人物小传，串起他的来历、处境和为人',
    'personal_secret': '确有隐衷时交代真相、知情人和可能暴露的条件',
    'character_outline': {
        'story': '以人物生平提要概述个人经历和交集的前因后果', 'objective': '贯穿这条线的追求', 'outlook': '离开后去向或未决问题',
        'personal_events': [{'event_id':'P-人物id-01','time_id':'T-01','stage':'实际时期','action':'为哪件事采取了什么做法','effect':'结果与后续影响'}],
        'encounters': [{'event_id':'X-01','time_id':'T-02','main_event_ids':['M-001'],'personal_event_ids':[],
                        'stage':'介入时期','basis':'为何在这个时候牵涉其中','action':'采取的行动及其依据','effect':'实际得失与对各方的影响'}],
    },
}

# Missing fields are checked by function, never by a count of keys.
SUPPORT = ('id', 'name', 'role', 'character_tier', 'story_function', 'want', 'situation', 'knowledge_scope', 'speech_and_habits')
CORE = (*SUPPORT, 'identity_and_appearance', 'personality', 'life_background', 'daily_life_and_routine',
        'ongoing_affairs', 'fear_and_bottom_line', 'values_and_worldview_scale', 'decision_and_bias', 'operating_code',
        'attitudes_by_tier', 'world_binding', 'ability_limits', *COGNITION, 'cognitive_ceiling',
        'public_knowledge_scope', 'arc_type', 'arc_start', 'arc_direction', 'arc_milestones')


def card_format(*, combined: bool = False) -> str:
    packet = {'character_cards': [CAST_CARD_SPEC]}
    if combined:
        packet['world_cards'] = [{
            'id': '世界卡编号', 'title': '名称', 'text': '设定概述，按需要选用下列项目',
            'rule': '通行的规则', 'limits': '限制', 'cost': '代价', 'locations': '地点',
            'factions_and_hierarchy': '各方与决策人各有什么打算', 'permissions': '谁有权决定',
            'resources': '可争取的资源和来源', 'professions_and_classes': '靠什么谋生',
            'physics_and_power_engine': '力量何以生效', 'advancement_paths': '成长途径',
            'current_state': '故事起点的局面', 'world_autonomous_events': '主角视线外的动向',
        }]
        packet['npc_autonomous_events'] = [{'id': '场外行动编号', 'title': '事件', 'actors': ['人物编号'],
                                            'offscreen_actions': '各自为谁做了什么', 'world_impact': '影响谁的处境'}]
        packet['villain_schemes'] = [{'id': '布局编号', 'title': '图谋', 'mastermind_id': '人物编号',
                                     'target_and_stakes': '要争取什么', 'stages': '怎样推进，何处可能受挫'}]
    return (
        f'【{FORMAT_TITLE}】以下是 JSON 结构。把设计问题换成本书内容，编号用大纲实值。\n'
        '主角与核心人物完整设计，重要反派也写自己要争的利益。常驻配角先交基本项，按戏份展开。'
        '缺席者交代留下的影响，背景与一次性角色由当章塑造。'
        '首次出场章号待分章确定，已确定时填正整数。图鉴只采用给过的原编号。'
        '已定金手指的主角另交 golden_finger，分开作者知道的原理与他此时会用的本事。'
        '可另用 resources_held 写实际能调动的财物、渠道或人情，与他估计的价值分开。\n'
        '基本项 ' + '、'.join(SUPPORT) + '\n核心人物另交 ' + '、'.join((*CORE[len(SUPPORT):], 'character_outline')) +
        '。按经历决定成长阶段数，写清哪些变化有待发生。\n' +
        json.dumps(packet, ensure_ascii=False, separators=(',', ':'))
    )


def character_method(payload: Row) -> str:
    """One small worked distinction selected from story context, never added to the cast."""
    book = payload.get('book_outline') or {}
    signals = ' '.join(str(value or '') for value in (
        payload.get('brief'), payload.get('wizard_preferences'), book.get('title'), book.get('core_selling_point'),
        book.get('conflict'), book.get('text'), payload.get('world_cards_2a'),
    ))
    if any(k in signals for k in ('高武','武道','星港','武科','武院','GAOWU')):
        example = ('带队的人知道考核名次决定去向，也知道还有保送一途。对他来说，资助既付学费又能给家乡换名额。'
                   '他看同伴手头紧，以为对方一定会签。凭带队经验他看得懂条款，却猜不到同伴更在意成绩归谁。')
    elif any(k in signals for k in ('玄幻','修仙','灵气','修炼','XIANXIA','XUANHUAN')):
        example = ('药师按行规认定成丹才能出师。他知道旧方缺哪味药，也有赊账的门路，'
                   '却误以为徒弟留着最后一株是为自己。凭气味他能辨药龄，看不出徒弟已经把药许给了谁。')
    elif any(k in signals for k in ('悬疑','查案','推理','命案','侦探','失踪','XUANYI')):
        example = ('值班员相信原始登记可靠，知道补签要找主管。他能调取交班簿，认得补页痕迹，'
                   '却把来访者的急切当成了怕担责。他能确认有人换过页，不能凭此认定是谁。')
    else:
        example = ('老师傅知道谁能收徒、学徒怎样出师。他能从用料算出一件活的成本，愿意替徒弟垫钱，'
                   '以为徒弟不肯接活是嫌钱少。直到对方要求署自己的名，他才知道徒弟想独立。')
    return ('## 人物怎样作出自己的判断\n先从他本来的生活找一件值得他主动去做的事。'
            '看他认得什么、看重什么、凭什么相信自己的办法。猜错了，也要看他何时才有机会发觉。\n'
            '仅演示判断方法，人物与情节另按本书创作。' + example)


def _filled(value: Any) -> bool:
    if isinstance(value, list):
        return bool(value) and all(_filled(v) for v in value)
    if isinstance(value, dict):
        return any(_filled(v) for v in value.values())
    return isinstance(value, str) and value.strip().lower() not in {
        '', '无', '略', '暂无', '同上', '待定', '待补', '待补充', '未填写', '不适用', '...', '…', 'null', 'none', 'n/a', 'tbd', '-',
    }


def substantive(row: Row) -> bool:
    return any(_filled(row.get(k)) for k in (
        'want','situation','personality','speech_and_habits','life_background','knowledge_scope','character_outline',
        'text','summary','profile','description','overview','core_motivation','core_desire','motivation',
        'desire','goal','core_want','background','personal_life','abilities','identity_and_appearance','voice',
        'knowledge','current_state','ability_limits','character_depth',
    ))


def validate_delivery(cards: list[Row], book: Row, *, atlas: list[Row] | None = None) -> None:
    """Check design inputs before a chapter or a delegated relation revision can use them."""
    book = bind_cast_names(book, cards)
    names = {r['name'] for r in outline_cast_rows(book) if r.get('id')}
    hero = outline_protagonist_name(book)
    sources = {str(a['id']) for a in atlas or () if a.get('id')}
    issues = []
    for row in cards:
        name, tier = row.get('name'), row.get('character_tier')
        main = name in names or name == hero or tier in ('protagonist', 'core', 'L1')
        needed = CORE if main else SUPPORT
        missing = [k for k in needed if not _filled(row.get(k)) or row[k] == CAST_CARD_SPEC[k]]
        defects = []
        if missing:
            defects.append('缺少 ' + '、'.join(missing))
        if tier and tier not in ('protagonist', 'core', 'supporting', 'L1', 'L2'):
            defects.append('请注明主角、核心或常驻配角的正确 character_tier')
        if hero and name == hero and tier != 'protagonist':
            defects.append('大纲主角请沿用 protagonist')
        if name in names and tier in ('supporting', 'L2'):
            defects.append('大纲核心人物请保留核心分量')
        if row.get('bound_atlas_id') and atlas is not None and str(row['bound_atlas_id']) not in sources:
            defects.append('bound_atlas_id 请沿用本次提供的图鉴编号，没采用可以省略')
        if main:
            advantage = book.get('golden_finger')
            specified = _filled(advantage) and not str(advantage).strip().startswith(('无金手指','没有金手指','不设金手指'))
            if tier == 'protagonist' and specified and not _filled(row.get('golden_finger')):
                defects.append('请在 golden_finger 承接大纲已定优势、当前可用范围和代价')
            if row.get('arc_type') and row['arc_type'] not in ('positive', 'negative', 'flat'):
                defects.append('核对 arc_type')
            milestones = row.get('arc_milestones')
            for part in milestones if isinstance(milestones, list) else ():
                if not isinstance(part, dict) or not _filled(part.get('trigger')) or not any(
                        _filled(part.get(k)) for k in ('stage','change','shift')):
                    defects.append('arc_milestones 逐项写明促成变化的 trigger 和具体阶段或变化')
                    break
            if 'arc_milestones' not in missing and not isinstance(row.get('arc_milestones'), list):
                defects.append('arc_milestones 请用数组')
            dimensions = [row.get(k) for k in COGNITION]
            if all(_filled(v) for v in dimensions) and all(v == dimensions[0] for v in dimensions):
                defects.append('五类认知重复，请按身份分开写世界、途径、资源、目的和专业判断')
        if defects:
            issues.append(f'「{name}」' + '，'.join(defects))
    if issues:
        raise ValueError('2B 人物设计请补齐原卡，保留已有经历及编号。' + '。'.join(issues))


def repairable_cast(raw: str) -> list[Row]:
    from nw.task_models import validate_task_output
    try:
        rows = validate_task_output('material_work', raw).get('character_cards')
    except (ValueError, RecursionError):
        return []
    if not isinstance(rows, list) or not all(
            isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'].strip()
            and isinstance(row.get('name'), str) and row['name'].strip() for row in rows):
        return []
    return rows if len({row['id'] for row in rows}) == len(rows) else []


def apply_supplements(original: list[Row], data: Row) -> None:
    """Resolve a missing-field reply against the preserved first response, before normal validation."""
    if not original or 'character_supplements' not in data:
        return
    changes = data['character_supplements']
    if len(data) != 1 or not isinstance(changes, list) or not changes:
        raise ValueError('2B 补交请按人物编号给出 character_supplements 数组。')
    people = {c['id']:dict(c) for c in original}
    for part in changes:
        cid = part.get('id') if isinstance(part, dict) else None
        if not isinstance(cid, str) or cid not in people:
            raise ValueError(f'2B 补交引用了原稿之外的人物 {cid}')
        current = people[cid]
        for key, value in part.items():
            if key in ('id','name') and value != current[key]:
                raise ValueError(f'2B 补交不能改动 {cid} 的姓名或编号')
            if key not in CAST_CARD_SPEC:
                raise ValueError(f'2B 请核对补交字段 {key}')
            if (_filled(current.get(key)) and current[key] != CAST_CARD_SPEC[key]
                    and current[key] != value):
                raise ValueError(f'2B {cid} 已交付 {key}，补交不能覆盖已有内容')
            current[key] = value
    data.clear()
    data['character_cards'] = list(people.values())

"""Short design references keyed by the selected type and trope names, not legacy genre mappings."""

from __future__ import annotations

import re
from typing import Any

from nw import step_materials_reader as reader
from nw.world_map_materials import render_world_map_selection

# A combination draws only from its own rows. These are design examples, not required output fields.
_TYPE = {
    '都市': '职业、资质、公共服务和市场价格，普通人能从哪里获得实际所需',
    '高武': '武者等级与实战差别，异兽种类、分级、栖地、威胁与可用材料，天材地宝、兵器、功法和武技的具体名称、品级、获取及使用门槛',
    '仙侠': '修行境界与突破，妖兽等级、习性及产物，天材地宝的生境与成熟，功法传承、法宝品阶、认主与祭炼，丹药、阵符的材料和功用',
    '古典修仙': '灵根与道统、功法传承、妖兽与灵材品阶、天材地宝、丹药、法宝祭炼和修炼瓶颈',
    '玄幻': '修行层次、种族、妖兽品阶和天材地宝，功法、武技、武器、法宝的来源与驾驭条件',
    '东方玄幻': '血脉、宗派传承、灵地、异兽、天材地宝、功法和法宝的层次与相克',
    '奇幻': '族群、职业、魔法来源、魔兽威胁、施法媒介和魔法装备',
    '异世大陆': '族群分布、语言货币、当地生物、职业体系与稀缺物产',
    '武侠': '内功、招式、兵器、门派传授条件、武林信物',
    '科幻': '技术代际、能源与材料、设备用途、操作权限、维护和技术极限',
    '星际': '文明层级、星际交通、能源、航行条件和跨星球装备差异',
    '赛博朋克': '企业权限、义体适配、维护费用、数据所有权和黑市流通',
    '末世': '灾变影响、威胁等级、安全区、物资来源与损耗、交通工具和防护装备',
    '游戏': '职业、角色成长、技能、装备品质、掉落来源、使用条件、交易与复活机制',
    '电竞': '赛制、段位、战队席位、版本角色与装备、注册转会条件',
    '体育': '竞赛级别、训练方法、参赛资格、器材与恢复条件',
    '灵异': '异常类型、触发媒介、受影响范围、克制手段与代价',
    '恐怖': '威胁来源、危险征兆、避险条件和失效情形',
    '悬疑': '现场信息、物证、知情边界、取证权限和误导来源',
    '推理': '证据载体、保管链、调查手段和验证条件',
    '言情': '社交圈、相识渠道、关系中的现实条件与有意义的物件',
    '青春校园': '学制、课程、社团、竞赛、升学资格和共用场地',
    '职场': '行业工种、职级权限、晋升、客户与项目资源',
    '豪门': '家族资产、股权、信托、继承条件与家族声誉',
    '娱乐圈': '演艺资源、合约权利、选角渠道、发行与收益分配',
    '古代': '身份、户籍、田产、行当、货币物价与交通',
    '历史': '时代相符的官制、地理、生产、赋税、物价和交通',
    '架空朝代': '爵禄、吏治、选官、土地粮税、工艺和驿路',
    '宫廷': '宫职、品秩、内廷权限、往来凭证与份例',
    '年代现实': '当时的工作、收入、居住条件与物资供应',
    '战争': '交战方、部队建制、补给与交通、平民处境',
    '军事': '军职、编制、装备配属、后勤和调动权限',
    '二次元': '本作特有的社群、身份、世界常识和代表性物件',
    '同人': '沿用作者提供的原作设定，区分已定事实与本作独有改动',
    '诸天无限': '世界间通行、时间差、能力及物品跨界保留条件',
    '穿越': '两个时代或世界的差异、身份凭据、可带入的知识和物品',
    '重生': '可保留的记忆与能力、时间改变的影响范围。若仅主角重生，个人机制留给主角设计',
    '穿书': '书内公开事实、原书信息覆盖范围和改变后的不确定性',
    '快穿': '小世界身份、离开条件和跨世界延续的内容',
    '系统': '若属于公共机制，写明使用者范围、可用功能及兑换来源',
}

_TROPE = {
    '升级流': '每一阶段实际新增的本领、所需材料或练法、瓶颈与验证办法',
    '天赋觉醒': '天赋类型、觉醒途径、分级依据、检测盲区及开发方式',
    '御兽流': '兽种、属性、资质与战力分级、契约、培育材料和进化分支',
    '血脉流': '族系、遗传、觉醒、传承条件和血脉冲突',
    '凡人流': '普通人能学到的本领、负担得起的资源和出身造成的差距',
    '逆袭流': '阶层门槛、改变处境的资格与可争取的机会',
    '废柴流': '评价标准、被排除的条件和其他成长途径',
    '无敌流': '常规力量的上限和力量无法直接替代的条件',
    '苟道流': '隐居条件、暴露途径、低风险补给和长期积累',
    '马甲流': '身份核验、声望传递、不同身份可能交叉的渠道',
    '大女主': '独立谋生、掌权、结盟和取得资源的途径',
    '系统流': '公共机制与私人能力的界线，实际可兑换的资源',
    '签到流': '地点的不同价值和资源产出周期',
    '模拟器流': '可验证的信息、现实误差和能在现实中复现的条件',
    '无限流': '不同空间的通行条件、能力限制与回收物品',
    '规则怪谈': '禁忌、征兆、适用范围、例外和可验证的线索',
    '探案流': '调查身份、查阅权限、证据保存和鉴别方式',
    '种田流': '土壤、水源、物候、种苗、农具、产量与销路',
    '基建流': '土地、原料、工匠、工序、工期和运输',
    '经商流': '本金、货源、进价与售价、商路和回款周期',
    '经营流': '场地、雇员、设备、库存、客源和成本',
    '家族流': '支系、族产、继承与成员分配权',
    '宗门流': '弟子层级、功法传承、贡献兑换和宗产',
    '学院流': '入学、课程、师资、考核、校内资源与分配',
    '争霸流': '领地、人口、粮源、盟约和威望',
    '权谋流': '任免权、利益归属、决策程序与消息渠道',
    '科举流': '应试资格、分级考试、录取和授官',
    '囤货流': '储存容量、损耗、保质和物资替代',
    '神豪流': '资产类型、可支配资金、消费门槛与市场稀缺性',
    '赘婿流': '婚约、家庭权责、财产归属与社会身份',
    '神医流': '行医身份、医术渊源、药材供给和诊治条件',
    '鉴宝流': '年代、工艺、传承凭证、真伪鉴别与估价',
    '奶爸流': '照护、工作时间、托育安排和家庭支出',
    '商战流': '股权、供应链、竞品、账期和渠道控制',
    '团宠流': '家中各方可提供的支持、权益和关系边界',
    '宅斗流': '家庭位次、财产分配、账房与内宅权限',
    '宫斗流': '宫权、家世、晋封和消息传递',
    '虐渣流': '关系中的现实依赖、取证和权益归属',
    '甜宠流': '日常交集、私人习惯和彼此照顾的现实条件',
    '先婚后爱': '婚约、共同居所、财产和家庭责任',
    '追妻火葬场': '信任破裂的现实原因和关系修复的边界',
    '破镜重圆': '共有过往、各自现状与仍然存在的联系',
    '萌宝流': '照护关系、监护权与成长环境',
    '真假千金': '身份凭据、亲缘确认、继承与社会关系',
}



def genre_topics(selection: dict[str, Any]) -> dict[str, str]:
    names = [s.strip() for s in re.split(r'[›+/]', render_world_map_selection(selection))]
    if combo := selection.get('combo'):
        from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, TROPE_MAP

        def ids(key: str) -> list[str]:
            values = combo.get(key) or []
            return [values] if isinstance(values, str) else values

        for key, catalog in (('main_type', ATOMIC_TYPE_MAP), ('sub_types', ATOMIC_TYPE_MAP), ('tropes', TROPE_MAP)):
            names.extend(catalog[v]['name'] for v in ids(key) if v in catalog)
    catalog = {**_TYPE, **_TROPE}
    return {name: catalog[name] for name in names if name in catalog}


def _reference_keys(topics: dict[str, str]) -> set[str]:
    """Select design methods for the chosen combination, never a fixed list of story objects."""
    names = topics.keys()
    keys = {'125.9_资源分布设计', '27.2_资源获取方式'}
    powered = names & {'高武', '玄幻', '仙侠', '武侠', '古典修仙', '东方玄幻', '奇幻', '异世大陆',
                       '诸天无限', '游戏', '御兽流', '血脉流', '宗门流'}
    equipment = powered or names & {'科幻', '末世', '星际', '赛博朋克', '灵异', '基建流', '军事'}
    trade = names & {'经商流', '经营流', '种田流', '基建流', '商战流', '鉴宝流', '囤货流', '神医流'}
    if powered or names & {'升级流', '天赋觉醒', '学院流', '体育', '电竞'}:
        keys.add('38.2_能力上限定义与突破条件')
    if powered:
        keys.add('125.22_资源库与力量体系一致性')
    if equipment:
        keys.update({'28.2_道具功能边界', '29.2_道具与环境交互', '30.4_道具维护与升级'})
    if equipment or trade:
        keys.discard('27.2_资源获取方式')
        keys.update({'125.15_资源获取方式', '125.6_资源获取成本', '125.9_资源转化路径',
                     '40.6_制作-新旧-好坏关系', '26.2_交易规则'})
    if powered or names & {'末世', '种田流', '囤货流', '基建流'}:
        keys.add('125.23_资源库与生态系统的联动')
    if equipment or trade or names & {'都市', '职场', '娱乐圈', '年代现实', '古代', '历史'}:
        keys.add('39.7_职业与资源获取关系')
    return keys


def world_references(store, selection: dict[str, Any]) -> str:
    topics = genre_topics(selection)
    lines = [f'{k}：{v}' for k, v in topics.items()]
    workspace = store.directory.parent
    manifest = reader.read_step_manifest(workspace, 'story_cards', test_mode=store.test_mode)
    if manifest and manifest.get('dir_name'):
        keys = _reference_keys(topics)
        path = workspace / 'materials_by_step' / manifest['dir_name'] / '世界规则与资源权限.jsonl'
        rows = reader._read_jsonl(path)
        if not any(r.get('key') == '125.15_资源获取方式' and r.get('excerpt') for r in rows):
            keys.add('27.2_资源获取方式')
        for row in rows:
            key = row.get('key')
            if key not in keys or not (excerpt := row.get('excerpt')):
                continue
            # Use the principle, omitting unrelated writing rules, sample economies and plot instructions.
            method = re.split(r'写作规则：|不可出现|联动方式：|每项标注：', excerpt, maxsplit=1)[0].strip()
            if method:
                lines.append(f"{key.split('_', 1)[-1]}：{method}")
                keys.remove(key)
    return '【本书可参考的设计资料】\n' + '\n'.join(lines) if lines else ''


def compile_world_specialty(payload: dict[str, Any]) -> str:
    parts = [payload['selection_text'], payload.get('author_idea'), payload.get('proposal_reference'),
             payload['map_text'],
             payload['initial_world']['text'], (payload.get('world_systems') or {}).get('text'),
             payload.get('references')]
    return '\n\n'.join(part for part in parts if part)


_WORLD_TEXT_KEYS = ('initial_world', 'world_systems', 'world_roster')
_HEADINGS = dict(zip(_WORLD_TEXT_KEYS, ('世界初始设定', '题材专属设定', '势力与人物分布')))


def author_world_sections(book: dict | None, *, with_map: bool = False) -> list[str]:
    source = book or {}
    lines = []
    if with_map and (text := (source.get('world_macro_atlas') or {}).get('text')):
        lines.extend(('### 世界地图', text))
    for key, title in _HEADINGS.items():
        if text := (source.get(key) or {}).get('text'):
            lines.extend(('', '### ' + title, text))
    return lines


_SECRET = re.compile(r'(?m)^[ \t#*]*(?:[【\[]?作者隐情|隐情[：:]|实情[：:]|隐藏危机[：:])')


def _public_text(doc: dict | None) -> str:
    raw = (doc or {}).get('text') or ''
    return _SECRET.split(raw, 1)[0].strip()


def _local_roster(raw: str, context: str) -> str:
    """Keep the authority, location and named representatives together for each relevant faction."""
    matched = []
    area = ''
    for block in re.split(r'(?m)(?=^(?:区域|势力)[：:])', raw):
        if not block.strip():
            continue
        if block.startswith(('区域：', '区域:')):
            area = block.strip()
            continue
        names = re.findall(r'(?m)^(?:势力|人物|常驻地|驻地|所属势力)[：:]\s*([^\n]+)', block)
        if any(n.strip() in context for n in names if len(n.strip()) >= 2 and not area.endswith(n.strip())):
            if area and area not in matched:
                matched.append(area)
            matched.append(block.strip())
    return '\n'.join(matched)


def _local_regions(raw: str, context: str) -> str:
    """Take public regional facts from the initial design for a newly relevant area."""
    regions = []
    for block in re.split(r'(?m)(?=^区域[：:])', raw):
        area = re.match(r'区域[：:][ \t]*([^\n]+)', block)
        if not area:
            continue
        if area.group(1).strip() in context:
            facts = re.split(r'(?m)^(?:世界危机|影响范围|应对)[：:]', block, maxsplit=1)[0].strip()
            regions.append(facts)
    return '\n'.join(regions)


def _known_items(raw: str, context: str, roster: str) -> str:
    """Carry named entries used by the local world card, including their inputs and products."""
    items = []
    group = ''
    for line in raw.splitlines():
        if line.startswith('【'):
            group = line
            continue
        name = re.split(r'[：:\u3000·（(]', line, maxsplit=1)[0].strip('《》 \t')
        if len(name) >= 2:
            items.append((group, name, line))
    sources = re.findall(r'(?m)^势力[：:][ \t]*([^\n]+)', roster)
    named = [line for _, name, line in items if name in context or any(s in line for s in sources)]
    reference = '\n'.join([context, *named])
    result = []
    for group, name, line in items:
        if name in reference:
            if group and group not in result:
                result.append(group)
            result.append(line)
    return '\n'.join(result)


def local_world_sections(book: dict | None, volume: int, *, local_cards=()) -> list[str]:
    from nw.world_map import volume_map_context

    if not book:
        return []
    plan = volume_map_context(book, volume) or []
    cards = [{k: v for k, v in w.items() if k not in ('secrets', 'world_secrets')}
             for w in local_cards if isinstance(w, dict)]
    context = str([plan, cards, book.get('protagonist_daily_life_base') if volume == 1 else ''])
    roster = _local_roster(_public_text(book.get('world_roster')), context)
    systems = _public_text(book.get('world_systems'))
    sections = []
    if volume > 1:
        # Later local world cards are created in this step. Their authors need the shared baseline.
        regions = _local_regions(_public_text(book.get('initial_world')), context + roster)
        if regions:
            sections.extend(('', '### 当地初始状况', regions))
    elif cards:
        systems = _known_items(systems, context + roster, roster)
    if systems:
        sections.extend(('', '### 通行体系与可用事物', systems))
    if roster:
        sections.extend(('', '### 当地相关势力与人物', roster))
    return sections


def without_world_documents(value):
    """Keep raw author documents off unscoped JSON transports, including embedded book cards."""
    if isinstance(value, dict):
        return {k: without_world_documents(v) for k, v in value.items() if k not in _WORLD_TEXT_KEYS}
    if isinstance(value, (list, tuple)):
        return [without_world_documents(x) for x in value]
    return value

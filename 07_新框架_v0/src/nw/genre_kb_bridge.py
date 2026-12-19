"""Precision 35-Genre Knowledge Base Bridge & Genre-Stratified Diction Guard (`v6.8`).

Connects the full 35-main-genre structural knowledge bases that previously lived only in legacy
`planning.py` directly into the active 6-step `workflow_v2.py` pipeline (Steps 1A/1B → 2A/2B/2C →
3A/3B → 4A/4B → 5B → 6):
  1. `nw.studio.world_materials.world_profile_for_types` (resources, currency, professions, physics, ecology)
  2. `nw.studio.character_materials.character_profile_for_types` (archetypes, relations, antagonist patterns)
  3. `nw.studio.plot_materials.plot_profile_for_types` (arc ladder, pacing/life breath, hooks, autonomous events)
  4. `nw.studio.execution_materials.execution_profile_for_types` (action style, POV blinds, costs, propagation)
  5. `library.db` `type_kb` & same-genre `craft_technique_cards` (respecting strict channel/combo isolation
     and filtering out old clinical-trial boilerplate such as "晋阶辅材")
  6. Genre-stratified Chinese readability & diction palette (`get_genre_diction_profile`): bans rare/obscure,
     awkward/translationese, and depressing-label words while recommending bright, readable genre vocabulary.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

# Atomic-type -> Main GENRE_* mapping so combo_profiles always unlock exact 35-genre KB packets
_ATOM_TO_GENRE: dict[str, str] = {
    'AT_XUANHUAN': 'GENRE_XUANHUAN',
    'AT_DONGFANG_XH': 'GENRE_XUANHUAN',
    'AT_YISHI': 'GENRE_XUANHUAN',
    'AT_GAOWU': 'GENRE_XUANHUAN',
    'AT_XIANXIA': 'GENRE_XIANXIA',
    'AT_GUDIAN_XX': 'GENRE_XIANXIA',
    'AT_XIUZHEN': 'GENRE_XIANXIA',
    'AT_WUXIA': 'GENRE_WUXIA',
    'AT_QIHUAN': 'GENRE_QIHUAN',
    'AT_DUSHI': 'GENRE_DUSHI',
    'AT_HAOMEN': 'GENRE_DUSHI',
    'AT_YULEQUAN': 'GENRE_DUSHI',
    'AT_XIANSHI': 'GENRE_XIANSHI',
    'AT_NIANDAI': 'GENRE_XIANSHI',
    'AT_ZHIYE': 'GENRE_ZHIYE',
    'AT_ZHICHANG': 'GENRE_ZHIYE',
    'AT_LISHI': 'GENRE_LISHI',
    'AT_GUDAI': 'GENRE_LISHI',
    'AT_JIAKONG': 'GENRE_LISHI',
    'AT_GONGTING': 'GENRE_GONGTING',
    'AT_YANQING': 'GENRE_YANQING',
    'AT_GUDAI_YQ': 'GENRE_GUDAI_YANQING',
    'AT_XIANDAI_YQ': 'GENRE_XIANDAI_YANQING',
    'AT_NVXING': 'GENRE_NVXING',
    'AT_JIATING': 'GENRE_JIATING',
    'AT_QINGCHUN': 'GENRE_QINGCHUN',
    'AT_XIAOYUAN': 'GENRE_QINGCHUN',
    'AT_XUANYI': 'GENRE_XUANYI',
    'AT_TUILI': 'GENRE_TUILI',
    'AT_LINGYI': 'GENRE_LINGYI',
    'AT_KONGBU': 'GENRE_KONGBU',
    'AT_MOSHI': 'GENRE_MOSHI',
    'AT_KEHUAN': 'GENRE_KEHUAN',
    'AT_XINGJI': 'GENRE_KEHUAN',
    'AT_SAIBO': 'GENRE_SAIBO',
    'AT_WEILAI': 'GENRE_WEILAI',
    'AT_YOUXI': 'GENRE_YOUXI',
    'AT_DIANJING': 'GENRE_DIANJING',
    'AT_TIYU': 'GENRE_TIYU',
    'AT_JUNSHI': 'GENRE_JUNSHI',
    'AT_ZHANZHENG': 'GENRE_JUNSHI',
    'AT_ZHUTIAN': 'GENRE_ZHUTIAN',
    'AT_KUAICHUAN': 'GENRE_ZHUTIAN',
    'AT_ERCIYUAN': 'GENRE_ERCIYUAN',
    'AT_QINGXIAOSHUO': 'GENRE_QINGXIAOSHUO',
    'AT_TONGREN': 'GENRE_TONGREN',
    'AT_SHEHUI': 'GENRE_SHEHUI',
    'AT_JISHI': 'GENRE_JISHI',
    'AT_ERTONG': 'GENRE_ERTONG',
    'AT_TONGHUA': 'GENRE_TONGHUA',
}

_BOILERPLATE_SUBSTRS = (
    '晋阶辅材', '受测者', '长期使用待验项', '副作用阈值', '改良型修行耗材',
    '分别设定总剂量', '限额防护器', '封存型传承资源', '分别建模',
    '验收指标', '可追踪的损失',
)

# ── Universal & Genre-Stratified Chinese Readability / Diction Profiles ────────

UNIVERSAL_RARE_OBSCURE_CHARS: tuple[str, ...] = (
    '鸷', '谲', '蹀', '躞', '踟', '蹰', '龃', '龉', '嶙', '峋',
    '赧', '恚', '窒', '瘀', '晦', '悚', '愕', '惘', '遽', '翳',
    '饕', '餮', '魍', '魉', '睥', '睨', '逡', '踽', '踯',
    '篾', '钎', '挲', '嘈', '黯', '骁', '晏', '烬', '溟', '曜',
)

UNIVERSAL_AWKWARD_PHRASES: tuple[str, ...] = (
    '蓦地', '骤然', '赫然', '兀自', '登时', '旋即', '甫一', '逡巡',
    '摩挲', '驳杂', '嘱咐罢', '恰朝',
    '发出一声冷笑', '发出一声轻笑', '发出一声嗤笑',
    '一股寒意顺着脊背', '令人窒息的', '空气仿佛凝固', '空气瞬间凝固',
)

# Everyday colloquial / onomatopoeia / common genre-noun chars that happen to sit in GB2312 Level-2
# so the GB2312 Level-1 (3,755 common chars) detector NEVER false-positives on normal readable prose.
_COMMON_L2_ALLOWLIST: frozenset[str] = frozenset(
    '嗯咱啥俺嘛喽咯哟咚啪砰咔嚓嘶吼咧瞪愣晃嘟咕噜嘀嗒哗啦唰嘭砰攥抿岚'
    '匕铠刃靴笠袍衫袖襟榻屉匣钵坛祠堂匾槛'
    '檐蜷瞟笃哒簌槌讷掂撬楔抹蹭渗溜撇拎拴苔淤锈篆'
    '昊漪瑾瑜宸曦萱茗芸芷筠笙斐洵泓煜烨潇'
)
_GENRE_L2_ALLOWLIST: dict[str, frozenset[str]] = {
    'xuanhuan_fantasy': frozenset('弩戟戟诀丹鼎'),
    'xianxia_xuanhuan': frozenset('诀丹鼎符箓'),
    'historical_court': frozenset('弩戟诏敕匾'),
    'mystery_thriller': frozenset('尸殓 Forensic'),
    'urban_modern': frozenset('咖呗'),
    'warm_slice': frozenset('灶炖焖烤煎炒拌'),
}
_EARTHLY_BRANCH_HOUR_RE = re.compile(r'[子丑寅卯辰巳午未申酉戌亥]时')


def detect_rare_obscure_chars(
    text: str,
    *,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic zero-dependency detector for rare/obscure Chinese characters.

    Flags:
      1. Any CJK character outside GB2312 Level-1 (3,755 common everyday characters, 0xB0-0xD7)
         unless in the tiny colloquial/genre everyday allowlist.
      2. Any character explicitly listed in `UNIVERSAL_RARE_OBSCURE_CHARS`.
      3. Earthly-branch archaic time words (`子/丑/寅/卯/辰/巳/午/未/申/酉/戌/亥时`) on non-historical genres.
    """
    raw = str(text or '')
    fam = get_genre_diction_profile(genre_ids, combo_profile=combo_profile)
    fam_id = str(fam.get('id') or 'xianxia_xuanhuan')
    allow = _COMMON_L2_ALLOWLIST | _GENRE_L2_ALLOWLIST.get(fam_id, frozenset())
    explicit_ban = set(UNIVERSAL_RARE_OBSCURE_CHARS)

    rare_chars: list[str] = []
    seen: set[str] = set()
    for ch in re.findall(r'[\u4e00-\u9fff]', raw):
        if ch in seen:
            continue
        if ch in explicit_ban:
            seen.add(ch)
            rare_chars.append(ch)
            continue
        if ch in allow:
            continue
        try:
            b = ch.encode('gb2312')
            if b[0] >= 0xD8:
                seen.add(ch)
                rare_chars.append(ch)
        except UnicodeEncodeError:
            seen.add(ch)
            rare_chars.append(ch)

    archaic_hours: list[str] = []
    if fam_id not in ('historical_court', 'xianxia_xuanhuan', 'xuanhuan_fantasy'):
        archaic_hours = list(dict.fromkeys(_EARTHLY_BRANCH_HOUR_RE.findall(raw)))

    return {
        'rare_chars': rare_chars,
        'archaic_hours': archaic_hours,
        'count': len(rare_chars) + len(archaic_hours),
    }

UNIVERSAL_DEPRESSING_LABELS: tuple[str, ...] = (
    '压抑', '令人窒息', '窒息感', '绝望', '死寂', '惨白', '阴森森',
    '不寒而栗', '毛骨悚然', '阴鸷', '晦暗', '腐朽气息', '透不过气',
    '沉甸甸的绝望', '戾气横生',
)

_GENRE_DICTION_FAMILIES: dict[str, dict[str, Any]] = {
    'xuanhuan_fantasy': {
        'id': 'xuanhuan_fantasy',
        'label': '玄幻/东方玄幻/高武/异世大陆（开阔清朗与宗族实战流）',
        'allow_cold_scene_words': False,
        'extra_avoid': ('阴翳', '腐败', '死气沉沉', '阴森', '错愕', '刚踏进', '叹了叹气', '闷雷般', '卯时', '申时', '亥时', '未时', '戌时'),
        'recommended_words': (
            '清', '朗', '青', '明', '锋', '定', '稳', '阔', '透', '破',
            '气', '脉', '纹', '骨', '印', '堂', '院', '台', '势', '烈',
            '沉', '亮', '劲', '石', '玉', '刃', '风', '光', '立', '开',
        ),
        'turn_craft': (
            '若场面因一场比试、宗族大事而变，转到变化直接影响的人身上。'
        ),
        'scene_bridge_craft': (
            '场景带过一句切达（如“穿过偏院回廊，议事大堂前已聚满各房支脉子弟”），点出地点同句就写里面的人正在干什么，'
            '省去迈腿走路、推门跨槛与空旷摆设。'
        ),
        'time_bridge_craft': (
            '时间带过借修炼成果或晨昏自然景象一句滑过（如“三日吐纳将异晶尽数化入气海，次日清晨演武大坪钟声已响”）；'
            '实时事件正在发生时直写眼前动作与言语。'
        ),
        'dialogue_artistry_cue': (
            '称呼随宗族辈分和亲疏自然变化；日常动作与叙述大胆用顺口大白话（走/看/说/拿/放），'
            '熟人同族间自然直说或随口打趣，快节奏交锋可连续对白推进，保持生活气息而非公文汇报腔。'
        ),
        'cue': '用字清亮顺口、自然凝练，寻常动作顺口利落，关键处配「清、朗、明、锋、定、稳、阔、透、破、气、脉、势」等精准动词与实词；',
        'review_word_guidance': '避开「鸷/谲/踟蹰/嶙峋/窒/瘀/晦」等疑难生僻字、「蓦地/兀自/登时/旋即/奉至/过目」等拗口词与公堂验尸腔，以及「错愕/压抑/死寂/惨白/阴森/闷雷般」等标签词（用清晨/午后/傍晚代卯申亥）。',
    },
    'xianxia_xuanhuan': {
        'id': 'xianxia_xuanhuan',
        'label': '仙侠/修真/武侠/古典奇幻（松弛白描与灵机山野流）',
        'allow_cold_scene_words': False,
        'extra_avoid': ('阴翳', '腐败', '死气沉沉', '阴森', '错愕', '刚踏进', '叹了叹气', '闷雷般', '卯时', '申时', '亥时', '未时', '戌时'),
        'recommended_words': (
            '清', '朗', '青', '白', '明', '松', '云', '风', '雪', '光',
            '锋', '定', '稳', '阔', '透', '落', '开', '破', '声', '气',
            '意', '境', '灵', '剑', '鼎', '炉', '石', '玉', '峰', '台',
        ),
        'turn_craft': (
            '文字转折靠「修行体感/灵机异变」或「现场一句话、一个真手艺结果打破预想」，顺畅自然不端架子。'
        ),
        'scene_bridge_craft': (
            '场景带过借山风钟声、炉火药气或眼熟人影一句切入新地方活人现场，省去山路跋涉与开关门废戏。'
        ),
        'time_bridge_craft': (
            '时间带过拿手头炼制/吐纳的小活跨过数日或数月，下段首句直接亮出新变化；实时交锋中不插时间词。'
        ),
        'dialogue_artistry_cue': (
            '仙门江湖重活人性情与天地灵机：同门师友间有松弛家常、打趣互损或直白叮嘱，话赶话时连续走零动作纯对白快拍；'
            '保持本题材原有的语言质地与交流分寸，自然贴合当下处境，不串入无关行业公文腔。'
        ),
        'cue': '用字清亮顺口、画面利落：大景几笔立山门与气象，中景靠动作对白因果推着人物动起来，关键一拍干脆切近落准，寻常动作自然凝练，写景运气配「清、朗、青、松、云、风、灵、剑、炉」等清爽实词；',
        'review_word_guidance': '避开「鸷/谲/踟蹰/嶙峋/窒/瘀/晦」等生僻字、「蓦地/兀自/登时/旋即/奉至案心」等造作词与公堂刑侦串味词，以及「错愕/压抑/死寂/惨白/阴森/绝望」等闷重标签词（时辰用清晨/午后/傍晚代卯申亥）。',
    },
    'urban_modern': {
        'id': 'urban_modern',
        'label': '都市/现代/职场/商战/科幻/电竞（鲜活利落流）',
        'allow_cold_scene_words': False,
        'extra_avoid': ('兀自', '颔首', '拂袖', '沉吟', '旋即', '登时', '冷笑道', '阴鸷', '死寂', '错愕', '刚踏进', '叹了叹气'),
        'recommended_words': (
            '利落', '敞亮', '实在', '热乎', '清', '稳', '顺', '新', '亮',
            '干脆', '透亮', '有数', '底气', '体面', '准头', '实在话',
        ),
        'turn_craft': (
            '文字转折靠「合同/账单/数据硬事实当场改写谈判筹码」，一句实绩落定立刻引出在场各方反应。'
        ),
        'scene_bridge_craft': (
            '场景带过直切会议室、茶水间或档口正在办的事，省去上下电梯、开车赶路与寒暄废话。'
        ),
        'time_bridge_craft': (
            '时间带过用项目节点或工作成果一句翻篇，正在发生的现场直写当下动作与对白。'
        ),
        'dialogue_artistry_cue': (
            '职业经验会影响人物随口用的词；和同事、亲友或陌生人谈同一件事，口气也可能不同。'
        ),
        'cue': '用干净利落的现代活人白话，多用「利落、敞亮、稳、顺、干脆、透亮、有数、体面」等顺口高频词；',
        'review_word_guidance': '避开半吊子文言冷词（兀自/颔首/拂袖/旋即）、生僻字与「错愕/压抑/绝望/窒息/惨白」等沉闷标签。',
    },
    'historical_court': {
        'id': 'historical_court',
        'label': '历史/权谋/宫廷/古言/军事（清雅骨力流）',
        'allow_cold_scene_words': False,
        'extra_avoid': ('阴鸷', '腐朽', '死寂', '窒息', '惨白', '兀自', '蓦地', '骤然', '赫然', '错愕', '刚踏进', '叹了叹气'),
        'recommended_words': (
            '清', '雅', '礼', '度', '印', '册', '茶', '灯', '阶', '屏',
            '分寸', '体面', '气象', '从容', '端方', '朗声', '温润', '威仪',
        ),
        'turn_craft': (
            '文字转折借「礼制文书、印信或席间半句机锋」破局，由人物眼光看向与实质接话完成场面翻转。'
        ),
        'scene_bridge_craft': (
            '场景带过借官署牌坊、宫门更鼓或席次一眼落位，点地即入人物交锋，省去穿堂过院碎步。'
        ),
        'time_bridge_craft': (
            '时间带过借奏折批复、节令或军报传递一句跨过，实时议事交锋中不插时间修饰词。'
        ),
        'dialogue_artistry_cue': (
            '公堂、家宴与私下交谈各有称谓和分寸。人物是否婉转，取决于他对谁说、在意什么。'
        ),
        'cue': '用字清雅有骨力、讲究礼数气象，多用「清、雅、礼、度、分寸、体面、从容、端方、威仪」等上口雅词；',
        'review_word_guidance': '避开生造晦涩文言、生僻官制字、拗口连词及「错愕/压抑」等标签词。',
    },
    'warm_slice': {
        'id': 'warm_slice',
        'label': '种田/日常/轻喜/甜宠/家庭/青春（烟火暖亮流）',
        'allow_cold_scene_words': False,
        'extra_avoid': ('阴森', '死寂', '压抑', '绝望', '戾气', '阴鸷', '惨白', '窒息', '兀自', '登时', '错愕', '刚踏进', '叹了叹气'),
        'recommended_words': (
            '暖', '香', '鲜', '甜', '亮', '净', '松', '快', '笑', '活',
            '轻', '顺', '满', '踏实', '红火', '敞快', '热腾腾',
        ),
        'turn_craft': (
            '文字转折从「手艺出炉的鲜活成果或邻里撞见的新鲜落差」自然长出，轻快通透。'
        ),
        'scene_bridge_craft': (
            '场景带过顺着饭菜香、市集吆喝或手头农活一句切进新地方，同句写人正在忙什么。'
        ),
        'time_bridge_craft': (
            '时间带过顺着庄稼长势、灶火收摊一句跨过，省略枯燥洗漱与起居流水账。'
        ),
        'dialogue_artistry_cue': (
            '人物可以风趣，也可以寡言。让熟人的叫法、玩笑和说话习惯自然留下来。'
        ),
        'cue': '用字暖亮带烟火气，多用「暖、香、鲜、亮、净、轻、顺、踏实、红火、敞快」等舒服顺口的日常活词；',
        'review_word_guidance': '避开阴冷压抑词、苦大仇深词、「错愕」标签及生僻冷门字。',
    },
    'mystery_thriller': {
        'id': 'mystery_thriller',
        'label': '悬疑/推理/灵异/恐怖/末世（克制实景寒意流）',
        'allow_cold_scene_words': True,
        'extra_avoid': ('令人窒息', '诡异无比', '恐怖至极', '压抑无比', '绝望透顶', '阴森森', '不寒而栗', '错愕', '刚踏进', '叹了叹气'),
        'recommended_words': (
            '冷', '静', '旧', '空', '潮', '雾', '影', '铁', '灰', '痕',
            '声', '门', '锁', '光', '线', '时', '证', '缺口',
        ),
        'turn_craft': (
            '文字转折靠「眼前物证细节与口供/旧常识当场对不上号」瞬间拉紧悬念，抛出反常事实即停。'
        ),
        'scene_bridge_craft': (
            '场景带过跟着证物去向或调查落点一句切入现场，点地即见物证与当事人动静，零赶路废话。'
        ),
        'time_bridge_craft': (
            '时间带过按勘验节点或期限刻度干净跳切；正在发生的对峙或避险中直写感官与行动。'
        ),
        'dialogue_artistry_cue': (
            '调查者的专业经验会改变问法；证人可以直说亲历，也可以因为害怕、误会或隐情说得不全。'
        ),
        'cue': '允许用「冷、静、旧、空、潮、雾、影、痕」等中性实景词立现场寒意，靠具体反常物证与事实拉紧神经；',
        'review_word_guidance': '避开生僻拗口字和「错愕/压抑/绝望/令人窒息/诡异无比/恐怖至极」等直白贴情绪标签词。',
    },
}


def resolve_precise_genre_ids(
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
    brief_text: str = '',
) -> list[str]:
    """Resolve clean, deduplicated `GENRE_*` / `SUB_*` ids from explicit genres, combo_profile & brief."""
    out: list[str] = []
    seen: set[str] = set()

    def _add(gid: str) -> None:
        g = str(gid or '').strip()
        if g and g not in seen:
            seen.add(g)
            out.append(g)

    for g in (genre_ids or ()):
        _add(g)
    if isinstance(combo_profile, dict):
        for lt in (combo_profile.get('legacy_type_ids') or ()):
            _add(lt)
        mt = str(combo_profile.get('main_type') or '').strip()
        if mt in _ATOM_TO_GENRE:
            _add(_ATOM_TO_GENRE[mt])
        for st in (combo_profile.get('sub_types') or ()):
            s = str(st or '').strip()
            if s in _ATOM_TO_GENRE:
                _add(_ATOM_TO_GENRE[s])
            elif s.startswith(('GENRE_', 'SUB_')):
                _add(s)

    if not out and brief_text:
        bt = str(brief_text)
        kw_map = (
            ('GENRE_XIANXIA', ('仙侠', '修仙', '修真', '筑基', '灵根', '炼气', '宗门')),
            ('GENRE_XUANHUAN', ('玄幻', '高武', '气血', '武道', '斗气', '神通', '灵力')),
            ('GENRE_WUXIA', ('武侠', '江湖', '内力', '剑客', '门派', '镖局')),
            ('GENRE_QIHUAN', ('奇幻', '魔法', '魔导', '骑士', '巫师', '魔兽')),
            ('GENRE_LISHI', ('历史', '朝堂', '科举', '大明', '大唐', '三国', '大宋', '皇权')),
            ('GENRE_GONGTING', ('宫斗', '后宫', '嫔妃', '太后', '宫廷')),
            ('GENRE_GUDAI_YANQING', ('古言', '宅斗', '世子', '嫡女', '侯府')),
            ('GENRE_XUANYI', ('悬疑', '推理', '凶案', '探案', '密室', '刑侦')),
            ('GENRE_LINGYI', ('灵异', '怪谈', '规则怪谈', '诡异', '民俗')),
            ('GENRE_MOSHI', ('末世', '丧尸', '废土', '避难所', '灾变')),
            ('GENRE_KEHUAN', ('科幻', '星际', '机甲', '太空', '跃迁')),
            ('GENRE_DUSHI', ('都市', '职场', '商战', '创业', '神医', '首富')),
            ('GENRE_YANQING', ('言情', '甜宠', '先婚后爱', '恋爱')),
        )
        for gid, kws in kw_map:
            if any(k in bt for k in kws):
                _add(gid)
                if len(out) >= 2:
                    break
    return out


def get_genre_diction_profile(
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
    brief_text: str = '',
) -> dict[str, Any]:
    """Select the exact readability & diction profile for the novel's genre family."""
    resolved = resolve_precise_genre_ids(genre_ids, combo_profile, brief_text)
    gset = set(resolved)
    tropes = set(str(x).strip() for x in ((combo_profile or {}).get('tropes') or ()) if str(x).strip())
    blob = f"{(combo_profile or {}).get('label') or ''} {brief_text or ''}"

    _has_scifi_or_modern = bool(
        gset & {
            'GENRE_DUSHI', 'GENRE_XIANSHI', 'GENRE_ZHIYE', 'GENRE_DIANJING', 'GENRE_TIYU', 'GENRE_YOUXI',
            'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI', 'GENRE_XIANDAI_YANQING', 'GENRE_SHEHUI', 'GENRE_JISHI',
        }
    )
    _has_fantasy = bool(gset & {'GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_GAOWU', 'GENRE_QIHUAN', 'GENRE_WUXIA'})
    _is_ancient_court = bool(
        gset & {'GENRE_GONGTING', 'GENRE_GUDAI_YANQING'}
        or tropes & {'TR_QUANMOU', 'TR_GONGDOU', 'TR_ZHAIDOU'}
        or ('GENRE_LISHI' in gset and not (tropes & {'TR_ZHONGTIAN', 'TR_MENGBAO'}) and not any(k in blob for k in ('种田', '轻喜')))
        or (tropes & {'TR_ZHENGBA'} and not _has_scifi_or_modern and not _has_fantasy)
        or (any(k in blob for k in ('权谋', '宫斗', '宅斗', '古言')) and not _has_scifi_or_modern)
    )

    _cp_main = str((combo_profile or {}).get('main_type') or '').strip()
    _cp_atoms = ({_cp_main} if _cp_main else set()) | {
        str(x).strip() for x in ((combo_profile or {}).get('sub_types') or ()) if str(x).strip()
    }
    _is_modern_gaowu = ('AT_GAOWU' in _cp_atoms) and bool(_cp_atoms & {'AT_DUSHI', 'AT_KEHUAN', 'AT_SAIBO'}) and not bool(_cp_atoms & {'AT_XUANHUAN', 'AT_DONGFANG_XH', 'AT_YISHI'})
    _is_modern_non_xianxia = bool(
        (_has_scifi_or_modern or (_cp_atoms & {'AT_DUSHI', 'AT_KEHUAN', 'AT_SAIBO', 'AT_ZHICHANG'}))
        and not (gset & {'GENRE_XIANXIA', 'GENRE_WUXIA', 'GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_GUDAI_YANQING'})
        and not (_cp_atoms & {'AT_XIANXIA', 'AT_GUDIAN_XX', 'AT_XIUZHEN', 'AT_WUXIA', 'AT_GUDAI', 'AT_LISHI', 'AT_XUANHUAN', 'AT_DONGFANG_XH', 'AT_YISHI'})
    )
    _mystery_atoms = {'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU', 'AT_MOSHI', 'AT_XINGZHEN', 'AT_GUITAN'}
    _main_is_mystery = _cp_main in _mystery_atoms
    _main_is_non_mystery = bool(_cp_main) and not _main_is_mystery
    if (
        _main_is_mystery
        or (
            not _main_is_non_mystery
            and (
                gset & {'GENRE_XUANYI', 'GENRE_TUILI', 'GENRE_LINGYI', 'GENRE_KONGBU', 'GENRE_MOSHI'}
                or tropes & {'TR_TANAN', 'TR_GUITAN', 'TR_WUXIAN', 'TR_MOSHI'}
                or any(k in blob for k in ('悬疑', '推理', '怪谈', '灵异', '恐怖', '末世'))
            )
            and not (_has_fantasy and not (tropes & {'TR_TANAN', 'TR_GUITAN'}))
        )
    ):
        fam = _GENRE_DICTION_FAMILIES['mystery_thriller']
    elif _is_ancient_court:
        fam = _GENRE_DICTION_FAMILIES['historical_court']
    elif (
        not _is_modern_gaowu
        and not _is_modern_non_xianxia
        and (gset & {'GENRE_XUANHUAN', 'GENRE_GAOWU', 'GENRE_QIHUAN'} or any(k in blob for k in ('玄幻', '高武', '异世大陆', '斗气', '血脉', '家族流')))
        and 'GENRE_XIANXIA' not in gset
        and not any(k in blob for k in ('仙侠', '修仙', '修真', '凡人流'))
    ):
        fam = _GENRE_DICTION_FAMILIES['xuanhuan_fantasy']
    elif (
        gset & {'GENRE_XIANXIA', 'GENRE_WUXIA'}
        or any(k in blob for k in ('仙侠', '修仙', '修真', '武侠'))
        or ('凡人流' in blob and not _is_modern_non_xianxia and not _is_modern_gaowu)
    ):
        fam = _GENRE_DICTION_FAMILIES['xianxia_xuanhuan']
    elif (
        (
            gset & {'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI', 'GENRE_DIANJING', 'GENRE_TIYU', 'GENRE_YOUXI',
                    'GENRE_ZHIYE', 'GENRE_SHEHUI', 'GENRE_JISHI', 'GENRE_JUNSHI'}
            or (gset & {'GENRE_DUSHI', 'GENRE_XIANDAI_YANQING'} and (
                bool(tropes & {'TR_SHANGZHAN', 'TR_MAJIA', 'TR_NUEZHA', 'TR_QIANJIN', 'TR_SHENHAO', 'TR_ZHUIXU', 'TR_SHENYI', 'TR_JIANBAO', 'TR_NIXI'})
                or not (tropes & {'TR_TIANCHONG', 'TR_TUANCHONG', 'TR_MENGBAO', 'TR_ZHONGTIAN', 'TR_NAIBA', 'TR_QINGXI'})
            ))
            or ('GENRE_XIANSHI' in gset and not (tropes & {'TR_ZHONGTIAN', 'TR_TIANCHONG', 'TR_MENGBAO', 'TR_JINGSHANG'}))
        )
        and not (tropes & {'TR_ZHONGTIAN', 'TR_QINGXI'})
    ):
        fam = _GENRE_DICTION_FAMILIES['urban_modern']
    elif (
        gset & {'GENRE_JIATING', 'GENRE_QINGCHUN', 'GENRE_TONGHUA', 'GENRE_ERTONG', 'GENRE_ERCIYUAN', 'GENRE_QINGXIAOSHUO', 'GENRE_YANQING', 'GENRE_NVXING', 'GENRE_XIANSHI'}
        or tropes & {'TR_ZHONGTIAN', 'TR_TIANCHONG', 'TR_TUANCHONG', 'TR_MENGBAO', 'TR_XIANHUN', 'TR_QINGXI', 'TR_NAIBA', 'TR_JINGSHANG', 'TR_JINGYING'}
        or any(k in blob for k in ('种田', '甜宠', '轻喜', '日常', '团宠', '美食', '言情'))
    ):
        fam = _GENRE_DICTION_FAMILIES['warm_slice']
    elif gset & {'GENRE_LISHI'} or any(k in blob for k in ('历史',)):
        fam = _GENRE_DICTION_FAMILIES['historical_court']
    elif any(k in blob for k in ('都市', '职场', '商战', '电竞', '科幻', '现代')):
        fam = _GENRE_DICTION_FAMILIES['urban_modern']
    else:
        fam = _GENRE_DICTION_FAMILIES['xianxia_xuanhuan']

    return {
        **fam,
        'cue': fam['cue'] + fam['review_word_guidance'],
        'resolved_genre_ids': resolved,
        'universal_avoid_chars': UNIVERSAL_RARE_OBSCURE_CHARS,
        'universal_avoid_phrases': UNIVERSAL_AWKWARD_PHRASES,
        'universal_depressing_labels': UNIVERSAL_DEPRESSING_LABELS,
    }


def format_genre_bridge_and_artistry_cue(
    diction: dict[str, Any] | None,
    *,
    include_bridges: bool = True,
    include_dialogue_art: bool = True,
) -> str:
    """Format concise per-genre scene/time transition bridges & dialogue artistry guidance."""
    if not isinstance(diction, dict) or not diction:
        return ''
    parts: list[str] = []
    if include_bridges:
        sb = str(diction.get('scene_bridge_craft') or '').strip()
        tb = str(diction.get('time_bridge_craft') or '').strip()
        tc = str(diction.get('turn_craft') or '').strip()
        b_items = [x for x in (sb, tb, tc) if x]
        if b_items:
            parts.append('【本流派转折与场景/时间带过技巧】' + '；'.join(b_items))
    if include_dialogue_art and diction.get('dialogue_artistry_cue'):
        parts.append('【本流派人物语言艺术】' + str(diction['dialogue_artistry_cue']).strip())
    return '\n'.join(f'- {p}' for p in parts)


def format_positive_writer_diction_and_artistry_cue(diction: dict[str, Any] | None) -> str:
    """Zero-ban, zero-pink-elephant Step 5B positive diction + bridge + dialogue artistry cue.

    Keeps 100% of positive vocabulary, transition craft & dialogue artistry while moving negative banned-word
    lists exclusively to Step 6 / `pre_review_gate` + `blind_reader_critic`.
    """
    if not isinstance(diction, dict) or not diction:
        return ''
    label = str(diction.get('label') or '').strip()
    raw_cue = str(diction.get('cue') or '').strip()
    # Only the explicitly supplied reviewer word list is omitted from the writer's cue.
    word_guidance = str(diction.get('review_word_guidance') or '').strip()
    pos_cue = raw_cue
    if word_guidance and raw_cue.endswith(word_guidance):
        pos_cue = raw_cue.removesuffix(word_guidance).rstrip(' ；;')
    if diction.get('id') != 'historical_court':
        pos_cue = f'{pos_cue}（时辰用清晨、午后、傍晚等日常表达）' if pos_cue else '用字清亮顺口、通俗常用（时辰用清晨、午后、傍晚）'
    lines: list[str] = []
    if pos_cue:
        label_text = f'（{label}）' if label else ''
        ending = '' if pos_cue.endswith(('。', '！', '？')) else '。'
        lines.append(f'- 本题材用字调性{label_text}：{pos_cue}{ending}')
    if bridge_art := format_genre_bridge_and_artistry_cue(diction):
        lines.append(bridge_art)
    return '\n'.join(lines)


# ── Genre-Stratified Dialogue Etiquette, Event Convergence & Growth Pace Profiles ──

_GENRE_INTERACTION_FAMILIES: dict[str, dict[str, Any]] = {
    'xianxia_wuxia': {
        'id': 'xianxia_wuxia',
        'label': '仙侠/玄幻/武侠/奇幻（宗门江湖礼数流）',
        'address_and_etiquette': (
            '称呼随辈分、门第与实力流动（师弟/师姐/道友/小友/前辈/阁下/执事），'
            '体面角色初见重礼数、留余地，常用敬称与问询试探分寸，体现各自身份修养。'
        ),
        'respectful_round_pattern': (
            '正派/贵人/可敬同门遇事走双向回合：先带称呼礼貌点出关键事并询问主角准备怎么做，'
            '听完主角回应后，顺着主角的倾向给出带分寸的建议或留白，把最终抉择交回人物自己。'
        ),
        'villain_self_interest_pattern': (
            '反派与逐利掌事同样讲称呼与表面客套，但发问专探主角底牌、人脉或软肋，'
            '给出的“为你着想/免得惹祸”式建议暗扣自己利益或顺势引主角入局。'
        ),
        'convergence_and_distance': (
            '靠山野历练、荒林异象、坊市遇奇、秘境残阵、突生追逃或师门风波等鲜活奇遇自然聚人（打破单一“办事大厅排队考核”套路）；'
            '人物按亲疏分寸自然相处，陌生人有戒心，熟人师友有温度与烟火气。'
        ),
        'protagonist_agency_and_growth_pace': (
            '主角靠灵机感应、实干手艺、临场变通与一腔道心破局，允许计划被意外打乱、允许嘴硬打趣或冒险一搏，'
            '让读者跟着真活人看仙途奇观，而不是围观小吏按步就班走流程。'
        ),
        'step5_writer_cue': (
            '【仙侠江湖活人对白与气口防火墙】人物按各自性情、亲疏与当下心境自然开口：'
            '同门师兄、师姐、师弟间有家常闲聊、顺口打趣、嘴硬护短或痛快直说；急处或话赶话时连续三五句走零微动作纯对白快拍（禁每句话端茶摸袖）；'
            '面对陌生利害方或确有隐情时点到即止留余地，交流贴合各自处境，省去旁白解释与神态播报。'
        ),
    },
    'history_court_ancient_romance': {
        'id': 'history_court_ancient_romance',
        'label': '历史/权谋/宫廷/古言（世情礼法委婉流）',
        'address_and_etiquette': (
            '称呼是权势与亲疏的实时晴雨表（大人/世子/姑娘/兄台/贤侄/王妃），'
            '正式朝堂高门讲礼数留余地，私下亲近家人或老部下相处则卸下官腔说实在家常话。'
        ),
        'respectful_round_pattern': (
            '体面盟友或尊长交谈顺着情理与场合走：家常相处温和自然，议事时点出利害、留出主意空间，不千篇一律套问答公式。'
        ),
        'villain_self_interest_pattern': (
            '政敌与内宅对手春风拂面、礼数周全，“替你分忧”的客套话里藏着夺权或试探软肋的用意。'
        ),
        'convergence_and_distance': (
            '靠家宴、朝议、边报、街市奇遇或家族突发风波自然聚人；'
            '人物各有门第立场与真性情，既有朝堂机锋，也有鲜活的私下喜怒与烟火日常。'
        ),
        'protagonist_agency_and_growth_pace': (
            '立足时代条件靠实干手腕与识人之明破局，允许计划遇意外变故临场应变，避免四平八稳走流程。'
        ),
        'step5_writer_cue': (
            '【历史古言活人对白与气口】正式场合重称谓礼数与半句机锋，私下熟人相处则落回鲜活顺口的家常人话；'
            '快拍问答时省去反复端茶掸袖的木偶小动作，不把每场戏都写成算账谈判，省去旁白解说动机。'
        ),
    },
    'urban_business_realism': {
        'id': 'urban_business_realism',
        'label': '都市/职场/商战/现言/现实家庭（现代松弛烟火流）',
        'address_and_etiquette': (
            '称呼贴合现代生活与熟度（陈总/林工/沈姐/老周），口语清爽利落，有现代人的松弛感、冷幽默与人情味。'
        ),
        'respectful_round_pattern': (
            '朋友同事日常聊天轻松接地气，正事沟通开门见山给实在话，不端架子不绕公文圈子。'
        ),
        'villain_self_interest_pattern': (
            '职场/商场对手说话体面客气、爱打行业太极，实际把风险往外推、把好处往里揽。'
        ),
        'convergence_and_distance': (
            '靠突发项目危机、生活偶遇、饭局闲谈、行业变故或家事摩擦自然碰撞，打破单一会议室对赌模板。'
        ),
        'protagonist_agency_and_growth_pace': (
            '主角像真实现代人一样有脾气、有烟火生活与专业准头，做事干脆不拖沓。'
        ),
        'step5_writer_cue': (
            '【现代都市活人对白与气口】用最自然顺口的现代口语说话：朋友间可吐槽打趣，谈事快刀斩乱麻，话赶话时走纯对白快拍零废动作；'
            '对话贴近现代人的真实口吻与情绪分寸，不端架子也不做旁白总结。'
        ),
    },
    'mystery_crime_rules': {
        'id': 'mystery_crime_rules',
        'label': '悬疑/推理/规则异象（信息差与线索推演流）',
        'address_and_etiquette': (
            '称呼贴合本书时代与身份；同行交流简练默契、直奔反常要点，试探外人时克制敏锐。'
        ),
        'respectful_round_pattern': (
            '同伴碰头直报反常发现、短句快拍交换判断，省去多余客套废话。'
        ),
        'villain_self_interest_pattern': (
            '心虚者或布局者或滴水不漏极度配合、或因恐惧慌乱露出细微破绽，反应因人而异不脸谱化。'
        ),
        'convergence_and_distance': (
            '靠贴合本书世界观的反常异象、细节错位、时间线矛盾与各方知情落差自然推进，避免照搬脱离本书时代背景的套路。'
        ),
        'protagonist_agency_and_growth_pace': (
            '主角靠亲眼观察、本行经验与主动试探撕开假象，允许踩坑遇险临场脱身，留白让读者同步推演。'
        ),
        'step5_writer_cue': (
            '【悬疑推演活人对白与气口】同伴交流简练快拍，各方说话贴合自身身份与知情边界（紧张、敷衍或平静撒谎各有活人样）；'
            '抛出反常细节即收口，省去旁白替主角总结与播报。'
        ),
    },
    'scifi_apocalypse_military_game': {
        'id': 'scifi_apocalypse_military_game',
        'label': '科幻/末世/废土/军事/游戏电竞（硬朗快拍实战流）',
        'address_and_etiquette': (
            '高压战场与赛场说话简短利落，重同伴默契与临场干脆劲，贴合现代实战节奏。'
        ),
        'respectful_round_pattern': (
            '过命队友之间三言两语直接分工或互损两句解压，零弯绕零客套。'
        ),
        'villain_self_interest_pattern': (
            '外部掠夺者或虚伪首领要么火力压迫、要么拿安全配额画饼让人探路。'
        ),
        'convergence_and_distance': (
            '靠突发险情、信号异动、副本突变、遭遇战或补给危机自然触发，节奏紧迫不拖泥带水。'
        ),
        'protagonist_agency_and_growth_pace': (
            '主角靠反应准头、战术配合与临场决断求生破局，动作与对白皆短促有力。'
        ),
        'step5_writer_cue': (
            '【硬核实战活人对白与气口】危机中说话惜字如金、连续纯对白快拍报点拍板，休整时可有队友间粗粝真实的玩笑烟火；'
            '身处险境时行动与言语紧扣求生判断，干脆直接，省去多余解说。'
        ),
    },
    'xuanhuan_fantasy': {
        'id': 'xuanhuan_fantasy',
        'label': '玄幻/东方玄幻/高武/异世大陆（少年意气与开阔实战流）',
        'address_and_etiquette': (
            '称呼随宗族师门与江湖辈分自然切换，透出少年意气、同辈锐气与前辈风骨。'
        ),
        'respectful_round_pattern': (
            '亲友师长相处敞亮有温度，强者对话直指本心与实力，不套繁琐商谈模板。'
        ),
        'villain_self_interest_pattern': (
            '宿敌天骄有自身的骄傲与道心压迫，谋私者才搞暗算借刀，反派层次分明不千人一面。'
        ),
        'convergence_and_distance': (
            '靠荒原历练、遗迹异象、功法突破异动、生死追逃或宗族大变破局，打破单一排队考核套路。'
        ),
        'protagonist_agency_and_growth_pace': (
            '主角靠实战搏杀、奇遇试错与不服输的少年心气一路向上，语言明快酣畅。'
        ),
        'step5_writer_cue': (
            '【玄幻高武活人对白与气口】用清爽顺口的大白话写出少年锐气、亲友烟火与强者风骨；'
            '快节奏交锋以利落对白与真实动作推进，省去多余旁白解说。'
        ),
    },
    'light_slice_youth': {
        'id': 'light_slice_youth',
        'label': '轻小说/种田日常/青春校园/二次元（轻快幽默烟火流）',
        'address_and_etiquette': (
            '称呼随熟度轻快鲜活（学长/阿婆/小陈），充满日常冷幽默、吐槽互损与暖心烟火气。'
        ),
        'respectful_round_pattern': (
            '家人邻里与伙伴随口搭话、边干活边斗嘴，完全是松弛自然的生活原声。'
        ),
        'villain_self_interest_pattern': (
            '极品亲戚或小竞争者爱占小便宜、爱攀比显摆，充满市井生活质感而非黑帮谈判。'
        ),
        'convergence_and_distance': (
            '靠灶台新菜、市集摆摊、社团乌龙、雨天借伞等鲜活生活小事自然推进。'
        ),
        'protagonist_agency_and_growth_pace': (
            '主角带着对生活的热爱与小机灵把日子过出滋味，轻松好读不紧绷。'
        ),
        'step5_writer_cue': (
            '【日常轻快活人对白与气口】大白话松弛俏皮，多用无功利的家常闲聊、顺口吐槽与零动作快拍拌嘴；'
            '重生活烟火与轻松人情味，让对白像熟人面对面聊天一样自然舒服。'
        ),
    },
}


def get_genre_interaction_profile(
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
    brief_text: str = '',
) -> dict[str, Any]:
    """Return genre-stratified dialogue etiquette, event convergence & growth-pace rules."""
    resolved = resolve_precise_genre_ids(genre_ids, combo_profile, brief_text)
    gset = set(resolved)
    tropes = set(str(x).strip() for x in ((combo_profile or {}).get('tropes') or ()) if str(x).strip())
    blob = f"{(combo_profile or {}).get('label') or ''} {brief_text or ''}"

    _cp_main = str((combo_profile or {}).get('main_type') or '').strip()
    _cp_atoms = ({_cp_main} if _cp_main else set()) | {
        str(x).strip() for x in ((combo_profile or {}).get('sub_types') or ()) if str(x).strip()
    }
    _is_modern_non_ancient = bool(
        (
            gset & {'GENRE_DUSHI', 'GENRE_XIANSHI', 'GENRE_ZHIYE', 'GENRE_XIANDAI_YANQING', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI'}
            or (_cp_atoms & {'AT_DUSHI', 'AT_KEHUAN', 'AT_SAIBO', 'AT_ZHICHANG'})
        )
        and not (gset & {'GENRE_XIANXIA', 'GENRE_WUXIA', 'GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_GUDAI_YANQING'})
        and not (_cp_atoms & {'AT_XIANXIA', 'AT_GUDIAN_XX', 'AT_XIUZHEN', 'AT_WUXIA', 'AT_GUDAI', 'AT_LISHI', 'AT_XUANHUAN', 'AT_DONGFANG_XH', 'AT_YISHI'})
    )

    if (
        gset & {'GENRE_XUANYI', 'GENRE_TUILI', 'GENRE_LINGYI', 'GENRE_KONGBU', 'GENRE_SHEHUI'}
        or tropes & {'TR_TANAN', 'TR_GUITAN'}
        or any(k in blob for k in ('悬疑', '推理', '刑侦', '凶案', '探案', '怪谈', '灵异', '恐怖'))
    ):
        fam = _GENRE_INTERACTION_FAMILIES['mystery_crime_rules']
    elif (
        (
            gset & {'GENRE_MOSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI', 'GENRE_YOUXI', 'GENRE_DIANJING', 'GENRE_ZHUTIAN'}
            or ('GENRE_JUNSHI' in gset and 'GENRE_LISHI' not in gset)
            or tropes & {'TR_MOSHI', 'TR_WUXIAN'}
            or (any(k in blob for k in ('末世', '废土', '丧尸', '科幻', '赛博', '机甲', '电竞', '军事', '副本')) and 'GENRE_LISHI' not in gset)
        )
    ):
        fam = _GENRE_INTERACTION_FAMILIES['scifi_apocalypse_military_game']
    elif (
        gset & {'GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_GUDAI_YANQING'}
        or tropes & {'TR_QUANMOU', 'TR_GONGDOU', 'TR_ZHAIDOU', 'TR_ZHENGBA'}
        or any(k in blob for k in ('权谋', '宫斗', '宅斗', '古言', '历史', '朝堂', '世情'))
    ):
        fam = _GENRE_INTERACTION_FAMILIES['history_court_ancient_romance']
    elif (
        not _is_modern_non_ancient
        and (gset & {'GENRE_XUANHUAN', 'GENRE_GAOWU', 'GENRE_QIHUAN'} or any(k in blob for k in ('玄幻', '高武', '异世大陆', '斗气', '血脉', '家族流')))
        and 'GENRE_XIANXIA' not in gset
        and not any(k in blob for k in ('仙侠', '修仙', '修真', '凡人流'))
    ):
        fam = _GENRE_INTERACTION_FAMILIES['xuanhuan_fantasy']
    elif (
        gset & {'GENRE_XIANXIA', 'GENRE_WUXIA'}
        or any(k in blob for k in ('仙侠', '修仙', '修真', '武侠'))
        or ('凡人流' in blob and not _is_modern_non_ancient)
    ):
        fam = _GENRE_INTERACTION_FAMILIES['xianxia_wuxia']
    elif (
        gset & {'GENRE_QINGXIAOSHUO', 'GENRE_ERCIYUAN', 'GENRE_QINGCHUN', 'GENRE_TIYU', 'GENRE_TONGHUA', 'GENRE_ERTONG', 'GENRE_TONGREN'}
        or (tropes & {'TR_ZHONGTIAN', 'TR_TIANCHONG', 'TR_TUANCHONG', 'TR_QINGXI', 'TR_MENGBAO'} and not (gset & {'GENRE_DUSHI', 'GENRE_ZHIYE'} and tropes & {'TR_SHANGZHAN'}))
        or any(k in blob for k in ('种田', '轻小说', '二次元', '青春', '甜宠', '轻喜', '校园'))
    ):
        fam = _GENRE_INTERACTION_FAMILIES['light_slice_youth']
    elif (
        gset & {'GENRE_DUSHI', 'GENRE_XIANSHI', 'GENRE_ZHIYE', 'GENRE_XIANDAI_YANQING', 'GENRE_YANQING', 'GENRE_JIATING', 'GENRE_NVXING', 'GENRE_JISHI'}
        or any(k in blob for k in ('都市', '职场', '商战', '现代', '家庭', '创业', '言情'))
    ):
        fam = _GENRE_INTERACTION_FAMILIES['urban_business_realism']
    else:
        fam = _GENRE_INTERACTION_FAMILIES['xianxia_wuxia']
    return {**fam, 'resolved_genre_ids': resolved}


# ── Stratified Human-Nature Value Hierarchy, Desires, Solo Research & Network Synergy (v7.0) ──

_HUMAN_NATURE_VALUE_FAMILIES: dict[str, dict[str, Any]] = {
    'xianxia_wuxia': {
        'id': 'xianxia_wuxia',
        'label': '仙侠/玄幻/武侠/奇幻（资源价值层级与群像立场分化）',
        'value_ladder': (
            '灵材、功法或入门资格难得时，说明它对眼前这个人物的处境有什么用。'
        ),
        'archetype_desire_matrix': (
            '每个出场人物都按自身的出身、师承、地位、年纪与当下所缺，各自看重不同的利益与目标，也有各自不屑或看不上的选择：'
            '上位者多看重传承兴盛与能扛事的实干之人；有眼界、有底气的同辈或强者各自追逐自身实力与前程，只在遇到真有深浅和手腕的人时才会另眼相看；'
            '安于眼前安稳或小利之人自有其现实算盘。人物之间的价值落差不必靠旁白点破或刻意贬损，只需从面对同一件事时的取舍与反应自然显出来。'
        ),
        'solo_depth_and_process': (
            '无变化的零阻力日常一笔带过；主角独处只在面临真实风险、悬念或破境抉择时展开，'
            '落到试错验证与下一步具体行动，不写成原地复盘说明书。'
        ),
        'mirror_contrast_and_resonance': (
            '让同辈各自的现实选择与主角独处钻研的沉稳韧劲自然并置呈现，不写旁白拔高或脸谱嘲讽，'
            '让读者透过主角的清醒取舍、真实本事与顽强生命力生发认同。'
        ),
        'step5_human_nature_cue': (
            '【仙侠人性与现场气口】贴着人物当下的处境写。修行中哪一次尝试真的改变了他的判断，就让读者看见那里。'
            '同门相处有公事，也有私交；平常话、好奇或关心都可以独立成立。'
        ),
    },
    'history_court_ancient_romance': {
        'id': 'history_court_ancient_romance',
        'label': '历史/权谋/宫廷/古言（权责名位层级与世情立场分化）',
        'value_ladder': (
            '俸禄、职位、粮饷与他人的信任各有不同用处。看人物眼下想保住什么，再判断哪样更重。'
        ),
        'archetype_desire_matrix': (
            '每个出场人物按门第、官阶、年纪与利害立场各有所求、各有所忌：'
            '掌权尊长看重基业稳固与能办实事的干才；有筹码与见识的高门人物看重实打实的退路与前程，不轻信浮夸虚礼；'
            '图稳守成之辈自有其保身算盘。主角洞穿虚名与实权之别，务实用实绩换取信任与筹码，价值反差从各自取舍里自然显露。'
        ),
        'solo_depth_and_process': (
            '略去无增量的请安起居；主角独处核账、权衡筹码或暗中试探，只在面临真实风险或抉择时展开并直接指向下一步动作。'
        ),
        'mirror_contrast_and_resonance': (
            '让同僚追逐虚礼宴饮与主角独灯筹谋实策自然同框，不刻意贬损他人，借主角稳重克制的抉择与扛事担当赢取读者共鸣与情感认可。'
        ),
        'step5_human_nature_cue': (
            '【权谋世情与现场气口】紧贴视角人物的眼耳观察与心境权衡，写实朝堂门第的利益阻力、暗查试探与进退分寸；'
            '朝堂上的谨慎与私下的亲疏可以不同，平常相处也可以照常。'
        ),
    },
    'urban_business_realism': {
        'id': 'urban_business_realism',
        'label': '都市/职场/商战/现言（阶层资产价值与现代人性分化）',
        'value_ladder': (
            '工资能解眼前之急，技术、渠道或信任也可能打开新路。何者更有价值由当事人的处境决定。'
        ),
        'archetype_desire_matrix': (
            '每个出场人物按职业位置、资本处境与现实压力各自盘算：'
            '掌舵者与高层看重降本破局和能独当一面的实绩；独立清醒的合作方或对手看重专业实力、可控利益与长远未来，不吃油腻讨好那一套；'
            '普通职场人各有求稳、升职或保全颜面的现实考量。人物间的眼界与价值反差从关键业务抉择中自然拉开，不靠嘴炮贬人。'
        ),
        'solo_depth_and_process': (
            '略去无增量的通勤吃喝；主角独处算账测试、拆解漏洞或备底牌，只在面临真实风险或博弈抉择时展开并落到具体行动。'
        ),
        'mirror_contrast_and_resonance': (
            '让旁人满足于小奖金闲聊与主角深夜钻研核心壁垒形成无声反差，不写嘴炮说教，凭主角解决现实难关的真本事与顽强劲头收获读者深度认同。'
        ),
        'step5_human_nature_cue': (
            '【现代现实与现场气口】从人物熟悉的生活和工作去看当下的事。真正遇上职场分歧时，写各自的处境怎样影响选择。'
        ),
    },
    'mystery_crime_rules': {
        'id': 'mystery_crime_rules',
        'label': '悬疑/推理/规则异象（真相求生价值与立场分化）',
        'value_ladder': (
            '一条说法、一处异状或一个可靠退路，价值在于它能让人物排除什么误判或避开什么危险。'
        ),
        'archetype_desire_matrix': (
            '每个出场人物按各自身份、隐情与安全诉求分化立场：'
            '掌局者看重稳住局面与识别可托付之人；同行伙伴或知情人看重实据、独立判断与可控退路，不轻信盲目自大者；'
            '涉事者与旁观者各有趋利避害、怕担责或急于脱身的本能。人物间的判断落差靠面对反常细节时的反应自然显出。'
        ),
        'solo_depth_and_process': (
            '省去无关寒暄与原地复盘；主角独处核对疑点或设计试探，只在面临真实风险、悬念或抉择时展开，直接落到行动验证与下一步局势变化。'
        ),
        'mirror_contrast_and_resonance': (
            '让旁人满足于表面结论与主角多留心一眼反常细处自然对照，不刻意凸显聪明，靠扎实过程赢得读者认同。'
        ),
        'step5_human_nature_cue': (
            '【悬疑推演与现场气口】紧贴视角人物的亲眼观察与时间压迫感，写实查证、受阻脱险与试探破绽；'
            '台词简练留白，对手与同伴的真实意图只从反常举动和细节错位里透出，不由旁白代为解说。'
        ),
    },
    'scifi_apocalypse_military_game': {
        'id': 'scifi_apocalypse_military_game',
        'label': '科幻/末世/军事/游戏电竞（硬核生存跃升与立场分化）',
        'value_ladder': (
            '食物、能源或进入据点的资格，各在什么时候能解眼前的困难，依本书处境而定。'
        ),
        'archetype_desire_matrix': (
            '每个出场人物按战力位置、补给缺口与生存风险各自权衡：'
            '据点首领或指挥官看重存续战力与扛事硬手；技术骨干或强手看重实打实的战力保障与可靠合作，不屑虚张声势；'
            '普通幸存者或队员在保命求稳与冒险突围之间各有挣扎。主角冷静核算风险与高价值回报，凭硬核实干自然拉开差距。'
        ),
        'solo_depth_and_process': (
            '略去无变化的放哨吃喝；主角独处试验装备、拆解规律或核算补给，只在面临真实生存风险与抉择时展开并直接导向行动。'
        ),
        'mirror_contrast_and_resonance': (
            '让旁人满足于混配给度日与主角冒算好的风险抢高价值先机自然对照，不空喊口号，借硬核实干与顽强求生劲赢得读者强烈认可。'
        ),
        'step5_human_nature_cue': (
            '【硬核求生与现场气口】紧贴视角人物的感官险境、补给消耗与生死舍得，写实废土伏击、脱险与独处硬核备战；'
            '语言硬朗务实不端古礼，人物立场与欲望随实战抉择自然显露，不替对手解释算盘。'
        ),
    },
    'xuanhuan_fantasy': {
        'id': 'xuanhuan_fantasy',
        'label': '玄幻/东方玄幻/高武/异世大陆（宗族血脉价值层级与群像分化）',
        'value_ladder': (
            '份例、传承或出场资格的意义，来自它会给人物增加什么选择；具体价值依本书已定的规则。'
        ),
        'archetype_desire_matrix': (
            '每个出场人物按出身脉系、地位与当下所需各怀目标与避忌：'
            '家族或大宗掌权者看重兴盛基业与能扛鼎的实干良才；有抱负、有底气的同辈强者追逐自身实力与更大前程，只看重真有深浅与手腕的对手或同行者；'
            '图稳求安的族人子弟自有其小算盘。人物之间的价值落差从面对同一件事的选择与行动里自然照出，不靠刻意贬损旁人。'
        ),
        'solo_depth_and_process': (
            '略去无增量的起居琐事；主角独处试错或破境筹备，只在面临真实压力、悬念或抉择时展开，直接落到实力或筹码变化。'
        ),
        'mirror_contrast_and_resonance': (
            '让同辈满足于寻常份例与主角冒实险抢高价值筹码自然并置，不用旁白拔高，'
            '让读者透过主角的清醒判断、真实实力与顽强生命力生发认同。'
        ),
        'step5_human_nature_cue': (
            '【玄幻人性与现场气口】从人物所处的险境和实际本领出发。取舍、伤势或修为什么时候影响他的下一步，就在那时起作用。'
            '宗族礼数如何起作用，看双方的关系和当下的场合。关心家人、说句玩笑或不愿多提，都可以照人情写。'
        ),
    },
    'light_slice_youth': {
        'id': 'light_slice_youth',
        'label': '轻小说/种田/青春日常（扎实成长价值与人间烟火分化）',
        'value_ladder': (
            '眼前的收入、手艺、口碑与亲近的人，各能解决不同难题；重要性从人物当下的选择看。'
        ),
        'archetype_desire_matrix': (
            '每个出场人物按年龄、营生与生活盼头各有在意之处：'
            '长辈、师傅或掌柜看重手艺传承与踏实肯钻研的好苗子；有主见的同龄伙伴各自奔着更体面的手艺与未来，欣赏踏实通透、手里有真活的人；'
            '安于眼前小日子的邻里同伴各有烟火气的念头。主角凭钻研韧劲与真诚待人自然显出朝气，无需贬低旁人。'
        ),
        'solo_depth_and_process': (
            '略去无增量的流水账起居；主角独处改良手艺或盘算账目，落到有悬念或有得失的具体尝试，直接牵出下一步变化。'
        ),
        'mirror_contrast_and_resonance': (
            '让旁人得过且过与主角暗暗较真琢磨形成暖亮不刻意的对比，让读者觉得真诚踏实、发自内心喜欢和认同主角。'
        ),
        'step5_human_nature_cue': (
            '【生活成长与现场气口】紧贴主角日常实感与细微观察，写活手艺试错、真实难题、人间烟火与温暖互动；'
            '人物说话鲜活自然不端架子，各自的小骄傲与追求融在具体做事里，不生硬拔高说教。'
        ),
    },
}

# Explicit archive interconnection chains translated into clean natural Chinese (0 machine IDs)
ARCHIVE_SYNERGY_CHAINS: dict[str, str] = {
    'desire_value_decision': (
        '【人性驱动链】角色不同层次的真实渴望、阶段野心、偏好避忌与价值标尺，'
        '共同决定其在是非与利益取舍中的决策依据，并牵动对稀缺资源与晋升机会的争夺。'
    ),
    'solo_cognition_vitality': (
        '【独处钻研与生命力链】主角独处时顺着眼耳感知捕捉异常细节、对照旧经验修正判断、权衡利弊后定下做法，'
        '配合韧劲与主动抉择，省去无意义流水账，把真正推动成长的思考和试错做扎实。'
    ),
    'mirror_cast_contrast': (
        '【配角镜像与自然反差链】重要配角各有独立行动线与利益算盘，不沦为工具人；'
        '各方按自身身份、处境与价值取向自然行事，与主角的选择形成无声反差。'
    ),
    'process_setup_resonance': (
        '【铺垫过程与深度认同链】人物心态、能力与关系的每一次演变都要有前后因果与铺垫过程，'
        '让读者亲历微小取舍、代价付出与成长轨迹，自然生发认同与生命力实感。'
    ),
    'conflict_obstacle_cost': (
        '【真实阻力与代价推进链】核心推进与真实冲突和代价挂钩，高价值资源必有竞争与变数；'
        '按剧情节奏写实受阻、代价、紧要脱险与试错破局，告别空洞的一帆风顺。'
    ),
}


def get_human_nature_value_profile(
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
    brief_text: str = '',
) -> dict[str, Any]:
    """Return genre-stratified human-nature desires, value hierarchy, solo-thinking & archive synergy chains."""
    interaction = get_genre_interaction_profile(genre_ids, combo_profile, brief_text)
    fam_id = str(interaction.get('id') or 'xianxia_wuxia')
    fam = _HUMAN_NATURE_VALUE_FAMILIES.get(fam_id, _HUMAN_NATURE_VALUE_FAMILIES['xianxia_wuxia'])
    return {
        **fam,
        'resolved_genre_ids': interaction.get('resolved_genre_ids') or [],
        'synergy_chains': dict(ARCHIVE_SYNERGY_CHAINS),
    }



_SLAPFACE_CLICHE_TOKS = ('装逼打脸', '倒吸凉气', '停杯', '泼妇反派')


def _conceptualize_kb_text(text: str) -> str:
    """Convert read-only library.db wording into calm Xingyue-style underlying conceptual prose."""
    s = str(text or '').strip()
    if not s:
        return ''
    for old, new in (
        ('跨界防串味红线', '流派风味边界'),
        ('法律红线', '法律边界'),
        ('红线', '边界'),
        ('严禁', '避开'),
        ('严防', '留意避开'),
        ('切忌', '避开'),
        ('绝不', '不'),
        ('必须', '需要'),
        ('禁止', '避开'),
        ('装逼打脸', '立住反差与实绩'),
        ('打脸爽点', '反差兑现感'),
        ('打脸', '反超'),
    ):
        s = s.replace(old, new)
    try:
        from nw.operational_cards import _soften_xingyue_voice
        s = _soften_xingyue_voice(s)
    except Exception:
        pass
    for old, new in (
        ('反转前奏（1–2场）与反转余响（1–2场）及 80%+ 回收率', '反转前奏、反转余响与高回收率'),
        ('反转前奏（1-2场）与反转余响（1-2场）及80%+回收率', '反转前奏、反转余响与高回收率'),
        ('（干湿鞋底、钟表快慢、熄灭烟灰）', '（贴合本书世界观的细微异状）'),
        ('每章至少埋 1 处与众人证词轻微冲突的物证细节', '在合适节点埋下与众人说法或既有常识轻微错位的细节线索'),
        ('每章至少埋1处与众人证词轻微冲突的物证细节', '在合适节点埋下与众人说法或既有常识轻微错位的细节线索'),
    ):
        s = s.replace(old, new)
    s = re.sub(r'（\s*\d+\s*[–\-~～]\s*\d+\s*场\s*）', '', s)
    s = re.sub(r'(?:及|与)?\s*\d+\s*%\s*\+?\s*(?:以上)?\s*的?回收率', '与高回收率', s)
    return s

def _strip_depressing_prime(text: str) -> str:
    """Neutralize legacy '拉满压抑期 / 确立压抑' phrasing inside static KB seeds without losing stakes."""
    s = str(text or '').strip()
    if not s:
        return ''
    s = s.replace('确立压抑与破局预期', '确立清晰目标、门槛张力与破局期待')
    s = s.replace('拉满压抑期', '拉满风险赌注与破局蓄势')
    s = s.replace('铺垫压抑', '铺垫门槛与悬念')
    return s


def _load_db_genre_extras(
    workspace_root: Path | None,
    step_id: str,
    resolved_genres: list[str],
    combo_id: str = '',
    *,
    limit_cards: int = 3,
) -> tuple[list[str], list[str]]:
    """Read `type_kb` summary + genre-matched `craft_technique_cards` from library.db (read-only)."""
    if workspace_root is None or not resolved_genres:
        return [], []
    lib_db = Path(workspace_root) / 'library' / 'library.db'
    if not lib_db.is_file():
        return [], []
    kb_lines: list[str] = []
    tech_lines: list[str] = []
    gset = set(resolved_genres)
    cid = str(combo_id or '').strip()
    try:
        conn = sqlite3.connect(f'file:{lib_db}?mode=ro', uri=True, timeout=3)
        conn.row_factory = sqlite3.Row
        try:
            # 1) Authoritative 35-genre type_kb definitions & hard excludes
            step_key_map = {
                'book_outline': 'book_outline',
                '1A': 'book_outline',
                '1B': 'book_outline',
                'story_cards': 'story_cards',
                '2A': 'story_cards',
                '2B': 'story_cards',
                '2C': 'story_cards',
                'volume_outline': 'volume_outline',
                '3A': 'volume_outline',
                '3B': 'volume_outline',
                'chapter_card': 'chapter_card',
                '4A': 'chapter_card',
                '4B': 'chapter_card',
                'draft_chapter': 'draft_chapter',
                '5B': 'draft_chapter',
                'review_and_update': 'review_and_update',
                '6': 'review_and_update',
            }
            target_step = step_key_map.get(step_id, step_id)
            if target_step in ('book_outline', 'story_cards', 'volume_outline'):
                placeholders = ','.join('?' for _ in resolved_genres[:3])
                rows = conn.execute(
                    f'SELECT type_id, definition, includes, excludes FROM type_kb WHERE type_id IN ({placeholders})',
                    tuple(resolved_genres[:3]),
                ).fetchall()
                for r in rows:
                    defn = _strip_depressing_prime(r['definition'] or '')[:140]
                    raw_exc = r['excludes'] or ''
                    try:
                        exc_parsed = json.loads(raw_exc) if isinstance(raw_exc, str) and raw_exc.strip().startswith('[') else raw_exc
                    except (ValueError, TypeError):
                        exc_parsed = raw_exc
                    if isinstance(exc_parsed, list):
                        exc = '；'.join(_strip_depressing_prime(x) for x in exc_parsed[:3] if str(x or '').strip())[:130]
                    else:
                        exc = _strip_depressing_prime(str(exc_parsed))[:130]
                    if defn:
                        _tid_raw = str(r['type_id'] or '')
                        _tid_cn = _tid_raw
                        try:
                            from nw.studio.catalog import type_map
                            _tid_cn = str((type_map().get(_tid_raw) or {}).get('name') or _tid_raw)
                        except Exception:
                            pass
                        kb_lines.append(
                            f"【流派底层概念·{_tid_cn}】{_conceptualize_kb_text(defn)}"
                        )

            # 2) Same-genre / same-combo craft_technique_cards for THIS step (zero cross-genre pollution)
            t_rows = conn.execute(
                "SELECT id, source_kind, craft_dimension, title, genre_tags_json, excluded_genres_json, "
                "target_steps_json, pattern_text, boundary_text, combo_id "
                "FROM craft_technique_cards WHERE status='approved'"
            ).fetchall()
            scored: list[tuple[int, str, str]] = []
            _voice_dims = frozenset({'voice_pacing', 'prose_voice', 'diction_rhythm', 'diction_cadence', 'dialogue_craft', 'voice', 'voice_style', 'word_density'})
            for r in t_rows:
                try:
                    tsteps = json.loads(r['target_steps_json'] or '[]')
                    gtags = json.loads(r['genre_tags_json'] or '[]')
                    ex_g = json.loads(r['excluded_genres_json'] or '[]')
                except (ValueError, TypeError):
                    continue
                if target_step not in tsteps:
                    continue
                dim = str(r['craft_dimension'] or '').strip().lower()
                title_raw = str(r['title'] or '').strip()
                if step_id == '2A' and (dim in _voice_dims or '用词密度' in title_raw or '句式呼吸' in title_raw):
                    continue
                if any(g in ex_g for g in gset):
                    continue
                rcid = str(r['combo_id'] or '').strip()
                src_kind = str(r['source_kind'] or '').strip()
                # Strict combo isolation for book-deconstructed cards; allow builtin 35-genre seeds matching genre
                if cid and rcid and rcid != cid:
                    continue
                if not gtags:
                    continue
                overlap = len(gset & set(gtags))
                if overlap == 0:
                    continue
                pat = _strip_depressing_prime(r['pattern_text'] or '')
                if not pat or any(b in pat for b in _BOILERPLATE_SUBSTRS) or any(c in pat or c in title_raw for c in _SLAPFACE_CLICHE_TOKS):
                    continue
                score = overlap * 10
                if cid and rcid == cid:
                    score += 30
                elif src_kind in ('builtin_genre_seed', 'genre_craft_packs_35'):
                    score += 15
                title = str(r['title'] or '').strip()
                bnd = _strip_depressing_prime(r['boundary_text'] or '')[:90]
                scored.append((score, title, f"「{title}」{_conceptualize_kb_text(pat[:180])}" + (f"（适用参考：{_conceptualize_kb_text(bnd)}）" if bnd else '')))
            scored.sort(key=lambda x: x[0], reverse=True)
            seen_t: set[str] = set()
            for _, ttl, line in scored:
                if ttl in seen_t:
                    continue
                seen_t.add(ttl)
                tech_lines.append(line)
                if len(tech_lines) >= limit_cards:
                    break
        finally:
            conn.close()
    except Exception:
        return kb_lines, tech_lines
    return kb_lines, tech_lines


def _is_modern_non_ancient_combo(
    combo_profile: dict[str, Any] | None,
    resolved_genres: list[str] | tuple[str, ...],
) -> bool:
    cp = combo_profile if isinstance(combo_profile, dict) else {}
    atoms = {str(cp.get('main_type') or '').strip(), *(str(x).strip() for x in (cp.get('sub_types') or ()))}
    atoms.discard('')
    gset = set(resolved_genres or ())
    has_modern = bool(
        atoms & {'AT_DUSHI', 'AT_KEHUAN', 'AT_SAIBO', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_YULEQUAN', 'AT_XIAOYUAN', 'AT_DIANJING', 'AT_TIYU'}
        or gset & {'GENRE_DUSHI', 'GENRE_XIANSHI', 'GENRE_ZHIYE', 'GENRE_XIANDAI_YANQING', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI'}
    )
    has_ancient_or_xianxia = bool(
        atoms & {'AT_XIANXIA', 'AT_GUDIAN_XX', 'AT_XIUZHEN', 'AT_XUANHUAN', 'AT_DONGFANG_XH', 'AT_YISHI', 'AT_WUXIA', 'AT_GUDAI', 'AT_LISHI', 'AT_GONGTING', 'AT_JIAKONG'}
        or gset & {'GENRE_XIANXIA', 'GENRE_WUXIA', 'GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_GUDAI_YANQING'}
    )
    return has_modern and not has_ancient_or_xianxia


def _adapt_modern_kb_lines(lines: list[str]) -> list[str]:
    """Adapt archaic cultivation vocabulary leaking from GENRE_XUANHUAN fallback on modern combos (e.g. 都市+高武)."""
    reps = (
        ('丹药/灵材', '气血药剂/异兽材料'),
        ('神器/法宝', '高阶合金兵器/特种装备'),
        ('高纯度能量币/灵石', '通用货币/能源晶石与功勋点'),
        ('资源枯竭与宗门垄断', '资源稀缺与武馆/机构壁垒'),
        ('宗门垄断', '武馆/机构资源壁垒'),
        ('宗门制度', '武馆与军政院校制度'),
        ('宗族师门', '现代武馆、院校与都市势力'),
        ('宗族血脉', '都市武道与阶层资源'),
        ('宗族大变', '都市异兽危机与势力变局'),
        ('领地/矿脉', '特区资源点/异兽禁区'),
        ('灵石', '能源晶石/功勋点'),
        ('灵材', '高阶异兽材料'),
        ('丹药', '气血药剂'),
        ('法宝', '高阶装备'),
        ('宗门', '武馆/机构'),
        ('门派', '武馆/流派'),
        ('仙侠', '高武'),
        ('修仙', '武道修炼'),
    )
    adapted: list[str] = []
    for ln in lines:
        cur = ln
        for old, new in reps:
            if old in cur:
                cur = cur.replace(old, new)
        adapted.append(cur)
    return adapted


def build_step_genre_kb_packet(
    workspace_root: Path | None,
    step_id: str,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    *,
    combo_profile: dict[str, Any] | None = None,
    combo_id: str = '',
    brief_text: str = '',
    substep: str = '',
    use_book_selection: bool = False,
) -> dict[str, Any]:
    """Compile a crisp, precision-routed 35-Genre Knowledge Base packet for the exact workflow step."""
    resolved = resolve_precise_genre_ids(genre_ids, combo_profile, brief_text)
    diction = get_genre_diction_profile(resolved, combo_profile, brief_text)
    interaction = get_genre_interaction_profile(resolved, combo_profile, brief_text)
    human_nature = get_human_nature_value_profile(resolved, combo_profile, brief_text)
    if not resolved:
        return {
            'resolved_genre_ids': [],
            'genre_names': [],
            'diction_profile': diction,
            'interaction_profile': interaction,
            'human_nature_profile': human_nature,
            'prompt_block': '',
        }

    from nw.studio.world_materials import world_profile_for_types
    from nw.studio.character_materials import character_profile_for_types
    from nw.studio.plot_materials import plot_profile_for_types
    from nw.studio.execution_materials import execution_profile_for_types

    wprof = world_profile_for_types(resolved)
    cprof = character_profile_for_types(resolved)
    pprof = plot_profile_for_types(resolved)
    eprof = execution_profile_for_types(resolved)

    genre_names = [
        str(t.get('name') or t.get('id') or '').strip()
        for t in (wprof.get('main_types') or wprof.get('types') or ())
        if isinstance(t, dict) and (t.get('name') or t.get('id'))
    ]
    glabel = ' / '.join(genre_names) if genre_names else ' / '.join(resolved)
    rp = wprof.get('resource_profile') if isinstance(wprof.get('resource_profile'), dict) else {}
    cp = cprof.get('cast_profile') if isinstance(cprof.get('cast_profile'), dict) else {}
    pp = pprof.get('plot_profile') if isinstance(pprof.get('plot_profile'), dict) else {}
    ep = eprof.get('execution_profile') if isinstance(eprof.get('execution_profile'), dict) else {}

    kb_lines, tech_lines = _load_db_genre_extras(
        workspace_root, substep or step_id, resolved, combo_id=combo_id, limit_cards=3,
    )

    lines: list[str] = [f'【精准流派知识库路由 · {glabel}】']
    mode = (substep or step_id).strip()

    if use_book_selection and (combo_profile or {}).get('main_type') and (combo_profile or {}).get('label'):
        # The caller renders the selected label and the book's treatment. The
        # extras below describe legacy *parent* categories, not this combination.
        lines = []
        tech_lines = []
        if mode == '2A':
            from nw.world_design import genre_topics
            topics = genre_topics({'combo': combo_profile})
            if topics:
                lines = ['【题材设定核对，按本卷实际用到的内容选取】',
                         *(f'{k}：{v}' for k,v in topics.items())]
    elif use_book_selection and mode in ('2A', '2B', '2C', '3A', '3U', '3B', '3C') and (combo_profile or {}).get('label'):
        lines = [f"【本书流派组合 · {combo_profile['label']}】", *kb_lines]
    elif mode in ('book_outline', '1A'):
        lines.extend(kb_lines[:2])
        if pp.get('arc_pattern'):
            lines.append(f"- 本流派核心成长阶梯：{_strip_depressing_prime(pp['arc_pattern'])}")
        if pp.get('pacing_profile'):
            lines.append(f"- 本流派节奏与生活呼吸：{_strip_depressing_prime(pp['pacing_profile'])}")
        lines.append(f"- 本流派主角主动成长跨度：{interaction['protagonist_agency_and_growth_pace']}")
        lines.append(f"- 普通价值 vs 高价值阶梯（24.2）：{human_nature['value_ladder']}")
        lines.append(f"- {ARCHIVE_SYNERGY_CHAINS['desire_value_decision']}")
        if rp.get('preferred_resources'):
            lines.append('- 本流派核心硬通货与争夺资源：' + '、'.join(str(x) for x in rp['preferred_resources'][:6]))
        if cp.get('antagonist_pattern'):
            lines.append(f"- 本流派合理反派与阻力生成模式：{_strip_depressing_prime(cp['antagonist_pattern'])}")
        if wprof.get('out_of_scope_categories'):
            lines.append('- 本流派跨界防串味边界：' + '、'.join(str(x) for x in wprof['out_of_scope_categories'][:4]))

    elif mode in ('2A', 'story_cards'):
        lines.extend(kb_lines[:1])
        lines.append(f"- 本流派普通价值 vs 高价值层级（24.2）：{human_nature['value_ladder']}")
        if rp.get('preferred_resources'):
            lines.append('- 本流派核心稀缺资源：' + '、'.join(str(x) for x in rp['preferred_resources'][:6]))
        if rp.get('exchange_media'):
            lines.append('- 本流派通用货币/交换媒介：' + '、'.join(str(x) for x in rp['exchange_media'][:5]))
        if rp.get('long_term_constraints'):
            lines.append('- 本流派世界硬物理/法则约束：' + '；'.join(str(x) for x in rp['long_term_constraints'][:4]))
        if rp.get('item_emphasis'):
            lines.append('- 本流派标志道具与器物焦点：' + '、'.join(str(x) for x in rp['item_emphasis'][:5]))
        if wprof.get('primary_categories'):
            cat_map = {c['id']: c['short_name'] for c in (wprof.get('categories') or ()) if isinstance(c, dict) and c.get('id')}
            cn = [cat_map.get(cid_, cid_) for cid_ in wprof['primary_categories'][:7]]
            lines.append('- 本流派世界必建维度（含职业/物理/势力/自动运转生态）：' + '、'.join(cn))
        if wprof.get('out_of_scope_categories'):
            lines.append('- 本流派跨界防串味边界：' + '、'.join(str(x) for x in wprof['out_of_scope_categories'][:4]))

    elif mode == '2B':
        if cp.get('archetype_focus'):
            lines.append(f"- 本流派立体人物群像侧重：{_strip_depressing_prime(cp['archetype_focus'])}")
        lines.append(f"- {human_nature['archetype_desire_matrix']}")
        lines.append(f"- {ARCHIVE_SYNERGY_CHAINS['desire_value_decision']}")
        lines.append(f"- 本流派称呼与人情礼数刻度：{interaction['address_and_etiquette']}")
        if diction.get('dialogue_artistry_cue'):
            lines.append(f"- 本流派人物语言艺术与气度辨识：{diction['dialogue_artistry_cue']}")
        lines.append(f"- 本流派反派智商与阴谋模式：{interaction['villain_self_interest_pattern']}")
        if rp.get('preferred_resources'):
            lines.append('- 角色资源认知与职业专长锚点（各身份须懂各自领域）：' + '、'.join(str(x) for x in rp['preferred_resources'][:6]))
        if cprof.get('out_of_scope_categories'):
            lines.append('- 本流派人物禁越界设定：' + '、'.join(str(x) for x in cprof['out_of_scope_categories'][:4]))

    elif mode == '2C':
        if cp.get('relation_focus'):
            lines.append(f"- 本流派核心关系网张力焦点：{_strip_depressing_prime(cp['relation_focus'])}")
        lines.append(f"- 本流派初始距离与事件汇聚律：{interaction['convergence_and_distance']}")
        lines.append(f"- {ARCHIVE_SYNERGY_CHAINS['mirror_cast_contrast']}")
        if cp.get('antagonist_pattern'):
            lines.append(f"- 本流派反派阴谋链模式：{_strip_depressing_prime(cp['antagonist_pattern'])}")
        if pp.get('hook_foreshadow_pattern'):
            lines.append(f"- 本流派势力暗线与伏笔联动：{_strip_depressing_prime(pp['hook_foreshadow_pattern'])}")

    elif mode == '1B':
        if pp.get('arc_pattern'):
            lines.append(f"- 本流派跨卷成长与格局阶梯：{_strip_depressing_prime(pp['arc_pattern'])}")
        if pp.get('hook_foreshadow_pattern'):
            lines.append(f"- 本流派长线伏笔与钩子脉络：{_strip_depressing_prime(pp['hook_foreshadow_pattern'])}")
        if wprof.get('out_of_scope_categories'):
            lines.append('- 本流派跨界防串味边界：' + '、'.join(str(x) for x in wprof['out_of_scope_categories'][:4]))

    elif mode in ('volume_outline', '3A', '3B', '3C'):
        if mode in ('volume_outline', '3A'):
            lines.append(f"- {ARCHIVE_SYNERGY_CHAINS['conflict_obstacle_cost']}")
            if pp.get('arc_pattern'):
                lines.append(f"- 本流派分卷经历阶梯：{_strip_depressing_prime(pp['arc_pattern'])}")
            if pp.get('pacing_profile'):
                lines.append(f"- 本流派重轻章与生活消化呼吸：{_strip_depressing_prime(pp['pacing_profile'])}")
            lines.append(f"- 本流派事件汇聚与陌生距离：{interaction['convergence_and_distance']}")
            lines.append(f"- 本流派主角主动规划与成长代价：{interaction['protagonist_agency_and_growth_pace']}")
            lines.append(f"- 主角独处推进边界：{human_nature['solo_depth_and_process']}")
            lines.append(f"- {ARCHIVE_SYNERGY_CHAINS['process_setup_resonance']}")
            if pp.get('hook_foreshadow_pattern'):
                lines.append(f"- 本流派钩子与长线伏笔范式：{_strip_depressing_prime(pp['hook_foreshadow_pattern'])}")
        elif mode == '3B':
            if pp.get('pacing_profile'):
                lines.append(f"- 本流派分章重轻呼吸：{_strip_depressing_prime(pp['pacing_profile'])}")
            lines.append(f"- 本流派主角主动推进与代价：{interaction['protagonist_agency_and_growth_pace']}")
            lines.append(f"- 主角独处推进边界：{human_nature['solo_depth_and_process']}")
            if pp.get('hook_foreshadow_pattern'):
                lines.append(f"- 本流派章尾钩子与伏笔范式：{_strip_depressing_prime(pp['hook_foreshadow_pattern'])}")
        else:
            if pp.get('pacing_profile'):
                lines.append(f"- 本流派续章呼吸：{_strip_depressing_prime(pp['pacing_profile'])}")
            if pp.get('hook_foreshadow_pattern'):
                lines.append(f"- 本流派伏笔续接范式：{_strip_depressing_prime(pp['hook_foreshadow_pattern'])}")

    elif mode in ('chapter_card', '4A', '4B'):
        # Consult the selected library as background; generic dialogue, resource
        # and staging recipes do not determine what happens in an approved chapter.
        lines.extend(kb_lines[:1])

    elif mode in ('draft_chapter', '5B', 'review_and_update', '6'):
        lines.append(f"- 本题材用字调性（{diction['label']}）：{diction['cue']}")
        if bridge_cue := format_genre_bridge_and_artistry_cue(diction):
            lines.append(bridge_cue)
        lines.append(f"- {interaction['step5_writer_cue']}")
        lines.append(f"- {human_nature['step5_human_nature_cue']}")

    # Substeps 1A..4B already receive the exact ct_g35_* cards via operational_cards right below;
    # avoid printing the exact same technique paragraph twice in the same prompt.
    if tech_lines and mode not in ('draft_chapter', '5B', '1A', '1B', '2A', '2B', '2C', '3A', '3B', '3C', '4A', '4B'):
        lines.append('- 本流派专属技法要点：' + '；'.join(tech_lines[:2]))

    if _is_modern_non_ancient_combo(combo_profile, resolved):
        lines = _adapt_modern_kb_lines(lines)

    return {
        'resolved_genre_ids': resolved,
        'genre_names': genre_names,
        'diction_profile': diction,
        'interaction_profile': interaction,
        'human_nature_profile': human_nature,
        'prompt_block': '\n'.join(lines) if len(lines) > 1 else '',
    }

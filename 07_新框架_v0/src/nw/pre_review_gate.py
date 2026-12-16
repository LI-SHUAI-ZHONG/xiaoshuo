"""Zero-token deterministic Pre-Review Script Gate (Scripts < Model < Author).

Runs immediately after Step 15 drafting and BEFORE expensive Step 16 LLM review:
  1. Completeness, structural integrity & Model Degeneration Guard (empty prose,
     placeholders, broken tail, meta/Markdown bold leaks, garbled chars, verbatim
     looping/repetition, censored-pinyin leaks, author meta headers, context-aware
     engineering-word leaks)
  2. Automatic POV knowledge-boundary leak scan derived from SQLite `story_state`
  3. 150k-chapter empirically calibrated AI-cliche, AI-rhetoric, slow micro-action tic,
     prose balance (`body_action` vs `causal_thought` equilibrium) & book-local
     `style_whitelist` masking
  4. Zero-token Outline-Copy Guard (>=16 contiguous Han chars with surgical anchor excision)
  5. Approved entity canonical name spelling guard (1-char near-miss typo detection)
  6. Optional word-budget check delegating to `scene_length_feedback`

3-Tier Severity Architecture:
  - `blocking` (`severity='hard'`, `overridable=False` for true invariants): auto-rewrite
  - `review_required` (`severity='review_required'`, `overridable=True`): Review-and-Ack
    via `override_ledger` or polish before acceptance
  - `advisory` (`severity='warning'`, `overridable=True`): handed to Step 16 review lens
"""
from __future__ import annotations

import json
import re
from statistics import median
from typing import Any

from nw.cards import read_card
from nw.length_plan import count_words, scene_length_feedback
from nw.outline_copy_guard import check_outline_copy, extract_outline_text_from_scene_card
from nw.store import Store
from nw.story_models import CardRef, StateHead
from nw.story_state import IDENTITY_STATUS_PREFIX, current_head, revision_state, state_at

# Common placeholders that must never leak into prose
_PLACEHOLDER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('bracket_todo', re.compile(r'[\[【\(（]\s*(?:待补|待定|待填|待写|占位|暂名|此处补|TODO|TBD|FIXME)[^\]】\)）]{0,30}[\]】\)）]', re.IGNORECASE)),
    ('brace_placeholder', re.compile(r'\{[^{}\n]{1,24}(?:占位|章纲|目标|人名|待填|待定)[^{}\n]{0,24}\}')),
    ('raw_xxx', re.compile(r'(?<![A-Za-z])(?:XXX+|TBD|TODO|FIXME)(?![A-Za-z])')),
)

# Meta-prompt leakage markers (writer leaking system/card structure into prose)
_META_LEAK_RE = re.compile(
    r'(?:```(?:json)?|##\s*[一二三四五]、本场硬约束|"card_id"\s*:|"voice_spec"\s*:|"disclosure_order"\s*:|'
    r'本场写前处境卡|本书语感规范卡|防漂移红线)'
)

# Degeneration & leakage guards (Fusion H)
_ZERO_WIDTH_RE = re.compile(r'[\u200b\u200c\u200d\ufeff\u2060]')
_MARKDOWN_BOLD_RE = re.compile(r'\*\*[^*\n]{1,60}\*\*')
_CENSORED_PINYIN_RE = re.compile(
    r'(?:身ti|杀si|尸ti|自sha|鲜xue|警cha|暴li|强jian|毒pin|枪zhi|胸bu|下ti|死wang|血xing)',
    re.IGNORECASE,
)
_AUTHOR_META_HEADER_RE = re.compile(
    r'(?:脑子寄存处|作者有话说|求五星好评|求推荐票|求月票|本书又名|架空历史请勿考据|新书启航求支持|每日稳定更新)'
)
_TIER1_ENGINEERING_LEAK_RE = re.compile(
    r'(?:爽点密度|情绪曲线|黄金三章|钩子回收|人设弧光|起承转合模板|剧情节拍卡|章纲目标|场景卡编号|系统提示词)'
)
_TIER2_ENGINEERING_LEAK_RE = re.compile(
    r'(?:主角光环|工具人配角|降智反派|剧情杀|打卡水字数|按大纲推进|推动主线进度)'
)
_SYSTEM_PANEL_RE = re.compile(r'【[^】\n]{1,200}】')

# High-confidence Chinese AI-cliche & translationese phrases
_AI_CLICHE_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ('cliche_chill_spine', '翻译腔套句「寒意顺着脊背」', re.compile(r'一股(?:冰冷的)?寒意(?:瞬间)?顺着脊背')),
    ('cliche_smirk', 'AI 高频套动作「嘴角勾起一抹冷笑/弧度」', re.compile(r'嘴角(?:微微)?勾起一抹(?:冷笑|嘲讽|诡异的弧度|玩味的笑)')),
    ('cliche_pupil', 'AI 高频套反应「瞳孔骤然一缩/猛地一缩」', re.compile(r'瞳孔(?:骤然|猛地|瞬间)?一缩')),
    ('cliche_air_freeze', 'AI 高频空洞氛围「空气瞬间/仿佛凝固」', re.compile(r'空气(?:瞬间|仿佛|陡然)(?:彻底)?凝固')),
    ('cliche_storm_heart', 'AI 抽象情绪标签「内心掀起惊涛骇浪」', re.compile(r'(?:内心|心中)(?:瞬间)?掀起了?惊涛骇浪')),
    ('cliche_destiny_gear', 'AI 开篇套话「命运的齿轮开始转动」', re.compile(r'命运的齿轮(?:悄然)?开始转动')),
    ('cliche_did_not_think', '剧透指路句「当时并没有多想/殊不知」', re.compile(r'(?:他|她)当时并没有多想|殊不知这将成为')),
    ('cliche_thunder_struck', 'AI 抽象情绪标签「如遭雷击/难以言喻的」', re.compile(r'瞬间如遭雷击|难以言喻的(?:恐惧|愤怒|悲痛|震撼)')),
    ('cliche_emit_sneer', '译制腔「发出一声冷笑/轻笑」', re.compile(r'发出一声(?:冷笑|嗤笑|叹息)')),
    ('cliche_unconscious', '高频虚副词「不由自主地/情不自禁地」', re.compile(r'(?:不由自主|情不自禁)地')),
)

# 150k-chapter empirically calibrated AI rhetoric & micro-action patterns (Fusion I)
_NOT_IS_RE = re.compile(
    r'(?:不是[^，。！？\n]{1,18}[，,]?而是|与其说是[^，。！？\n]{1,16}[，,]?不如说是|更像是[^，。！？\n]{1,16}[，,]?而不是)'
)
_VOICE_CONTRAST_RE = re.compile(r'(?:声音不大|语气平淡|话音很轻|语调不高|嗓音低沉)[，,]?却')
_NEGATION_PARADE_RE = re.compile(
    r'(?:没有[^，。！？\n]{1,12}[，,]没有[^，。！？\n]{1,12}[，,]也没有|不[^，。！？\n]{1,8}[，,]不[^，。！？\n]{1,8}[，,]也不)'
)
_TRAILER_ENDING_RE = re.compile(
    r'(?:这场(?:较量|风波|棋局|游戏|风暴)[，,]?才刚刚开始|'
    r'真正的好戏[，,]?还在后头|'
    r'属于(?:他|她|他们)的时代[，,]?(?:正式|才刚刚)拉开帷幕|'
    r'(?:他|她)不知道的是[，,]?更大的(?:风暴|危机|麻烦)|'
    r'一切[，,]?都将在(?:明天|今夜|接下来)揭晓)'
)
_SLOW_MICRO_TIC_RE = re.compile(
    r'(?:指腹(?:轻轻|慢慢|缓缓)?摩挲|慢慢拢住|手往袖里缩|'
    r'视线落(?:在|向)[^。！？\n]{1,12}停了?半秒|'
    r'指尖(?:在|轻敲|轻点)[^。！？\n]{1,10}(?:停了?一下|顿了?顿)|'
    r'唇角微不可察地|喉结上下滚动)'
)
_NEGATION_PAIR_RE = re.compile(r'没[^，。！？\n]{1,12}[，,]也没[^，。！？\n]{1,12}')
_DRAMATIC_CLICHE_WORD_RE = re.compile(r'(?:死寂|轰然|骤然|猛地|瞬间)')
_IDLE_PROP_RE = re.compile(r'(?:磨砂|骨瓷|紫檀|冷白光|空调外机|百叶窗|霓虹倒影|咖啡拉花)')
_CAMERA_ACTION_VERB_RE = re.compile(
    r'(?:拿起|放下|转身|抬头|低头|收回|坐下|起身|望向|点点头|摇摇头)'
)

# Empirical prose-balance markers (calibrated on 151k real human web-novel chapters)
_BODY_ACTION_SENT_RE = re.compile(
    r'(?:指尖|指腹|手指|掌心|手背|袖口|眉梢|眉心|眉头|眼神|视线|目光|嘴角|唇角|喉结|下颌|呼吸|胸口|肩膀|指节)'
)
_CAUSAL_THOUGHT_SENT_RE = re.compile(
    r'(?:因为|所以|省得|免得|索性|偏偏|反正|好在|幸好|亏得|心想|暗想|盘算|掂量|估摸|料到|明白|知道|想来|怕是|保不齐|左右|与其|宁可)'
)
_COLLOQUIAL_CONNECTIVE_RE = re.compile(
    r'(?:因为|所以|省得|免得|索性|偏偏|反正|好在|幸好|倒是|倒也|干脆|罢了|横竖|左右|本就|原是|却说|偏生|不料|谁知|却是|不过|只是|毕竟|显然|居然|竟然|旋即|于是|可如今|哪知|哪曾想|难怪|多半|想必|其实|终究|总归|只得|只怕)'
)
_CLASSICAL_FLOW_CONNECTIVE_RE = re.compile(
    r'(?:便|随即|当下|此时|只见|哪料|原来|正要|刚要|连忙|急忙|顿时|不由|顺势|却也|哪肯|岂料|只顾|方才|这才|一面|一边)'
)
_CLASSICAL_OR_LAYERED_REGISTERS = frozenset({'semi_classical', 'atmospheric_poetic', 'hard_documentary'})
_CLASSICAL_OR_LAYERED_VOICES = frozenset({
    'VOICE_CLASSICAL_EDGE', 'VOICE_STRATEGIC_GROUP', 'VOICE_EPIC_ATMOSPHERE', 'VOICE_HARD_REALISM',
})

# Knob-triggered extra checks
_MODERN_SLANG_RE = re.compile(
    r'(?:yyds|绝绝子|破防了|芭比Q|显眼包|社死|内卷|摆烂|PUA|CPU|DNA动了|emo了|纯爱战神|泰裤辣|尊嘟假嘟)',
    re.IGNORECASE,
)
# Stage-A deterministic quality & platform guards
_ANACHRONISM_GENRES = frozenset({
    'GENRE_XUANHUAN', 'GENRE_XIANXIA', 'GENRE_WUXIA', 'GENRE_LISHI', 'GENRE_QIHUAN',
})
_MODERN_EXEMPT_GENRES = frozenset({
    'GENRE_DUSHI', 'GENRE_KEHUAN', 'GENRE_WEILAI', 'GENRE_DIANJING', 'GENRE_YOUXI', 'GENRE_ZHUTIAN',
})
_ANACHRONISM_SLANG_RE = re.compile(
    r'(?:零帧启动|零帧|液压|血条|拉满|开挂|(?<![A-Za-z])(?:NPC|buff|debuff|BOSS)(?![A-Za-z]))',
    re.IGNORECASE,
)
_PLATFORM_GORE_RE = re.compile(
    r'(?:排泄物|大小便失禁|下身失禁|裤裆湿透|尿湿裤裆|捣烂眼球|眼球爆碎|脑浆四溅|碎尸万段|啃食内脏|解剖级|爆出脑浆)'
)
_REALM_TOKEN_RE = re.compile(r'([\u4e00-\u9fff]{2}境)(?!界)')
_STRAY_XIANXIA_TIER_RE = re.compile(
    r'((?:炼气|练气|筑基|金丹|元婴|化神|合体|渡劫)(?:初期|中期|后期|巅峰|圆满|[一二三四五六七八九十]+层|境)?)'
)
_NON_REALM_JING_WORDS = frozenset({
    '绝境', '死境', '险境', '困境', '秘境', '梦境', '意境', '心境', '处境', '环境',
    '边境', '国境', '境内', '境外', '北境', '南境', '东境', '西境', '关境', '塞境',
    '州境', '郡境', '县境', '府境', '省境', '城境', '镇境', '乡境', '山境', '海境',
    '幻境', '佳境', '胜境', '仙境', '圣境', '化境', '极境', '老境', '晚境', '家境', '尘境',
    '逆境', '顺境', '人境', '凡境', '奇境', '窘境', '止境', '无境', '实境', '旧境',
    '新境', '此境', '同境', '高境', '低境', '本境', '外境', '内境', '异境', '灵境',
    '古境', '荒境', '暗境', '幽境', '冥境', '凶境', '生境', '魔境', '鬼境', '佛境',
    '道境', '战境', '画境', '诗境', '禅境', '物境', '情境', '语境', '全境', '越境',
    '出境', '入境', '过境', '临境', '离境', '分境', '破境', '跌境', '卡境', '跨境',
    '俗境', '世境', '虚境', '危境', '苦境', '安境', '恶境', '惨境', '净境', '清境', '妙境', '至境',
    '一境', '二境', '三境', '四境', '五境', '六境', '七境', '八境', '九境', '十境',
    '前境', '后境', '上境', '下境', '中境', '初境', '末境', '大境', '小境', '重境',
})
_EXCLUSIVE_PHYSICAL_TRAITS = ('独眼', '独臂', '断臂', '盲眼', '瞎眼', '哑巴')
DEFAULT_STRICT_MAX_CHAPTER_WORDS = 3800
_PREACHING_RE = re.compile(
    r'(?:其实人生就是这样|他终于明白了一个道理|这或许就是生活的真相|世事无常，人生亦然|命运总是喜欢开玩笑)'
)
_OVER_EXPLANATION_RE = re.compile(
    r'(?:因为|所以|怪不得|原来如此|这分明是|也就是说|说白了|换句话说|正因如此|由此可见|省得|免得|难怪|想必是|之所以|要知道|须知|所谓|只因|其实这是因为)'
)
_TRANSIT_FILLER_RE = re.compile(
    r'(?:转身走出|沿着[^，。！？\n]{1,10}(?:走|行)|顺着[^，。！？\n]{1,10}(?:路|坡|阶|巷)|迈步走向|一步步走|一路走到|走回[^，。！？\n]{1,8}|缓步走出|穿过走廊|走下(?:台阶|石阶|高台)|推门走出|往回走)'
)
_NON_PLOT_ACTION_RE = re.compile(
    r'(?:抖了抖[^，。！？\n]{0,6}袖|甩着[^，。！？\n]{0,6}袖|拂案|扬了扬下巴|下巴抬得|抬起[^，。！？\n]{0,4}眼皮|'
    r'缩回脖子|眼珠[^，。！？\n]{0,8}滚了|喉结(?:一滚|重重一滚|上下滚动)|指节捏得|点点头|摇摇头|'
    r'直起身|居高临下盯|皱了皱眉|叹了口气|深吸一口气|搓了搓手|叩在[^，。！？\n]{0,6}边|抽动两下|晃了晃)'
)
_INTENSIFIER_STACK_RE = re.compile(
    r'(?:狠狠|硬生生|生生|猛地|骤然|轰然|死死|彻底|狂躁|恶毒|凶狠|狰狞|刺骨|滔天|森然|'
    r'撕心裂肺|气急败坏|恼羞成怒|猪肝色|筛糠般|冰冷[^，。！？\n]{0,3}弧度|千万根[^，。！？\n]{0,3}钢针)'
)
_LONG_DIALOGUE_LEAD_RE = re.compile(r'(?:^|\n)[^“”「」\n]{32,}[：:][“「]')
_DIALOGUE_EXPR_TAG_RE = re.compile(
    r'(?:语气(?:平缓|温和|放软|低沉|冷冷|急促|冰冷|淡淡|柔和|僵硬|发虚)|'
    r'脸上的?笑意(?:收住|一僵|敛去|淡了)|脸色(?:一沉|沉下来|一变|骤变|发白|发青)|'
    r'声音(?:压得很低|压低|低下去|拔高|发紧|发颤)|又?发了狠|嘴还硬|喘着粗气|像长辈劝人|带着笑意|皮笑肉不笑)[^。！？\n]{0,18}[：:][“「]'
)
_IMPLICIT_NARRATOR_EXPLAIN_RE = re.compile(
    r'(?:(?:搁在|换在)平时|(?:搁在|换在)平日|平日走到|平日里?只够|残本(?:只够|所载)|'
    r'原够他(?:在[^，。！？\n]{1,10})?换|原是留着[^，。！？\n]{1,10}|原就差一线|'
    r'只够(?:抵去|补半日|补足)|换了地方[，,]?[^，。！？\n]{1,8}也得|'
    r'(?:一落到|若径直归到)[^，。！？\n]{1,8}名下[，,]?[^，。！？\n]{0,8}便要|'
    r'(?:要赶到|从这里上去)[^，。！？\n]{0,8}[，,]?得先|'
    r'恰与[^，。！？\n]{1,10}(?:那一笔|旧线|图上)相合|'
    r'(?:认得[^，。！？\n]{1,8}[，,]?)?看不清上头的小字|还没用脚验过)'
)
_PRE_EXPLAIN_FLASHBACK_RE = re.compile(
    r'(?:(?:突然|忽然|猛然)想起|早?留了个心眼|我知道他在怕什么|为了他搭上|不值当[；;，,]|'
    r'同住[^，。！？\n]{1,6}[多三五]年|前[两三几]个?月[^。！？\n]{0,16}(?:扣|骂|打|欺)|'
    r'[两三五]年前[^。！？\n]{0,16}(?:断腿|踹|求|被|欺|骂))'
)
_ADDRESSED_ORDER_RE = re.compile(
    r'(?:(?:转头|回头|侧头|抬眼)?(?:对|向|朝|冲|看着|看向|吩咐|交代)(?:站在[^，。！？\n]{1,6}的)?([\u4e00-\u9fff]{2,3}?)(?:说|道|下令|嘱咐|交代|喝问|喝道)?)[：:][“「][^”」]{4,}[”」]'
)
_SCENE_BREAK_LINE_RE = re.compile(r'^(?:…{2,}|\.{3,}|-{3,}|\*{3,}|—{2,})$')
_PROCESS_INSPECTION_RE = re.compile(
    r'(?:提笔蘸墨|蘸墨|凑到[^，。！？\n]{0,6}灯[^，。！？\n]{0,4}照|拿[^，。！？\n]{0,8}布擦|'
    r'擦[^，。！？\n]{0,4}(?:绞轴|铁轴)|闻了闻|凑近闻|铜秤盘|轻磕了一下|沙沙声|翻来覆去(?:查看|摸)|仔细检查了一遍)'
)
_PROTAG_PASSIVE_Q_RE = re.compile(
    r'(?:[“「][^”」\n]{2,26}[？?][”」]\s*(?:我|[\u4e00-\u9fff]{2,3})问|(?:我|[\u4e00-\u9fff]{2,3})问[：:][“「][^”」\n]{2,26}[？?][”」])'
)
_NARRATOR_COMMENTARY_RE = re.compile(
    r'(?:这辈子[^。！？\n]{1,10}(?:也就到头了|算完了|休想翻身)|'
    r'(?:干系|牵扯)这么大|'
    r'明天(?:谁进来|他进来)看见都会起疑|'
    r'(?:只配|只会)招来灭顶之灾|'
    r'修为已(?:稳破|突破)[^。！？\n]{1,28}怀里揣着|'
    r'至于[^。！？\n]{1,28}(?:自己会头疼|自己头疼去吧|留给他去头疼)|'
    r'(?:若是|要是)[^。！？\n]{4,24}(?:都会起疑|未必肯放活口|绝不会放过))'
)
_CHAPTER_TAIL_RECAP_RE = re.compile(
    r'(?:修为已(?:稳破|突破)|怀里揣着[^。！？\n]{2,30}(?:至于|只待)|至于[^。！？\n]{1,28}(?:自己会头疼|留给[^。！？\n]{1,6}头疼))'
)
_SUMMARY_ACTION_COMP_RE = re.compile(
    r'(?:探头确认|迈步走出|反手将[^，。！？\n]{1,6}虚掩|喘匀两口气|停了一息|迅速摸遍|第一时间收回)'
)
_MICRO_BODY_CAMERA_RE = re.compile(
    r'(?:右手|左手|左掌|右掌|掌心|指腹|指尖|手指|五指|鞋尖|脚跟|袖中|袖口|袖底|襟前|衣襟|目光|抬眼)'
)
_EVASIVE_OUTCOME_RE = re.compile(
    r'(?:手指在[^，。！？\n]{1,6}划了一下[^。！？\n]{0,10}(?:再没动静|不动了|没了动静)|仍抢在[^，。！？\n]{1,10}(?:之前|前))'
)
_TONE_SMILE_TELEMETRY_RE = re.compile(
    r'(?:(?:语声|语气|嗓音|话音)(?:却|倒|依旧|仍旧)?(?:沉稳|温和|平缓|缓和|轻快|冷峻|克制)了几分|'
    r'语气(?:克制却|依旧温雅|平缓却|温雅却|干脆|平和|平淡|冷淡|从容)|'
    r'语声(?:清亮从容|清亮|温和|沉稳|平缓)|声音清亮|'
    r'(?:面上|脸上)(?:仍|依旧|依然)?(?:维持|保持)(?:着)?(?:从容|温和|淡淡)?(?:浅笑|微笑|笑意)|'
    r'神色(?:清冷|平和|淡漠|从容|温和|凝重|微沉|冷峻|阴沉|既羡慕|平静)|'
    r'满脸(?:向往|震惊|嫉妒|得意|轻蔑|欣喜|崇拜)|脸色(?:铁青|微变|难看|松缓了几分)|'
    r'笑吟吟|笑眯眯|温声笑道|温和一笑|淡然一笑|笑容不减半分|'
    r'嘴角(?:极轻地|微微|淡淡)?(?:扬起|勾起|扬了)一(?:丝|抹|分)(?:兴味|笑意|弧度|嘲讽|冷笑)|'
    r'眼(?:底|中)(?:掠过|闪过|带起)一(?:分|丝|抹)(?:真切)?(?:欣赏|赞许|寒意|冷意|讥讽|玩味)|'
    r'礼数周全[，,]不卑不亢)'
)
_NARRATOR_MOTIVE_RESUME_RE = re.compile(
    r'(?:(?:她|他)是[^，。！？\n]{2,14}(?:嫡女|世子|长老|掌门|宗师|高手|管事)[，,]自幼|'
    r'(?:她|他|这位)一向只认[^，。！？\n]{2,18}|压根懒得理会|'
    r'(?:她|他)懂[^，。！？\n]{2,14}[，,]一眼便看出|'
    r'偏偏眼前这个[^，。！？\n]{2,16}[，,]既能[^。！？\n]{4,32}还能|'
    r'那是[^，。！？\n]{2,16}(?:挤破头|梦寐以求|求之不得)[^。！？\n]{0,24}(?:单是|光是)|'
    r'已经把[^，。！？\n]{2,12}最挂心的软肋露出来了|说明[^，。！？\n]{1,10}根本没|'
    r'(?:心里|心中)暗暗记下(?:这个名字|此人|这笔账)|'
    r'(?:原打算|原本打算|早打算)(?:塞给|用来|趁机|借机)|'
    r'早料到这位[^，。！？\n]{1,10}(?:见识非凡|来者不善|心怀鬼胎|不会善罢甘休)|'
    r'绝非寻常[^，。！？\n]{1,10}能轻易|'
    r'心里有数[，,][^。！？\n]{2,18}(?:别想|不敢|不会))'
)
_POLITE_FORMULA_CLICHE_RE = re.compile(
    r'(?:冒昧问一句|冒昧打听一句|既如此|我倒有个不情之请|'
    r'至于怎么[^。！？\n]{1,12}(?:自己拿主意|你自己定)|全凭[^，。！？\n]{1,6}自己拿主意|'
    r'省得(?:白白糟蹋|你在[^，。]{1,8}面前|耽误))'
)
_PUPPET_AND_EXIT_CLICHE_RE = re.compile(
    r'(?:指尖(?:轻轻)?一顿|霍然起身|袖袍一拂|手猛地一僵|嘴唇动了动|停了半拍|'
    r'目送[^。！？\n]{2,14}(?:背影|剑影|远去)|'
    r'转身(?:也)?往[^，。！？\n]{2,12}走去|往[^，。！？\n]{2,10}方向去了|转身大步走向)'
)
_PAST_TENSE_RETRO_RE = re.compile(
    r'(?:(?:半月前|数日前|前些日子|几天前|前两周)(?:他|她)在[^，。！？\n]{2,18}(?:劈过|拆过|试过|见过|听过|练过)[^，。！？\n]{0,18}[，,][^。！？\n]{0,16}(?:发现|得知|明白|总结))'
)
_MUNDANE_CHORE_SKIP_PROCESS_RE = re.compile(
    r'(?:(?:扫完地|擦了擦桌子|叠好被子|烧水洗漱|洗漱完毕|收拾完屋子|整理完床铺|吃完早饭后|吃过午饭后)|'
    r'(?:盘腿修炼了一夜|打坐了一夜|修炼了一会儿)[，,][^。！？\n]{0,12}(?:感觉修为精进|修为又涨了|实力大增|顺理成章突破)|'
    r'暗暗发誓[^。！？\n]{2,18}(?:出人头地|变强|甩在身后|踩在脚下))'
)
_MICRO_TIMER_RE = re.compile(r'(?:[二三四五六七八九]十息|[一二三四五六七八九]十余息)')
_SCENE_SENSORY_ANCHOR_RE = re.compile(
    r'(?:日光|阳光|斜阳|夕阳|余晖|暮色|晨光|天光|灯火|火光|烛火|月光|星光|雪光|霞光|灯光|灯管|光晕|微光|蓝光|红光|白光|暖灯|路灯|台灯|霓虹|车灯|大灯|荧光|阴影|幽暗|昏黄|惨白|暗红|幽蓝|昏暗|漆黑|灯影|'
    r'暮雾|山雾|晨雾|薄雾|冷雾|浓雾|雾气|白雾|夜雾|雨雾|细雨|暴雨|雨水|雨滴|积水|山风|晚风|冷风|寒风|夜风|海风|风声|潮气|寒意|湿冷|闷热|冰凉|阴冷|湿滑|潮冷|燥热|冷气|暖气|水汽|'
    r'药香|苦腥|霉味|烟气|铁锈|机油|血腥|腥味|焦味|烟味|酒气|香水|茶香|饭香|泥土|消毒水|汽油|油烟|花香|檀香|墨香|尘土|灰尘|咖啡|'
    r'水声|滴水|钟声|虫鸣|鸟鸣|脚步声|回音|回响|鸣笛|轰鸣|滋滋|沙沙|嗒嗒|嘀嗒|咔哒|刺耳|嘶鸣|雨声|鼓声|琴声|笑声|喧闹|嘈杂|寂静|死寂|车轮|引擎|警报|广播|电流|'
    r'石壁|山崖|药畦|青石|木阶|石阶|瓦檐|回廊|远山|山道|广场|石台|站台|铁轨|走廊|楼梯|车厢|窗外|窗台|玻璃|巷口|街灯|街道|病房|大厅|办公室|会议室|实验室|舱室|甲板|城墙|城门|宫殿|庭院|院落|长廊|茶楼|客栈|酒馆|集市|渡口|码头|田埂|屋檐|铁门|木门)'
)
_IDIOM_STACK_RE = re.compile(r'(?<![\u4e00-\u9fff])(?:[\u4e00-\u9fff]{4}[、，,]){3,}[\u4e00-\u9fff]{4}(?![\u4e00-\u9fff])')
_TELEGRAPH_CHOP_RE = re.compile(r'(?:^|\n)(?:[^。！？\n]{1,6}[。！？]){4,}')

# Common 2-4 CJK words that should never be treated as leaked secret terms or typo candidates
_COMMON_STOPWORDS = frozenset({
    '自己', '这里', '那里', '什么', '没有', '不是', '知道', '时候', '现在', '已经', '可以', '不能',
    '一个', '这个', '那个', '他们', '她们', '我们', '你们', '如此', '虽然', '但是', '因为', '所以',
    '主角', '反派', '配角', '人物', '世界', '地点', '组织', '物品', '身份', '秘密', '事实', '计划',
    '规则', '境界', '力量', '时间', '空间', '任务', '目标', '冲突', '线索', '伏笔', '承诺', '正常',
    '存活', '死亡', '受伤', '失踪', '安全', '危险', '未知', '公开', '隐藏', '真实', '虚假', '表面',
})

_SENTENCE_SPLIT_RE = re.compile(r'[。！？!?…\n]+')
_DIALOGUE_QUOTE_RE = re.compile(r'“[^”\n]{1,400}”|「[^」\n]{1,400}」|"[^"\n]{1,400}"')
_CJK_TOKEN_RE = re.compile(r'[\u4e00-\u9fff]{2,6}')

_FOUR_CHANNEL_FIX_HINT = (
    '拉回角色视角内部，用直接动作后果、带脾气的锋利对白与简短直觉推进事件，'
    '切勿堆砌无用解释词（因为/所以/省得/免得）或无后果的慢速摆拍微动作。'
)


def _strip_quotes_keep_len(text: str) -> str:
    """Mask quoted dialogue and `【…】` panels with equal-length spaces for narration-only scans."""
    out = _DIALOGUE_QUOTE_RE.sub(lambda m: ' ' * len(m.group(0)), text)
    out = _SYSTEM_PANEL_RE.sub(lambda m: ' ' * len(m.group(0)), out)
    return out


def _mask_style_whitelist(text: str, whitelist: list[str] | tuple[str, ...] | None) -> str:
    """Mask book-local whitelisted literals with equal-length neutral chars so offsets remain exact."""
    if not text or not whitelist:
        return text
    out = text
    for lit in sorted({str(w) for w in whitelist if isinstance(w, str) and w.strip()}, key=len, reverse=True):
        if lit in out:
            out = out.replace(lit, '〇' * len(lit))
    return out


def _char_bigrams(text: str) -> set[str]:
    clean = re.sub(r'[\s\u3000，。！？、；：“”「」『』（）()—….,!?;:\-]', '', text)
    if len(clean) < 2:
        return set()
    return {clean[i:i + 2] for i in range(len(clean) - 1)}


def compute_prose_stats(text: str) -> dict[str, Any]:
    """Compute zero-token objective statistical prose fingerprint + empirical prose_balance."""
    raw = (text or '').strip()
    if not raw:
        return {
            'chars': 0,
            'cjk_words': 0,
            'paragraphs': 0,
            'avg_paragraph_chars': 0.0,
            'max_paragraph_chars': 0,
            'sentences': 0,
            'avg_sentence_len': 0.0,
            'short_sentence_ratio': 0.0,
            'dialogue_ratio': 0.0,
            'cliche_hits': 0,
            'cliche_density_per_1k': 0.0,
            'body_action_sentence_ratio': 0.0,
            'causal_thought_sentence_ratio': 0.0,
            'colloquial_connective_per_1k': 0.0,
            'narration_sentence_median': 0.0,
        }
    paragraphs = [p.strip() for p in re.split(r'\n+', raw) if p.strip()]
    para_lens = [len(p) for p in paragraphs]
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(raw) if len(s.strip()) >= 2]
    sent_lens = [len(s) for s in sentences]
    short_sents = sum(1 for n in sent_lens if n <= 12)
    dialogue_chars = sum(len(m.group(0)) for m in _DIALOGUE_QUOTE_RE.finditer(raw))
    cjk_words = count_words(raw)
    cliche_hits = sum(len(pat.findall(raw)) for _, _, pat in _AI_CLICHE_PATTERNS)
    total_chars = len(raw)

    # Narration-only empirical prose balance metrics
    narration_only = _strip_quotes_keep_len(raw)
    narration_chars = len(re.sub(r'\s+', '', narration_only))
    narration_sents = [
        cleaned
        for part in re.split(r'[。！？!?\n]+', narration_only)
        if len(cleaned := re.sub(r'\s+', '', part)) >= 4
    ]
    if narration_sents:
        body_sents = sum(1 for s in narration_sents if _BODY_ACTION_SENT_RE.search(s))
        causal_sents = sum(1 for s in narration_sents if _CAUSAL_THOUGHT_SENT_RE.search(s))
        body_ratio = round(body_sents / len(narration_sents), 3)
        causal_ratio = round(causal_sents / len(narration_sents), 3)
        narr_median = round(float(median(len(s) for s in narration_sents)), 1)
    else:
        body_ratio, causal_ratio, narr_median = 0.0, 0.0, 0.0
    connective_hits = len(_COLLOQUIAL_CONNECTIVE_RE.findall(narration_only))
    denom_chars = narration_chars if narration_chars >= 200 else max(1, total_chars)
    connective_per_1k = round(connective_hits * 1000.0 / max(1, denom_chars), 2)

    return {
        'chars': total_chars,
        'cjk_words': cjk_words,
        'paragraphs': len(paragraphs),
        'avg_paragraph_chars': round(sum(para_lens) / max(1, len(para_lens)), 1),
        'max_paragraph_chars': max(para_lens, default=0),
        'sentences': len(sentences),
        'avg_sentence_len': round(sum(sent_lens) / max(1, len(sent_lens)), 1),
        'short_sentence_ratio': round(short_sents / max(1, len(sent_lens)), 3),
        'dialogue_ratio': round(min(1.0, dialogue_chars / max(1, total_chars)), 3),
        'cliche_hits': cliche_hits,
        'cliche_density_per_1k': round(cliche_hits * 1000.0 / max(1, total_chars), 2),
        'body_action_sentence_ratio': body_ratio,
        'causal_thought_sentence_ratio': causal_ratio,
        'colloquial_connective_per_1k': connective_per_1k,
        'narration_sentence_median': narr_median,
    }


def _issue(
    code: str,
    category: str,
    severity: str,
    message: str,
    *,
    quote: str = '',
    fix_hint: str = '',
    overridable: bool = False,
    location: str = '',
    tier: str | None = None,
) -> dict[str, Any]:
    if tier is None:
        if severity == 'hard':
            tier = 'review_required' if overridable else 'blocking'
        elif severity == 'review_required':
            tier = 'review_required'
        else:
            tier = 'advisory'
    return {
        'code': code,
        'category': category,
        'severity': severity,
        'tier': tier,
        'message': message,
        'quote': quote[:160],
        'fix_hint': fix_hint,
        'overridable': overridable,
        'location': location,
    }


def _snippet(text: str, start: int, end: int, pad: int = 22) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return text[lo:hi].replace('\n', ' ').strip()


def _paragraph_index_at(text: str, pos: int) -> str:
    prefix = text[:max(0, pos)]
    if not prefix.strip():
        return '第1段'
    lines = prefix.split('\n')
    non_empty_before = sum(1 for ln in lines[:-1] if ln.strip())
    return f'第{non_empty_before + 1}段'


def _extract_cjk_terms(val: Any) -> set[str]:
    terms: set[str] = set()
    if isinstance(val, str):
        s = val.strip()
        if 2 <= len(s) <= 8 and re.fullmatch(r'[\u4e00-\u9fff]{2,8}', s):
            if s not in _COMMON_STOPWORDS:
                terms.add(s)
    elif isinstance(val, dict):
        for k in ('identity', 'name', 'title', 'alias', 'secret_name', 'true_identity'):
            if k in val:
                terms.update(_extract_cjk_terms(val[k]))
    elif isinstance(val, list):
        for item in val[:10]:
            terms.update(_extract_cjk_terms(item))
    return terms


def _derive_pov_secret_terms(
    store: Store,
    *,
    scene_id: str,
    branch: str,
    revision: int | None,
    story_order: int | None,
    disclosure: tuple[int, int, int] | None,
) -> tuple[str, set[str], set[str], dict[str, Any] | None]:
    """Derive secret terms unknown to current POV, approved entity names, and scene card body."""
    if not store.managed_story():
        return '', set(), set(), None
    try:
        head = StateHead(branch, revision) if revision is not None else current_head(store, branch)
        snapshot = revision_state(store, head)
        scene = store.get('scene', scene_id)
        scene_meta = json.loads(scene.card_json).get('story') or {}
        scene_ref = scene_meta.get('scene_ref')
        if not isinstance(scene_ref, dict):
            return '', set(), set(), None
        scene_card = read_card(store, CardRef(str(scene_ref['card_id']), int(scene_ref['version'])))
        scene_card_body = scene_card.get('body') if isinstance(scene_card.get('body'), dict) else None
        pov = str((scene_card_body or {}).get('pov') or '').strip()
        if not pov or pov in ('AUTHOR', 'WORLD', 'READER'):
            return '', set(), set(), scene_card_body
        s_order = story_order if isinstance(story_order, int) else int(scene_meta.get('story_order') or 0)
        ch = store.get('chapter', scene.chapter_id)
        disc = disclosure if disclosure is not None else (ch.index, scene.index, 0)
        pov_view = state_at(store, head.branch_id, head.revision, s_order, pov, disc,
                            before_scene=scene_id, snapshot=snapshot)
        author_view = state_at(store, head.branch_id, head.revision, s_order, 'AUTHOR', disc,
                               before_scene=scene_id, snapshot=snapshot)
    except Exception:
        return '', set(), set(), None

    visible_card_ids = {c['card_id'] for c in pov_view.settings}
    visible_terms: set[str] = set()
    canonical_names: set[str] = set()
    for card in pov_view.settings:
        body = card.get('body') or {}
        for key in ('name', 'title'):
            nm = str(body.get(key) or '').strip()
            if 2 <= len(nm) <= 6 and re.fullmatch(r'[\u4e00-\u9fff]{2,6}', nm):
                visible_terms.add(nm)
                if card.get('kind') in ('character', 'world'):
                    canonical_names.add(nm)
        for alias in (body.get('aliases') or ()):
            if isinstance(alias, str) and 2 <= len(alias.strip()) <= 6:
                visible_terms.add(alias.strip())
                canonical_names.add(alias.strip())
    for fact in pov_view.facts:
        visible_terms.update(_extract_cjk_terms(fact.value))

    secret_terms: set[str] = set()
    # Collect any explicitly authorized secondary POV character IDs (ONLY allowed under non-first-person POV!)
    authorized_pov_ids: set[str] = {pov}
    if isinstance(scene_card_body, dict) and str(scene_card_body.get('narrative_person') or '').strip().lower() != 'first':
        for beat in (scene_card_body.get('secondary_pov_beats') or ()):
            if isinstance(beat, dict):
                spov = str(beat.get('pov') or beat.get('pov_id') or '').strip()
                if spov:
                    authorized_pov_ids.add(spov)
            elif isinstance(beat, str) and beat.strip():
                authorized_pov_ids.add(beat.strip())
        for sc_row in (scene_card_body.get('chapter_script') or ()):
            if isinstance(sc_row, dict) and str(sc_row.get('scene_pov_mode') or '').strip().lower() == 'secondary_pov_cut':
                spov = str(sc_row.get('scene_pov') or '').strip()
                if spov:
                    authorized_pov_ids.add(spov)
    for ref in snapshot.get('settings', ()):
        cid = ref['card_id']
        try:
            card_obj = read_card(store, CardRef(cid, ref['version']))
        except Exception:
            continue
        body = card_obj.get('body') or {}
        card_name = str(body.get('name') or '').strip()
        is_authorized_pov = (cid in authorized_pov_ids) or bool(card_name and card_name in authorized_pov_ids)
        if cid in visible_card_ids:
            # Even on public non-POV character cards, explicit secret-identity fields remain hidden from POV.
            if card_obj.get('kind') == 'character' and not is_authorized_pov:
                casting = body.get('casting') if isinstance(body.get('casting'), dict) else {}
                for sk in ('secret_identity', 'hidden_identity', 'true_identity'):
                    secret_terms.update(_extract_cjk_terms(body.get(sk)))
                    secret_terms.update(_extract_cjk_terms(casting.get(sk)))
            continue
        if card_obj.get('kind') == 'character' and not is_authorized_pov:
            secret_terms.update(_extract_cjk_terms(body.get('name')))
            secret_terms.update(_extract_cjk_terms(body.get('aliases')))
            casting = body.get('casting') if isinstance(body.get('casting'), dict) else {}
            secret_terms.update(_extract_cjk_terms(casting.get('secret_identity')))
            for sk in ('secret_identity', 'hidden_identity', 'true_identity'):
                secret_terms.update(_extract_cjk_terms(body.get(sk)))
    pov_fact_sigs = {(f.entity_id, f.predicate, json.dumps(f.value, ensure_ascii=False, sort_keys=True))
                     for f in pov_view.facts}
    for fact in author_view.facts:
        if fact.holder not in ('WORLD', 'AUTHOR'):
            continue
        sig = (fact.entity_id, fact.predicate, json.dumps(fact.value, ensure_ascii=False, sort_keys=True))
        if sig in pov_fact_sigs:
            continue
        if fact.predicate.startswith(IDENTITY_STATUS_PREFIX) or 'secret' in fact.predicate.lower() or '隐藏' in fact.predicate:
            secret_terms.update(_extract_cjk_terms(fact.value))

    secret_terms -= visible_terms
    secret_terms -= _COMMON_STOPWORDS
    return pov, secret_terms, canonical_names, scene_card_body


def _find_near_miss_typos(text: str, canonical_names: set[str]) -> list[tuple[str, str, int]]:
    """Detect 1-char near-miss spelling drifts for 2-3 char Chinese character names."""
    if not canonical_names or not text:
        return []
    target_names = [n for n in sorted(canonical_names) if 2 <= len(n) <= 3]
    if not target_names:
        return []
    hits: list[tuple[str, str, int]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for name in target_names:
        if len(name) == 2:
            surname = name[0]
            pat = re.compile(rf'(?<![\u4e00-\u9fff]){re.escape(surname)}([\u4e00-\u9fff])(?=(?:道|说|问|笑|冷|看|望|皱|点|摇|站|走|转|伸|握|叹|沉))')
            for m in pat.finditer(text):
                cand = surname + m.group(1)
                if cand == name or cand in canonical_names or cand in _COMMON_STOPWORDS:
                    continue
                if (name, cand) not in seen_pairs:
                    seen_pairs.add((name, cand))
                    hits.append((name, cand, m.start()))
        elif len(name) == 3:
            prefix = name[:2]
            pat = re.compile(rf'{re.escape(prefix)}([\u4e00-\u9fff])')
            for m in pat.finditer(text):
                cand = prefix + m.group(1)
                if cand == name or cand in canonical_names or cand in _COMMON_STOPWORDS:
                    continue
                if (name, cand) not in seen_pairs:
                    seen_pairs.add((name, cand))
                    hits.append((name, cand, m.start()))
    return hits[:6]


def _scan_degeneration(
    raw_text: str,
    scan_text: str,
    narration_text: str,
    issues: list[dict[str, Any]],
) -> None:
    """Zero-token model degeneration, corruption, censored-pinyin, and meta-header guards."""
    if not raw_text:
        return

    # Garbled replacement character (HARD blocking)
    if '\ufffd' in raw_text:
        pos = raw_text.find('\ufffd')
        issues.append(_issue(
            'PRE_GARBLED_CHAR', 'degeneration', 'hard',
            '正文中出现乱码替换符（\\ufffd），存在编码损坏或模型输出异常。',
            quote=_snippet(raw_text, pos, pos + 1),
            location=_paragraph_index_at(raw_text, pos),
            fix_hint='清除乱码字符并补写受损语句。',
            overridable=False,
            tier='blocking',
        ))

    # Zero-width invisible chars (advisory, auto-cleanable via prose_normalizer)
    if m := _ZERO_WIDTH_RE.search(raw_text):
        issues.append(_issue(
            'PRE_ZERO_WIDTH_CHAR', 'degeneration', 'warning',
            '正文中包含不可见零宽字符（如 U+200B / U+FEFF），可能导致上架排版异常。',
            quote=_snippet(raw_text, m.start(), m.end()),
            location=_paragraph_index_at(raw_text, m.start()),
            fix_hint='运行「标点与排版归一化」自动清除零宽字符。',
            overridable=True,
            tier='advisory',
        ))

    # Markdown bold leak (**...**) outside whitelist (HARD blocking)
    if m := _MARKDOWN_BOLD_RE.search(scan_text):
        issues.append(_issue(
            'PRE_MARKDOWN_BOLD_LEAK', 'degeneration', 'hard',
            f'正文中混入 Markdown 加粗标记「{raw_text[m.start():m.end()]}」。',
            quote=_snippet(raw_text, m.start(), m.end()),
            location=_paragraph_index_at(raw_text, m.start()),
            fix_hint='删除所有 Markdown 星号标记，只保留纯小说正文。',
            overridable=False,
            tier='blocking',
        ))

    # Verbatim repetition & near-repeat degeneration
    lines = [(idx + 1, ln.strip()) for idx, ln in enumerate(scan_text.splitlines()) if ln.strip()]
    verbatim_flagged = False
    for i in range(1, len(lines)):
        prev_no, prev_ln = lines[i - 1]
        cur_no, cur_ln = lines[i]
        stripped_no_q = _strip_quotes_keep_len(cur_ln).strip()
        if cur_ln == prev_ln and len(re.sub(r'\s+', '', stripped_no_q)) >= 8:
            issues.append(_issue(
                'PRE_VERBATIM_REPEAT', 'degeneration', 'hard',
                f'检测到相邻行完全重复复读（第{prev_no}行与第{cur_no}行完全一致），疑似模型生成退化。',
                quote=cur_ln[:120],
                location=f'第{cur_no}段',
                fix_hint='删除重复复读段落，确认上下文衔接正常。',
                overridable=False,
                tier='blocking',
            ))
            verbatim_flagged = True
            break

    if not verbatim_flagged:
        # Check long non-quoted sentences repeated >= 3 times
        sent_counts: dict[str, int] = {}
        for s in _SENTENCE_SPLIT_RE.split(narration_text):
            cleaned = re.sub(r'\s+', '', s)
            if len(cleaned) >= 12:
                sent_counts[cleaned] = sent_counts.get(cleaned, 0) + 1
                if sent_counts[cleaned] >= 3:
                    issues.append(_issue(
                        'PRE_VERBATIM_REPEAT', 'degeneration', 'hard',
                        f'同一句长叙述在单场内逐字重复 {sent_counts[cleaned]} 次，疑似模型复读退化。',
                        quote=cleaned[:120],
                        fix_hint='删去复读句，保留必要推进。',
                        overridable=False,
                        tier='blocking',
                    ))
                    verbatim_flagged = True
                    break

    # Non-adjacent near-repeat (Bigram Jaccard >= 0.85 within 20-line window -> advisory)
    if not verbatim_flagged and len(lines) >= 2:
        line_bgs = [(no, ln, _char_bigrams(_strip_quotes_keep_len(ln))) for no, ln in lines]
        near_found = False
        for i in range(len(line_bgs)):
            if near_found:
                break
            no_a, ln_a, bg_a = line_bgs[i]
            if len(bg_a) < 16:
                continue
            for j in range(i + 2, min(len(line_bgs), i + 21)):
                no_b, ln_b, bg_b = line_bgs[j]
                if len(bg_b) < 16:
                    continue
                union = len(bg_a | bg_b)
                if union and (len(bg_a & bg_b) / union) >= 0.85:
                    issues.append(_issue(
                        'PRE_NEAR_REPEAT', 'degeneration', 'warning',
                        f'检测到相距不远的近重复段落（第{no_a}行与第{no_b}行高度重合），疑似无意重复描写。',
                        quote=ln_b[:120],
                        location=f'第{no_b}段',
                        fix_hint='核对是否属刻意呼应；若为无意重复，合并或重写其中一处。',
                        overridable=True,
                        tier='advisory',
                    ))
                    near_found = True
                    break

    # Censored-pinyin leak (review_required)
    if m := _CENSORED_PINYIN_RE.search(scan_text):
        issues.append(_issue(
            'PRE_CENSORED_PINYIN', 'degeneration', 'review_required',
            f'正文中出现敏感词拼音代写残留「{raw_text[m.start():m.end()]}」。',
            quote=_snippet(raw_text, m.start(), m.end()),
            location=_paragraph_index_at(raw_text, m.start()),
            fix_hint='改为正常中文表达或自然隐写，不要混入半中文半拼音谐音。',
            overridable=True,
            tier='review_required',
        ))

    # Author meta header in first 500 visible chars (review_required)
    head_500 = scan_text[:500]
    if m := _AUTHOR_META_HEADER_RE.search(head_500):
        issues.append(_issue(
            'PRE_AUTHOR_META_HEADER', 'degeneration', 'review_required',
            f'开篇混入网文作者题外话/求票栏「{raw_text[m.start():m.end()]}」。',
            quote=_snippet(raw_text, m.start(), m.end()),
            location=_paragraph_index_at(raw_text, m.start()),
            fix_hint='正文只保留故事内容，删除“脑子寄存处/作者有话说/求票”等戏外话。',
            overridable=True,
            tier='review_required',
        ))

    # Context-aware engineering-word leak (narration-only outside dialogue & system panels)
    if m := _TIER1_ENGINEERING_LEAK_RE.search(narration_text):
        issues.append(_issue(
            'PRE_ENGINEERING_META_LEAK', 'degeneration', 'hard',
            f'正文中混入写作工程/系统内部术语「{raw_text[m.start():m.end()]}」。',
            quote=_snippet(raw_text, m.start(), m.end()),
            location=_paragraph_index_at(raw_text, m.start()),
            fix_hint='删除一切大纲、节拍、情绪曲线、爽点密度等制作后台术语。',
            overridable=False,
            tier='blocking',
        ))
    elif m := _TIER2_ENGINEERING_LEAK_RE.search(narration_text):
        issues.append(_issue(
            'PRE_ENGINEERING_META_SOFT', 'degeneration', 'warning',
            f'旁白中出现出戏网文评论/套路术语「{raw_text[m.start():m.end()]}」。',
            quote=_snippet(raw_text, m.start(), m.end()),
            location=_paragraph_index_at(raw_text, m.start()),
            fix_hint='若非穿书/快穿刻意玩梗，建议改回故事内人物视角的自然叙述。',
            overridable=True,
            tier='advisory',
        ))


def _scan_empirical_ai_patterns(
    raw_text: str,
    scan_text: str,
    narration_text: str,
    stats: dict[str, Any],
    issues: list[dict[str, Any]],
    *,
    voice_spec: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    is_opening_chapter: bool = False,
    canonical_names: set[str] | list[str] | tuple[str, ...] | None = None,
) -> None:
    """150k-chapter empirically calibrated AI-rhetoric and micro-action checks (Fusion I)."""
    if not raw_text:
        return
    total_chars = max(1, stats['chars'])

    # ── review_required tier (overridable=True -> integrates with override_ledger) ──
    not_is_hits = list(_NOT_IS_RE.finditer(narration_text))
    if len(not_is_hits) >= 3:
        first = not_is_hits[0]
        issues.append(_issue(
            'PRE_NOT_IS_CLUSTER', 'voice_rhetoric', 'review_required',
            f'单场旁白高频堆叠「不是……而是……/与其说是……不如说是……」对比句（共 {len(not_is_hits)} 处），呈典型 AI 论证腔。',
            quote=_snippet(raw_text, first.start(), first.end()),
            location=_paragraph_index_at(raw_text, first.start()),
            fix_hint='直接陈述事物本身或人物利害判断，单场最多保留 1 处转折对比。' + _FOUR_CHANNEL_FIX_HINT,
            overridable=True,
            tier='review_required',
        ))

    voice_contrast_hits = list(_VOICE_CONTRAST_RE.finditer(narration_text))
    if len(voice_contrast_hits) >= 2:
        first = voice_contrast_hits[0]
        issues.append(_issue(
            'PRE_VOICE_CONTRAST', 'voice_rhetoric', 'review_required',
            f'单场重复出现「声音不大，却……/语气平淡，却……」模板（共 {len(voice_contrast_hits)} 处）。',
            quote=_snippet(raw_text, first.start(), first.end()),
            location=_paragraph_index_at(raw_text, first.start()),
            fix_hint='直接写台词内容与对方反应，用话本身的份量压场。',
            overridable=True,
            tier='review_required',
        ))

    neg_parade_hits = list(_NEGATION_PARADE_RE.finditer(narration_text))
    if len(neg_parade_hits) >= 2:
        first = neg_parade_hits[0]
        issues.append(_issue(
            'PRE_NEGATION_PARADE', 'voice_rhetoric', 'review_required',
            f'单场出现 {len(neg_parade_hits)} 处三连否定排比（没有……没有……也没有……），易显模板抒情腔。',
            quote=_snippet(raw_text, first.start(), first.end()),
            location=_paragraph_index_at(raw_text, first.start()),
            fix_hint='直接写现场真正存在的东西或人物当下的决定。',
            overridable=True,
            tier='review_required',
        ))

    tail_start = max(0, len(narration_text) - 250)
    tail_chunk = narration_text[tail_start:]
    if m := _TRAILER_ENDING_RE.search(tail_chunk):
        abs_s = tail_start + m.start()
        abs_e = tail_start + m.end()
        issues.append(_issue(
            'PRE_TRAILER_ENDING', 'voice_rhetoric', 'review_required',
            f'章尾/场尾出现预告片式总结句「{raw_text[abs_s:abs_e]}」，削弱现场追读感。',
            quote=_snippet(raw_text, abs_s, abs_e),
            location='末段',
            fix_hint='删掉预告式拔高总结，把结尾停在具体动作、未了异象或刚甩出的台词上。',
            overridable=True,
            tier='review_required',
        ))

    narr_dash_count = narration_text.count('——')
    narr_dash_per_1k = narr_dash_count * 1000.0 / total_chars
    if narr_dash_count >= 5 and narr_dash_per_1k >= 2.0:
        pos = narration_text.find('——')
        issues.append(_issue(
            'PRE_NARRATION_EM_DASH_OVERLOAD', 'voice_rhetoric', 'review_required',
            f'旁白破折号「——」过密（{narr_dash_count} 处，{narr_dash_per_1k:.1f}/千字；易变臃肿解说腔，拖慢短句转折）。',
            quote=_snippet(raw_text, pos, pos + 2),
            location=_paragraph_index_at(raw_text, pos),
            fix_hint='删去旁白解说性破折号，改用利落短句和直接动作结果推进，仅保留极少数对话打断处的破折号。',
            overridable=True,
            tier='review_required',
        ))

    # ── advisory tier (calibrated false-positive-guarded style alerts) ──
    micro_hits = list(_SLOW_MICRO_TIC_RE.finditer(narration_text))
    micro_per_1k = len(micro_hits) * 1000.0 / total_chars
    if len(micro_hits) >= 4 and micro_per_1k >= 1.5:
        first = micro_hits[0]
        issues.append(_issue(
            'PRE_SLOW_MICRO_ACTION_TIC', 'voice_balance', 'warning',
            f'高频出现无后果慢速手眼道具套动作（{len(micro_hits)} 处，如指腹摩挲/慢慢拢住/视线停半秒），警惕“展示而非讲述”矫枉过正。',
            quote=_snippet(raw_text, first.start(), first.end()),
            location=_paragraph_index_at(raw_text, first.start()),
            fix_hint=_FOUR_CHANNEL_FIX_HINT,
            overridable=True,
            tier='advisory',
        ))

    # Action-list camera paragraph check
    for idx, para in enumerate(narration_text.split('\n'), start=1):
        p = para.strip()
        if len(p) < 40:
            continue
        commas = p.count('，') + p.count(',')
        verbs = len(_CAMERA_ACTION_VERB_RE.findall(p))
        if commas >= 4 and verbs >= 5 and not _COLLOQUIAL_CONNECTIVE_RE.search(p):
            issues.append(_issue(
                'PRE_ACTION_LIST_CAMERA', 'voice_balance', 'warning',
                f'第{idx}段呈无目的机械摆拍动作串（{verbs} 处重复抬头/低头/点头/拿起放下）。',
                quote=p[:120],
                location=f'第{idx}段',
                fix_hint='删去无后果机械摆拍（拿起/放下/点头/摇头），改成能看清角色实际做法与结果的清晰实操动作链，切勿在动作里硬塞旁白心理。',
                overridable=True,
                tier='advisory',
            ))
            break

    neg_pairs = list(_NEGATION_PAIR_RE.finditer(narration_text))
    if len(neg_pairs) >= 3:
        first = neg_pairs[0]
        issues.append(_issue(
            'PRE_NEGATION_PAIR_TIC', 'voice_rhetoric', 'warning',
            f'单场出现 {len(neg_pairs)} 处「没A，也没B」对称否定句式。',
            quote=_snippet(raw_text, first.start(), first.end()),
            location=_paragraph_index_at(raw_text, first.start()),
            fix_hint='改用正面动作或人物直接意图推进，减少对称否定填充。',
            overridable=True,
            tier='advisory',
        ))

    excl_count = narration_text.count('！') + narration_text.count('!')
    excl_per_1k = excl_count * 1000.0 / total_chars
    if excl_count >= 12 and excl_per_1k >= 10.0:
        issues.append(_issue(
            'PRE_EXCLAMATION_ROAR', 'voice_balance', 'warning',
            f'旁白感叹号过密（{excl_count} 处，{excl_per_1k:.1f}/千字），情绪持续满格易疲劳。',
            fix_hint='只把感叹号留给真正震撼或爆发的 1–2 句，其余回落句号以拉出反差。',
            overridable=True,
            tier='advisory',
        ))

    siji_count = narration_text.count('死寂')
    dramatic_hits = list(_DRAMATIC_CLICHE_WORD_RE.finditer(narration_text))
    dramatic_per_1k = len(dramatic_hits) * 1000.0 / total_chars
    if siji_count >= 2 or (len(dramatic_hits) >= 6 and dramatic_per_1k >= 3.5):
        first = dramatic_hits[0] if dramatic_hits else None
        issues.append(_issue(
            'PRE_DRAMATIC_CLICHE_TIC', 'voice_rhetoric', 'warning',
            f'强情绪套词聚集（死寂 {siji_count} 次，死寂/轰然/骤然/猛地/瞬间 合计 {len(dramatic_hits)} 次）。',
            quote=_snippet(raw_text, first.start(), first.end()) if first else '',
            location=_paragraph_index_at(raw_text, first.start()) if first else '',
            fix_hint='用具体声音/动作后果代替抽象的“死寂/骤然/猛地”。',
            overridable=True,
            tier='advisory',
        ))

    unique_props = set(_IDLE_PROP_RE.findall(narration_text))
    if len(unique_props) >= 3 and stats['colloquial_connective_per_1k'] <= 7.0:
        issues.append(_issue(
            'PRE_IDLE_PROP_DECORATION', 'voice_balance', 'warning',
            f'检测到多处闲置精装物件摆拍（{"、".join(sorted(unique_props)[:4])}）且口语推进偏少。',
            fix_hint='只保留与当前冲突或人物利害直接相关的物件，删去纯氛围摆拍。',
            overridable=True,
            tier='advisory',
        ))

    is_classical_or_layered = False
    if isinstance(voice_spec, dict):
        knobs = voice_spec.get('knobs') if isinstance(voice_spec.get('knobs'), dict) else {}
        reg = str(knobs.get('register') or '').strip()
        cad = str(knobs.get('cadence') or '').strip()
        base_vid = str(voice_spec.get('base_voice_id') or voice_spec.get('base_id') or '').strip()
        is_classical_or_layered = (
            reg in _CLASSICAL_OR_LAYERED_REGISTERS
            or cad == 'measured_layered'
            or base_vid in _CLASSICAL_OR_LAYERED_VOICES
        )
    evasive_hits = list(_EVASIVE_OUTCOME_RE.finditer(narration_text))
    micro_timers = list(_MICRO_TIMER_RE.finditer(narration_text))
    if evasive_hits or len(micro_timers) >= 2:
        ev_desc = '；'.join(m.group(0) for m in (evasive_hits[:2] + micro_timers[:2]))
        issues.append(_issue(
            'PRE_EVASIVE_OR_MICRO_TIMER_CLICHE', 'voice_balance', 'warning',
            f'检测到疑似虚晃式结局/拗口桥接或生硬微秒计时（{ev_desc}）。',
            fix_hint='动作与生死结果请干脆直白落地，不靠手指划地等微动作虚晃，也不用几十息这类秒表计时压扁戏剧空间。',
            overridable=True,
            tier='advisory',
        ))

    if stats['chars'] >= 400:
        eff_connective = float(stats['colloquial_connective_per_1k'])
        if is_classical_or_layered:
            narr_clean_len = len(re.sub(r'\s+', '', narration_text))
            denom = narr_clean_len if narr_clean_len >= 200 else max(1, stats['chars'])
            classical_hits = len(_CLASSICAL_FLOW_CONNECTIVE_RE.findall(narration_text))
            eff_connective = round(eff_connective + classical_hits * 1000.0 / max(1, denom), 2)
            dry_median_limit = 45.0
            dry_conn_limit = 3.5
            norm_hint = '古典/厚重语体常模约 26–38 字'
        else:
            dry_median_limit = 42.0
            dry_conn_limit = 5.5
            norm_hint = '人类手机端常模约 23–35 字'
        if eff_connective <= dry_conn_limit and stats['narration_sentence_median'] >= dry_median_limit:
            issues.append(_issue(
                'PRE_DRY_NARRATION', 'voice_balance', 'warning',
                f'叙述偏干硬冗长（纯叙述中位句长 {stats["narration_sentence_median"]:.0f} 字，{norm_hint}；像旁观报告而非角色亲历）。',
                fix_hint='精简冗长静态说明句，用清晰可见的实操动作链、先发现再开口的对白与事件转折推进，切勿把连贯动作切碎成电报体，也切勿靠硬塞“因为/所以/省得/免得”等解释词凑流利感。',
                overridable=True,
                tier='advisory',
            ))

        # Opening chapter allows 1-2 brief coordinate sentences in para 0; real-time events strictly reject narrator explanation words!
        expl_scope = narration_text
        if is_opening_chapter:
            narr_paras = [p for p in narration_text.split('\n') if p.strip()]
            if len(narr_paras) > 2:
                expl_scope = '\n'.join(narr_paras[1:])
        narr_clean_len = len(re.sub(r'\s+', '', expl_scope))
        expl_hits = _OVER_EXPLANATION_RE.findall(expl_scope)
        expl_density = len(expl_hits) * 1000.0 / max(1, narr_clean_len)
        if narr_clean_len >= 300 and len(expl_hits) >= 5 and expl_density >= 4.0:
            top_expl = '、'.join(dict.fromkeys(expl_hits[:5]))
            issues.append(_issue(
                'PRE_OVER_EXPLANATION_CLUTTER', 'voice_balance', 'warning',
                f'实时事件中旁白剧情解释词偏密（命中 {len(expl_hits)} 处，{expl_density:.1f}/千字：{top_expl}），请核查是否偏向旁观解说而非直接演活现场。',
                fix_hint='仅在全书开场或跨大地图定坐标时允许极简定锚，实时事件中删除“因为/所以/原来如此/要知道/所谓”式作者解说，改由人物带着身份认知与利益说出口或直接演结果。',
                overridable=True,
                tier='advisory',
            ))

        # Genre-stratified readability & diction audit (v6.8): catch rare/obscure, awkward/translationese & depressing-label words!
        try:
            from nw.genre_kb_bridge import (
                UNIVERSAL_AWKWARD_PHRASES,
                UNIVERSAL_DEPRESSING_LABELS,
                UNIVERSAL_RARE_OBSCURE_CHARS,
                get_genre_diction_profile,
            )
            dp = get_genre_diction_profile(genre_ids)
            rare_hits = [ch for ch in UNIVERSAL_RARE_OBSCURE_CHARS if ch in narration_text]
            awk_hits = [ph for ph in UNIVERSAL_AWKWARD_PHRASES if ph in narration_text]
            dep_pool = list(UNIVERSAL_DEPRESSING_LABELS) + list(dp.get('extra_avoid') or ())
            dep_hits = list(dict.fromkeys(w for w in dep_pool if w in narration_text))
            total_diction_hits = len(rare_hits) + len(awk_hits) + len(dep_hits)
            if narr_clean_len >= 250 and (len(rare_hits) >= 2 or total_diction_hits >= 3):
                found_parts: list[str] = []
                if rare_hits:
                    found_parts.append('生僻冷门字:' + '、'.join(rare_hits[:5]))
                if awk_hits:
                    found_parts.append('拗口/译制词:' + '、'.join(awk_hits[:4]))
                if dep_hits:
                    found_parts.append('压抑/闷重词:' + '、'.join(dep_hits[:4]))
                rec_sample = '、'.join(str(x) for x in (dp.get('recommended_words') or ())[:8])
                issues.append(_issue(
                    'PRE_RARE_AWKWARD_OR_DEPRESSING_DICTION', 'voice_balance', 'warning',
                    f'检测到生僻/拗口/压抑词偏多（{"；".join(found_parts)}），易造成扫读卡顿或闷重感。',
                    fix_hint=f'改用常见顺口、贴合本题材（{dp["label"]}）的清亮实词（如：{rec_sample}），以事实细节代压抑结论词。',
                    overridable=True,
                    tier='advisory',
                ))
        except Exception:
            pass

        # v6.9 anti-telemetry & anti-narrator-motive-resume checks: stop explaining characters to readers!
        tele_hits = list(_TONE_SMILE_TELEMETRY_RE.finditer(narration_text))
        if narr_clean_len >= 250 and len(tele_hits) >= 2:
            sample_t = '；'.join(dict.fromkeys(m.group(0)[:20] for m in tele_hits[:3]))
            issues.append(_issue(
                'PRE_TONE_SMILE_TELEMETRY', 'voice_balance', 'warning',
                f'检测到 {len(tele_hits)} 处播报式语气变化/微笑标签或作者点评（{sample_t}），稀释语言本身张力。',
                quote=_snippet(raw_text, tele_hits[0].start(), tele_hits[0].end()),
                fix_hint='删掉“语声沉稳了几分 / 面上仍维持微笑 / 眼底掠过欣赏 / 礼数周全”等播报标签，把人物心思与礼数直接压进称呼、台词内容和停顿里。',
                overridable=True,
                tier='advisory',
            ))

        resume_hits = list(_NARRATOR_MOTIVE_RESUME_RE.finditer(narration_text))
        if narr_clean_len >= 250 and len(resume_hits) >= 2:
            sample_r = '；'.join(dict.fromkeys(m.group(0)[:24] for m in resume_hits[:3]))
            issues.append(_issue(
                'PRE_NARRATOR_MOTIVE_RESUME_EXPLAIN', 'voice_balance', 'warning',
                f'检测到 {len(resume_hits)} 处旁白替主角或配角解说身世简历、动机或后续打算（{sample_r}），破坏读者自行代入感。',
                quote=_snippet(raw_text, resume_hits[0].start(), resume_hits[0].end()),
                fix_hint='删去旁白替人物报出身、懂什么法门、原打算干嘛与“心里暗暗记下/心里有数”式解说，改由人物自己用带称呼、有礼貌的高浓度对白回合或具体行动演出来，关键事实点出即收。',
                overridable=True,
                tier='advisory',
            ))

        chore_skip_hits = list(_MUNDANE_CHORE_SKIP_PROCESS_RE.finditer(narration_text))
        if narr_clean_len >= 250 and len(chore_skip_hits) >= 2:
            sample_cs = '；'.join(dict.fromkeys(m.group(0)[:22] for m in chore_skip_hits[:3]))
            issues.append(_issue(
                'PRE_MUNDANE_CHORE_OR_SKIP_PROCESS', 'voice_balance', 'warning',
                f'检测到 {len(chore_skip_hits)} 处无价值日常琐事或跳过独处思考与铺垫过程的空泛口号（{sample_cs}）。',
                quote=_snippet(raw_text, chore_skip_hits[0].start(), chore_skip_hits[0].end()),
                fix_hint='省略无价值的扫地洗漱流水账与“暗暗发誓/修炼一夜精进”式跳过过程写法，把独处篇幅留给主角观察细节、盘算普通价值与高价值差距、试错推演破局门道的真实思考过程。',
                overridable=True,
                tier='advisory',
            ))

        # v7.2: demote rigid dialogue-ratio / sentence-length / stock-word policing!
        # Only flag extreme run-on wall sentences (>= 120 chars without break) and protect high-tension sneaking/escape from transit false positives.
        sents_all = [re.sub(r'\s+', '', s) for s in _SENTENCE_SPLIT_RE.split(raw_text) if len(re.sub(r'\s+', '', s)) >= 2]
        extreme_walls = [s for s in sents_all if len(s) >= 120]
        if extreme_walls:
            issues.append(_issue(
                'PRE_LONG_BLOATED_SENTENCES', 'voice_balance', 'warning',
                f'检测到 {len(extreme_walls)} 句超过 120 字的无断句超长砖墙句，建议按自然呼吸切开以利阅读。',
                quote=extreme_walls[0][:60],
                fix_hint='按自然语义停顿拆开超长无断句砖墙，保持顺畅呼吸感（不限制正常长短句交错）。',
                overridable=True,
                tier='advisory',
            ))

        transit_hits = list(_TRANSIT_FILLER_RE.finditer(narration_text))
        high_tension_escape = bool(re.search(r'潜行|血迹|渗血|追兵|追杀|巡山|屏息|止血|脱身|埋伏|刀伤', narration_text))
        if narr_clean_len >= 300 and len(transit_hits) >= 8 and not high_tension_escape:
            sample = '；'.join(m.group(0) for m in transit_hits[:3])
            issues.append(_issue(
                'PRE_TRANSIT_FILLER_RISK', 'voice_balance', 'warning',
                f'检测到 {len(transit_hits)} 处平淡赶路/移动过场描写（{sample}），请核查是否拖慢事件节奏。',
                fix_hint='若属无戏可演的平淡赶路，可顺着戏眼利落跳过；若为高危脱险、潜行避巡或氛围过渡则完整保留。',
                overridable=True,
                tier='advisory',
            ))

        non_plot_act_hits = list(_NON_PLOT_ACTION_RE.finditer(narration_text))
        non_plot_per_1k = len(non_plot_act_hits) * 1000.0 / max(1, narr_clean_len)
        if narr_clean_len >= 300 and len(non_plot_act_hits) >= 6 and non_plot_per_1k >= 2.5:
            sample = '；'.join(dict.fromkeys(m.group(0) for m in non_plot_act_hits[:4]))
            issues.append(_issue(
                'PRE_NON_PLOT_MICRO_ACTION_BLOAT', 'voice_balance', 'warning',
                f'检测到 {len(non_plot_act_hits)} 处高频重复微动作（{sample}），请核查是否显得零碎。',
                fix_hint='精简重复的套路小动作（如反复抖袖、滚喉结、叩桌、皱眉叹气），把镜头重心留在主要人物、整体空间和真正推动局面的动作上。',
                overridable=True,
                tier='advisory',
            ))

        intens_hits = _INTENSIFIER_STACK_RE.findall(narration_text)
        intens_per_1k = len(intens_hits) * 1000.0 / max(1, narr_clean_len)
        if narr_clean_len >= 300 and len(intens_hits) >= 8 and intens_per_1k >= 3.5:
            sample = '、'.join(dict.fromkeys(intens_hits[:5]))
            severe_shout = len(intens_hits) >= 12 and intens_per_1k >= 4.8
            issues.append(_issue(
                'PRE_ADJECTIVE_INTENSIFIER_STACK', 'voice_rhetoric', 'warning',
                f'旁白强情绪修饰词/AI嘶吼套词堆砌过重（命中 {len(intens_hits)} 处，{intens_per_1k:.1f}/千字：{sample}），像拿喇叭嘶吼，削弱白描与呼吸感。',
                fix_hint='删减“死死/硬生生/骤然/森然/筛糠般/冰冷弧度”等嘶吼套词与过度碎裂短句，改用克制精准的动词、自然长短句呼吸与活人对白推动张力。',
                overridable=True,
                tier='review_required' if severe_shout else 'advisory',
            ))

        long_leads = list(_LONG_DIALOGUE_LEAD_RE.finditer(raw_text))
        if stats['chars'] >= 400 and len(long_leads) >= 5:
            issues.append(_issue(
                'PRE_DIALOGUE_TAG_BLOAT', 'voice_balance', 'warning',
                f'检测到 {len(long_leads)} 处超长台词前导动作/解释串（每句超过 32 字再开口），容易打断对白节奏。',
                fix_hint='适当把过长的动作/铺垫从台词前导里拆出，让人物对白与关键动作错落推进。',
                overridable=True,
                tier='advisory',
            ))

        expr_tags = list(_DIALOGUE_EXPR_TAG_RE.finditer(raw_text))
        if stats['chars'] >= 400 and len(expr_tags) >= 5:
            sample = '；'.join(dict.fromkeys(m.group(0)[:18] for m in expr_tags[:3]))
            issues.append(_issue(
                'PRE_DIALOGUE_EXPRESSION_TAG_BLOAT', 'voice_balance', 'warning',
                f'检测到 {len(expr_tags)} 处高频神态/语气播报式对白标签（{sample}），容易削弱台词本身张力。',
                fix_hint='精简重复的“语气平缓/笑意收住/脸色一沉/声音低下去”标签，多让台词本身与人物反应带出情绪。',
                overridable=True,
                tier='advisory',
            ))

        impl_expl = list(_IMPLICIT_NARRATOR_EXPLAIN_RE.finditer(narration_text))
        if narr_clean_len >= 300 and len(impl_expl) >= 2:
            sample_ie = '；'.join(dict.fromkeys(m.group(0)[:20] for m in impl_expl[:4]))
            issues.append(_issue(
                'PRE_IMPLICIT_NARRATOR_EXPLAIN', 'voice_balance', 'warning',
                f'检测到 {len(impl_expl)} 处无连词隐性旁白解释（{sample_ie}），像在向读者科普规则、算账或向审稿自证守边界。',
                quote=_snippet(raw_text, impl_expl[0].start(), impl_expl[0].end()),
                fix_hint='请结合上下文标出前后两次讲明的同一事实；首次出现的事实、感受和必要因果可以直叙。',
                overridable=True,
                tier='advisory',
            ))

        pre_expl = list(_PRE_EXPLAIN_FLASHBACK_RE.finditer(narration_text))
        if narr_clean_len >= 300 and len(pre_expl) >= 3:
            sample = '；'.join(dict.fromkeys(m.group(0)[:16] for m in pre_expl[:3]))
            issues.append(_issue(
                'PRE_SUDDEN_MEMORY_EXPLAIN', 'voice_balance', 'warning',
                f'检测到 {len(pre_expl)} 处中途插入回忆记恨或事前解释（{sample}），容易显得在给读者找补解释而非写正在发生。',
                fix_hint='回忆如果让人读懂当下的反应或情绪转变就保留；仅在重复已明的往事时删并。',
                overridable=True,
                tier='advisory',
            ))

        paras = [p.strip() for p in re.split(r'\n+', raw_text) if p.strip()]
        unclosed_orders: list[tuple[int, str]] = []
        for pidx in range(len(paras) - 1):
            m_ord = _ADDRESSED_ORDER_RE.search(paras[pidx])
            if not m_ord:
                continue
            target_name = m_ord.group(1)
            if target_name in ('自己', '众人', '大家', '门外', '屋里', '四周', '旁边'):
                continue
            nxt = paras[pidx + 1]
            is_next_break = bool(_SCENE_BREAK_LINE_RE.match(nxt))
            is_protag_cut = nxt.startswith(('我', '他', '她', '说完', '话落', '转身')) and target_name not in nxt
            if is_next_break or is_protag_cut:
                unclosed_orders.append((pidx + 1, f'第{pidx + 1}段向「{target_name}」说话/下令后未等其回应即切走'))
        if unclosed_orders:
            issues.append(_issue(
                'PRE_UNCLOSED_ORDER_OR_CUT', 'voice_balance', 'warning',
                f'有 {len(unclosed_orders)} 处对话后切换叙述（{"；".join(row[1] for row in unclosed_orders[:2])}），请对照后文判断是否漏掉必要回应。',
                location=f'第{unclosed_orders[0][0]}段',
                fix_hint='只有后文行动确实依赖一个尚未交代的答复，才指出断处。能从后文读出的回应和有意的沉默都可保留。',
                overridable=True,
                tier='advisory',
            ))

        scene_breaks = sum(1 for p in paras if _SCENE_BREAK_LINE_RE.match(p))
        if (stats['chars'] < 1800 and scene_breaks >= 3) or (stats['chars'] < 3800 and scene_breaks >= 5):
            issues.append(_issue(
                'PRE_FRAGMENTED_TASK_CHOP', 'voice_balance', 'warning',
                f'单章（{stats["chars"]} 字）出现 {scene_breaks} 处硬切转场（拆成 {scene_breaks + 1} 段场景），疑似拆得过碎赶场。',
                fix_hint='按本章戏份自然收拢到 1–3 个饱满场景段，给足现场画面感与人物拉扯呼吸，避免把故事切碎成赶场片段。',
                overridable=True,
                tier='advisory',
            ))

        # Detect single-spot prolonged trivial counter-procedure stall (higher quote threshold so dramatic confrontation scenes aren't falsely flagged)
        all_quotes = _DIALOGUE_QUOTE_RE.findall(raw_text)
        if stats['chars'] >= 1500 and scene_breaks == 0 and len(all_quotes) >= 26:
            _shift_re = re.compile(
                r'(?:入夜|天擦黑|夜深|傍晚|暮色|日头西斜|次日|天亮|天明|半个时辰后|一炷香后|'
                r'走出.{0,8}(?:后|不久)|离开.{0,8}(?:后|不久)|回到.{1,8}|折返.{1,8}|折回.{1,8}|'
                r'赶去.{1,8}|转进.{1,8}|转往.{1,8}|拐进.{1,8}|路过.{1,8}|行至.{1,8}|'
                r'径直朝.{1,8}|快步往.{1,8}|来到.{1,8}(?:外|前|口|里))'
            )
            mid_paras = paras[max(2, len(paras) // 5): max(3, len(paras) * 4 // 5)]
            has_mid_shift = any(_shift_re.search(p[:42]) for p in mid_paras)
            if not has_mid_shift:
                issues.append(_issue(
                    'PRE_PROLONGED_SINGLE_SPOT_TALK', 'voice_balance', 'warning',
                    f'单章（{stats["chars"]} 字）在同一地点连续堆叠 {len(all_quotes)} 句对话且全程未见明显场景推进，请核查是否围着琐碎手续原地扯皮（若属高张力摊牌大戏可忽略）。',
                    fix_hint='若属重要人物高张力博弈/情感拉扯可保留；若只是围着签字、单据等琐碎手续原地打转，请精简手续交流并推进下一实质剧情。',
                    overridable=True,
                    tier='advisory',
                ))

        micro_body_hits = _MICRO_BODY_CAMERA_RE.findall(narration_text)
        micro_body_per_1k = len(micro_body_hits) * 1000.0 / max(1, narr_clean_len)
        if narr_clean_len >= 800 and len(micro_body_hits) >= 16 and micro_body_per_1k >= 6.5 and stats['dialogue_ratio'] < 0.16:
            issues.append(_issue(
                'PRE_MICRO_BODY_CAMERA_DRIFT', 'voice_balance', 'warning',
                f'非对话叙述高频堆叠局部手眼/衣袖/脚尖微距词（共 {len(micro_body_hits)} 处，{micro_body_per_1k:.1f}/千字）且对白占比偏低（{stats["dialogue_ratio"]*100:.1f}%），疑似镜头沉迷局部细节、淡化空间感与人物冲突。',
                fix_hint='把镜头拉回完整空间与主要人物核心冲突，用清晰全局动作和有来有往的人物拉扯推进，减少反复拍手掌、指尖、袖口、鞋尖。',
                overridable=True,
                tier='advisory',
            ))

        proc_hits = list(_PROCESS_INSPECTION_RE.finditer(narration_text))
        if narr_clean_len >= 300 and len(proc_hits) >= 3:
            sample = '、'.join(dict.fromkeys(m.group(0) for m in proc_hits[:4]))
            issues.append(_issue(
                'PRE_USELESS_PROCESS_INSPECTION', 'voice_balance', 'warning',
                f'检测到 {len(proc_hits)} 处疑似不推动剧情的过程/反复检查描写（{sample}），请核查是否可精简。',
                fix_hint='连读前后，若后一次动作只把同一结果又演一遍，可合并；人物的习惯、情绪和关系也可能通过一件小事显出来。',
                overridable=True,
                tier='advisory',
            ))

        passive_qs = list(_PROTAG_PASSIVE_Q_RE.finditer(raw_text))
        if stats['chars'] >= 400 and len(passive_qs) >= 3:
            issues.append(_issue(
                'PRE_PASSIVE_QUESTION_CHAIN', 'voice_balance', 'warning',
                f'有 {len(passive_qs)} 处相近问句，请看它们各自引出了什么。',
                fix_hint='人物可以出于关心或好奇直接问。如果几个问答只复述读者已知的事，再合并。',
                overridable=True,
                tier='advisory',
            ))

        comm_hits = list(_NARRATOR_COMMENTARY_RE.finditer(narration_text))
        tail_recap_m = _CHAPTER_TAIL_RECAP_RE.search(narration_text[max(0, len(narration_text) - 260):])
        if narr_clean_len >= 300 and (len(comm_hits) >= 2 or tail_recap_m is not None):
            first_c = comm_hits[0] if comm_hits else tail_recap_m
            sample_c = '；'.join(dict.fromkeys(m.group(0)[:20] for m in comm_hits[:3])) if comm_hits else (tail_recap_m.group(0)[:24] if tail_recap_m else '')
            issues.append(_issue(
                'PRE_NARRATOR_COMMENTARY_SUMMARY', 'voice_balance', 'warning',
                f'检测到旁白替角色解说结论或章尾复盘总结（{sample_c}），削弱画面代入感。',
                quote=_snippet(raw_text, first_c.start(), first_c.end()) if (comm_hits and first_c) else '',
                fix_hint='避免旁观解说或章尾复盘总结，回到角色当下的感官、自然念头、亲手发现的实证与落地行动收束。',
                overridable=True,
                tier='advisory',
            ))

        comp_hits = list(_SUMMARY_ACTION_COMP_RE.finditer(narration_text))
        if narr_clean_len >= 300 and len(comp_hits) >= 3:
            sample_a = '、'.join(dict.fromkeys(m.group(0) for m in comp_hits[:4]))
            issues.append(_issue(
                'PRE_SUMMARY_ACTION_COMPRESSION', 'voice_balance', 'warning',
                f'检测到 {len(comp_hits)} 处偏提纲汇报式的压缩动作短语（{sample_a}），请核查是否缺少亲历画面感。',
                fix_hint='从视角人物的眼睛和当下处境顺叙展开具体行动与直接结果，既连贯有画面感，也不站在旁边做大纲式总结。',
                overridable=True,
                tier='advisory',
            ))

        if narr_clean_len >= 1000:
            sensory_hits = len(set(_SCENE_SENSORY_ANCHOR_RE.findall(narration_text)))
            if sensory_hits < 2:
                issues.append(_issue(
                    'PRE_FLAT_STAGE_NO_SCENE', 'voice_balance', 'warning',
                    f'场景空间锚点过少（全篇仅 {sensory_hits} 处地点/环境词），像无落脚点的白板对话。',
                    fix_hint='换场或开篇可用一句精炼短段独立点明新地点定场，或在人物动作与目光落点处带出空间实感（避免百字死景堆砌）。',
                    overridable=True,
                    tier='advisory',
                ))

        # Detect robotic full-name subject repetition in narration (e.g., "陈默...陈默...陈默..." 30 times like a lab log)
        narr_sents = [
            cleaned
            for part in re.split(r'[。！？!?\n]+', narration_text)
            if len(cleaned := re.sub(r'^[\s\u3000，、；：—…]+', '', part)) >= 5
        ]
        if len(narr_sents) >= 20:
            _non_name_starts = frozenset({
                '此时', '此刻', '这时', '那人', '众人', '四周', '空气', '远处', '眼前', '身后',
                '片刻', '不过', '只是', '然而', '但是', '所以', '因此', '其实', '原来', '忽然',
                '突然', '接着', '随后', '于是', '只见', '话音', '目光', '声音', '院里', '门外',
                '屋内', '石阶', '风从', '一缕', '一股', '一道', '一块', '这回', '今日', '当年',
            })
            lead_counts: dict[str, int] = {}
            for s in narr_sents:
                m_lead = re.match(r'^([\u4e00-\u9fff]{2,3})', s)
                if not m_lead:
                    continue
                tok = m_lead.group(1)
                # Prefer 2-char prefix if followed by common verb/particle; check both 2-char and 3-char candidates
                cand = tok[:2]
                if cand not in _non_name_starts:
                    lead_counts[cand] = lead_counts.get(cand, 0) + 1
                if len(tok) == 3 and tok not in _non_name_starts:
                    lead_counts[tok] = lead_counts.get(tok, 0) + 1
            if lead_counts:
                # Pick longest name if 3-char count is close to its 2-char prefix count
                top_tok, top_cnt = max(lead_counts.items(), key=lambda kv: (kv[1], len(kv[0])))
                top_ratio = top_cnt / max(1, len(narr_sents))
                # Also check max consecutive narration paragraphs starting with the same name
                narr_paras = [
                    re.sub(r'^[\s\u3000]+', '', p)
                    for p in re.split(r'\n+', narration_text)
                    if len(re.sub(r'\s+', '', p)) >= 8
                ]
                max_run = 0
                cur_run = 0
                for np in narr_paras:
                    if np.startswith(top_tok):
                        cur_run += 1
                        if cur_run > max_run:
                            max_run = cur_run
                    else:
                        cur_run = 0
                fired_name_rep = False
                # 1. Combined multi-character paragraph-leading name repetition guard (checked FIRST):
                # catches alternating `林砚… / 周长顺… / 林老栓…` paragraphs that bypass single-name counts!
                if len(narr_paras) >= 12:
                    _known_names = {
                        str(nm).strip()
                        for nm in (canonical_names or ())
                        if isinstance(nm, str) and 2 <= len(str(nm).strip()) <= 4 and re.fullmatch(r'[\u4e00-\u9fff]{2,4}', str(nm).strip())
                    }
                    if _known_names:
                        _matched_by_name: dict[str, int] = {}
                        _any_name_paras = 0
                        _any_max_run = 0
                        _any_cur_run = 0
                        for np_p in narr_paras:
                            _hit_nm = next((nm for nm in sorted(_known_names, key=len, reverse=True) if np_p.startswith(nm)), None)
                            if _hit_nm:
                                _any_name_paras += 1
                                _matched_by_name[_hit_nm] = _matched_by_name.get(_hit_nm, 0) + 1
                                _any_cur_run += 1
                                if _any_cur_run > _any_max_run:
                                    _any_max_run = _any_cur_run
                            else:
                                _any_cur_run = 0
                        _any_ratio = _any_name_paras / max(1, len(narr_paras))
                        if (_any_name_paras >= 8 and _any_ratio >= 0.50) or _any_max_run >= 4:
                            fired_name_rep = True
                            _breakdown = '、'.join(f'{k}({v})' for k, v in sorted(_matched_by_name.items(), key=lambda kv: -kv[1])[:4])
                            issues.append(_issue(
                                'PRE_PROTAGONIST_NAME_REPETITION', 'voice_balance', 'review_required',
                                f'叙述段落高频机械以角色名字开头（全员合计 {_any_name_paras}/{len(narr_paras)} 段，占 {_any_ratio*100:.1f}%，最长连续 {_any_max_run} 段：{_breakdown}），读感偏流水账报幕。',
                                fix_hint='换人焦点或主角出手时大方用人名起段，只需把连续多段机械报幕揉顺（交替用代词、对话或实景/结果起段），切忌为了躲人名改出“步子迈过去/声音凉下来”式无主语断头怪句。',
                                overridable=True,
                                tier='review_required',
                            ))
                # 2. Fallback single-name subject repetition guard (works even when canonical_names is omitted)
                if not fired_name_rep and ((top_cnt >= 10 and top_ratio >= 0.25) or max_run >= 4):
                    issues.append(_issue(
                        'PRE_PROTAGONIST_NAME_REPETITION', 'voice_balance', 'review_required',
                        f'非对话叙述中「{top_tok}…」作句首主语高频复读（共 {top_cnt}/{len(narr_sents)} 句，占 {top_ratio*100:.1f}%，最长连续 {max_run} 段以此开头），读感偏机械记录。',
                        fix_hint='单视角连续叙事里主语已清晰时，自然交替使用“他/她”、承前省主语、或以环境动静/物品变化/对手反应起句，让句子有活人的呼吸和流畅节奏。',
                        overridable=True,
                        tier='review_required',
                    ))


def run_pre_review_gate(
    store: Store | None,
    scene_id: str,
    draft_text: str,
    *,
    branch: str = 'main',
    revision: int | None = None,
    story_order: int | None = None,
    disclosure: tuple[int, int, int] | None = None,
    manifest: dict[str, Any] | None = None,
    voice_spec: dict[str, Any] | None = None,
    craft_specs: dict[str, Any] | None = None,
    extra_secret_terms: set[str] | None = None,
    forbidden_spoiler_terms: list[str] | tuple[str, ...] | set[str] | None = None,
    extra_canonical_names: set[str] | None = None,
    style_whitelist: list[str] | tuple[str, ...] | None = None,
    outline_text: str = '',
    verbatim_anchors: list[str] | tuple[str, ...] | None = None,
    outline_copy_min_han: int = 16,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    allowed_realms: list[str] | set[str] | tuple[str, ...] | None = None,
    exclusive_trait_owners: dict[str, str] | None = None,
    max_chapter_words: int | None = DEFAULT_STRICT_MAX_CHAPTER_WORDS,
    publish_safe_combat: bool = True,
) -> dict[str, Any]:
    """Run zero-token deterministic checks on a freshly drafted scene before Step 16 LLM review."""
    raw = (draft_text or '')
    stripped = raw.strip()
    issues: list[dict[str, Any]] = []
    stats = compute_prose_stats(stripped)

    # Load voice spec & book-local style whitelist (strictly per-book, never cross-book)
    if voice_spec is None and store is not None:
        try:
            from nw.voice_specs import load_book_voice_spec
            voice_spec = load_book_voice_spec(store)
        except Exception:
            voice_spec = None
    if craft_specs is None and store is not None:
        try:
            from nw.craft_specs import load_all_craft_specs
            craft_specs = load_all_craft_specs(store)
        except Exception:
            craft_specs = None

    eff_whitelist: list[str] = list(style_whitelist or ())
    if style_whitelist is None:
        if isinstance(voice_spec, dict) and isinstance(voice_spec.get('style_whitelist'), list):
            eff_whitelist = [str(w).strip() for w in voice_spec['style_whitelist'] if str(w).strip()]
        elif store is not None:
            try:
                from nw.voice_specs import load_book_style_whitelist
                eff_whitelist = load_book_style_whitelist(store)
            except Exception:
                eff_whitelist = []

    scan_text = _mask_style_whitelist(stripped, eff_whitelist)
    narration_text = _strip_quotes_keep_len(scan_text)

    # 1. Completeness, structural integrity & Degeneration Guard
    if not stripped:
        issues.append(_issue(
            'PRE_EMPTY_DRAFT', 'completeness', 'hard',
            '草稿正文为空，无法进入审稿。',
            fix_hint='重新生成本场完整正文。',
            overridable=False,
            tier='blocking',
        ))
    else:
        for pid, pat in _PLACEHOLDER_PATTERNS:
            for m in list(pat.finditer(scan_text))[:3]:
                issues.append(_issue(
                    f'PRE_PLACEHOLDER_{pid.upper()}', 'completeness', 'hard',
                    f'正文中残留未填写的占位标记「{stripped[m.start():m.end()]}」。',
                    quote=_snippet(stripped, m.start(), m.end()),
                    location=_paragraph_index_at(stripped, m.start()),
                    fix_hint='将占位标记补写为真实剧情细节或正式名称。',
                    overridable=False,
                    tier='blocking',
                ))
        if m := _META_LEAK_RE.search(scan_text):
            issues.append(_issue(
                'PRE_META_LEAK', 'completeness', 'hard',
                f'正文中混入了系统提示词或内部字段标记「{stripped[m.start():m.end()]}」。',
                quote=_snippet(stripped, m.start(), m.end()),
                location=_paragraph_index_at(stripped, m.start()),
                fix_hint='删除所有非正文的系统标题、JSON 字段或规则说明，只输出纯小说正文。',
                overridable=False,
                tier='blocking',
            ))
        # Broken tail / unclosed quote detection (only on non-trivial prose)
        clean_tail = _ZERO_WIDTH_RE.sub('', stripped)
        if len(clean_tail) >= 60:
            if clean_tail[-1] in (',', '，', '、', '：', ':', '（', '(', '“', '「', '『'):
                issues.append(_issue(
                    'PRE_BROKEN_TAIL', 'completeness', 'hard',
                    f'正文结尾异常截断（以「{clean_tail[-1]}」结尾，未自然收句）。',
                    quote=clean_tail[-60:],
                    location='末段',
                    fix_hint='补全最后一句动作或对白，以自然句末标点收束。',
                    overridable=False,
                    tier='blocking',
                ))
            for open_q, close_q in (('“', '”'), ('「', '」')):
                diff = clean_tail.count(open_q) - clean_tail.count(close_q)
                if abs(diff) >= 2:
                    issues.append(_issue(
                        'PRE_UNCLOSED_QUOTES', 'completeness', 'warning',
                        f'正文引号配对不平衡（{open_q} 出现 {clean_tail.count(open_q)} 次，{close_q} 出现 {clean_tail.count(close_q)} 次）。',
                        fix_hint='核对对白起止引号，补齐遗漏的半边引号。',
                        overridable=True,
                        tier='advisory',
                    ))
        _scan_degeneration(stripped, scan_text, narration_text, issues)

    # 2. Automatic POV knowledge-boundary leak scan (derived from SQLite story_state)
    pov_id = ''
    secret_terms: set[str] = set(extra_secret_terms or ())
    canonical_names: set[str] = set(extra_canonical_names or ())
    scene_card_body: dict[str, Any] | None = None
    if store is not None and scene_id:
        pov_id, derived_secrets, derived_names, scene_card_body = _derive_pov_secret_terms(
            store, scene_id=scene_id, branch=branch, revision=revision,
            story_order=story_order, disclosure=disclosure,
        )
        secret_terms.update(derived_secrets)
        canonical_names.update(derived_names)

    if stripped and secret_terms:
        for term in sorted(secret_terms):
            pos = stripped.find(term)
            if pos >= 0:
                issues.append(_issue(
                    'PRE_POV_SECRET_LEAK', 'pov_leak', 'warning',
                    f'正文出现当前视角（{pov_id or "POV"}）尚未获知的隐藏身份/秘密词「{term}」，疑似越界泄密。',
                    quote=_snippet(stripped, pos, pos + len(term)),
                    location=_paragraph_index_at(stripped, pos),
                    fix_hint='核查该词是否属于获准的读者旁白节拍；若属 POV 视角越界，请改为视角人物可见的外在迹象，绝不提前点破。',
                    overridable=False,
                    tier='blocking',
                ))

    # 2b. Step 3/4 Secret-Unlock Ledger spoiler-term guard (Loophole L2)
    locked_spoiler_terms: list[str] = [
        str(t).strip() for t in (forbidden_spoiler_terms or ()) if str(t or '').strip()
    ]
    if isinstance(scene_card_body, dict) and isinstance(scene_card_body.get('forbidden_spoiler_terms'), list):
        for t in scene_card_body['forbidden_spoiler_terms']:
            ts = str(t or '').strip()
            if ts and ts not in locked_spoiler_terms:
                locked_spoiler_terms.append(ts)
    if store is not None and disclosure:
        try:
            from dataclasses import replace as _dc_rep_sl
            from nw.fact_ledger import collect_active_secret_locks
            _hd_sl = current_head(store, branch)
            _tgt_sl = _dc_rep_sl(_hd_sl, revision=revision) if revision is not None else _hd_sl
            _st_sl = revision_state(store, _tgt_sl)
            _vol_bodies = []
            for _sr in (_st_sl.get('settings') or ()):
                _cd = read_card(store, CardRef(_sr['card_id'], _sr['version']))
                if _cd.get('kind') == 'volume' and isinstance(_cd.get('body'), dict):
                    _vol_bodies.append(_cd['body'])
            if _vol_bodies:
                _sl_res = collect_active_secret_locks(_vol_bodies, int(disclosure[0]))
                for t in (_sl_res.get('forbidden_terms') or ()):
                    ts = str(t or '').strip()
                    if ts and ts not in locked_spoiler_terms:
                        locked_spoiler_terms.append(ts)
        except Exception:
            pass
    if stripped and locked_spoiler_terms:
        seen_leaked: set[str] = set()
        for term in locked_spoiler_terms:
            if len(term) < 2 or term in _COMMON_STOPWORDS or term in seen_leaked:
                continue
            pos = stripped.find(term)
            if pos >= 0:
                seen_leaked.add(term)
                issues.append(_issue(
                    'PRE_SPOILER_TERM_LEAK', 'pov_leak', 'hard',
                    f'正文提前泄露了未到解锁章的秘密禁词「{term}」（来自卷级秘密解锁台账/本章防剧透清单）。',
                    quote=_snippet(stripped, pos, pos + len(term)),
                    location=_paragraph_index_at(stripped, pos),
                    fix_hint=f'删除或改写涉及「{term}」的提前泄底句，仅保留当前章节允许角色感知的表层异常。',
                    overridable=True,
                    tier='review_required',
                ))

    # 3. AI-cliche, empirically calibrated AI-rhetoric & active voice_spec anti-drift bans
    active_bans: set[str] = set()
    if isinstance(voice_spec, dict) and voice_spec.get('enabled', True):
        knobs = voice_spec.get('knobs') if isinstance(voice_spec.get('knobs'), dict) else {}
        active_bans.update(str(x) for x in (knobs.get('anti_drift_bans') or ()) if x)

    cliche_matches: list[tuple[str, str, int, int]] = []
    if stripped:
        for cid, label, pat in _AI_CLICHE_PATTERNS:
            for m in pat.finditer(scan_text):
                cliche_matches.append((cid, label, m.start(), m.end()))
        if len(cliche_matches) >= 5:
            sample = '、'.join(dict.fromkeys(row[1] for row in cliche_matches[:4]))
            issues.append(_issue(
                'PRE_AI_CLICHE_OVERLOAD', 'voice_cliche', 'hard',
                f'单场命中 {len(cliche_matches)} 处高频 AI 腔/翻译腔套句（{sample}），触发写后自动打回重写阈值。',
                quote=_snippet(stripped, cliche_matches[0][2], cliche_matches[0][3]),
                location=_paragraph_index_at(stripped, cliche_matches[0][2]),
                fix_hint='删除“冷笑/瞳孔一缩/寒意顺脊背/空气凝固”等模板词，' + _FOUR_CHANNEL_FIX_HINT,
                overridable=True,
                tier='review_required',
            ))
        elif cliche_matches:
            for cid, label, s_pos, e_pos in cliche_matches[:3]:
                issues.append(_issue(
                    f'PRE_{cid.upper()}', 'voice_cliche', 'warning',
                    f'检测到 {label}。',
                    quote=_snippet(stripped, s_pos, e_pos),
                    location=_paragraph_index_at(stripped, s_pos),
                    fix_hint=_FOUR_CHANNEL_FIX_HINT,
                    overridable=True,
                    tier='advisory',
                ))

        _is_open_ch = bool(isinstance(scene_card_body, dict) and int(scene_card_body.get('chapter_index') or 0) == 1)
        _scan_empirical_ai_patterns(
            stripped, scan_text, narration_text, stats, issues,
            voice_spec=voice_spec, genre_ids=genre_ids, is_opening_chapter=_is_open_ch,
            canonical_names=canonical_names,
        )

        if 'no_modern_slang' in active_bans:
            if m := _MODERN_SLANG_RE.search(scan_text):
                issues.append(_issue(
                    'PRE_MODERN_SLANG_BAN', 'voice_cliche', 'hard',
                    f'违反语感禁令（禁现代网梗）：正文中出现「{stripped[m.start():m.end()]}」。',
                    quote=_snippet(stripped, m.start(), m.end()),
                    location=_paragraph_index_at(stripped, m.start()),
                    fix_hint='替换为符合本书时代与语体寄存器的自然表达。',
                    overridable=True,
                    tier='review_required',
                ))
        if 'no_narrator_preaching' in active_bans:
            if m := _PREACHING_RE.search(scan_text):
                issues.append(_issue(
                    'PRE_NARRATOR_PREACHING', 'voice_cliche', 'warning',
                    f'疑似违反语感禁令（禁旁白说教）：出现说教总结句「{stripped[m.start():m.end()]}」。',
                    quote=_snippet(stripped, m.start(), m.end()),
                    location=_paragraph_index_at(stripped, m.start()),
                    fix_hint='删除旁白升华总结，改写人物当下真实情绪或具体选择。',
                    overridable=True,
                    tier='advisory',
                ))
        if 'no_idiom_stacking' in active_bans:
            if m := _IDIOM_STACK_RE.search(scan_text):
                issues.append(_issue(
                    'PRE_IDIOM_STACKING', 'voice_cliche', 'warning',
                    '疑似违反语感禁令（禁四字成语堆砌）：检测到连续 4 个以上四字词排比。',
                    quote=_snippet(stripped, m.start(), m.end()),
                    location=_paragraph_index_at(stripped, m.start()),
                    fix_hint='拆成自然口语叙述和可感细节，避免空泛四字堆叠。',
                    overridable=True,
                    tier='advisory',
                ))
        if 'no_telegraph_chop' in active_bans:
            if m := _TELEGRAPH_CHOP_RE.search(scan_text):
                issues.append(_issue(
                    'PRE_TELEGRAPH_CHOP', 'voice_cliche', 'warning',
                    '疑似违反语感禁令（禁电报体碎短句）：检测到连续 4 句以上超短碎句排比。',
                    quote=_snippet(stripped, m.start(), m.end()),
                    location=_paragraph_index_at(stripped, m.start()),
                    fix_hint='按意思自然连贯说完，长短句交替。',
                    overridable=True,
                    tier='advisory',
                ))

        # Paragraph wall check (aligned with mobile vertical reading & 7-method paragraph separation)
        if stats['max_paragraph_chars'] > 240:
            issues.append(_issue(
                'PRE_PARAGRAPH_WALL', 'voice_cliche', 'warning',
                f'存在超长粘连段落墙（最长单段 {stats["max_paragraph_chars"]} 字，建议单段不超过 180–220 字以保持手机竖屏呼吸感）。',
                fix_hint='按七法分段（新地点单立短段定场、换镜头焦点换段、换行动主体换段、对话一人一轮、关键硬结果独句成段）切开空行。',
                overridable=True,
                tier='advisory',
            ))

    # 4. Zero-Token Outline-Copy Guard (Fusion G)
    eff_outline = (outline_text or '').strip()
    eff_anchors = list(verbatim_anchors or ())
    if not eff_outline and scene_card_body:
        card_out, card_anchors = extract_outline_text_from_scene_card(scene_card_body)
        eff_outline = card_out
        eff_anchors.extend(card_anchors)
    outline_copy_report: dict[str, Any] | None = None
    if stripped and eff_outline:
        outline_copy_report = check_outline_copy(
            stripped, eff_outline, extra_anchors=eff_anchors, min_han=outline_copy_min_han,
        )
        for hit in outline_copy_report['hits'][:3]:
            issues.append(_issue(
                'PRE_OUTLINE_COPY', 'outline_copy', 'warning',
                f'疑似逐字抄写章纲/场景卡原句（连续重合 {hit["han_length"]} 个汉字）。',
                quote=hit['draft_quote'],
                location=hit['draft_location'],
                fix_hint='将提纲概述拆成现场发生的对白、直接心理与具体推进，而非把纲要句子直接贴进正文。',
                overridable=True,
                tier='advisory',
            ))

    # 5. Canonical entity spelling guard (1-char near-miss detection)
    if stripped and canonical_names:
        for canon_name, cand, pos in _find_near_miss_typos(stripped, canonical_names):
            issues.append(_issue(
                'PRE_ENTITY_SPELLING_DRIFT', 'entity_spelling', 'warning',
                f'疑似人名/专名错字：「{cand}」（已批准设定名录为「{canon_name}」）。',
                quote=_snippet(stripped, pos, pos + len(cand)),
                location=_paragraph_index_at(stripped, pos),
                fix_hint=f'若指同一人物/专名，请统一更正为「{canon_name}」。',
                overridable=True,
                tier='advisory',
            ))

    # 5b. Zero-Token Self-Stated Count Auditor (Fusion O: catches "只有八个字：'十一字引文'" / list count bugs!)
    if stripped:
        _scan_self_stated_counts(stripped, issues)

    # 5c. Stage-A Deterministic Quality & Platform Guards (anachronism slang, realm whitelist,
    #     intra-sentence repeat, exclusive physical trait drift, publish-safe combat, strict word cap)
    if stripped:
        _scan_stage_a_quality_guards(
            stripped,
            scan_text,
            narration_text,
            stats,
            issues,
            store=store,
            branch=branch,
            revision=revision,
            canonical_names=canonical_names,
            genre_ids=genre_ids,
            allowed_realms=allowed_realms,
            exclusive_trait_owners=exclusive_trait_owners,
            max_chapter_words=max_chapter_words,
            publish_safe_combat=publish_safe_combat,
        )

    # 6. Optional word budget check via existing scene_length_feedback
    if store is not None and scene_id and manifest and stripped:
        try:
            length_issues = scene_length_feedback(store, scene_id, manifest, stripped)
        except Exception:
            length_issues = []
        for msg in length_issues:
            issues.append(_issue(
                'PRE_WORD_BUDGET', 'word_budget', 'warning',
                msg,
                fix_hint='按批准的章场篇幅预算补充场景展开或压缩冗余说明。',
                overridable=True,
                tier='advisory',
            ))

    blind_reader_report: dict[str, Any] = {'passed': True, 'blocking_count': 0, 'advisory_count': 0, 'issues': [], 'metrics': {}}
    _br_genres: list[str] = list(genre_ids) if genre_ids else []
    _br_pov_name = ''
    if store is not None:
        try:
            if scene_card_body is None and scene_id:
                _raw_sc_row = store.get('scene', scene_id)
                _raw_sc_obj = json.loads(_raw_sc_row.card_json) if _raw_sc_row and _raw_sc_row.card_json else None
                if isinstance(_raw_sc_obj, dict) and (_raw_sc_obj.get('pov') or _raw_sc_obj.get('narrative_person') or _raw_sc_obj.get('chapter_script')):
                    scene_card_body = _raw_sc_obj
                    if not pov_id and _raw_sc_obj.get('pov'):
                        pov_id = str(_raw_sc_obj['pov']).strip()
            if not _br_genres:
                from nw.project_card import project_card_reference, reference_genre_ids
                _pref = project_card_reference(store)
                if _pref:
                    _br_genres = list(reference_genre_ids(_pref) or ())
            if pov_id:
                _row_pov = store.connection.execute(
                    'SELECT body_json FROM cards WHERE card_id=? ORDER BY version DESC LIMIT 1',
                    (pov_id,),
                ).fetchone()
                if _row_pov and _row_pov[0]:
                    _br_pov_name = str(json.loads(_row_pov[0]).get('name') or '')
        except Exception:
            pass
    try:
        from nw.blind_reader_critic import run_blind_reader_regression_checks
        _br_np = str(scene_card_body.get('narrative_person') or '').strip().lower() if isinstance(scene_card_body, dict) else ''
        _br_scene_modes = tuple(
            str(r.get('scene_pov_mode') or '').strip().lower()
            for r in ((scene_card_body.get('chapter_script') or ()) if isinstance(scene_card_body, dict) else ())
            if isinstance(r, dict) and r.get('scene_pov_mode')
        )
        blind_reader_report = run_blind_reader_regression_checks(
            stripped,
            genre_ids=_br_genres or None,
            pov_name=_br_pov_name,
            source_names=tuple(canonical_names),
            narrative_person=_br_np,
            scene_pov_modes=_br_scene_modes,
        )
    except Exception:
        pass

    # Elevate deterministic blind-reader & Ring-4 hard regressions into `review_required` issues so
    # all V1–V8 physical rulers (rare chars, five shells of disguised explanation, zero-risk prop/travel bloat,
    # skipped high-risk escape, micro-expression telemetry, live time stamps & POV leaks) NEVER silently pass!
    from nw.first_principles_compiler import CANONICAL_BLIND_AND_RING_REVIEW_CODES
    _elevate_codes = (
        CANONICAL_BLIND_AND_RING_REVIEW_CODES - {'BLIND_EMPTY_SCENERY_OPENING'}
        if len(stripped) < 120
        else CANONICAL_BLIND_AND_RING_REVIEW_CODES
    )
    existing_codes = {str(r.get('code') or '') for r in issues}
    for brow in (blind_reader_report.get('issues') or ())[:16]:
        bcode = str(brow.get('code') or '')
        if bcode in _elevate_codes and bcode not in existing_codes and str(brow.get('severity') or '') in ('hard', 'review'):
            issues.append(_issue(
                bcode,
                'blind_reader_craft',
                'warning',
                str(brow.get('diagnosis') or bcode),
                location=f"第{brow.get('paragraph_index', 1)}段",
                quote=str(brow.get('excerpt') or '')[:80],
                fix_hint='按盲读回归诊断局部精修，保持其余健康段落不动。',
                overridable=True,
                tier='review_required',
            ))
            existing_codes.add(bcode)

    hard_count = sum(1 for row in issues if row['severity'] == 'hard')
    review_required_items = [row for row in issues if row.get('tier') == 'review_required']
    review_required_count = len(review_required_items)
    advisory_count = sum(1 for row in issues if row.get('tier') == 'advisory')
    warning_count = sum(1 for row in issues if row['severity'] != 'hard')

    if hard_count > 0:
        action = 'auto_rewrite'
    elif review_required_count > 0:
        action = 'review_required'
    elif warning_count > 0:
        action = 'warn_to_review'
    else:
        action = 'pass'

    handoff_lines: list[str] = []
    handed_codes: set[str] = set()
    if issues:
        # Prioritize hard & review_required issues first; cap low-priority advisory style nitpicks to 2
        # so the reviewer stays focused on story, fact consistency & genre payoff instead of micro-tics.
        priority_issues = [r for r in issues if r.get('severity') == 'hard' or r.get('tier') == 'review_required']
        advisory_issues = [r for r in issues if r not in priority_issues]
        selected_handoff = [*priority_issues[:6], *advisory_issues[:2]][:6]
        if selected_handoff:
            handoff_lines.append('【0-Token 写后机检线索（优先核实硬错与事实项，次要文风预警仅作参考、切勿为修小词毁掉好文气）】')
            for idx, row in enumerate(selected_handoff, start=1):
                handed_codes.add(str(row.get('code') or ''))
                sev = '硬错' if row['severity'] == 'hard' else ('须核验' if row.get('tier') == 'review_required' else '预警')
                loc = f'（{row["location"]}）' if row.get('location') else ''
                q = f'｜摘录：{row["quote"]}' if row.get('quote') else ''
                handoff_lines.append(f'{idx}. [{sev}/{row["category"]}]{loc} {row["message"]}{q}')
    blind_handoff = [row for row in blind_reader_report.get('issues', ())
                     if row.get('code') not in handed_codes and row.get('code') != 'BLIND_RARE_OBSCURE_CHARS']
    if blind_handoff:
        handoff_lines.append('【v8.0 盲读读者回归体检线索（专抓旁白解说/现在进行时碎动作/情绪标签/上帝视角越界/人景分离）】')
        for bidx, brow in enumerate(blind_handoff[:6], start=1):
            handoff_lines.append(
                f"{bidx}. [P{brow['paragraph_index']}/{brow['code']}] 「{brow['excerpt']}」→ {brow['diagnosis']}"
            )

    return {
        'passed': hard_count == 0 and review_required_count == 0,
        'action': action,
        'hard_count': hard_count,
        'review_required_count': review_required_count,
        'advisory_count': advisory_count,
        'warning_count': warning_count,
        'issues': issues,
        'review_required_items': review_required_items,
        'blind_reader_regressions': blind_reader_report,
        'pov_id': pov_id,
        'pov_secret_terms_checked': len(secret_terms | set(locked_spoiler_terms)),
        'locked_spoiler_terms_checked': len(locked_spoiler_terms),
        'canonical_names_checked': len(canonical_names),
        'style_whitelist_applied': len(eff_whitelist),
        'outline_copy': outline_copy_report,
        'metrics': stats,
        'review_handoff_note': '\n'.join(handoff_lines),
    }


_CN_SMALL_NUM: dict[str, int] = {
    '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10,
    '十一': 11, '十二': 12, '十三': 13, '十四': 14, '十五': 15, '十六': 16, '十七': 17, '十八': 18, '十九': 19, '二十': 20,
}
_STATED_CHAR_QUOTE_RE = re.compile(
    r'(?:只有|仅有|不过|写着|刻着|共|一共|短短)([一二两三四五六七八九十]{1,2}|\d{1,2})个?字[：:，,、\s]*[“「『"]([^”」』"\n]{1,60})[”」』"]'
)
_STATED_LIST_ITEMS_RE = re.compile(
    r'(?:有|摆着|放着|藏着|列出|分作|一共|共)([二两三四五六七八九十]|\d)([件样条个枚项种张本把])[^。\n：:]{0,10}[：:]([^。\n！？!?;；]{4,120})'
)


def _parse_small_cn_int(token: str) -> int | None:
    t = str(token or '').strip()
    if t.isdigit():
        val = int(t)
        return val if 1 <= val <= 30 else None
    return _CN_SMALL_NUM.get(t)


def _scan_self_stated_counts(stripped: str, issues: list[dict[str, Any]]) -> None:
    """Deterministically verify self-stated character counts and enumerated item counts in prose."""
    for m in _STATED_CHAR_QUOTE_RE.finditer(stripped):
        stated = _parse_small_cn_int(m.group(1))
        if stated is None:
            continue
        actual_chars = len(re.findall(r'[\u4e00-\u9fffA-Za-z0-9]', m.group(2)))
        if actual_chars > 0 and actual_chars != stated:
            issues.append(_issue(
                'PRE_SELF_STATED_CHAR_COUNT_MISMATCH', 'fact_consistency', 'hard',
                f'自报字数与引文实测不符：正文写「{m.group(1)}个字」，引文「{m.group(2)}」实测 {actual_chars} 字。',
                quote=_snippet(stripped, m.start(), m.end()),
                location=_paragraph_index_at(stripped, m.start()),
                fix_hint=f'将自报数字改为「{actual_chars}」字，或把引文精修为正好 {stated} 字。',
                overridable=True,
                tier='review_required',
            ))

    for m in _STATED_LIST_ITEMS_RE.finditer(stripped):
        stated = _parse_small_cn_int(m.group(1))
        if stated is None or stated < 2:
            continue
        body = m.group(3).strip()
        if '、' not in body:
            continue
        parts = [p.strip() for p in re.split(r'[、]|(?:以及|还有|和|与)', body) if p.strip()]
        if len(parts) >= 2 and len(parts) != stated:
            issues.append(_issue(
                'PRE_SELF_STATED_LIST_COUNT_MISMATCH', 'fact_consistency', 'warning',
                f'自报列举数量与实测不符：正文写「{m.group(1)}{m.group(2)}」，冒号后实列 {len(parts)} 项。',
                quote=_snippet(stripped, m.start(), m.end()),
                location=_paragraph_index_at(stripped, m.start()),
                fix_hint=f'核对列举项并使自报数量与实际列举项（{len(parts)} 项）严格一致。',
                overridable=True,
                tier='review_required',
            ))


_INTRA_SENT_IGNORE_PHRASES = frozenset({
    '这个时候', '那个时候', '与此同时', '就在这时', '一动不动', '不由分说', '不可思议',
})


_REALM_NON_PREFIX_CHARS = frozenset(
    '入出于在到进破跌跨踏临离处落陷置身全之的此这那为成有无已方才仍尚'
    '现显见铸练修打达至越高低上下大小前后内外新旧一二三四五六七八九十百千万半每各众诸'
)
_REALM_TIER_LIST_RE = re.compile(
    r'(?:境界|修炼|修为|武道|实力|阶位|等级|品阶)[^。！？\n"”]{0,18}'
    r'(?:分(?:为|作)?|依次为|共分|包括|有|：|:)\s*([^。！？\n"”]{4,140})'
)
_REALM_TIER_CHAIN_RE = re.compile(
    r'([\u4e00-\u9fff]{2}(?:（[^）]{1,10}）|\([^)]{1,10}\))?'
    r'(?:[、→\-－>到至][\u4e00-\u9fff]{2}(?:（[^）]{1,10}）|\([^)]{1,10}\))?){2,})'
    r'(?:[一二三四五六七八九十\d]?大?境|阶|重|层|体系)?'
)
_REALM_TIER_STOPWORDS = frozenset({
    '境界', '修为', '修炼', '实力', '等级', '阶位', '品阶', '大境', '小境', '六大', '七大', '八大', '九大',
    '五大', '四大', '三大', '初期', '中期', '后期', '巅峰', '圆满', '以上', '以下', '体系', '层次',
})


def _extract_declared_realms(blob: str) -> set[str]:
    """Extract declared realm tier names from world/outline cards (both bare lists and `*境` forms)."""
    out: set[str] = set()
    if not blob:
        return out
    # 1. Explicit enumerated tier chains (e.g. '修炼分凝气（九层）、开脉（九重）、筑基、金丹、元婴、化神六大境')
    list_segments: list[str] = [m.group(1) for m in _REALM_TIER_LIST_RE.finditer(blob)]
    for seg in list_segments:
        cleaned = re.sub(r'[（(][^）)]{1,12}[）)]', '', seg)
        # Keep only the enumeration part before any narrative clause separator
        cleaned = re.split(r'[；;]', cleaned, maxsplit=1)[0]
        parts = [p.strip() for p in re.split(r'[、,，→\-－>/｜|与和及]', cleaned) if p.strip()]
        if len(parts) < 2:
            continue
        tier_candidates: list[str] = []
        for raw_p in parts:
            p = re.sub(r'(?:等)?[一二三四五六七八九十\d]{0,2}大?(?:境(?:界)?|阶|重|层|体系).*$', '', raw_p).strip()
            if re.fullmatch(r'[\u4e00-\u9fff]{2}', p) and p not in _REALM_TIER_STOPWORDS:
                if f'{p}境' not in _NON_REALM_JING_WORDS and p[0] not in _REALM_NON_PREFIX_CHARS:
                    tier_candidates.append(f'{p}境')
        if len(tier_candidates) >= 2:
            out.update(tier_candidates)
    # 2. Explicit `*境` tokens with stricter non-realm prefix & compound-verb boundary guards
    for m in _REALM_TOKEN_RE.finditer(blob):
        tok = m.group(1)
        if tok in _NON_REALM_JING_WORDS or tok[-2:] in _NON_REALM_JING_WORDS or tok[0] in _REALM_NON_PREFIX_CHARS:
            continue
        prev_ch = blob[m.start() - 1] if m.start() > 0 else ''
        if prev_ch and f'{prev_ch}{tok[0]}' in ('兑现', '实现', '展现', '呈现', '显现', '发现', '出现', '铸脉', '炼脉', '通脉'):
            continue
        out.add(tok)
    return out


def _derive_store_stage_a_context(
    store: Store | None,
    *,
    branch: str = 'main',
    revision: int | None = None,
) -> tuple[set[str], set[str], dict[str, str]]:
    """Derive genre_ids, declared realm whitelist, and exclusive physical trait owners from store."""
    derived_genres: set[str] = set()
    declared_realms: set[str] = set()
    trait_holders: dict[str, set[str]] = {}
    if store is None:
        return derived_genres, declared_realms, {}
    try:
        from nw.project_card import project_card_reference, reference_genre_ids
        ref = project_card_reference(store)
        if ref:
            derived_genres.update(str(g).strip() for g in reference_genre_ids(ref) if str(g).strip())
    except Exception:
        pass
    try:
        from dataclasses import replace as _dc_replace
        from nw.story_models import CardRef
        head = current_head(store, branch)
        target_head = _dc_replace(head, revision=revision) if revision is not None else head
        st = revision_state(store, target_head)
        for ref_row in (st.get('settings') or ()):
            card = read_card(store, CardRef(ref_row['card_id'], ref_row['version']))
            body = card.get('body') if isinstance(card.get('body'), dict) else {}
            ckind = card.get('kind')
            if ckind in ('plot', 'world', 'book_outline'):
                blob = json.dumps(body, ensure_ascii=False)
                declared_realms.update(_extract_declared_realms(blob))
            elif ckind == 'character':
                cname = str(body.get('name') or '').strip()
                if not cname:
                    continue
                cblob = ' '.join(
                    str(body.get(k) or '')
                    for k in ('identity_and_appearance', 'memory_anchor', 'physical_state', 'public_persona', 'text')
                )
                for trait in _EXCLUSIVE_PHYSICAL_TRAITS:
                    if trait in cblob:
                        trait_holders.setdefault(trait, set()).add(cname)
    except Exception:
        pass
    exclusive_owners = {t: next(iter(owners)) for t, owners in trait_holders.items() if len(owners) == 1}
    # Only enforce auto-derived realm whitelist when at least 2 distinct realm tiers are declared
    if len(declared_realms) < 2:
        declared_realms = set()
    return derived_genres, declared_realms, exclusive_owners


_QUANTITY_NOUN_REPEAT_RE = re.compile(
    r'^[一二两三四五六七八九十几半每各][枚块株粒颗瓶滴张柄口根条道座处件层重阶斤两钱文贯]'
)


def _find_intra_sentence_repeat(sentence: str) -> str | None:
    """Return a >=4 Han-char clumsy repeated phrase in nearby clauses of a single sentence, or None."""
    if len(sentence) < 10:
        return None
    for length in (6, 5, 4):
        seen: dict[str, int] = {}
        for i in range(0, len(sentence) - length + 1):
            sub = sentence[i : i + length]
            if not re.fullmatch(r'[\u4e00-\u9fff]+', sub):
                continue
            if (len(set(sub)) <= 2 or sub in _INTRA_SENT_IGNORE_PHRASES
                    or _QUANTITY_NOUN_REPEAT_RE.match(sub)
                    or (i > 0 and _QUANTITY_NOUN_REPEAT_RE.match(sentence[i - 1 : i + 2]))
                    or (i >= 2 and _QUANTITY_NOUN_REPEAT_RE.match(sentence[i - 2 : i]))):
                continue
            prev = seen.get(sub)
            if prev is not None and i >= prev + length and (i - prev) <= 28:
                return sub
            seen[sub] = i
    return None


def _scan_stage_a_quality_guards(
    stripped: str,
    scan_text: str,
    narration_text: str,
    stats: dict[str, Any],
    issues: list[dict[str, Any]],
    *,
    store: Store | None = None,
    branch: str = 'main',
    revision: int | None = None,
    canonical_names: set[str] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    allowed_realms: list[str] | set[str] | tuple[str, ...] | None = None,
    exclusive_trait_owners: dict[str, str] | None = None,
    max_chapter_words: int | None = DEFAULT_STRICT_MAX_CHAPTER_WORDS,
    publish_safe_combat: bool = True,
) -> None:
    store_genres, store_realms, store_traits = _derive_store_stage_a_context(
        store, branch=branch, revision=revision,
    )
    eff_genres = {str(g).strip() for g in (genre_ids or ()) if str(g).strip()} or store_genres
    eff_realms = {str(r).strip() for r in (allowed_realms or ()) if str(r).strip()} if allowed_realms is not None else store_realms
    eff_traits = dict(exclusive_trait_owners) if exclusive_trait_owners is not None else store_traits

    # 1. Strict chapter word cap (2,500-3,500 target; > 3,800 triggers Step 6 compress/split)
    if max_chapter_words is not None and int(max_chapter_words) > 0:
        total_w = int(stats.get('cjk_words') or count_words(stripped))
        if total_w > int(max_chapter_words):
            issues.append(_issue(
                'PRE_CHAPTER_OVERSIZED', 'word_budget', 'warning',
                f'本章代码实测字数为 {total_w} 字，超过单章严格上限 {int(max_chapter_words)} 字（建议控制在 2,500–3,500 字）。',
                fix_hint='请在第 6 步压缩冗余过渡/重复描写，或在自然钩子处拆分为两章。',
                overridable=True,
                tier='review_required',
            ))

    # 2. Platform publish-safe combat guard (default ON; preserves crisp lethal martial action)
    if publish_safe_combat:
        for m in list(_PLATFORM_GORE_RE.finditer(scan_text))[:3]:
            issues.append(_issue(
                'PRE_PLATFORM_GORE_GUARD', 'platform_safety', 'warning',
                f'检测到可能触发平台卡审或模型安全拒答的低俗/过激猎奇词「{stripped[m.start():m.end()]}」。',
                quote=_snippet(stripped, m.start(), m.end()),
                location=_paragraph_index_at(stripped, m.start()),
                fix_hint='保留拳拳到肉与狠辣搏杀张力，替换为干净利落的高武/仙侠动作描写（符合主流网文平台过审标准）。',
                overridable=True,
                tier='review_required',
            ))

    # 3. Genre-aware modern/industrial anachronism slang guard
    is_ancient_or_fantasy = bool(
        eff_genres
        and not (eff_genres & _MODERN_EXEMPT_GENRES)
        and any(
            g in _ANACHRONISM_GENRES or g.startswith(('SUB_XUANHUAN', 'SUB_XIANXIA', 'SUB_WUXIA', 'SUB_LISHI', 'SUB_QIHUAN'))
            for g in eff_genres
        )
    )
    if is_ancient_or_fantasy:
        no_panel = _SYSTEM_PANEL_RE.sub(lambda m: ' ' * (m.end() - m.start()), scan_text)
        for m in list(_ANACHRONISM_SLANG_RE.finditer(no_panel))[:3]:
            issues.append(_issue(
                'PRE_ANACHRONISM_SLANG', 'voice_cliche', 'warning',
                f'非现代/科幻题材正文中出现出戏热梗或现代工业词「{stripped[m.start():m.end()]}」。',
                quote=_snippet(stripped, m.start(), m.end()),
                location=_paragraph_index_at(stripped, m.start()),
                fix_hint='替换为符合本书时代与题材语感的自然表达（如用“刹那/重闸/铁钳”替代“零帧/液压”）。',
                overridable=True,
                tier='review_required',
            ))

    # 4. Declared realm-tier whitelist check (prevents stray '通脉境' outside book's tier list)
    if eff_realms:
        flagged_realms: set[str] = set()
        _non_realm_prefixes = frozenset('入出于在到进破跌跨踏临离处落陷置身全之的此这那为成有无已方才仍尚')
        for m in _REALM_TOKEN_RE.finditer(scan_text):
            tok = m.group(1)
            if (
                tok in _NON_REALM_JING_WORDS
                or tok[-2:] in _NON_REALM_JING_WORDS
                or tok[0] in _non_realm_prefixes
                or tok in eff_realms
                or tok in flagged_realms
            ):
                continue
            flagged_realms.add(tok)
            issues.append(_issue(
                'PRE_UNDEFINED_REALM', 'fact_consistency', 'warning',
                f'正文出现未在书纲/世界卡境界体系中声明的境界词「{tok}」（已声明体系：{sorted(eff_realms)[:6]}）。',
                quote=_snippet(stripped, m.start(), m.end()),
                location=_paragraph_index_at(stripped, m.start()),
                fix_hint='替换为本书已锁定境界体系中的对应阶位名称，保持全书战力标尺统一。',
                overridable=True,
                tier='review_required',
            ))
            if len(flagged_realms) >= 3:
                break
        if len(flagged_realms) < 3:
            realm_prefixes = {r[:2] for r in eff_realms if len(r) >= 2}
            for m in _STRAY_XIANXIA_TIER_RE.finditer(scan_text):
                tok = m.group(1)
                if len(tok) < 3 or tok[:2] in realm_prefixes or tok in flagged_realms:
                    continue
                flagged_realms.add(tok)
                issues.append(_issue(
                    'PRE_UNDEFINED_REALM', 'fact_consistency', 'warning',
                    f'正文出现未在书纲/世界卡境界体系中声明的境界词「{tok}」（已声明体系：{sorted(eff_realms)[:6]}）。',
                    quote=_snippet(stripped, m.start(), m.end()),
                    location=_paragraph_index_at(stripped, m.start()),
                    fix_hint='替换为本书已锁定境界体系中的对应阶位名称，保持全书战力标尺统一。',
                    overridable=True,
                    tier='review_required',
                ))
                if len(flagged_realms) >= 3:
                    break

    # 5. Intra-sentence phrase duplication guard (>=4 Han chars repeated in the same sentence)
    rep_hits = 0
    for m in re.finditer(r'[^。！？!?\n]{10,}', narration_text):
        sent = m.group(0)
        dup = _find_intra_sentence_repeat(sent)
        if dup:
            issues.append(_issue(
                'PRE_INTRA_SENTENCE_REPEAT', 'voice_cliche', 'warning',
                f'同一句内重复出现短语「{dup}」，语感啰嗦。',
                quote=_snippet(stripped, m.start(), m.end()),
                location=_paragraph_index_at(stripped, m.start()),
                fix_hint=f'保留一处「{dup}」，将重复的另一处删去或换用更精准的描写。',
                overridable=True,
                tier='review_required',
            ))
            rep_hits += 1
            if rep_hits >= 3:
                break

    # 6. Cross-chapter exclusive physical trait ownership drift (e.g. '独眼' drifting from 老姜头 to 赵莽)
    if eff_traits and canonical_names:
        other_names = {n for n in canonical_names if len(n) >= 2}
        _kinship_before_trait = ('父亲', '老父', '老爹', '生父', '母亲', '师父', '恩师', '儿子', '女儿', '兄长', '大哥', '义父')
        _causal_harm_verbs = ('构陷', '打断', '震断', '砍断', '废去', '废掉', '刺瞎', '弄瞎', '害得', '逼得')
        for trait, owner in eff_traits.items():
            for m in re.finditer(re.escape(trait), scan_text):
                left_win = scan_text[max(0, m.start() - 24) : m.start()]
                wide_win = scan_text[max(0, m.start() - 28) : min(len(scan_text), m.end() + 12)]
                if owner in wide_win:
                    continue
                if any(k in left_win[-6:] for k in _kinship_before_trait):
                    continue
                wrong_person = next((nm for nm in other_names if nm != owner and nm in left_win), None)
                if wrong_person:
                    after_wrong = left_win.split(wrong_person, 1)[-1]
                    if any(v in after_wrong for v in _causal_harm_verbs):
                        continue
                    issues.append(_issue(
                        'PRE_FEATURE_TRAIT_DRIFT', 'fact_consistency', 'warning',
                        f'疑似角色专属体貌特征串人：「{trait}」在设定中仅属「{owner}」，此处却紧邻「{wrong_person}」。',
                        quote=_snippet(stripped, m.start(), m.end()),
                        location=_paragraph_index_at(stripped, m.start()),
                        fix_hint=f'核对此处人物是否为「{wrong_person}」，若是则删去或替换为「{wrong_person}」本人的外貌特征。',
                        overridable=True,
                        tier='review_required',
                    ))
                    break


def format_pre_review_rewrite_feedback(report: dict[str, Any]) -> str:
    """Format hard/review_required pre-review failures into an actionable Step 15 rewrite note."""
    target_items = [
        row for row in (report.get('issues') or ())
        if row.get('severity') in ('hard', 'review_required')
    ]
    if not target_items:
        return ''
    lines = ['写后机检发现以下必须修正的硬问题，请在保持剧情、POV边界与已批准设定不变的前提下原地重写修正：']
    for idx, row in enumerate(target_items[:6], start=1):
        loc = f'[{row["location"]}] ' if row.get('location') else ''
        lines.append(f'{idx}. {loc}{row["message"]} → 修法：{row["fix_hint"]}')
    return '\n'.join(lines)

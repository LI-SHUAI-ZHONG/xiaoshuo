"""v8.0 Blind-Reader Regression Critic & Zero-Outline Experience Auditor.

Why a Blind-Reader Critic is required alongside Fact-Ledger Verification:
- Traditional Step 6 reviewers receive the 4B outline AND the draft prose, creating severe
  confirmation bias: when prose robotically recites/explains the outline, the outline-aware
  reviewer sees every bullet checked off and rubber-stamps `PASS_UNTOUCHED`.
- A real paying reader NEVER reads the outline. This module provides:
  1. `run_blind_reader_regression_checks(...)`: deterministic 0-token regression checks covering
     the exact recurring reading-experience defects (narrator plot/price/countdown exposition,
     live-time micro-choreography clutter, emotion-label/telemetry clichés, omniscient offscreen
     leaks, empty-scenery opening separation, gloomy/rare diction drift on bright genres, and
     fixed-template mechanical politeness).
  2. `build_blind_reader_review_messages(...)`: constructs a TRUE blind-reader LLM review prompt
     containing ONLY `prev_chapter_tail` + `draft_prose` + `pov_name` + genre diction anchor
     (ZERO 4B outline, ZERO book synopsis, ZERO author design doc) to catch real reader friction
     and produce surgical local-patch anchors.
"""
from __future__ import annotations

import re
from typing import Any


# 1. Narrator/author explaining plot, market prices, deadlines, or world rules to the reader
_NARRATOR_EXPOSITION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('narrator_price_or_value_lecture', re.compile(
        r'(?:黑市价|坊市价|市面上)[^\n。！？]{0,12}(?:抵得上|足够|堪比|价值|值[一二三四五六七八九十两百千])'
    )),
    ('narrator_deadline_broadcast', re.compile(
        r'(?:距离|距)[^\n。！？]{1,18}(?:只剩|还有|不过)[一二三四五六七八九十两\d]+[日天个]?月?'
    )),
    ('narrator_backstory_rule_lecture', re.compile(
        r'(?:照着这条老路|按(?:宗门|家族|外坊|大炎|局里)?规矩|殊不知|要知道|所谓[^，。！？]{2,10}(?:正是|便是|就是))'
    )),
    ('narrator_motive_explanation', re.compile(
        r'(?:这一招分明是想|他故意[^，。！？]{1,16}(?:就是|正是|好让|好坐实)|表面上[^，。！？]{2,14}实则心里)'
    )),
)

# 2. Live-time fillers & over-granular present-tense micro-choreography
_PRESENT_CLUTTER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('live_time_step_in', re.compile(r'(?:刚踏进|才刚踏入|刚刚走进|刚一迈进)')),
    ('time_filler_sigh', re.compile(r'(?:叹了叹气|轻轻叹了口气|长长吐出一口浊气|无奈地叹了口气)')),
    ('micro_choreography_chain', re.compile(
        r'(?:先把[^，。！？]{2,14}(?:靠定|放稳|搁定|搁稳)[^。！？]{0,20}(?:拍掉|拍净|掸去|理了理)[^。！？]{0,16}(?:这才|才缓缓)(?:转身|抬头|开口))'
    )),
)

# 3. Banned flat emotion labels & narrator facial/tone telemetry clichés (V6)
_EMOTION_TELEMETRY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('tone_smile_telemetry', re.compile(
        r'(?:面上仍维持(?:着)?[^，。！？]{0,6}笑|语声(?:却)?(?:沉稳|冷|柔和|淡)了几分|语气(?:沉稳|冷|淡|缓)了(?:一分|几分)|'
        r'嘴角(?:极轻地)?扬起一丝兴味|心里暗暗记下|神色平和地|眼中闪过一丝(?:赞许|惊异|寒芒|精光)|眼底掠过(?:一丝|一抹))'
    )),
    ('facial_fraction_telemetry', re.compile(
        r'(?:(?:脸色|面色|神色|眉色)(?:微|略|陡然|瞬间)?(?:沉|冷|紧|变|暗|缓)了(?:一分|几分|半分)|'
        r'(?:脸皮|眼皮|眉心)(?:微微|略微|极轻地)?(?:一紧|一抽|一跳)|眉间略带倦意)'
    )),
)

# 3b. Disguised eye-scan card-checking explanation & nameless crowd loudspeaker commentary (V1-C, V1-D, V7)
_DISGUISED_EYE_SCAN_RE = re.compile(
    r'(?:多看了[他她][一两]眼[，,]?\s*(?:视线|目光)(?:扫过|落在|掠过)[他她][^。！？\n]{1,18}(?:疤|茧|胎记|印记)|'
    r'(?:视线|目光)特意(?:扫过|落在)[他她][^。！？\n]{1,18}(?:旧烫疤|伤疤|疤痕|旧伤))'
)
_NAMELESS_CROWD_COMMENTARY_RE = re.compile(
    r'(?:(?:人群里|人群中|场边|台下|四周)?有人(?:脱口)?(?:低呼|惊呼|失声叫道|倒吸一口凉气)[：:，“「])'
)
_COMBAT_OPPONENT_MIND_HOP_RE = re.compile(
    r'(?:(?:那黑衣人|对手|敌修|恶汉|刀客)(?:心中|心底)(?:大骇|暗惊|一凛|暗骂一声|盘算着))'
)
_POV_SELF_EXTERNAL_CAMERA_RE = re.compile(
    r'(?:(?:眼里|眼中|眸中|眼底)(?:渐渐|慢慢|一点点|顿时)?(?:亮了起来|亮起来|亮了三分|泛起一丝|闪过一丝|掠过一丝|浮出几分)|'
    r'(?:嘴角|唇角)(?:微微|极轻地)?(?:扬起|勾起|弯起)(?:一丝|一抹|几分)|'
    r'(?:脸上|面上)(?:浮出|露出)(?:几分|一丝)(?:沉静|得意|笃定|玩味|冷意))'
)

# 4. Omniscient offscreen declarations bypassing POV perception
_OMNISCIENT_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('omniscient_offscreen_gone', re.compile(r'(?:早趁乱[^，。！？]{0,10}(?:窜|跑|逃)没了影|早已经不见踪影)')),
    ('omniscient_enemy_inner', re.compile(r'(?:见状又听见|心中暗道一声不好|暗骂一声心知不妙)')),
    ('omniscient_unseen_sleeve_grip', re.compile(r'袖中[^，。！？]{1,10}无声(?:捏住|攥紧|掐紧)')),
)

# 5. Mechanical repetitive politeness formula stacking
_POLITE_TEMPLATE_RE = re.compile(r'(?:冒昧问一句|冒昧打听一句|顺道问一句|既如此|全凭[^，。！？]{1,6}自己拿主意|全凭[^，。！？]{1,6}定夺)')

# 6. Gloomy / rare / awkward diction drift on bright-diction genres
_BRIGHT_GENRE_IDS = frozenset({
    'GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_GAOWU', 'GENRE_WUXIA', 'GENRE_QIHUAN',
    'GENRE_QINGXIAOSHUO', 'GENRE_ERCIYUAN', 'GENRE_QINGCHUN', 'GENRE_TIYU',
})
_GLOOMY_RARE_RE = re.compile(r'(?:黑黢黢|阴森|惨白|绝望|死寂|压抑|踟蹰|嶙峋|蓦地|兀自|登时|旋即|阴鸷|诡谲|晦暗)')

# 7. POV autonomous solo thought signals (positive check — ensures protagonist thinks for themselves!)
_POV_THINKING_SIGNALS_RE = re.compile(
    r'(?:想起|算过|盘算|掂量|估摸|寻思|默算|比对|对比|想起家里|不对劲|蹊跷|怎么才|若把|若是|只要|'
    r'莫说|反观|实则是|想定|总不能|迟早|指望不上|这一回|先留|先摸清|先在|试过|验过|盯着|心里有数|暗忖|念头)'
)

# 8. Human action/presence markers for checking opening paragraph scene-vs-character separation
_HUMAN_PRESENCE_RE = re.compile(
    r'(?:[他她我]|说道|问道|开口|伸手|抬眼|低头|盘膝|站定|坐着|蹲在|推开|拎起|收掌|握着|敲了|走上|看着|看向|递出|递给|按住|咽下|抽回|睁开眼|咬牙|转身|跨出|拎着|揣好|端着|端起|顺手|翻开|合上|刷开|拿起|把[^，。！？]{1,12}[放按搁排取拿提挪递推拉倒])'
)


def _split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r'\n\s*\n|\n', str(text or '').strip()) if p.strip()]


def run_blind_reader_regression_checks(
    text: str,
    *,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    pov_name: str = '',
    source_names: tuple[str, ...] = (),
    narrative_person: str = '',
    scene_pov_modes: tuple[str, ...] | list[str] = (),
) -> dict[str, Any]:
    """Run deterministic 0-token blind-reader regression audit covering the 10 recurring prose failures.

    Returns:
        {
          'passed': bool,
          'blocking_count': int,
          'advisory_count': int,
          'issues': [{'code', 'severity', 'paragraph_index', 'excerpt', 'diagnosis'}],
          'metrics': {...}
        }
    """
    raw = str(text or '').strip()
    paras = _split_paragraphs(raw)
    issues: list[dict[str, Any]] = []

    def _add(code: str, severity: str, pidx: int, excerpt: str, diagnosis: str) -> None:
        issues.append({
            'code': code,
            'severity': severity,
            'paragraph_index': pidx,
            'excerpt': excerpt[:80],
            'diagnosis': diagnosis,
        })

    # Skip markdown title line if paragraph 0 is a heading like `# 第1章`
    body_start = 1 if (paras and re.match(r'^(?:#+\s*)?第[一二三四五六七八九十百千万零两\d]+[章回节]', paras[0])) else 0
    spoken_span_re = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』')

    for idx in range(body_start, len(paras)):
        p = paras[idx]
        # Strip spoken dialogue spans when checking for NARRATOR exposition so characters
        # speaking active clan rules / prices in live dialogue are never misflagged as narrator lectures!
        narration_only = spoken_span_re.sub(' ', p)
        for subcode, rx in _NARRATOR_EXPOSITION_PATTERNS:
            m = rx.search(narration_only)
            if m:
                _add(
                    'BLIND_NARRATOR_EXPOSITION',
                    'advisory',
                    idx,
                    narration_only[max(0, m.start() - 10): min(len(narration_only), m.end() + 26)].strip(),
                    f'核对这个叙述与前文是否重复（{subcode}）。首次交代的事实或人物自己的判断可直接叙述。',
                )
        for subcode, rx in _PRESENT_CLUTTER_PATTERNS:
            m = rx.search(p)
            if m:
                _add(
                    'BLIND_PRESENT_TENSE_CLUTTER',
                    'advisory',
                    idx,
                    p[max(0, m.start() - 8): min(len(p), m.end() + 24)],
                    f'核对此处动作是否又交代了一次相同意思（{subcode}）；如有情绪或节奏作用则保留。',
                )
        for subcode, rx in _EMOTION_TELEMETRY_PATTERNS:
            m = rx.search(p)
            if m:
                _add(
                    'BLIND_EMOTION_LABEL_OR_TELEMETRY',
                    'advisory',
                    idx,
                    p[max(0, m.start() - 8): min(len(p), m.end() + 24)],
                    f'核对神态、声音与前后文是否重复表现同一情绪（{subcode}）；动作、感受与直叙可各有作用。',
                )
        _allow_omni = (
            str(narrative_person or '').strip().lower() == 'third_omniscient'
            or any(str(m or '').strip().lower() in ('third_omniscient', 'secondary_pov_cut') for m in (scene_pov_modes or ()))
        )
        if not _allow_omni:
            for subcode, rx in _OMNISCIENT_LEAK_PATTERNS:
                m = rx.search(p)
                if m:
                    _add(
                        'BLIND_OMNISCIENT_POV_LEAK',
                        'review',
                        idx,
                        p[max(0, m.start() - 8): min(len(p), m.end() + 24)],
                        f'疑似上帝视角越界宣布主角未亲眼看到的动静或敌方内心（{subcode}），须改为由主角眼耳现场观察发现。',
                    )
        if m := _DISGUISED_EYE_SCAN_RE.search(narration_only):
            _add(
                'BLIND_DISGUISED_EYE_SCAN_EXPLANATION',
                'review',
                idx,
                narration_only[max(0, m.start() - 4): min(len(narration_only), m.end() + 22)].strip(),
                '借“多看了他一眼，视线扫过旧疤/印记”替人物卡静态设定画重点，属于变相解释词，应删去刻意扫视，靠实打实的对白与行动立住人物。',
            )
        if m := _NAMELESS_CROWD_COMMENTARY_RE.search(p):
            _add(
                'BLIND_NAMELESS_CROWD_COMMENTARY',
                'review',
                idx,
                p[max(0, m.start() - 4): min(len(p), m.end() + 34)],
                '借无名路人“有人脱口低呼/惊呼”充当作者嘴替解说成色或局势，应删去无名惊呼，改由具名关键人物的实质反应与裁决体现。',
            )
        if m := _COMBAT_OPPONENT_MIND_HOP_RE.search(narration_only):
            _add(
                'BLIND_COMBAT_OPPONENT_MIND_HOP',
                'review',
                idx,
                narration_only[max(0, m.start() - 4): min(len(narration_only), m.end() + 24)].strip(),
                '交手过程中越界切入对手内心想法，破坏主角对战视角紧迫感，应锁死视角人物可感知的招式力道与破绽。',
            )
        if pov_name:
            if m := _POV_SELF_EXTERNAL_CAMERA_RE.search(narration_only):
                prefix = narration_only[max(0, m.start() - 36): m.start()]
                if pov_name in prefix or re.search(r'(?:^|[，。！？\s])[他她](?:[^，。！？]{0,18})$', prefix):
                    _add(
                        'BLIND_EXTERNAL_POV_SELF_CAMERA',
                        'advisory',
                        idx,
                        narration_only[max(0, m.start() - 12): min(len(narration_only), m.end() + 12)].strip(),
                        '疑似外置摄影机拍视角人物自己看不见的眼神/神态（如“眼里渐渐亮起来”），破坏代入感；建议删去外貌播报，改由人物当下的念头或顺势而起的下一步动作直接推出去。',
                    )

    # Check unmarked same-paragraph person drift (allows legal *** separated first_insert/second_insert scenes)
    try:
        from nw.director_lens import check_same_paragraph_person_drift
        for drift_row in check_same_paragraph_person_drift(raw, narrative_person=narrative_person, pov_name=pov_name):
            _add(
                drift_row['code'],
                drift_row['severity'],
                drift_row['paragraph_index'],
                drift_row['excerpt'],
                drift_row['diagnosis'],
            )
    except Exception:
        pass

    # Check opening paragraph scene-vs-character separation:
    # Explicitly WELCOME crisp standalone location-anchoring short paragraphs (6–74 chars, e.g. "外门丹坪，青石长案前早已排起长队。");
    # ONLY flag bloated >=75-char empty weather/furniture scenery walls devoid of any human presence!
    if body_start < len(paras):
        first_p = paras[body_start]
        has_pov_ref = bool(pov_name and pov_name in first_p)
        if len(first_p) >= 75 and not has_pov_ref and not _HUMAN_PRESENCE_RE.search(first_p):
            _add(
                'BLIND_EMPTY_SCENERY_OPENING',
                'review',
                body_start,
                first_p[:72],
                '开篇首段堆砌超长空景却无活人气息；宜改为一句精炼地点短段独立定场，下一段直接切入人物正在做的事。',
            )

    # Check mechanical polite cliché stacking
    polite_hits = _POLITE_TEMPLATE_RE.findall(raw)
    if len(polite_hits) >= 2:
        _add(
            'BLIND_MECHANICAL_POLITE_CLICHE',
            'review',
            body_start,
            ' / '.join(polite_hits[:4]),
            '出现重复的固定客套模板词（如“冒昧问一句/既如此/全凭自己拿主意”），应随角色性格与流派自然分流礼数。',
        )

    # Check rare / obscure / non-GB2312-Level-1 characters & archaic earthly-branch hours
    from nw.genre_kb_bridge import detect_rare_obscure_chars
    rare_rep = detect_rare_obscure_chars(raw, genre_ids=genre_ids)
    name_chars = set(''.join([pov_name, *source_names]))
    uncommon = [ch for ch in rare_rep['rare_chars'] if ch not in name_chars]
    if uncommon:
        _add(
            'BLIND_RARE_OBSCURE_CHARS',
            'advisory',
            body_start,
            '、'.join(uncommon[:10]),
            '普通用字的字表提示，仅在上下文中确实妨碍理解时考虑改写。保留专名、准确动作与人物本来会用的词。',
        )
    if rare_rep['archaic_hours']:
        _add(
            'BLIND_RARE_OBSCURE_CHARS',
            'advisory',
            body_start,
            '、'.join(rare_rep['archaic_hours'][:6]),
            f"出现冷僻地支时辰词（{'、'.join(rare_rep['archaic_hours'][:6])}），宜改用清晨、上午、午后、傍晚等顺口时间词。",
        )

    # Check gloomy / rare / awkward diction drift on bright-diction genres
    gset = {str(g or '').strip().upper() for g in (genre_ids or ())}
    gloomy_hits = _GLOOMY_RARE_RE.findall(raw)
    if (not gset or bool(gset & _BRIGHT_GENRE_IDS)) and len(gloomy_hits) >= 3:
        _add(
            'BLIND_GLOOMY_RARE_DICTION_CLUSTER',
            'advisory',
            body_start,
            '、'.join(dict.fromkeys(gloomy_hits))[:60],
            f'清亮题材中连续出现 {len(gloomy_hits)} 处闷重/生僻/拗口词，建议换成清亮顺口的常见实词。',
        )

    # Ring 4 structural checks (stand-up-must-speak, hollow adjective/dragged result, talk-while-acting,
    # passive look without response, post-fact explanation tail, and zero-risk chore housework bloat)
    from nw.five_ring_engine import audit_ring4_crispness_and_dialogue
    for r4 in audit_ring4_crispness_and_dialogue(raw):
        _add(
            r4['code'],
            r4['severity'],
            r4['paragraph_index'],
            r4['excerpt'],
            r4['diagnosis'],
        )

    cjk_len = len(re.findall(r'[\u4e00-\u9fff]', raw))
    pov_mind_hits = len(_POV_THINKING_SIGNALS_RE.findall(raw))

    review_cnt = sum(1 for x in issues if x['severity'] == 'review')
    adv_cnt = sum(1 for x in issues if x['severity'] == 'advisory')
    return {
        'passed': review_cnt == 0,
        'blocking_count': review_cnt,
        'advisory_count': adv_cnt,
        'issues': issues,
        'metrics': {
            'cjk_chars': cjk_len,
            'paragraphs': len(paras),
            'pov_mind_signals': pov_mind_hits,
            'gloomy_rare_hits': len(gloomy_hits),
            'polite_template_hits': len(polite_hits),
        },
    }


BLIND_READER_SYSTEM_PROMPT = (
    '你是一位极挑剔、经验老道的付费网文读者体验官。你**不看大纲、不看设定说明书**，只凭手头这章正文判断真实阅读观感。\n'
    '请像挑剔的老读者一样逐段盲读，**只抓真正让人出戏、拖慢节奏或露 AI 味的真硬伤（最多 5 处；本身流畅自然的段落一字不动）**：\n'
    '1. `narrator_exposition`：后一句是否只替读者重说已明白的事？指出前后原句。事实或感受第一次出现时可以直说。\n'
    '2. `present_clutter_or_skip_break`：连续动作是在加深感受、交代必要经过，还是反复交代同一个结果？\n'
    '3. `pov_sensory_or_camera_error`：按本章已建立的视角，读者能否辨清什么是亲历，什么是人物的猜测？\n'
    '4. `low_iq_or_contrived_cast`：按场中已经写明的关系，这个人说话和办事是否说得通？沉默或直说都可能合适。\n'
    '5. `diction_or_missing_drive`：只有具体句子妨碍理解、破坏已建立的人物声音或叙述口吻时才提出来。\n'
    '若整章读来通透抓人、代入感稳、无明显出戏硬伤，直接输出 `verdict:"PASS_UNTOUCHED"` 与 `issues:[]`！\n'
    '只输出严格合法 JSON：{"verdict":"PASS_UNTOUCHED|NEEDS_SURGICAL_FIX","reader_verdict_summary":"两句真实读者感受",'
    '"issues":[{"flaw_type":"","paragraph_index":0,"excerpt_anchor":"15-50字原文子串","diagnosis":"","surgical_hint":"不破坏周边文气的局部改法"}]}。'
)


def build_blind_reader_review_messages(
    draft_text: str,
    *,
    pov_name: str = '',
    prev_prose: str = '',
    genre_label: str = '',
    diction_cue: str = '',
    regression_report: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Build a TRUE zero-outline Blind-Reader review prompt (immune to outline-confirmation bias)."""
    parts: list[str] = []
    if genre_label:
        parts.append(f'【题材频道】{genre_label}')
    if pov_name:
        parts.append(f'【主视角人物】{pov_name}')
    if diction_cue:
        parts.append(f'【本流派用字手感参考】{diction_cue[:180]}')
    if prev_prose and str(prev_prose).strip():
        parts.append('【上一章尾段（仅用于检查衔接是否自然）】\n' + str(prev_prose).strip()[-600:])
    if regression_report and regression_report.get('issues'):
        hint_lines = [
            f"- P{it['paragraph_index']} [{it['code']}] 「{it['excerpt']}」：{it['diagnosis']}"
            for it in (regression_report.get('issues') or ())[:8]
        ]
        parts.append('【0-Token 回归线索（供核实，误报可忽略，真出戏则纳入外科修改）】\n' + '\n'.join(hint_lines))
    parts.append('【待盲读审验的正文（无大纲剧透，请纯粹站在挑剔付费读者视角判断）】\n' + str(draft_text or '').strip())
    return [
        {'role': 'system', 'content': BLIND_READER_SYSTEM_PROMPT},
        {'role': 'user', 'content': '\n\n'.join(parts)},
    ]

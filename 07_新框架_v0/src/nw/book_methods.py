"""Story questions derived from the atomic playbooks, without their sample episode sequences."""
from __future__ import annotations


# Use the playbook IDs, never infer a genre from a convenient word in the brief.
# These project the underlying way a trope develops, leaving the events to 1B.
DEVELOPMENT = {
    'TR_SHENGJI': '想想眼下哪件事还做不到。怎样练、怎样悟或怎样争取条件才够得着？跨过这道坎后，哪些事能由自己做主了？',
    'TR_FANREN': '一个本钱和见识都有限的人，靠什么长期积累？同一份难得的资源，用在今天与留到将来各有何价值？',
    'TR_NIXI': '看轻他的人原来凭什么占上风？当他亲手改变了其中一个条件，谁往后不得不重新对待他？',
    'TR_FEICHAI': '公认的短处在什么条件下判断得准，又会漏掉什么长处？让成长真正改变从前被挡住的路。',
    'TR_WUDI': '胜负已有把握，读者仍想看他怎么处理什么事？他一出手，别人原本以为的局面会怎样变化？',
    'TR_GOUDAO': '藏拙能换来哪种长期优势？什么机会值得他冒暴露的风险，靠准备又能做到哪一步？',
    'TR_MAJIA': '分开各方见过的证据和他们据此相信的身份。名声越大，怎样既带来便利又改变公开身份的分量？',
    'TR_DANVZHU': '她要自己决定哪件事？当她具备独立作决定的本事与条件，周围人的选择怎样随之改变？',
    'TR_TIANFU': '常人如何识别天赋，容易漏掉哪种用法？持有者怎样发现、练熟、用在原先无解的地方？',
    'TR_XUEMAI': '传承带来哪些原本得不到的本事和牵连？拥有者能凭自己的理解把它发展到哪一步？',
    'TR_XITONG': '想清得到帮助的条件和回报用途。面对同一种奖励，什么判断能使人的选择产生不同结果？',
    'TR_QIANDAO': '积累的回报平日改变什么？到真正要用时，长期积累能使角色从容办到哪件事？',
    'TR_MONI': '一次试错究竟能带回什么？改变一项条件后，哪些结论还可信，哪些得亲自验证？',
    'TR_WUXIAN': '不同环境轮流考验什么？选能留到下一段的本领、经验或关系，让再次选择发生变化。',
    'TR_GUITAN': '人们依据哪些迹象相信某条说法？什么能被亲历证实，代价在哪里，证据之间为何看似矛盾？',
    'TR_YUSHOU': '双方各有怎样的本领和性情？一次培养选择能给同伴打开哪种可能，同伴又能帮主人走多远？',
    'TR_TANAN': '先想清实际发生了什么，再看各人能留下什么痕迹，同一条线索为什么曾被另一种解释说通。',
    'TR_ZHONGTIAN': '从手头的土地、人力与时令出发。今天的一点改善能给来年留下什么，又怎样改变一家人的日子？',
    'TR_JIJIAN': '什么使当地人办事难？改造之后谁能做以前做不到的事，又靠什么长期维持？',
    'TR_JINGSHANG': '谁真愿意花钱，货和客从哪里来？把眼光、周转和交易信用放在同一门生意里想。',
    'TR_JINGYING': '平日靠什么留住人、维持运转？改进一处之后，新的客人或规模会带来怎样的新需求？',
    'TR_JIAZU': '不同代际的人能给彼此什么，又争什么？个人长进怎样改变家族处境，反过来又得到哪些机会？',
    'TR_ZONGMEN': '靠什么养活门人并传下本事？想想同门间的利益、师承和对外处境怎样随实力一起变化。',
    'TR_XUEYUAN': '机会怎样分到学生手里？同一所学校的人会因路线、资源和师友的不同走向哪里？',
    'TR_ZHENGBA': '争得一地或一方支持以后，还要有怎样的治理本事才能守住成果？',
    'TR_QUANMOU': '各方受什么牵制，能调动谁？同一份利益或消息，在不同人手里为什么会改变力量对比？',
    'TR_KEJU': '功名改变谁能做哪些事？从求学条件到取得身份后要应付的实务，哪些本事能一直用上？',
    'TR_TUNHUO': '人在当时能预见什么，真正稀缺的又是什么？已有储备怎样影响后来与人合作或自立的选择？',
    'TR_SHENHAO': '拥有财力后谁先改变态度？钱能买到的机会，怎样变成靠眼光才留得住的东西？',
    'TR_ZHUIXU': '人物在家中的位置、实际贡献和能做主的事有什么落差？什么会使一家人重新衡量彼此？',
    'TR_SHENYI': '旁人对难处的判断依据是什么？独特见识怎样提供新解，事后的信任又给人带来什么？',
    'TR_JIANBAO': '别人为何看错，懂行的人凭什么辨出真伪与价值？鉴定结果落地后，物件的归属、价钱或人情会怎样变？',
    'TR_NAIBA': '照料孩子改变了他生活中的哪些轻重缓急？哪一件共同经历会使双方重新认识彼此？',
    'TR_SHANGZHAN': '各方各自捏着哪一项条件，能承受多大损失？一次交易怎样改变下一次合作或竞争的地位？',
    'TR_TUANCHONG': '不同的人为何愿意为她出力？想想她的回应如何使彼此更亲近，各人的表达又如何不同。',
    'TR_ZHAIDOU': '家里谁有名分、谁管钱物、谁传话？公开礼数与实际权力的差别能让人如何行事？',
    'TR_GONGDOU': '分清名位、实际倚重和消息来源。关系变动后，有哪些人能借势，有哪些选择反而危险？',
    'TR_NUEZHA': '伤害原来靠什么维持？当这个条件变了，受害者如何拿回自己的东西，对方又承担什么后果？',
    'TR_TIANCHONG': '注意双方各自在意却没说出口的小事。熟悉彼此以后，原本很难开口的需要怎样自然得到回应？',
    'TR_XIANHUN': '名义上的亲近与真实信任相差多远？什么共同生活的经历会让两个人自己改动约好的界限？',
    'TR_HUOZANG': '伤害给对方留下了什么？悔意要经过什么才值得相信，受过伤的人如今还有哪些选择？',
    'TR_POJING': '两人上一次没能解决的事是什么？这些年各自的变化怎样让今天的决定与当年不同？',
    'TR_MENGBAO': '孩子按自己的年纪能看懂、想要、做成什么？大人之间的关系怎样在日常相处里显出变化？',
    'TR_QIANJIN': '身份揭晓会改变谁的生活和利益，哪些感情已经形成？承认身份以后，谁仍要自己争取什么？',
}


def development_notes(tropes: list[tuple[str, str]]) -> str:
    notes = [f'「{name}」{DEVELOPMENT[key]}' for key, name in tropes if key in DEVELOPMENT]
    return '\n'.join(['从所选流派取用的构思方法', *notes]) if notes else ''


def outline_reading(payload: dict) -> list[str]:
    """Keep one worked technique, plus the applicable whole-story methods.

    The catalog has chapters, opening scenes and book structure in the same file.
    Select by function, not by the first available excerpt or its result order.
    """
    from nw.context.stage_briefings import _clean_material_excerpt

    notes = []
    for source in ('deconstruct_method_references', 'corpus_method_references'):
        for row in payload.get(source) or ():
            if not isinstance(row, dict):
                continue
            raw = row.get('excerpt') or row.get('operation') or row.get('summary')
            if raw and (sample := _clean_material_excerpt(str(raw).partition('写作规则：')[0])):
                notes.append(f"【取材参考　{row.get('title') or row.get('key') or '已有写法'}】\n{sample}")
                break
        if notes:
            break

    rows = [row for row in payload.get('step_materials') or () if isinstance(row, dict)]
    # The use_for is the stage editor's application of a source to this task.
    # Preserve a usable source definition too, but never its chapter quotas.
    for prefixes, purpose in (
        (('154_', '板块154 '), '把长线写成阶段'),
        (('124.2_',), '按篇幅安排各卷的进展'),
        (('153_', '板块153 '), '有不同立场的人为何相遇'),
        (('122.1_',), '局面为何变化'),
        (('112.5_', '112.8_', '112.9_'), '前后的照应与结果'),
    ):
        for row in rows:
            key = str(row.get('key', ''))
            if not key.startswith(prefixes):
                continue
            use = str(row.get('use_for') or '').strip()
            if key.startswith('124.2_'):
                # The source classifies book lengths. Its thresholds are not this project's choices.
                if not use:
                    continue
                notes.append(f'【取材参考　{purpose}】\n' + use)
                break
            raw = str(row.get('excerpt') or row.get('meaning') or '').partition('写作规则：')[0]
            if key.startswith(('154_', '板块154 ', '153_', '板块153 ', '112.')):
                # Older copies append a numbered recipe to the definition.
                raw = raw.partition('；1.')[0].partition('**')[0]
            raw = raw.partition(' - 多动力叠加')[0]
            definition = _clean_material_excerpt(raw) if raw else ''
            if use and definition.startswith('贯穿全书的叙事骨架和逐层拆解工具'):
                # The application above is more useful than defining chapters as tasks.
                definition = ''
            if not use and key.startswith('112.'):
                continue  # An unscoped scene example does not belong in book planning.
            selected = [s for s in (use, definition) if s]
            if selected:
                notes.append(f'【取材参考　{purpose}】\n' + '\n'.join(dict.fromkeys(selected)))
                break
    return notes

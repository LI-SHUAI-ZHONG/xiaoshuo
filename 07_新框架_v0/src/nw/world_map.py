"""The book's world map is a saved design, independent of the outline and cast."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nw.task_models import content_sha256
from nw.world_map_materials import (
    render_world_map_book_context,
    render_world_map_selection,
    world_map_book_context,
    world_map_selection,
)

if TYPE_CHECKING:
    from nw.novel_store import Journal

DESIGN_STEP = 'sixstep:book_outline:sub1w_world_atlas'
MAP_STEP = 'sixstep:book_outline:world_map'
INITIAL_WORLD_STEP = 'sixstep:book_outline:initial_world'
WORLD_SYSTEMS_STEP = 'sixstep:book_outline:world_systems'
WORLD_ROSTER_STEP = 'sixstep:book_outline:world_roster'

WORLD_MAP_PROMPT = """请结合下方【本题材与流派组合专属世界地图知识库】，根据收到的作者小说类型与流派组合、预计篇幅及前置构想线索，自主设计本书开篇时的全局世界地图，供后续世界设定、势力人物、全书大纲、卷章纲、细纲与正文直接沿用原名。

先依据本题材的实际创作需求与预计篇幅，自主确立适合本书的层级深度（允许不同题材拥有不同层数，同一本书不同分支也可细分深度不同）、区域规模、主角专属开篇活动区、地理归属树与实际掌控关系。能容纳一整篇故事、内部各方会互相影响的范围可用“总区域”或对应高层级区域标出；其下按真实包含关系逐级展开下级区域，直至实际发生办事、相遇或争夺的具体地点。远方中后期区域只留高层名称、归属与通道，名称与分布全部由你按本书需要原创拟定。

核心要求：
1. 围绕主线、篇卷推进和角色事件选择区域与地点：明确标出主角起步的“开篇活动区”，考虑人物在何处活动、会遇见谁、受谁管辖，哪些距离、资源和准入条件会改变他们的选择。按本书需要取舍，同一地点可以承担多种用途，无需逐类凑齐。把实际影响人物处境、合作、考核或资源分配的组织列为势力，供后续安排角色归属。
2. 严格区分地理归属与实际掌控：每个下级区域与地点必须挂在唯一上级之下，在括号内简明标明实际掌控关系（如掌控：XX / 独立掌控：XX / 共管：XX、YY / 争议：XX与YY / 无主），并按需标出“开篇活动区”及特殊性质（如资源产区/险地/封闭区等）。
3. 篇幅与承载力自主平衡：综合预计篇幅、题材流动性、成长跨度与单区承载力自主决定各级区域数量，拒绝机械配额；既要为后期留足发展空间，也要避免闲置废地和无意义频繁换图。
4. 小说级命名（短实可入对白）与开篇公开口径：名称以 2–5 字为主（机构简称尽量不超 6–7 字），像真实存在或专业小说作者手笔。严禁拿功能说明书拼地名（用途、归属、性质与准入全部放括号，绝不塞进地名本身），严禁扎堆使用“栖/青/云/镜/晚风/梧桐/苍穹/星辰/铁山”等空泛 AI 套字；同一物理地点只列一次；严禁提前写入秘密据点、未建成设施、隐藏真相、未来记忆、私有系统面板、物价数值、人物经历或剧情安排。

纯文本交付格式（只交付清单，按上下级归属排列，可缩进方便阅读，一行一项，严禁解说、介绍、段落描写或 Markdown 标题）：
世界设定：世界类型与核心空间格局简名
边界：影响全局的空间边界或隔断名称（按需选用）
通道：跨区域交通咽喉、航线或关口名称（按需选用）
跨区势力：跨多区运作的大型组织名称（按需选用）
总区域：总区域名称（可选，多篇或宏大结构按需选用；单层或多级树也可直接用一级区域起头）
一级区域：顶级区域名称（必要时用一对括号简注方位/性质/掌控关系）
　二级区域：下属区域名称（按树状归属逐级展开至适合本书的层级，如三级区域、四级区域、五级区域…；较简结构也可直接用“区域：”）
　　边界：本区边界或封锁线名称（按需选用）
　　通道：本区对外或对内关键通道名称（按需选用）
　　区域势力：本区实权组织或核心单位名称（按需选用）
　　地点：地点名称（必要时用一对括号简注核心用途/掌控归属/准入或风险边界）

以上各类与层数全部按本书题材和篇幅实际需要选用或省略，名称、种类、层数与数量完全由本书决定。"""


def build_world_map_prompt(
    selection: dict[str, Any] | str | None = None,
    *,
    book_context: dict[str, Any] | None = None,
) -> str:
    """Attach the strictly genre/combo-isolated World Map KB to the concise map prompt."""
    from nw.world_map_kb import render_world_map_kb

    kb_text = render_world_map_kb(selection, book_context=book_context)
    if not kb_text:
        return WORLD_MAP_PROMPT
    return f'{WORLD_MAP_PROMPT}\n\n【本题材与流派组合专属世界地图知识库】\n{kb_text}'

INITIAL_WORLD_PROMPT = """根据收到的小说类型、流派组合、作者构想和地图，写出开篇时已经存在的世界。沿用原名，作者构想必需而地图缺少的区域可补名。

按本书需要自定条目。交代世界背景、时代与发展水平、区域之间的联系和通行边界，以及实际决定人们生活、身份、权力和机会的制度或规律。写清人们凭什么了解、判断和核实重要信息，普遍认识与实际情况有何差别。

本书存在危机或地区危险时，标明发生地、现状、波及范围和各方已有的应对。公开部分只写当下可知的事实、征兆和流传说法。日常题材按实际环境设计。

用“条目：名称或短句”分行列出，分区时以“区域：原名”起头。只写世界现状，具体物产、人物经历、个人专有能力和未来剧情留给相应步骤。省去介绍和解说。

如有隐情，文末单列【作者隐情】，写明实情、谁知道哪部分、依据和未知部分。"""

WORLD_SYSTEMS_PROMPT = """请根据本书的类型与流派组合、作者构想、地图和初始设定，设计本书独有的体系与事物。自行决定适用的类别、条目和区分方式。参考资料供取用，缺少的自行设计。

沿着这个世界里的人怎样生活、谋生、学习和成长来设计。写出不同起点的人能走的途径、需要的条件、投入、瓶颈以及进步后实际能做到什么。让日常收入、开销和获取机会彼此相称。

沿用地图原名，按地点列出各处独有的用途。写清谁能进入、凭什么参与、有什么危险或限制、能获得什么、所得归谁。地点本身能带来提升的，写出怎样起作用、适用于谁、能练到什么程度。

把重要资源的产地、获取、加工、使用和流通用同一批名称串起来。可交易的写清由谁收购或供应、怎样计价。相同事物若有品质差别，写清分档依据、效用和价值差别，区分物品品质与使用者水平。稀缺性、时效或环境变化影响供给时一并写明。

按类别列简表，标题用【类别】，每行以具体名称起头，冒号后只写有用的区别。只写世界里已有的条件和选择，个人持有、专有能力及剧情留给后续。有隐情才在文末另列【作者隐情】及知情范围。"""

WORLD_ROSTER_PROMPT = """根据收到的小说类型、流派组合、作者构想和世界资料，列出开篇时有影响的势力与重要人物。按本书实际情况选择条目，沿用已定名称和条件。

势力凭什么立足、靠什么获益、需要什么、掌握哪些资源和权力、与其他势力有何现实关系？为真正能作决定的代表人物写清职责和权限，区分组织要他做的事和他本人想得到的东西。个人缺什么、打算怎么争取、利益相冲时怎样取舍，写有实际区别的部分。

从作者构想和世界现状找出组织之外的关键行动者。已明确的反派或对立方，即使未露面或并非人类，有自主意图也要单独列出。以其自身处境设计需求、目的和当前打算。没有意志的危险按自然现象保留，是否存在反派由本书决定。

按区域分组，以“区域：原名”“势力：名称”“人物：姓名或称谓”标明归属，其余用短语分行列出。写到开篇已有的意图为止，主角和普通身边人物留待后续设计，省去经历、相遇、冲突经过和结局。隐秘身份、真实目的及知情范围单列在文末【作者隐情】下，隐秘行动者也保留独立条目。"""


def world_map_payload(journal: Journal, prefs: dict[str, Any], *,
                      proposal_input: dict[str, Any] | None = None) -> dict[str, Any]:
    from nw.project_card import project_card_reference

    ref = project_card_reference(journal.store) or {}
    if proposal_input is not None:
        # Read the project card on each run, but keep the edition used by 1A.
        ref = proposal_input.get('project_card_reference') or {}
        prefs = proposal_input.get('wizard_preferences') or {}
    card = ref.get('card') or {}
    selection = world_map_selection(card, prefs)
    payload: dict[str, Any] = {'selection': selection}
    book_context = world_map_book_context(card, prefs)
    if proposal_input and (idea := proposal_input['brief'].get('text')):
        book_context['author_idea'] = idea
    if book_context:
        payload['book_context'] = book_context
    return payload


def compile_world_map_briefing(payload: dict[str, Any]) -> str:
    """Render the author's selected taxonomy plus any clean pre-map book context (length/idea/golden-finger hint)."""
    selection = payload.get('selection')
    if not selection:
        card = (payload.get('project_card_reference') or {}).get('card') or {}
        selection = world_map_selection(card, payload.get('wizard_preferences') or {})
    selection_text = render_world_map_selection(selection)
    context_text = render_world_map_book_context(payload.get('book_context'))
    return '\n'.join(part for part in (selection_text, context_text, payload.get('proposal_reference')) if part)


def compile_initial_world_briefing(payload: dict[str, Any]) -> str:
    return '\n\n'.join(s for s in (payload['selection_text'], payload.get('author_idea'),
                                    payload.get('proposal_reference'), payload['map_text']) if s)


def validate_world_text(data: dict[str, Any]) -> None:
    if not isinstance(data.get('text'), str) or not data['text'].strip():
        raise ValueError('未返回设定原文')


def save_world_map(journal: Journal, design: dict[str, Any]) -> dict[str, Any]:
    """Store the exact map before initial world design. Resume without calling a model."""
    source = {'source_step': DESIGN_STEP, 'sha256': content_sha256(design)}
    row = journal.latest(MAP_STEP)
    if row is None:
        row = journal.reserve(MAP_STEP, source)
    if row['input'] != source:
        raise ValueError('世界地图的来源与本次设计不一致')
    if row['status'] != 'DONE':
        journal.check_active(MAP_STEP)
        journal.result(MAP_STEP, 'DONE', {'title': '世界地图', 'world_macro_atlas': design})
        row = journal.latest(MAP_STEP)
    saved = row['output']['world_macro_atlas']
    if content_sha256(saved) != source['sha256']:
        raise ValueError('世界地图保存内容与设计原件不一致')
    return saved


def volume_map_context(book: dict[str, Any], volume_index: int) -> list[dict] | None:
    """Derive geography from this volume's plan and assigned arcs, not an appearance schedule."""
    from nw.context.stage_briefings import _volume_span_covers

    current = None
    for index, row in enumerate(book.get('volume_roadmap') or (), 1):
        if not isinstance(row, dict):
            continue
        try:
            number = int(row.get('volume_index') or index)
        except (ValueError, TypeError):
            number = index
        if number == volume_index:
            current = row
            break
    if current is None:
        return None
    seeds = str(current.get('volume_subplot_seeds') or '')
    context = [current]
    for arc in book.get('sub_arcs') or ():
        if not isinstance(arc, dict):
            continue
        names = (arc.get('id'), arc.get('title'))
        if (_volume_span_covers(str(arc.get('volume_span') or ''), volume_index)
                or any(name and str(name) in seeds for name in names)):
            context.append(arc)
    return context

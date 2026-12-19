"""The author's proposal, before the map. Later steps receive only their share."""
from __future__ import annotations

from typing import Any

PROPOSAL_STEP = 'sixstep:book_outline:sub1_contract'
PROPOSAL_VERSION = 'sixstep-book-outline-1a-v2'
OUTLINE_VERSION = 'sixstep-book-outline-1b-v2'
OUTLINE_REVISION_VERSION = 'sixstep-book-outline-1b-upgrade-v2'

# One set of headings for the writing brief, the approved proposal and 1B.
PROPOSAL_SECTIONS = (
    ('小说定位', (
        ('title', '暂定书名'), ('positioning', '类型、流派与体量'),
        ('story_drive_mode', '推进重心'), ('combo_design_blueprint', '流派组合的独特作用'),
    )),
    ('核心构想与卖点', (
        ('core_selling_point', '核心卖点'), ('reader_promise', '读者期待'),
    )),
    ('金手指设计', (('golden_finger', '原理、用途、限制与潜力'),)),
    ('世界总体构想', (
        ('world_concept', '世界背景与活动范围'), ('world_factions_and_stakes', '各方利益'),
    )),
    ('主角总体构想', (
        ('protagonist_daily_life_base', '主角起点处境'), ('protagonist_want', '主角核心诉求'),
        ('protagonist_payoff_dna', '主角的独到之处'), ('protagonist_emotional_anchor', '牵挂'),
    )),
    ('全书主线与剧情构想', (
        ('contract_summary', '全书剧情构想'), ('core_conflict_direction', '核心矛盾'),
        ('antagonist_force_direction', '主要对手与阻力'), ('no_easy_exit', '难以绕开的困难'),
        ('core_mystery_and_symbol', '贯穿全书的悬念与真相'),
    )),
    ('成长与发展路线', (
        ('growth_route', '发展路线'), ('protagonist_arc_spine', '主角自身的转变'),
    )),
    ('剧情节奏与重大转折', (
        ('escalation_ladder', '全书转折与节奏构想'), ('first_30_payoff_ladder', '开篇最先兑现的期待'),
        ('dual_climax_plan', '高潮与情感回应'),
    )),
    ('结局构想', (('ending_concept', '最终变化与余波'), ('ending_tone', '结局基调'))),
)

_REQUIRED = ('positioning', 'core_selling_point', 'world_concept', 'protagonist_daily_life_base',
             'protagonist_want', 'contract_summary', 'no_easy_exit', 'growth_route',
             'escalation_ladder', 'ending_concept')
_METHODS = (
    '从作者的构想和篇幅出发，写明选定的小说类型、流派组合如何共同决定这本书的读法和规模。',
    '找出这本书最有吸引力的独特可能。沿着它往深处想，读者开篇为之而来，后来还想看它怎样变化？',
    '按作者意愿和题材创作。它使什么原本办不到的事成为可能，靠什么生效，受什么限制，还能怎样发展？无金手指时留空，人物本领写在主角构想里。',
    '什么样的时代、秩序和利益格局能让这个构想成立？从主角起步的生活环境想到全书可能触及的范围，说明扩大或深入的理由。地名和区域划分交给地图。',
    '概括起点、长处、牵挂和贯穿全书的追求，想清楚换个人来，这部小说会失去什么。人物履历交给人物设计。',
    '把整本书当作已经发生过的故事，在 contract_summary 中连贯追述主线。从哪些前因改变了主角的处境，后来主角的选择如何改变各方的处境，最终使全书走向了什么结果？概括贯穿始终的难处。具体事件留给大纲。',
    '顺着这条主线，写出前期得到或失去的东西怎样改变后来能做的事，主角凭什么会走到最后。依本书选择能力、关系、认识或生活等真正变化的方面。',
    '找出让故事改向的重大转折，交代前因与后果、哪些期待先兑现、哪些值得积累到高潮。用全书的轻重和起伏安排节奏。',
    '写清最后解决了什么，主角和受影响的人从此有何不同，结局如何回应开篇吸引读者的地方。保留作者指定的结局。',
)

SUB1A_CONTRACT_PROMPT = (
    '【子步骤 1A · 全书立项】\n你是这本小说的作者。将收到的原始构想和已选方向发展成一份完整的全书立项。'
    '用简明中文写创作结果，现场描写留给小说正文。\n'
    + '\n'.join(f'【{heading}】{method}（{"、".join(key for key, _ in fields)}）'
                for (heading, fields), method in zip(PROPOSAL_SECTIONS, _METHODS, strict=True))
    + '\n交付一个 JSON 对象，括号内为顶层字段名。' + '、'.join(_REQUIRED)
    + ' 各用中文文本写清。其余按本书需要补充，避免重复。'
    'story_drive_mode 选 plot_driven / emotion_driven / romance_driven / mystery_rule_driven / slice_living_driven，'
    'ending_tone 选 HE / BE / OE。有贯穿悬念时 core_mystery_and_symbol 分列表象 surface_mystery、'
    '真相 hidden_truth 与依据 core_plot_items。'
)

# Keep author-only revelations and the planned ending out of the world builders.
_WORLD_INPUTS = {
    'map': ('positioning', 'core_selling_point', 'world_concept', 'protagonist_daily_life_base',
            'golden_finger', 'growth_route'),
    'initial': ('world_concept', 'world_factions_and_stakes', 'core_conflict_direction',
                'protagonist_daily_life_base'),
    'systems': ('combo_design_blueprint', 'world_concept', 'golden_finger', 'growth_route'),
    'roster': ('world_factions_and_stakes', 'protagonist_daily_life_base', 'protagonist_want',
               'protagonist_emotional_anchor', 'core_conflict_direction', 'antagonist_force_direction'),
}


def world_proposal_input(proposal: dict[str, Any] | None, stage: str) -> dict[str, str]:
    """A separate excerpt per request. Never forward a previous step's excerpt."""
    if not proposal:
        return {}
    from nw.substep_pipeline import _nonempty

    labels = dict(field for _, fields in PROPOSAL_SECTIONS for field in fields)
    lines = [f'{labels[key]}：{value}' for key in _WORLD_INPUTS[stage]
             if (value := _nonempty(proposal.get(key)))]
    return {'proposal_reference': '\n'.join(['【立项摘录 · 作者构想】', *lines])} if lines else {}


def validate_proposal(proposal: dict[str, Any]) -> None:
    """Only require inputs that the following stages depend on. A cheat is optional."""
    def supplied(key: str) -> bool:
        value = proposal.get(key) if isinstance(proposal, dict) else None
        if key in ('growth_route', 'escalation_ladder') and isinstance(value, list):
            return bool(value) and all(isinstance(line, str) and line.strip() for line in value)
        return isinstance(value, str) and bool(value.strip())

    missing = [label for _, fields in PROPOSAL_SECTIONS for key, label in fields
               if key in _REQUIRED and not supplied(key)]
    if missing:
        raise ValueError('立项缺少' + '、'.join(missing))

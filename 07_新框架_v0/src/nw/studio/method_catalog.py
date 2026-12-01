"""Production tasks for reusable methods; classifications are not writing rules."""
from copy import deepcopy

from nw.materials.phase_routes import EXTERNAL_REQUIRES, ORDER, REQUIRES, phase_order

from nw.materials.step_organizer import load_rules


FIELDS: dict[str, set[str]] = {
    'book_outline': {'title', 'reader_promise', 'protagonist_want', 'conflict', 'opening_hook',
                     'choice', 'key_turns', 'cost', 'consequence', 'ending_direction', 'world_and_cast_needs'},
    'story_cards': {'world_cards', 'character_cards', 'asymmetric_relations'},
    'volume_outline': {'title', 'opening_situation', 'goal', 'key_choices', 'turn',
                       'ending_shift', 'pacing_table'},
    'chapter_card': {'title', 'inherits_from', 'pov', 'core_event', 'key_choice_and_cost',
                     'knowledge_boundary', 'reader_gains', 'chapter_hook', 'chapter_synopsis',
                     'plot_beats', 'cast_notes'},
    'draft_chapter': {'prose'},
    'review_and_update': {'recommendation', 'notes', 'card_updates'},
}
METHOD_FIELDS = FIELDS
# Retain the names imported by the archived method validators. Six-step outputs
# have no standalone cast assignments or per-action receipts.
CAST_OUTPUTS: dict[str, set[str]] = {}
PROGRESS_OUTPUTS: dict[str, set[str]] = {}


def conditional_outputs(stage: str) -> dict[str, str]:
    return {}


SCOPES = {'book': '全书', 'volume': '卷', 'chapter': '章', 'scene': '场景'}
STAGES = {step['step_id']: step['title'] for step in load_rules()['steps']}
INPUTS = {'brief': '立项需求', 'parent_outline': '已批准的上层大纲',
          'accepted_state': '已接受正文及状态', **STAGES}
CONSUMERS = {**STAGES, 'acceptance': '定稿确认'}
ARTIFACTS = {'stage_product': '步骤产物', 'world': '世界卡', 'character': '人物卡',
    'plot': '剧情卡', 'promise': '伏笔/承诺卡', 'volume': '卷纲', 'chapter': '章节卡', 'scene': '场景卡'}
OUTPUT_LABELS = {'world_cards': '世界卡', 'character_cards': '人物卡', 'asymmetric_relations': '人物卡中的非对称关系',
    'pacing_table': '卷节奏安排', 'chapter_synopsis': '本章概要', 'plot_beats': '剧情推进',
    'cast_notes': '本章出场', 'knowledge_boundary': '视角与知情范围', 'prose': '正文',
    'recommendation': '审稿结论', 'card_updates': '定稿后更新的卡片'}
_CARD_FIELDS = {
    'book_outline': {field: ('plot',) for field in FIELDS['book_outline']},
    'story_cards': {'world_cards': ('world',), 'character_cards': ('character',),
                    'asymmetric_relations': ('character',)},
    'volume_outline': {field: ('volume',) for field in FIELDS['volume_outline']},
    'chapter_card': {field: ('chapter',) for field in FIELDS['chapter_card']},
    'review_and_update': {'card_updates': ('character', 'world', 'promise')},
}


def output_artifacts(stage: str, field: str) -> tuple[str, ...]:
    return ('stage_product', *_CARD_FIELDS.get(stage, {}).get(field, ()))


_ROWS = (
    ('type_choice', '类型选择与边界', '确定读者预期和题材边界。', 'book_outline', 'brief'),
    ('type_adaptation', '类型组合与适配', '落实多题材组合的适用范围。', 'book_outline', 'brief'),
    ('world_rules', '世界规则与限制', '记录会改变剧情的规则、资源及权限。', 'story_cards chapter_card', 'book_outline parent_outline'),
    ('character_arc', '人物目标与弧光', '以关键抉择和实际后果追踪人物变化。', 'story_cards chapter_card review_and_update', 'book_outline accepted_state'),
    ('relationships', '人物关系与势力', '保留双方态度、信任和各自所知，定稿后更新。', 'story_cards review_and_update', 'book_outline accepted_state'),
    ('main_plot', '全书主线与结局兑现', '建立总问题、关键选择、代价和结尾回应。', 'book_outline', 'brief'),
    ('subplot', '支线与主线交汇', '确定支线目的、交汇点及对主线的后果。', 'book_outline volume_outline chapter_card', 'parent_outline'),
    ('volume_outline', '分卷目标与转折', '承接全书主线并确定本卷关键转折。', 'volume_outline', 'book_outline story_cards'),
    ('chapter_outline', '章节任务与承接', '说明本章目标、抉择、后果与相邻章的交接。', 'chapter_card', 'parent_outline accepted_state'),
    ('event_chain', '事件触发与因果', '核对关键事件的前因与后果。', 'chapter_card', 'parent_outline accepted_state'),
    ('action_chain', '动作与阻碍的写法', '按当前段落选择动作和反应的表现方法。', 'draft_chapter', 'chapter_card story_cards'),
    ('scene_composition', '场景组织', '安排场景视角、边界及本章职责。', 'chapter_card', 'parent_outline story_cards'),
    ('state_change', '人物与关系变化', '从已审正文核对实际发生的变化。', 'review_and_update', 'draft_chapter accepted_state'),
    ('state_propagation', '后果与影响', '将有正文证据的后果交给后续章节。', 'review_and_update', 'draft_chapter accepted_state'),
    ('anchors', '读者能察觉的细节', '在落笔时按需选用动作、物件和感官写法。', 'draft_chapter', 'chapter_card story_cards'),
    ('information', '信息披露与悬念', '分清人物和读者所知，按本章边界透露。', 'chapter_card draft_chapter', 'story_cards parent_outline'),
    ('hook', '钩子与问题接力', '安排设问、回应及下一步压力。', 'book_outline chapter_card', 'brief parent_outline'),
    ('foreshadow', '伏笔埋设、提示与回收', '规划伏笔窗口并在正文或定稿时核对。', 'volume_outline chapter_card review_and_update', 'parent_outline accepted_state'),
    ('pacing', '节奏与情绪', '按卷章设定张弛，写手依现场组织叙述。', 'volume_outline chapter_card draft_chapter', 'parent_outline chapter_card'),
    ('expression', '叙事、对话与文风', '正文按人物声线、知情边界及现场实际写作。', 'draft_chapter', 'story_cards chapter_card'),
    ('narration', '叙述时序、视角与呈现', '在章节卡确定知情范围，在正文中选择呈现方法。', 'chapter_card draft_chapter', 'story_cards chapter_card'),
    ('method_binding', '参考资料的核对', '在审稿中核对与正文有关的写作方法和事实。', 'review_and_update', 'draft_chapter chapter_card'),
)


def method_scope_stages(scope: str) -> tuple[str, ...]:
    if scope in ('chapter', 'scene'):
        return ('chapter_card', 'draft_chapter', 'review_and_update')
    return tuple(phase_order(scope))


TASKS = {
    ident: {'id': ident, 'name': name, 'purpose': purpose, 'stages': stages.split(),
            'scopes': [scope for scope in SCOPES if set(stages.split()) & set(method_scope_stages(scope))],
            'input_kinds': inputs.split()}
    for ident, name, purpose, stages, inputs in _ROWS
}


def method_catalog(*, include_story_outputs: bool = True) -> dict:
    fields = METHOD_FIELDS if include_story_outputs else FIELDS
    labels = set.union(*fields.values())
    stages = [{'id': stage, 'name': STAGES[stage], 'required_stages': list(REQUIRES[stage]),
        'scopes': [scope for scope in SCOPES if stage in method_scope_stages(scope)],
        'hierarchical_scopes': [scope for scope in SCOPES if stage in method_scope_stages(scope)],
        'output_fields': sorted(fields[stage]),
        **({'conditional_output_fields': conditional_outputs(stage)} if include_story_outputs else {}),
        'consumers': [consumer for consumer in ORDER if stage in REQUIRES[consumer]],
        'note': '在目标步骤按需作为参考。'} for stage in ORDER]
    tasks = []
    for row in TASKS.values():
        outputs = [{'stage': stage, 'field': field, 'artifact_kinds': output_artifacts(stage, field),
                    'scopes': [scope for scope in row['scopes'] if stage in method_scope_stages(scope)]}
                   for stage in row['stages'] for field in sorted(fields[stage])]
        tasks.append({**deepcopy(row), 'allowed_outputs': outputs})
    return {'schema_version': 1, 'tasks': tasks, 'scopes': SCOPES, 'stages': stages,
        'input_kinds': INPUTS, 'consumers': CONSUMERS, 'artifact_kinds': ARTIFACTS,
        'output_labels': {field: label for field, label in OUTPUT_LABELS.items() if field in labels},
        'output_artifact_kinds': {stage: {field: output_artifacts(stage, field) for field in fields[stage]}
                                  for stage in ORDER},
        'external_requires': {key: list(value) for key, value in EXTERNAL_REQUIRES.items()},
        'required_sections': {'applicability': '适用条件', 'prerequisites': '所需前置',
            'operations': '具体操作', 'outputs': '预期产物', 'downstream': '下游用途',
            'acceptance': '验收方法', 'evidence': '原作证据', 'non_applicability': '不适用情况'},
        'missing_input_policy': 'return_design',
        'runtime_integration': 'six_step_optional_reference',
        'notes': ['目录是生产需求，不能当作原作拆解或类型写法的完整经验。',
                  '项目启用后按实际类型、任务、前置确认和具体产物执行；方法获批不代表已经用于任何小说。']}

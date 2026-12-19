"""Routes and model reading guidance for the six-step writing workflow."""
from __future__ import annotations

from nw.task_models import content_sha256

POLICY = 'readable-six-step-v1'
STAGED_POLICIES = {POLICY}
NON_PROSE_ONLY = '【非正文交付】只有小说正文可以写现场。本步严禁写现场、逐个动作、逐句对白、即时内心独白或现场解说。'
NON_PROSE_BOUNDARY = NON_PROSE_ONLY + (
    '涉及剧情时写明事情实际如何发生，保留改变结果的做法、条件和后果。人物愿望、事后简介都不能代替事件经过。'
)
REFERENCE_READING = (
    '【本步必读资料】先读本书项目卡、已确认的上游产物、前文及随请求提供的本步资料说明。'
    '上游事实和作者明确的硬约束需遵守。其他资料按本步内容选择合适的写法。'
    '请把有用的方法用于本书的实际产物，无需列出引用回执。'
)

ORDER = (
    'book_outline',
    'story_cards',
    'volume_outline',
    'chapter_card',
    'draft_chapter',
    'review_and_update',
)

REQUIRES: dict[str, tuple[str, ...]] = {
    'book_outline': (),
    'story_cards': ('book_outline',),
    'volume_outline': ('book_outline', 'story_cards'),
    'chapter_card': ('book_outline', 'story_cards', 'volume_outline'),
    'draft_chapter': ('chapter_card', 'story_cards'),
    'review_and_update': ('draft_chapter', 'chapter_card'),
}

ROUTES: dict[str, tuple[str, ...]] = {
    'brief': ('book_outline',),
    'type_identity': ('book_outline',),
    'type_combination': ('book_outline',),
    'type_link': ('book_outline',),
    'world': ('story_cards',),
    'character': ('story_cards', 'draft_chapter'),
    'static_relation': ('story_cards',),
    'static_binding': ('story_cards',),
    'plot': ('book_outline', 'volume_outline', 'chapter_card'),
    'opening': ('book_outline', 'chapter_card'),
    'scene': ('chapter_card', 'draft_chapter'),
    'knowledge': ('story_cards', 'chapter_card', 'review_and_update'),
    'dynamic_relation': ('review_and_update',),
    'dynamic_binding': ('review_and_update',),
    'type_transition': ('review_and_update',),
    'anchor': ('draft_chapter',),
    'expression': ('draft_chapter',),
    'type_expression': ('draft_chapter',),
    'prose_review': ('review_and_update',),
    'scope_review': ('review_and_update',),
    'editor': ('review_and_update',),
    'character_editor': ('story_cards', 'review_and_update'),
    'continuity': ('review_and_update',),
}

EXTERNAL_REQUIRES: dict[str, tuple[str, ...]] = {
    'writer': ('approved_chapter_card', 'current_pov_context'),
    'review': ('frozen_draft', 'chapter_card'),
    'acceptance': ('passing_review', 'reviewed_state_delta', 'author_decision'),
    'governance': ('source_original', 'workflow_policy'),
}


def phase_order(scope: str, *, planning_hierarchy: bool = False) -> list[str]:
    if scope == 'book':
        return ['book_outline', 'story_cards', 'volume_outline', 'chapter_card']
    if scope == 'volume':
        return ['volume_outline']
    if scope == 'chapter':
        return ['chapter_card']
    return list(ORDER)


def route_method(source: dict) -> dict:
    ref = source.get('source', source)
    profile = ref.get('profile', 'expression')
    stages = list(ROUTES.get(profile, ('draft_chapter',)))
    requires = sorted({name for stage in stages for name in REQUIRES.get(stage, ())}, key=ORDER.index)
    return {
        'policy': POLICY,
        'stages': stages,
        'requires': requires,
        'role_basis': 'six_step_profile_route',
        'authority': 'optional_on_demand_reference',
        'requires_by_stage': {stage: list(REQUIRES.get(stage, EXTERNAL_REQUIRES.get(stage, ()))) for stage in stages},
        'source_state': source.get('source_state', source.get('state')),
    }


def readiness(stage: str, products: dict, scope: str = 'chapter', *, planning_hierarchy: bool = False) -> dict:
    required = REQUIRES.get(stage, ())
    missing = [name for name in required if not isinstance(products.get(name), dict)]
    return {'stage': stage, 'state': 'waiting_for_inputs' if missing else 'ready', 'missing': missing}


def product_ref(record: dict) -> dict:
    if content_sha256(record['products']) != record['sha256']:
        raise ValueError('MATERIAL_STAGE: upstream product hash mismatch')
    return {'stage': record['stage'], 'task_id': record['task_id'], 'sha256': record['sha256']}

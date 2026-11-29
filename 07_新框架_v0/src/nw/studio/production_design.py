"""Choose the next 6-step planning level from approved cards on this branch."""
from nw.cards import read_card
from nw.story_models import CardRef
from nw.story_state import current_head, revision_state
from nw.store import Store


SCOPE_LABELS = {'book': '定方向与写书纲', 'volume': '写卷纲', 'chapter': '写下一章章节卡',
                'scene': '写章节卡', 'replan': '调整设计'}


def _active_kinds(store: Store, branch: str) -> dict[str, list[dict]]:
    if not store.managed_story():
        return {}
    head = current_head(store, branch)
    snap = revision_state(store, head)
    by_kind: dict[str, list[dict]] = {}
    for row in snap['settings']:
        card = read_card(store, CardRef(row['card_id'], row['version']))
        by_kind.setdefault(card['kind'], []).append(card)
    return by_kind


def design_route(store: Store, branch: str, scope: str | None = None,
                 parent_id: str | None = None) -> tuple[str, str | None]:
    by_kind = _active_kinds(store, branch)
    if scope is None:
        if by_kind.get('volume'):
            return 'chapter', by_kind['volume'][-1]['card_id']
        if by_kind.get('plot'):
            return 'volume', by_kind['plot'][-1]['card_id']
        return 'book', None
    if scope == 'book':
        return 'book', None
    if scope == 'volume':
        book = by_kind.get('plot', [None])[-1]
        return 'volume', (book['card_id'] if book else None)
    if scope == 'chapter':
        vol = by_kind.get('volume', [None])[-1] or by_kind.get('plot', [None])[-1]
        return 'chapter', (vol['card_id'] if vol else None)
    raise ValueError('请选择书纲（book）、卷纲（volume）或章节卡（chapter）层级')


def next_design(store: Store, branch: str) -> dict:
    scope, parent = design_route(store, branch)
    result = {'scope': scope, 'label': SCOPE_LABELS.get(scope, '继续设计')}
    if parent is not None:
        result['approved_parent'] = {'card_id': parent}
    return result

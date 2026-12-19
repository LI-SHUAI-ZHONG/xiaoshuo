"""Choose the next 6-step planning level from approved cards on this branch."""
import json

from nw import story_order
from nw.cards import read_card
from nw.story_models import CardRef
from nw.story_state import current_head, revision_state
from nw.store import Store


SCOPE_LABELS = {'book': '大纲', 'volume': '写卷纲', 'chapter': '写下一章章节卡',
                'scene': '写章节卡', 'replan': '调整设计'}


def rejected_book_design(store: Store, branch: str) -> tuple[str, dict] | None:
    """Only resume the latest rejected book design on the selected branch."""
    row = store.connection.execute('''
        SELECT j.step_key, j.request_json FROM novel_jobs j
        WHERE j.rowid=(SELECT MAX(rowid) FROM novel_jobs WHERE branch_id=?)
          AND j.status='REJECTED' AND j.step_key IN ('sixstep:book_outline:confirm','sixstep:story_cards:confirm')
          AND EXISTS (SELECT 1 FROM novel_steps s WHERE s.job_id=j.id AND s.step_key IN (?, ?))
    ''', (branch, story_order.WORLD, story_order.DEVELOPMENT)).fetchone()
    if not row:
        return None
    request = json.loads(row['request_json'])
    return row['step_key'].split(':')[1], request.get('governance_inputs', {})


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
        if rejected_book_design(store, branch):
            return 'book', None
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
    raise ValueError('请选择大纲（book）、卷纲（volume）或章节卡（chapter）层级')


def next_design(store: Store, branch: str) -> dict:
    scope, parent = design_route(store, branch)
    result = {'scope': scope, 'label': SCOPE_LABELS.get(scope, '继续设计')}
    if scope == 'book' and (retry := rejected_book_design(store, branch)):
        result['stage'] = retry[0]
        result['label'] = '重新制作人物大纲与世界发展' if retry[0] == 'story_cards' else '重新制作大纲'
    if parent is not None:
        result['approved_parent'] = {'card_id': parent}
    return result

"""A first reader sees the novel before the formal editor verifies it against its plan."""
import json
import re

from nw.materials.phase_routes import NON_PROSE_BOUNDARY
from nw.spot_fix import segment_prose


def reading_messages(text: str, previous: list[dict]) -> list[dict]:
    prior = '\n\n'.join(it['text'] for it in previous)
    body = (f'【已定前文】\n{prior}\n\n' if prior else '') + '【本章】\n' + '\n\n'.join(
        f"[P{p['index']}] {p['text']}" for p in segment_prose(text))
    return [{'role': 'system', 'content':
             '你是本章首读的小说编辑。' + NON_PROSE_BOUNDARY + '\n'
             '按书里的先后读，留意人物实际说了什么、做了什么，读者在什么时候已经明白。'
             '重讲可能是一句解释，也可能是把人物已经办成的事又用一串动作收一遍尾。'
             '读后一次有没有使局面、理解、选择、感受或声音发生变化，再判断它在这段里的分量。'
             '每条意见逐字引用待改原句 excerpt_anchor、另一处已表达同一意思的小说原句 reader_evidence，'
             '并在 diagnosis 说清两处各交代什么，以及删并会不会损失有用的部分。只交确实成立的意见；不代写，不概括剧情。'
             '输出 JSON {"issues":[{"excerpt_anchor":"本章原句","reader_evidence":"另一处小说原句","diagnosis":"读者所得的对照"}]}。'
             '没有这样的意见就交空数组。'},
            {'role': 'user', 'content': body}]


def quoted_passages(value: str) -> list[str]:
    # Accept paired editorial quotation marks around separately cited passages; every non-separator must be accounted for.
    pattern = r'(?:「([^」]+)」|『([^』]+)』|“([^”]+)”|‘([^’]+)’|"([^"]+)")'
    joiner = r'(?:[\s、，,；;]*(?:(?:与|和|以及|及|and)[\s、，,；;]*)?)'
    if re.fullmatch(rf'\s*{pattern}(?:{joiner}{pattern})*\s*', value):
        return [next(group for group in match.groups() if group is not None) for match in re.finditer(pattern, value)]
    blocks = re.split(r'\s*[/／|｜]\s*|\r?\n+', value)
    if len(blocks) > 1 and all(block.strip() for block in blocks):
        return [quoted for block in blocks for quoted in quoted_passages(block.strip())]
    return [value]


def verified_citations(value, prose) -> bool:
    if isinstance(value, list):
        return bool(value) and all(isinstance(part, str) and verified_citations(part, prose) for part in value)
    if not isinstance(value, str) or not value.strip():
        return False
    return any(value in part for part in prose) or all(
        any(quote in part for part in prose) for quote in quoted_passages(value))


def separate_excerpt(anchor: str, other: str, text: str, previous: list[dict]) -> bool:
    if not all(isinstance(s, str) and s.strip() for s in (anchor, other)) or anchor not in text:
        return False
    before, _, after = text.partition(anchor)
    prose = (before, after, *(p['text'] for p in previous))
    return verified_citations(other, prose)


def read_opinions(run, text: str, previous: list[dict]) -> dict:
    raw = json.loads(run.output_text)
    if not isinstance(raw, dict) or not isinstance(raw.get('issues'), list):
        raise ValueError('independent reading needs an issues array')
    anchored, unlocated = [], []
    for issue in raw['issues']:
        if (not isinstance(issue, dict) or not isinstance(issue.get('diagnosis'), str) or not issue['diagnosis'].strip()
                or not separate_excerpt(issue.get('excerpt_anchor'), issue.get('reader_evidence'), text, previous)):
            anchor = issue.get('excerpt_anchor') if isinstance(issue, dict) else None
            unlocated.append(anchor if isinstance(anchor, str) and anchor.strip() and anchor in text else '')
            continue
        anchored.append({'flaw_type': 'reader_restatement', **{k: issue[k] for k in ('excerpt_anchor','reader_evidence','diagnosis')}})
    return {'issues': anchored, **({'unlocated': unlocated} if unlocated else {})}


def reconcile_reading(review: dict, opinions: list[dict], text: str) -> None:
    """A fact pass cannot close an independent prose issue without a reason from the novel."""
    if not opinions:
        return
    defended = {}
    for item in review.get('reading_responses', []):
        if not isinstance(item, dict) or item.get('decision') != 'keep':
            continue
        index = item.get('issue')
        quote, gain = item.get('evidence'), item.get('reader_gain')
        if (type(index) is int and 0 <= index < len(opinions) and verified_citations(quote, (text,))
                and isinstance(gain, str) and gain.strip()):
            defended[index] = item
    issues = review.setdefault('issues', [])
    for i, opinion in enumerate(opinions):
        if i not in defended and not any(issue.get('flaw_type') == opinion['flaw_type']
                                         and issue.get('excerpt_anchor') == opinion['excerpt_anchor']
                                         and set(quoted_passages(issue['reader_evidence'])).intersection(quoted_passages(opinion['reader_evidence']))
                                         for issue in issues):
            issues.append(dict(opinion))
    if issues:
        review['recommendation'] = 'revise'
        review['verdict'] = 'NEEDS_SURGICAL_FIX'
        review.setdefault('repair_scope', 'local')

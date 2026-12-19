# -*- coding: utf-8 -*-
"""Step-specific adaptations of the local Xingyue reading notes."""
from __future__ import annotations

XINGYUE_IN_STORY_GUIDES: dict[str, str] = {
    '0': (
        '【星月写作参考 · 立项】同类读者的期待从哪里来？本书的设定和流派组合给这种期待带来什么新意？'
    ),
    '1A': (
        '【星月写作参考 · 1A】区分主角本领与外在优势各自的作用，说明它们的边界怎样支撑长期矛盾。'
    ),
    '1B': (
        '【星月写作参考 · 1B · 法 07/22】若拿掉中间那段经历，结尾的主角还能做出同样的决定、赢得同样的结果吗？'
        '把让结局成立的那段经历写进大纲。'
    ),
    '2A': (
        '【星月写作参考 · 2A】同一项资源或资格，谁能给，谁用得起，谁有权拒绝？'
        '在世界卡里讲清适用条件，人物摸索出的用法留给他的经历。'
    ),
    '2B': (
        '【星月写作参考 · 2B】想想他没有遇到主角时过着怎样的日子。'
        '同一件事落到他身上，哪些经历、本领和牵挂会让他的做法与别人不同？'
    ),
    '2C': (
        '【星月写作参考 · 2C】两人对同一次来往可能各有理解。'
        '从各自确实看见、听见的事推想今后如何相处，区别当时的误会和后来才知道的缘由。'
    ),
    '3A': (
        '【星月写作参考 · 3A】从本卷最值得期待的那段经历往回看，'
        '哪些先前的所得、失误或关系让它在此刻成立？用这些经历安排篇幅。'
    ),
    '3B': (
        '【星月写作参考 · 3B】卷纲给出转折或结果时，设计出促成它的事件经过。'
        '谁用了什么办法，遇到什么变故，凭什么改用另一种办法？把改变结果的环节写进章纲。'
    ),
    '3C': (
        '【星月写作参考 · 3C】用定稿中已经发生的事衔接本批分到的卷纲剧情。'
        '写清前一件事的结果如何改变了条件，各方怎样利用或应对这些变化，事情进展到哪一步。'
    ),
    '4A': (
        '【星月写作参考 · 4A】读者跟着谁发现这件事最有意味？'
        '想想他凭什么认得眼前这个人，又有哪些事只能等对方开口或做出来才知道。'
    ),
    '4B': (
        '【星月写作参考 · 4B】分场标明在哪一段揭明什么事实，谁因此改变了判断或做法。'
        '谈话只记交涉内容、分歧和实际结果，台词留给正文。'
    ),
    '5B': (
        '【星月写作参考 · 正文】沿用前文的口吻。旧事在此刻重新有了意味时，'
        '让读者从眼前的细节和人物自己的想法读出那层联系。'
    ),
    '6': (
        '【星月写作参考 · 审稿】指出原句给读者造成的实际问题和最小改法，保留原段的作用。'
    ),
}

_STEP_FALLBACK: dict[str, str] = {
    'direction': '0',
    'book_directions': '0',
    'book_outline': '1B',
    'story_cards': '2B',
    'volume_outline': '3A',
    'chapter_card': '4B',
    'draft_chapter': '5B',
    'draft_prose': '5B',
    'review_and_update': '6',
    'review': '6',
}


def format_xingyue_step_guide(step_id: str, substep: str = '', *, compact: bool = False) -> str:
    """Return the selected project reference for a step (`0`, `1A`–`4B`, `5B`, `6`)."""
    sub = str(substep or '').strip().upper()
    key = sub if sub in XINGYUE_IN_STORY_GUIDES else _STEP_FALLBACK.get(str(step_id or '').strip().lower(), '')
    txt = XINGYUE_IN_STORY_GUIDES.get(key, '')
    if compact and txt:
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        return ' '.join(lines)
    return txt

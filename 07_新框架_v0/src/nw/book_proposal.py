"""The author's book proposal, shared by review and direct outline creation."""
import re


PROPOSAL_SECTIONS = (
    ('作品定位', '书名或拟名、项目选定的主副类型、读者和基调。这群读者会为什么一直读下去？'),
    ('核心构想', '用一句话讲出本书自己的卖点。有金手指就写它给故事带来的独特可能和作者已定条件，无外挂时写明凭什么有这样的机会。'),
    ('流派分工', '沿用项目卡中所选流派原名，说明合在这本书里有哪种单独使用时读不到的乐趣。'),
    ('人物与矛盾', '故事需要怎样的身份与处境，围绕什么会产生矛盾。沿用作者已给的人物和关系。'),
    ('长线与篇幅', '主线从哪里走向哪里，最初的期待兑现后还有什么值得读，据此说明适合的篇幅。'),
)

AUTHOR_ROLE = (
    '你是这部小说的作者。根据作者构想和项目卡上选定的类型、流派，设计一本有独特看点的小说，按立项书的体例说明构想。\n'
)
DESIGN_SCOPE = (
    '立项决定这本书写什么、好看在哪里、为什么值得写到这个篇幅。保留作者已经想好的事。'
    '想象几种能兑现这些期待的写法，提炼出最吸引人的故事前提，给接手的人留出发挥的空间。'
    '全书设计展开能力机制，世界与人物设计确定开篇条件，大纲据此创作重大事件、转折与结局。\n'
)
PROPOSAL_SPEC = (
    '交付一份简明、能独立评审的中文小说立项书。按以下五节写同一个构想。\n'
    + '\n'.join(f'【{name}】{purpose}' for name, purpose in PROPOSAL_SECTIONS)
)
PROPOSAL_BODY = AUTHOR_ROLE + DESIGN_SCOPE + PROPOSAL_SPEC + '\n直接返回立项书原文。'
PROPOSAL_PROMPT = PROPOSAL_BODY + '若需比较多个方案，每份都须完整，让核心构想和长线追求有实质差别，用单独一行的 --- 分隔。'
SINGLE_PROPOSAL_PROMPT = PROPOSAL_BODY + '由你选定最合适的构想，本次只交付一份立项书。'


# The same delimiter is used when freezing the author's candidate IDs.
def proposal_parts(text: str) -> list[str]:
    return re.split(r'\r?\n[ \t]*---[ \t]*\r?\n', text)


def has_content(value: object) -> bool:
    """Reject empty labels and explicit placeholders, without judging a story by its length."""
    if isinstance(value, dict):
        return any(has_content(item) for item in value.values())
    if isinstance(value, list):
        return any(has_content(item) for item in value)
    if not isinstance(value, str):
        return False
    words = re.sub(r'[\W_]+', '', value.strip().removeprefix('[FAKE]')).casefold()
    return words not in {
        '', '无', '有', '略', '无内容', '暂无', '尚未确定', '未定', '待定', '待补', '待补充', '同上',
        '见上', '如上', '后续补充', '待完善', '按需填写', '按剧情需要', '无特殊要求', 'todo', 'tbd', 'none', 'null', 'na',
    }


def check_trope_roles(value: object, names: tuple[str, ...]) -> None:
    """The proposal requests each chosen name. Accept 鉴宝 as well as 鉴宝流."""
    missing = [name for name in names if name.removesuffix('流') not in str(value)]
    if missing:
        raise ValueError('请在流派分工中说明' + '、'.join(missing) + '各自为本书带来什么。')


def validate_proposal(text: str, *, trope_names: tuple[str, ...] = ()) -> None:
    """Keep the five-section plain text, including the exact author's candidate bytes."""
    headings = list(re.finditer(r'【(' + '|'.join(name for name, _ in PROPOSAL_SECTIONS) + r')】', text))
    if [item[1] for item in headings] != [name for name, _ in PROPOSAL_SECTIONS]:
        raise ValueError('小说立项书需依次写全' + ''.join(f'【{name}】' for name, _ in PROPOSAL_SECTIONS))
    contents = {}
    for index, item in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        value = text[item.end():end].strip(' \r\n\t#*：:-')
        if not has_content(value) or value in (item[1], PROPOSAL_SECTIONS[index][1]):
            raise ValueError(f'小说立项书的【{item[1]}】缺少内容')
        contents[item[1]] = value
    if contents['核心构想'] == contents['人物与矛盾'] == contents['长线与篇幅']:
        raise ValueError('请分别交代本书独有的卖点、人物的两难和贯穿全书的追求。')
    check_trope_roles(contents['流派分工'], trope_names)

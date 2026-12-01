"""Read-only uses of five indexed references specifically authored for plot design."""
import re

from nw.materials.stage_input import _COMBO_ROW, _ORIG_JSON_ROW, _STEP_HEADING


_MODES = {
    'G3C_ADAPT_信息差适配_002': ('conditional_template',
        '仅在确有角色先于读者知情的安排时，交代谁通过哪件已知的事得知什么，读者何时从何处获知，披露推动谁采取何种行动。'),
    'TDR_017_E01': ('candidate_example',
        '作为节奏压力候选的例子；只对照现有进度、读者预期与事件依据，不指定数值或已发生的效果。'),
    '板块132 创作意图与承诺': ('conditional_reference',
        '依据作者已有表述和已选方向安排承诺；不要补写作者私人动机。'),
    '板块45 伏笔与反转#伏笔回收率': ('post_completion_check',
        '本步只安排完稿后核对的范围、分母与凭据；成稿及回收证据齐备后再计算实际比例。'),
    '105.1_伏笔回收不改变意义': ('conditional_reference',
        '本步对照已有埋设方向与预期意义安排回收，待对应正文和实际揭示出现后再核验是否一致。'),
}
INSTRUCTION = ('plot_reference_guidance 提供第 06 步已编写的条件用法、候选示例及完稿核对依据。'
               '按各条适用范围安排剧情；实际达到的效果需要作品证据。'
               '资料回执只覆盖 sources 中正式交付的来源；其中实际未采用的才填 _excluded。')


def _own_uses(material: str) -> dict[str, str]:
    """Use the first contiguous use paragraph after this exact heading/JSON row."""
    lines = material.splitlines()
    uses = {}
    for index, line in enumerate(lines):
        heading = _STEP_HEADING.fullmatch(line) or _ORIG_JSON_ROW.match(line) or _COMBO_ROW.match(line)
        if not heading or (key := heading[1]) not in _MODES:
            continue
        for position in range(index + 1, len(lines)):
            following = lines[position].strip()
            if not following or following.startswith('#') or re.match(r'^(?:【原文行\s|\d+[｜])', following):
                break
            if following.startswith(('【本步用法】', '【本条用法】')):
                parts = [following.partition('】')[2].strip()]
                for line in lines[position + 1:]:
                    line = line.strip()
                    if not line or line.startswith(('【', '#')) or re.match(r'^\d+[｜]', line):
                        break
                    parts.append(line)
                if text := '\n'.join(filter(None, parts)):
                    uses[key] = text
                break
    return uses


def guidance(material: str, step_pool: dict, rows: dict) -> list[dict]:
    own_uses = _own_uses(material)
    matches = {}
    for ident in step_pool:
        row = rows.get(ident, {})
        if row.get('key') in own_uses and row.get('state') in ('reference', 'design_ready'):
            matches.setdefault(row['key'], []).append(row)
    result = []
    for key, (mode, boundary) in _MODES.items():
        found = matches.get(key, [])
        if len(found) == 1:
            row = found[0]
            result.append({'source_id': row['id'], 'source_key': key, 'source_sha256': row['sha256'],
                           'mode': mode, 'step_use': own_uses[key], 'boundary': boundary})
    return result

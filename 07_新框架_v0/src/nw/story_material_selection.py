"""Select craft references for a new request without editing the author's book or source material."""
from __future__ import annotations

import re
from typing import Any

from nw.studio.plot_materials import combination_plot_method, modern_martial


# Signals are drawn from the approved story, never from an example suggesting its own use.
_WHEN = {
    '41.6_': ('同时', '另一边', '暗线', '并行', '交汇'),
    '43.1_': ('稀缺', '争夺', '争抢', '名额'),
    '43.8_': ('误判', '误会', '推翻', '反转', '意外', '出乎'),
    '43.10_': ('重复', '雷同'),
    '板块155 ': ('休整', '缓冲', '回落', '余波'),
    '44.3_': ('代价', '付出', '牺牲', '失去'),
    '118.': ('代价', '欠', '受伤', '承诺', '损失'),
    '116.5_': ('隐瞒', '保密', '隐藏', '尚未', '保留', '不知'),
    '122.9_': ('代价', '付出', '失去', '取舍'),
    '122.12_': ('日常', '生活', '相处'),
    '122.25_': ('伏笔', '回收', '线索', '揭开'),
    '120.12_': ('多视角', '旁观', '误会', '目击'),
    '127.9_': ('交谈', '谈判', '问', '说', '劝', '告白', '对话'),
    '145_': ('因果脱节', '来由不明', '缺少前因'),
    '148_': ('观察', '证据', '线索', '认出', '物证', '证言'),
    '152_': ('试探', '博弈', '反击', '谋划', '计策'),
    '板块62 ': ('节奏', '余波', '重逢', '情绪'),
}
_PRIMARY = {
    'story_cards': ('24.2_', '121.15_', '5.7_'),
    '2A': ('24.2_', '31.2_'), '2B': ('1.1_', '121.15_', '2.7_'), '2C': ('5.7_', '121.9_'),
    '3A': ('124.2_', '102.2_', '119.6_'), '3B': ('122.8_', '122.3_'), '3C': ('102.2_', '122.3_'),
    '4A': ('116.6_', '102.2_'), '4B': ('149_', '122.8_'),
}
CARD_OUTPUTS = {'2A': 'world_cards', '2B': 'character_cards', '2C': 'asymmetric_relations'}
# Screening applies only to method templates. A character's speech or a story fact is never rewritten.
_RIGID = re.compile(r'每[章场].{0,12}(?:必须|至少|均须|都要)|每个POV角色各|必须走足|本板块子项：|不可逆.{0,4}变化.{0,4}至少')
_HISTORICAL_FANTASY = ('宗门', '宗族破局', '长老', '修士', '修仙', '仙侠', '炼气', '灵根', '灵石', '测验石', '玄幻', '天劫', '执事', '外门管事')


def _relevant(item: dict, stage: str, story: str, exclusions: tuple[str, ...]) -> int:
    key = str(item.get('key') or item.get('title') or '')
    text = str(item.get('use_for') or item.get('excerpt') or item.get('operation') or item.get('summary') or '')
    if not text or _RIGID.search(text) or any(t in key + text for t in exclusions):
        return -1
    for prefix, signals in _WHEN.items():
        if key.startswith(prefix):
            return 4 if any(w in story for w in signals) else -1
    title = key.partition('_')[-1] or key
    if len(title) > 1 and title in story:
        return 5
    if key.startswith(_PRIMARY[stage]):
        return 3
    return 1 if item.get('use_for') else 0


def _card_reference(row: dict, exclusions: tuple[str, ...]) -> dict:
    """Separate a retrieved definition from old exercises, quotas and scene instructions."""
    note = row['use_for']
    if row.get('excerpt_basis') in ('curated_fallback', 'author_application', 'source_child_headings'):
        return {**row, 'excerpt': note, 'excerpt_basis': 'author_application'}
    raw = str(row.get('excerpt') or '')
    source = re.split(r'；\s*(?:写作规则[：:]|1[.、])', raw, maxsplit=1)[0]
    # These entries continue with a prescribed return to the hero or a compulsory
    # change in the relationship. The definition itself describes independent work.
    if str(row.get('key')).startswith(('121.9_', '121.14_')):
        source = source.split('。', 1)[0] + '。' if '。' in source else source
    definition = ''.join(
        sentence for sentence in re.split(r'(?<=[。！？])', source)
        if not _RIGID.search(sentence) and not any(w in sentence for w in exclusions)
        and not re.search(r'必须|至少|每次.{0,12}都|\d+[-～–]\d+|…', sentence)
    ).strip(' ；')
    if definition and definition != note:
        return {**row, 'excerpt': definition, 'excerpt_basis': 'story_card_definition'}
    return {**row, 'excerpt': note, 'excerpt_basis': 'author_application'}


def select_story_materials(payload: dict[str, Any], stage: str, *, profile: dict | None,
                           constraints: str = '', context: str = '') -> dict[str, Any]:
    """Project a small set of compatible references into either outgoing request format."""
    if stage not in _PRIMARY:
        return payload
    out = dict(payload)
    urban_power = modern_martial(profile)
    excluded: list[str] = []
    if urban_power:
        excluded.extend(_HISTORICAL_FANTASY)
    if re.search(r'(?:无|没有|不设|不用|不要|不靠|拒绝)\s*(?:任何)?系统', constraints):
        excluded.extend(('系统', '面板', '签到奖励'))
    if re.search(r'(?:无|没有|不设|不用|不要|不靠|拒绝)\s*(?:任何)?宗门', constraints):
        excluded.extend(('宗门', '宗族破局', '外门管事'))
    exclusions = tuple(excluded)
    story = context or str(payload.get('current_detailed_chapter') or payload.get('volume_story_3a')
                            or payload.get('book_outline') or '')
    # Give the book's own acquired methods and relevant deconstructions room.
    remaining = 4
    seen: set[str] = set()
    fields = ['step_materials', 'corpus_method_references', 'deconstruct_method_references']
    if stage == 'story_cards':
        # The combined call draws from several card kinds inside the same four slots.
        fields[0], fields[1] = fields[1], fields[0]
    for field in fields:
        selected = []
        ranked = [(score, row) for row in payload.get(field) or () if isinstance(row, dict)
                  and (score := _relevant(row, stage, story, exclusions)) >= 0]
        card_material = field == 'step_materials' and stage in ('2A', '2B', '2C')
        cap = 1
        if field == 'step_materials':
            cap = 2 if payload.get('corpus_method_references') and payload.get('deconstruct_method_references') else 3
            if stage == 'story_cards':
                cap = min(cap, remaining - int(bool(payload.get('deconstruct_method_references'))))
            if card_material:
                # Preserve all pinned design references, including the lower ranked
                # cast tiers and cognition. Do not expand the unrelated search pool.
                additional = max(0, sum(bool(row.get('use_for')) for _, row in ranked) - cap)
                cap += additional
                remaining += additional
        ranked.sort(key=lambda pair: (bool(card_material and pair[1].get('use_for')), pair[0]), reverse=True)
        if field == 'corpus_method_references' and (stage in CARD_OUTPUTS or stage == 'story_cards'):
            # Match the verified output fields, not the wording of the example.
            # Older references with no field metadata are a fallback only.
            targets = CARD_OUTPUTS.values() if stage == 'story_cards' else [CARD_OUTPUTS[stage]]
            picked = []
            for target in targets:
                match = next((pair for pair in ranked if target in (pair[1].get('output_fields') or ())), None)
                if match and match not in picked:
                    picked.append(match)
            ranked = picked or [pair for pair in ranked if not pair[1].get('output_fields')][:1]
            cap = min(len(ranked), 2 if payload.get('deconstruct_method_references') else 3)
        for _, row in ranked:
            if not remaining or len(selected) >= cap:
                break
            key = str(row.get('key') or row.get('title') or row.get('excerpt') or '')
            if key and key not in seen:
                seen.add(key)
                # A pinned use is specific to this stage; an older undigested extract
                # must not reappear in the structured request alongside it.
                if card_material and row.get('use_for'):
                    selected.append(_card_reference(row, exclusions))
                else:
                    selected.append({**row, 'excerpt': row['use_for']} if row.get('use_for') else row)
                remaining -= 1
        if selected:
            out[field] = selected
        else:
            out.pop(field, None)
    method = combination_plot_method(profile, stage)
    if method and method in str(out.get('combo_playbook_guidance') or ''):
        out['selected_plot_method'] = True
        out.pop('genre_scope', None)
    if exclusions:
        for key in ('combo_playbook_guidance', 'genre_kb_guidance'):
            if isinstance(out.get(key), str):
                out[key] = '\n'.join(l for l in out[key].splitlines() if not any(t in l for t in exclusions))
        for key in ('craft_world_spec', 'craft_cast_spec', 'craft_relations_spec', 'craft_plot_pacing_spec',
                    'craft_world_gate_spec', 'craft_pacing_spec'):
            packet = out.get(key)
            if isinstance(packet, dict) and any(t in str(packet.get('prompt_block')) for t in exclusions):
                # A frozen old default may describe a different setting. Retain user notes.
                notes = [l for l in packet['prompt_block'].splitlines() if '作者补充' in l]
                out[key] = {**packet, 'prompt_block': '\n'.join(notes)}
        if out.get('character_atlas_references'):
            out['character_atlas_references'] = [
                row for row in out['character_atlas_references'] if not any(t in str(row) for t in exclusions)
            ]
    return out

"""Edit the planning scale of a candidate volume before its events become chapter obligations."""
import json
import re

from nw.substep_pipeline import normalize_volume_outline, volume_stage_display_text
from nw.task_models import content_sha256


VOLUME_EDITOR_PROMPT = (
    '你为分章编辑收卷纲。顺着这卷已经定下的事件读，看每一段在安排下一件什么事。'
    '如果一段已经交代人物如何脱困、作出决定或改变与人的关系，之后只是预演这件事平常怎样料理，'
    '把这一截收回到事件本身。日常小事也可能使人物走上另一条路，保留真正造成后事的那一步。'
    '原书纲点明的主动行动、代价、线索和故事结果都要带下去。道具有什么限制和在这一刻是否引出事端，分别判断。'
    '只改需要交给分章的阶段经过。返回 {"edits":[{"stage":1,"original":"阶段经过中需要调整的连续原文",'
    '"replacement":"写给分章编辑的经过，整句多余可留空"}]}。没有要改的，返回 {"edits":[]}。'
)


def apply_volume_edits(story, report):
    """Keep each edit on its cited stage and retain independently authored outline fields."""
    edits = report.get('edits') if isinstance(report, dict) else None
    if not isinstance(edits, list):
        raise ValueError('卷纲编辑需返回 edits 数组')
    if not edits:
        return story
    stages = list(story['volume_stages'])
    replacements = {}
    for edit in edits:
        if not isinstance(edit, dict):
            raise ValueError('卷纲改动需指向一个阶段')
        number, original, replacement = (edit.get(key) for key in ('stage', 'original', 'replacement'))
        if (type(number) is not int or not 1 <= number <= len(stages) or
                not isinstance(original, str) or not original.strip() or not isinstance(replacement, str)):
            raise ValueError('卷纲改动缺少有效的阶段号、原文或替换文字')
        stage = stages[number - 1]
        text = stage.get('protagonist_journey') if isinstance(stage, dict) else None
        if not isinstance(text, str) or text.count(original) != 1:
            raise ValueError('待改原文未能在阶段经过中唯一定位')
        start = text.index(original)
        replacements.setdefault(number - 1, []).append((start, start + len(original), replacement))
    for index, spans in replacements.items():
        text = stages[index]['protagonist_journey']
        limit = len(text)
        for start, end, replacement in sorted(spans, reverse=True):
            if end > limit:
                raise ValueError('同一处卷纲原文收到重叠改动')
            text = text[:start] + replacement + text[end:]
            limit = start
        if not text.strip():
            raise ValueError('整段故事不能被无意清空')
        stages[index] = {**stages[index], 'protagonist_journey': text.strip()}
    revised = {**story, 'volume_stages': stages}
    derived = normalize_volume_outline({'volume_stages': story['volume_stages']})
    if story.get('volume_arcs') == derived.get('volume_arcs'):
        revised.pop('volume_arcs', None)
    return normalize_volume_outline(revised)


def read_volume_revision_source(journal, volume_index, source):
    """Rebuild the named pre-chapter candidate from completed calls in this book."""
    from nw.novel_store import job_row

    if not isinstance(source, dict) or not all(
        isinstance(source.get(key), str) and source[key].strip()
        for key in ('job_id', 'story_task_id', 'edit_task_id')
    ):
        raise ValueError('作者改卷的来源需指定原卷任务及两项已完成的候选、编辑调用')
    request = json.loads(job_row(journal.store, source['job_id'])['request_json'])
    if any(request.get(key) != journal.request.get(key) for key in ('head', 'brief_ref')):
        raise ValueError('作者改卷的来源与当前书的分支修订或创作简报不一致')

    def completed(task_id, stage):
        row = journal.store.connection.execute(
            """SELECT s.step_key, t.result_json FROM novel_steps s JOIN task_calls t
                   ON t.id=json_extract(s.output_json, '$.task_id') AND t.budget_id=s.job_id
               WHERE s.job_id=? AND s.status='DONE' AND t.id=?
                   AND t.finish_reason='complete' AND t.validation='VALID'""",
            (source['job_id'], task_id),
        ).fetchone()
        key = f'sixstep:volume_outline:{volume_index}:{stage}'
        if not row or not re.fullmatch(re.escape(key) + r'(?::kb\d+)?(?::jsonfix)?', row['step_key']):
            raise ValueError('作者改卷的来源调用不属于指定卷的对应步骤')
        result = json.loads(row['result_json'])
        if not isinstance(result, dict):
            raise ValueError('作者改卷的来源调用缺少完整有效的结果')
        return result

    story = completed(source['story_task_id'], 'sub1_story')
    if not story.get('volume_stages'):
        raise ValueError('作者改卷需要已经产生卷级阶段的候选')
    return apply_volume_edits(story, completed(source['edit_task_id'], 'stage_edit'))


def apply_author_volume_revision(story, revision, volume_index):
    if (type(revision.get('volume_index')) is not int or revision['volume_index'] != volume_index
            or revision.get('base_sha256') != content_sha256(story)):
        raise ValueError('作者改卷指定的卷号或原候选指纹不一致')
    if not isinstance(revision.get('reason'), str) or not revision['reason'].strip():
        raise ValueError('作者改卷需要记录采纳理由')
    adopted = apply_volume_edits(story, revision)
    if adopted is not story and story.get('text') and story['text'] == volume_stage_display_text(story['volume_stages']):
        adopted['text'] = volume_stage_display_text(adopted['volume_stages'])
    return adopted

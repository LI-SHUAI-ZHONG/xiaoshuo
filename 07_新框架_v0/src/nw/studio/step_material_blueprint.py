"""Expose the six production steps and the material files actually read by them."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

from nw.materials.phase_routes import ORDER, POLICY, REQUIRES
from nw.materials.step_organizer import MANIFEST_NAME, load_rules
from nw.step_materials_reader import ensure_step_materials
from nw.studio.corpus_catalog import DOMAINS, SCHEMA_VERSION, domains_for
from nw.studio.method_catalog import CONSUMERS, METHOD_FIELDS, STAGES, TASKS, output_artifacts

MATERIAL_NATURES: dict[str, dict[str, Any]] = {
    'rule_constraint': {
        'id': 'rule_constraint',
        'name': '规则与约束类',
        'description': '决定故事中什么可以发生、什么被禁止、触发门槛、资源成本与例外边界。',
        'primary_steps': ['story_cards', 'review_and_update'],
    },
    'functional_role': {
        'id': 'functional_role',
        'name': '功能与作用类',
        'description': '说明人物、配角、事件、支线或章场在推进故事、制造阻力、形成交汇中承担的实际作用。',
        'primary_steps': ['story_cards', 'chapter_card'],
    },
    'method_technique': {
        'id': 'method_technique',
        'name': '方式与技法类',
        'description': '说明作者具体用什么行动博弈、叙述时序、视角权限、信息披露次序或段落技法实现叙事效果。',
        'primary_steps': ['chapter_card', 'draft_chapter'],
    },
    'structural_causal': {
        'id': 'structural_causal',
        'name': '结构与因果链类',
        'description': '定义类型承诺、组合适配、全书主线、钩子接力、伏笔埋收与跨章承接的宏观组织逻辑。',
        'primary_steps': ['book_outline', 'volume_outline', 'chapter_card'],
    },
    'observable_anchor': {
        'id': 'observable_anchor',
        'name': '表现锚点与感官节拍类',
        'description': '把抽象情绪、状态变化、身份线索与空间氛围落实为当前视角可感知的具象动作、物件、外貌与嗓音细节。',
        'primary_steps': ['draft_chapter'],
    },
    'verification_gate': {
        'id': 'verification_gate',
        'name': '核验与收口判据类',
        'description': '把已采用的规则、技法与状态变化转为可独立核查的正文证据口径与连续性收口条件。',
        'primary_steps': ['review_and_update'],
    },
}


DECOMPOSITION_METHODOLOGY: list[dict[str, str]] = [
    {
        'step': 'read',
        'order': '1',
        'name': '读取（原文与范围定位）',
        'summary': '通读映射 + 章场细拆，保留精确 Unicode 原文引文、章节范围、故事时间与文本顺序差异，区隔非正文章节（前言/感言）。',
    },
    {
        'step': 'retrieve',
        'order': '2',
        'name': '检索（按步骤资料需求定向回查）',
        'summary': '按新版六步流程实际读取的资料需求分类，在原文事件、人物、关系和段落中定向检索可证实实例并跨章关联。',
    },
    {
        'step': 'judge_function',
        'order': '3',
        'name': '判定作用性（功能与效果）',
        'summary': '判定该处原文承担的实际功能：改变了谁的目标、认知、关系或局面？引发了什么读者预期、情绪转向或跨章承接？删去会损失什么？',
    },
    {
        'step': 'judge_method',
        'order': '4',
        'name': '判定方式性（可迁移做法与绑定步骤）',
        'summary': '剥离原作人名与情节，归纳达成该作用的具体操作方式、所需前置、适用条件与不适用边界，并按资料性质精准指向适用的六步环节和可观察的结果。',
    },
]



_DOMAIN_TASKS = {
    'main_plot': ('main_plot', 'hook'),
    'subplot': ('subplot',),
    'character_arc': ('character_arc', 'relationships'),
    'hook': ('hook',),
    'foreshadow': ('foreshadow',),
    'information': ('information',),
    'pacing': ('pacing',),
    'world_rules': ('world_rules',),
    'narration': ('narration', 'expression', 'anchors'),
    'chapter_progress': ('chapter_outline', 'event_chain', 'state_change'),
    'cast_entry': ('character_arc', 'scene_composition'),
    'cast_roster': ('relationships', 'scene_composition'),
}


def domain_bindings(version: int | None = None) -> dict[str, dict[str, Any]]:
    result = {}
    rules = {s['step_id']: s for s in load_rules()['steps']}
    for domain in domains_for(SCHEMA_VERSION if version is None else version):
        tasks = [TASKS[task] for task in _DOMAIN_TASKS[domain]]
        stages = [stage for stage in ORDER if any(stage in task['stages'] for task in tasks)]
        result[domain] = {
            'name': DOMAINS[domain], 'target_steps': stages,
            'target_step_names': [STAGES[stage] for stage in stages],
            'recommended_tasks': [task['id'] for task in tasks],
            'recommended_task_names': [task['name'] for task in tasks],
            'retrieval_cues': '回查相关人物、事件以及能定位的原作短引。',
            'functional_judgment': '按原文说明这一处实际改变了什么。',
            'method_judgment': ' '.join(task['purpose'] for task in tasks),
            'target_outputs': [{'stage': stage, 'fields': sorted(METHOD_FIELDS[stage])} for stage in stages],
            'downstream_consumers': list(dict.fromkeys(rules[stage]['execution']['next_step'] for stage in stages)),
        }
    return result


def domain_prompt_guide(domain: str, *, craft: bool = True) -> str:
    spec = domain_bindings().get(domain)
    if spec is None:
        return ''
    return (f"按{spec['name']}回查原作证据，提炼适用条件与具体做法。"
            f"用于{'、'.join(spec['target_step_names'])}。{spec['method_judgment']}")


def method_derivation_guide(domain: str) -> dict[str, Any]:
    spec = domain_bindings().get(domain)
    if spec is None:
        return {}
    rules = {step['step_id']: step for step in load_rules()['steps']}
    return {
        'source_domain': domain, 'source_domain_name': spec['name'],
        'target_steps': [{'step': step, 'step_name': STAGES[step], 'usage_rules': rules[step]['usage_rules']}
                         for step in spec['target_steps']],
        'recommended_tasks': [TASKS[task] for task in spec['recommended_tasks']],
        'recommended_outputs': spec['target_outputs'],
        'recommended_consumers': [{'id': step, 'name': CONSUMERS[step]} for step in spec['downstream_consumers']],
        'functional_role_check': spec['functional_judgment'],
        'method_pattern_check': spec['method_judgment'],
    }


def build_step_blueprint(library: Any = None, *, workspace: Path | None = None) -> dict[str, Any]:
    from nw.workflow_v2 import six_step_overview

    if workspace is None and library is not None:
        workspace = library.workspace
    root = ensure_step_materials(workspace) if workspace is not None else None
    rules = load_rules()
    steps = []
    for step in rules['steps']:
        step_id = step['step_id']
        if root is None:
            files = [{**file, 'item_count': None} for file in step['functional_files']]
        else:
            manifest = json.loads((root / step['dir_name'] / MANIFEST_NAME).read_text(encoding='utf-8'))
            files = manifest['functional_files']
        steps.append({
            **step, 'order': step['step_order'], 'name': step['title'], 'requires': list(REQUIRES[step_id]),
            'functional_files': files, 'output_fields': sorted(METHOD_FIELDS[step_id]),
            'output_artifact_kinds': {field: output_artifacts(step_id, field) for field in METHOD_FIELDS[step_id]},
            'recommended_tasks': [task['id'] for task in TASKS.values() if step_id in task['stages']],
        })
    return {
        'schema_version': rules['schema_version'], 'policy': POLICY,
        'material_policy': rules['policy'], 'material_index_ready': root is not None,
        'global_retrieval_rules': rules['global_retrieval_rules'],
        'methodology': deepcopy(DECOMPOSITION_METHODOLOGY), 'steps': steps,
        'creative_workflow': six_step_overview(),
        'domain_bindings': domain_bindings(),
        'summary': {'total_steps': len(steps), 'design_steps': 4, 'execution_steps': 2},
    }

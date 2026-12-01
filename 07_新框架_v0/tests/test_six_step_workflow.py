"""End-to-end verification of the redesigned 6-step readable-design-doc workflow.

Uses 《楼顶那块地》 to verify:
1. Step 1 (book_outline) -> Step 2 (story_cards with asymmetric relations) ->
   Step 3 (single-volume 0-call reuse) -> Step 4 (chapter_card, 1 scene by default,
   zero action_design / expression_design / bind_scope calls).
2. Step 5 (draft_chapter) with Option 1C hybrid KB lookup (pre-draft reference pack
   + mid-draft `{"kb_query": "..."}` lookup without usage receipts).
3. Step 6 (review_and_update): 4-point review without action-order receipts;
   pending changes stay on StateDelta until approval; rejecting a draft does NOT
   mutate character cards; accepting a draft atomically updates character cards
   (asymmetric relations + knowledge_scope + chapter-stamped state_history);
   and main-branch continuation directly starts Chapter 2 without forcing a branch fork.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'src'))

from nw.cards import read_card
from nw.config import Config
from nw.llm.base import GenResult
from nw.novel_flow import resume_job
from nw.novel_store import JobRequest, show_job, start_job
from nw.store import Store
from nw.story_models import CardRef
from nw.story_state import adopt_story, current_head, revision_state
from nw.task_models import Budget
from nw.writer_kb import format_kb_lookup_reply, parse_kb_query


class ScriptedProvider:
    name = 'fake'

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict]] = []

    def generate(self, messages: list[dict], **params) -> GenResult:
        self.calls.append(messages)
        if not self._responses:
            raise AssertionError(f'Unexpected extra LLM call #{len(self.calls)}')
        text = self._responses.pop(0)
        return GenResult(text=text, finish_reason='complete', usage={'total_tokens': 100}, request_id=f'req-{len(self.calls)}', raw={})


def _make_config() -> Config:
    return Config(
        provider='fake',
        base_url='',
        model='scripted-v1',
        api_key_env='',
        timeout=30,
        params={},
        workspace='workspace',
        context_window_tokens=128000,
    )


class SixStepWorkflowTests(unittest.TestCase):
    def test_kb_query_parser_and_formatter(self) -> None:
        self.assertEqual(
            parse_kb_query('{"kb_query": "争执停顿与手部动作", "category": "action"}'),
            {'kb_query': '争执停顿与手部动作', 'category': 'action'},
        )
        self.assertIsNone(parse_kb_query('阿琴蹲在菜箱边，手里还捏着半截湿绳。'))
        reply = format_kb_lookup_reply('争执停顿', [{'key': '动作停顿', 'profile': 'expression', 'excerpt': '先写手上的活停顿半拍，再开口。'}])
        self.assertIn('无需交回执', reply)
        self.assertIn('动作停顿', reply)

    def test_full_six_step_flow_rooftop_garden(self) -> None:
        book_outline_json = json.dumps({
            'title': '楼顶那块地',
            'reader_promise': '克制写实的邻里权益冲突与账目疑点',
            'protagonist_want': '阿琴想保住楼顶这茬菜的交付，同时不越权替邻居作主',
            'conflict': '物业限当天清出楼顶消防通道，各家菜箱利益与权限纠缠',
            'resistance': '时间紧迫、邻居各自盘算、公共账目不清',
            'choice': '阿琴决定先撤自己的菜箱，不替别人作主',
            'key_turns': '撤箱损失原定交付；章末翻账发现“代”字疑点',
            'cost': '阿琴失去这茬菜的原定交付收入',
            'consequence': '通道按时清出，但账目疑点迫使她追查下去',
            'ending_direction': '理清楼顶公共账目与邻里边界',
            'ending_echo': '回应“谁有权替别人作主”',
            'single_volume': True,
        }, ensure_ascii=False)

        story_cards_json = json.dumps({
            'world_cards': [{
                'id': 'w_rooftop',
                'title': '楼顶菜地与消防通道规定',
                'rule': '物业要求当天清出消防通道，各箱主只对自家菜箱有处置权',
                'limits': '任何住户不得擅自搬动或代签他人菜箱',
                'locations': '老居民楼顶层平台',
                'resources': '当茬成熟蔬菜与公摊维护账本',
                'permissions': '仅箱主本人可决定撤箱方式',
            }],
            'character_cards': [
                {
                    'id': 'c_aqin',
                    'name': '阿琴',
                    'role': '主角',
                    'want': '按时交付这茬菜并守住邻里体面',
                    'situation': '当天必须清出通道，菜箱尚未收完',
                    'knowledge_scope': '知道清理期限和自家菜箱情况，尚不知道公共账本背后的隐情',
                    'ability_limits': '只能处置自家菜箱，无权替其他箱主作主',
                    'speech_and_habits': '说话直但不抢话，急的时候先低头干手上的活',
                    'arc_start': '习惯默默扛事，不愿当面撕破脸',
                    'arc_direction': '从忍让转向据理查清账目与边界',
                    'asymmetric_relations': [{
                        'target_id': 'c_laozhou',
                        'target_name': '老周',
                        'attitude': '客气但保留三分防备',
                        'trust': '中等偏低',
                        'knows_about_target': '知道老周管过公摊账，不知账上有“代”字',
                    }],
                },
                {
                    'id': 'c_laozhou',
                    'name': '老周',
                    'role': '邻居箱主',
                    'want': '保住自家菜箱少受损失',
                    'situation': '也在楼顶清箱，言语间试探大家口风',
                    'knowledge_scope': '知道账本经手情况',
                    'ability_limits': '同样无权强制别人撤箱',
                    'speech_and_habits': '爱打圆场，碰到钱账就岔开话题',
                    'arc_start': '想息事宁人',
                    'arc_direction': '在追查下被迫摊牌',
                    'asymmetric_relations': [{
                        'target_id': 'c_aqin',
                        'target_name': '阿琴',
                        'attitude': '觉得阿琴好说话、不会细究账目',
                        'trust': '高（误以为她不会翻旧账）',
                        'knows_about_target': '知道阿琴急着交这茬菜',
                    }],
                },
            ],
        }, ensure_ascii=False)

        ch1_card_json = json.dumps({
            'title': '清通道',
            'inherits_from': '开书第一场：物业限当天清出楼顶消防通道',
            'pov': 'c_aqin',
            'characters': ['c_aqin', 'c_laozhou'],
            'core_event': '阿琴决定先撤自己的菜箱，因此失去这茬菜的原定交付；其他箱主各自决定怎么撤。',
            'goal': '在当天清出通道，同时不越权替别人作主',
            'key_choice_and_cost': '阿琴主动撤自己的箱，损失原定交付；坚持让其他箱主各自决定',
            'consequence': '通道让出来了，阿琴在收账本时看见一个“代”字，只知道有疑点',
            'knowledge_boundary': '阿琴只看到账上的“代”字，尚不知道是谁代签、代了什么',
            'reader_gains': '明白阿琴的牺牲、权限边界以及账本上的“代”字悬念',
            'chapter_hook': '账本边角那个“代”字到底是谁写的？',
            'scene_splits': [],
        }, ensure_ascii=False)

        # Writer turn 1: optional mid-draft KB lookup (Option 1C)
        writer_kb_lookup = json.dumps({'kb_query': '邻里争执与手部动作停顿', 'category': 'action'}, ensure_ascii=False)
        # Writer turn 2: full chapter prose
        ch1_prose = (
            '午后风从楼顶女儿墙刮过去，阿琴蹲在自家菜箱边，手里的剪刀顿了顿，把最后几把还没长齐的青菜割进筐里。'
            '这茬菜原本说好明天一早送去菜站，现在通道限今天清出来，她只能先撤自己的箱，这一茬的交付算是黄了。\n\n'
            '老周拎着空桶走过来，劝她顺手把隔壁两家的箱也挪了。阿琴摇摇头，说各家箱子各家作主，她只管自己的。'
            '几户人吵了两句，最后还是各自搬各自的。\n\n'
            '傍晚收完箱子，阿琴翻开公摊账本核对清理费，在去年秋天的那一栏边角，忽然看见一个细小的“代”字。'
            '她盯着那个字看了一会儿，心里沉了沉，却还不知道究竟是谁代的、代了什么。'
        )
        # Review pass (4-point review, NO material_checks receipts!)
        review_pass_json = json.dumps({
            'recommendation': 'pass',
            'notes': '剧情、权限边界、代价牺牲与“代”字知情边界均自然成立，文字克制有效。',
            'core_changes': [],
        }, ensure_ascii=False)

        # Extract pending delta: asymmetric relation shift + knowledge update on c_aqin
        idx_dai = ch1_prose.index('看见一个细小的“代”字')
        idx_rel = ch1_prose.index('劝她顺手把隔壁两家的箱也挪了')
        extract_json = json.dumps({
            'operations': [
                {
                    'op': 'set',
                    'entity_id': 'c_laozhou',
                    'predicate': 'trust',
                    'holder': 'c_aqin',
                    'claim': 'fact',
                    'story_order': 1,
                    'disclosure_order': [1, 1, 0],
                    'expected_old': None,
                    'new_value': '察觉老周试图推责，信任度下降',
                    'evidence': [{'draft_id': '__DRAFT_ID__', 'text_sha256': '__DRAFT_SHA__', 'start': idx_rel, 'end': idx_rel + 14}],
                },
                {
                    'op': 'set',
                    'entity_id': 'w_rooftop',
                    'predicate': 'discover_ledger_mark',
                    'holder': 'c_aqin',
                    'claim': 'suspicion',
                    'story_order': 1,
                    'disclosure_order': [1, 1, 0],
                    'expected_old': None,
                    'new_value': '发现公摊账本上有“代”字疑点，尚不知内情',
                    'evidence': [{'draft_id': '__DRAFT_ID__', 'text_sha256': '__DRAFT_SHA__', 'start': idx_dai, 'end': idx_dai + 11}],
                },
            ],
        }, ensure_ascii=False)
        fact_review_json = json.dumps({'findings': []}, ensure_ascii=False)

        ch2_card_json = json.dumps({
            'title': '问那个代字',
            'inherits_from': '承接第1章：通道已清，阿琴发现账本上的“代”字疑点',
            'pov': 'c_aqin',
            'characters': ['c_aqin', 'c_laozhou'],
            'core_event': '阿琴拿着账本向老周求证“代”字的来历',
            'goal': '弄清“代”字由谁经手',
            'key_choice_and_cost': '当面追问意味着打破邻里表面客气',
            'consequence': '老周含糊其辞，反而坐实了账目另有隐情',
            'knowledge_boundary': '阿琴仍只掌握账本字迹线索',
            'reader_gains': '确认老周在隐瞒关键经手人',
            'chapter_hook': '账本后页少了一张收据',
            'scene_splits': [],
        }, ensure_ascii=False)

        with tempfile.TemporaryDirectory() as tmp:
            project_dir = pathlib.Path(tmp) / 'rooftop'
            with Store(project_dir, test_mode=True, create=True) as store:
                store.init_project('楼顶那块地')
                store.add_brief('物业要求当天清出楼顶消防通道，阿琴撤箱并发现账本“代”字。', '现实克制，不越权不剧透。')
                adopt_story(store, {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
                                    'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []}, {})
                cfg = _make_config()
                budget = Budget(max_calls=30, context_char_limit=150000, output_limit=4096, max_revisions=2)

                # ── Steps 1–4: Book -> Story Cards -> Volume (0-call reuse) -> Chapter 1 Card ──
                design_provider = ScriptedProvider([book_outline_json, story_cards_json, ch1_card_json])
                design_job = start_job(store, JobRequest('design', design_scope='book', budget=budget,
                                                         planning_hierarchy=True, creative_workflow=True))
                res = resume_job(store, design_job.id, design_provider, cfg)
                self.assertEqual(res.status, 'DONE', res.reason)
                # Exactly 3 LLM calls total (book_outline + story_cards + chapter_1_card; volume reused with 0 calls!)
                self.assertEqual(len(design_provider.calls), 3)

                scenes = store.list('scene')
                self.assertEqual(len(scenes), 1)
                scene1 = scenes[0]

                # Verify asymmetric relations were preserved distinctly on c_aqin vs c_laozhou.
                head = current_head(store, 'main')
                snap = revision_state(store, head)
                by_id = {r['card_id']: read_card(store, CardRef(r['card_id'], r['version'])) for r in snap['settings']}
                self.assertEqual(by_id['c_aqin']['version'], 1)
                self.assertTrue(by_id['volume_1']['body']['reused_from_book'])
                self.assertNotIn('pacing_table', by_id['volume_1']['body'])
                self.assertNotEqual(
                    by_id['c_aqin']['body']['asymmetric_relations'][0]['trust'],
                    by_id['c_laozhou']['body']['asymmetric_relations'][0]['trust'],
                )

                # ── Step 5 & 6: Draft (with 1 mid-draft KB lookup) -> 4-point Review -> Pending Delta ──
                class DynamicExtractProvider(ScriptedProvider):
                    def generate(self, messages: list[dict], **params) -> GenResult:
                        raw = super().generate(messages, **params)
                        if '__DRAFT_ID__' in raw.text:
                            payload = json.loads(messages[-1]['content'])
                            d_id = payload['draft']['id']
                            d_sha = payload['evidence_format']['text_sha256']
                            raw.text = raw.text.replace('__DRAFT_ID__', d_id).replace('__DRAFT_SHA__', d_sha)
                        return raw

                write_provider = DynamicExtractProvider([
                    writer_kb_lookup,
                    ch1_prose,
                    review_pass_json,
                    extract_json,
                    fact_review_json,
                ])
                from nw.studio.api import StudioService
                from nw.studio.library import LibraryService
                from nw.studio.production import ProductionService

                studio = StudioService(pathlib.Path(tmp))
                production = ProductionService(studio, LibraryService(studio.workspace), test_mode=True,
                                               runtime_factory=lambda: (cfg, write_provider))
                novel_id = store.project().id
                self.assertTrue(production.db.add(novel_id, project_dir.name, store.project().name, {}))
                legacy_job = start_job(store, JobRequest('design', design_scope='chapter', budget=budget))
                with store.connection:
                    store.connection.execute("UPDATE novel_jobs SET status='BLOCKED',step_key='plan:chapter:propose' WHERE id=?",
                                             (legacy_job.id,))
                production.db.update(novel_id, job_id=legacy_job.id)
                progress = production.progress(novel_id)
                self.assertEqual(progress['current_stage'], 'draft_chapter')
                self.assertEqual(progress['next_action']['kind'], 'run')
                self.assertTrue(any(node['status'] == 'archived' for node in progress['tree']))
                write = production.run(novel_id, {})
                write_job_id = write['job_id']
                self.assertNotEqual(write_job_id, legacy_job.id)
                self.assertEqual(show_job(store, legacy_job.id).status, 'STALE')
                production._workers[novel_id].join(timeout=10)

                # First run pauses at batch:confirm; cards must NOT be mutated yet!
                paused = show_job(store, write_job_id)
                self.assertEqual(paused.status, 'WAITING', paused.reason)
                snap_before_accept = revision_state(store, current_head(store, 'main'))
                aqin_before = next(r for r in snap_before_accept['settings'] if r['card_id'] == 'c_aqin')
                self.assertEqual(aqin_before['version'], 1)

                # Now approve & accept -> character card c_aqin MUST be updated to version 2 with chapter=1!
                def approve_batch(step_key: str, target: dict) -> dict:
                    return {'action': 'accept', 'reason': '第1章审稿通过，确认定稿并更新卡片'}

                accepted = resume_job(store, write_job_id, write_provider, cfg, decision=approve_batch)
                self.assertEqual(accepted.status, 'DONE')

                snap_after = revision_state(store, current_head(store, 'main'))
                by_id_after = {r['card_id']: read_card(store, CardRef(r['card_id'], r['version'])) for r in snap_after['settings']}
                aqin_v2 = by_id_after['c_aqin']
                laozhou_v1 = by_id_after['c_laozhou']
                self.assertEqual(aqin_v2['version'], 2)
                self.assertEqual(aqin_v2['body']['updated_at_chapter'], 1)
                self.assertIn('信任度下降', aqin_v2['body']['asymmetric_relations'][0]['trust'])
                self.assertIn('代”字', aqin_v2['body']['knowledge_scope'])
                # Asymmetric check: laozhou's own card was NOT overwritten by aqin's private suspicion!
                self.assertEqual(laozhou_v1['version'], 1)

                # ── Seamless Continuation: Chapter 2 directly on main branch ──
                # Verify Chapter 1 acceptance automatically recorded actual_summary on chapter_1 card!
                ch1_after = by_id_after['chapter_1']
                self.assertIn('actual_summary', ch1_after['body'])
                self.assertIn('代', ch1_after['body']['actual_summary'])

                ch2_provider = ScriptedProvider([ch2_card_json])
                ch2_job = start_job(store, JobRequest('design', design_scope='chapter', budget=budget,
                                                      planning_hierarchy=True, creative_workflow=True))
                ch2_res = resume_job(store, ch2_job.id, ch2_provider, cfg)
                self.assertEqual(ch2_res.status, 'DONE')
                # Verify Chapter 2 received Chapter 1's actual prose tail!
                ch2_payload = json.loads(ch2_provider.calls[0][-1]['content'])
                self.assertIn('previous_prose_tail', ch2_payload)
                self.assertIn('代', ch2_payload['previous_prose_tail'])
                self.assertEqual(len(store.list('chapter')), 2)
                self.assertEqual(len(store.list('scene')), 2)

        # Exercise actual desktop entry points through both author gates. No
        # manually created cards, explicit writer job, or candidate branch.
        direction_text = (
            '[FAKE] 阿琴从清理消防通道时发现的账本疑点着手。\n\n'
            '她询问邻居，同时保留各自处理菜箱的决定权。  '
        )
        multi_volume_outline = '{"title":"[FAKE] 楼顶那块地","text":"阿琴清消防通道时发现账本疑点，查清代签权从何而来。"}'
        volume_outline = '{"title":"[FAKE] 楼顶之争","text":"阿琴先清通道，再从公摊账入手查清谁有权搬箱。"}'
        brief_cards = json.loads(story_cards_json)
        world_note = '各箱主只有权搬自家的菜箱，楼顶的消防通道须当天清出。'
        cast_note = '阿琴想按时交付这一茬菜，急的时候先低头干手上的活。'
        brief_cards['world_cards'] = [{'id': 'w_rooftop', 'title': '楼顶通道', 'text': world_note}]
        aqin = brief_cards['character_cards'][0]
        for key in ('want', 'role'):
            aqin.pop(key)
        aqin['text'] = cast_note
        chapter_one_card = json.loads(ch1_card_json)
        chapter_note = '阿琴先撤自己的箱，再从收据上发现“代”字。'
        for key in ('goal', 'consequence'):
            chapter_one_card.pop(key)
        chapter_one_card.update(text=chapter_note, pov='阿琴')
        ch2_prose = '[FAKE] 阿琴摊开公摊账本，指了指收据边的代字，老周把桶朝自己那边挪了一下。'
        provider = DynamicExtractProvider([
            direction_text,
            multi_volume_outline, json.dumps(brief_cards, ensure_ascii=False),
            volume_outline, json.dumps(chapter_one_card, ensure_ascii=False),
            writer_kb_lookup, ch1_prose, review_pass_json, extract_json, fact_review_json,
            ch2_card_json, ch2_prose,
            review_pass_json, '{"operations":[]}', fact_review_json,
        ])

        class IsolatedStudio(StudioService):
            def _open_store(self, project_name: str, *, create: bool = False) -> Store:
                return Store(self.workspace / project_name, projects_root=self.projects_root,
                             create=create, test_mode=True)

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            studio = IsolatedStudio(root / 'workspace', projects_root=root / 'books')
            app = ProductionService(studio, LibraryService(studio.workspace), test_mode=True,
                                    runtime_factory=lambda: (_make_config(), provider))
            created = app.create({
                'title': '[FAKE] 客户端六步验收', 'idea': '清理通道时发现账本疑点。',
                'genre_ids': ['GENRE_DUSHI'], 'design_mode': 'auto', 'direction_review': True, 'chapter_count': 2,
                'tone_ids': ['TONE_SERIOUS'], 'auto_recommendations': True, 'method_policy_mode': 'strict_corpus',
            })
            ident = created['novel']['id']
            self.assertEqual(created['run'], {'status': 'PROJECT_CARD_SAVED', 'job_id': None})
            self.assertEqual(app.progress(ident)['next_action']['kind'], 'project_card')
            receipt = created['project_card']
            card_path = pathlib.Path(receipt['path'])
            self.assertEqual(card_path, root / 'books' / created['novel']['project_dir'] / '成品' / 'project_card.json')
            with app.open_store(app.db.get(ident)) as store:
                self.assertEqual(store.connection.execute('SELECT COUNT(*) FROM novel_jobs').fetchone()[0], 0)
            self.assertIsNone(app.run(ident, {})['job_id'])
            card_path.unlink()
            with self.assertRaisesRegex(ValueError, 'PROJECT_CARD_REQUIRED'):
                app.confirm_project_card(ident, {'sha256': receipt['sha256']})
            self.assertEqual(app.run(ident, {}, retry=True)['status'], 'PROJECT_CARD_REQUIRED')
            self.assertFalse(provider.calls)
            self.assertEqual(app.save_pending_project_card(ident), receipt)
            started = app.confirm_project_card(ident, {'sha256': receipt['sha256']})
            with self.assertRaisesRegex(ValueError, '已经|已处理'):
                app.confirm_project_card(ident, {'sha256': receipt['sha256']})

            def snapshot() -> dict:
                worker = app._workers[ident]
                worker.join(timeout=10)
                self.assertFalse(worker.is_alive())
                return app.progress(ident)

            direction = snapshot()
            self.assertEqual(direction['current_stage'], 'book_outline', direction['reason'])
            self.assertEqual(direction['next_action']['label'], '选择全书方向')
            self.assertEqual(len(provider.calls), 1)
            with app.open_store(app.db.get(ident)) as store:
                card_path = store.data_file('成品', 'project_card.json')
                self.assertTrue(card_path.is_file(), card_path)
                stored_card = card_path.read_bytes()
                card = json.loads(stored_card.decode('utf-8'))
                self.assertEqual(card['project_id'], store.project().id)
                self.assertEqual(card['author_idea'], '清理通道时发现账本疑点。')
                self.assertTrue(any(genre['id'] == 'GENRE_DUSHI' and genre['definition']
                                    for genre in card['genres']))
                job = show_job(store, direction['job']['id'])
                request_row = store.connection.execute(
                    'SELECT request_json FROM novel_jobs WHERE id=?', (job.id,),
                ).fetchone()
                direction_input = json.loads(request_row[0])['governance_inputs']['direction_input']['text']
            self.assertEqual(provider.calls[0][-1]['content'], direction_input)
            self.assertIn('清理通道时发现账本疑点。', direction_input)
            self.assertEqual(app.detail(ident)['project_card_path'], str(card_path))
            reference = json.loads(provider.calls[0][-2]['content'])['project_card_reference']
            self.assertEqual(reference['card'], card)
            self.assertIn('参考', reference['instruction'])
            gate = direction['gates'][0]
            candidates = gate['target']['candidates']
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0]['text'], direction_text)
            app.decide(ident, gate['id'], {'token': gate['token'], 'action': 'approve', 'reason': '隔离测试确认',
                                          'root': candidates[0]['id']})

            chapter_one = snapshot()
            approved = json.loads(provider.calls[1][-1]['content'])['approved_direction']
            self.assertEqual(approved['candidate'], candidates[0])
            self.assertEqual(chapter_one['status'], 'WAITING', chapter_one['reason'])
            self.assertEqual(chapter_one['current_stage'], 'review_and_update')
            self.assertEqual(chapter_one['next_action']['label'], '确认定稿并更新卡片')
            self.assertNotEqual(chapter_one['job']['id'], started['job_id'])
            self.assertEqual(chapter_one['job']['step'], 'batch:confirm')
            self.assertTrue(chapter_one['tree'][0]['children'][-1]['output']['members'][0]['body']['title'])
            from nw.context.briefing_compiler import compile_writer_briefing
            context = json.loads(provider.calls[5][-1]['content'])
            writer_input = compile_writer_briefing(context)
            for received in (world_note, cast_note, chapter_note):
                self.assertIn(received, writer_input)
            gate = chapter_one['gates'][0]
            app.decide(ident, gate['id'], {'token': gate['token'], 'action': 'accept', 'reason': '隔离测试定稿'})

            chapter_two = snapshot()
            self.assertEqual(chapter_two['status'], 'WAITING', chapter_two['reason'])
            self.assertEqual(chapter_two['job']['step'], 'batch:confirm')
            self.assertEqual(chapter_two['branch_id'], 'main')
            self.assertFalse(chapter_two['continuation']['needs_candidate_branch'])
            second_plan = json.loads(provider.calls[10][-1]['content'])
            self.assertIn('代', second_plan['previous_prose_tail'])
            aqin = next(row for row in second_plan['character_cards'] if row['id'] == 'c_aqin')
            self.assertEqual(aqin['updated_at_chapter'], 1)

            gate = chapter_two['gates'][0]
            app.decide(ident, gate['id'], {'token': gate['token'], 'action': 'accept', 'reason': '隔离测试定稿'})
            final = snapshot()
            self.assertEqual(final['status'], 'DONE', final['reason'])
            self.assertEqual(final['continuation']['latest_completed_chapter'], 2)
            self.assertNotIn('scene_design', json.dumps(final['workflow_overview'], ensure_ascii=False))
            old_card_path = card_path.parent.parent / card_path.name
            card_path.rename(old_card_path)
            exported, _ = app.export(ident, 'txt')
            self.assertEqual((card_path.parent / '全书.txt').read_text(encoding='utf-8'), exported)
            self.assertEqual(card_path.read_bytes(), stored_card)
            self.assertFalse(old_card_path.exists())
            self.assertEqual(app.finish(ident)['status'], 'DONE')
            for manuscript in ('全书.txt', '全书.md'):
                prose = (card_path.parent / manuscript).read_text(encoding='utf-8')
                self.assertIn(ch1_prose, prose)
                self.assertIn(ch2_prose, prose)
            self.assertEqual(card_path.read_bytes(), stored_card)
            self.assertEqual(len(provider.calls), 15)
            for number, stage in ((1, '书纲'), (2, '设定卡'), (3, '卷纲'), (4, '第一章章卡'), (10, '第二章章卡')):
                with self.subTest(stage=stage):
                    payload = json.loads(provider.calls[number][-1]['content'])
                    self.assertEqual(payload['project_card_reference'], reference)
            for number, stage in ((5, '第一章正文'), (6, '第一章查库后正文'), (7, '第一章审稿'),
                                  (11, '第二章正文'), (12, '第二章审稿')):
                with self.subTest(stage=stage):
                    messages = provider.calls[number]
                    payload = json.loads(messages[1 if number == 6 else -1]['content'])
                    items = payload.get('context', payload)['items']
                    item = next(item for item in items if item['source'] == 'project_card_reference')
                    self.assertEqual(json.loads(item['text']), reference)
            for number, stage in ((8, '第一章状态提取'), (9, '第一章事实复核'),
                                  (13, '第二章状态提取'), (14, '第二章事实复核')):
                with self.subTest(stage=stage):
                    payload = json.loads(provider.calls[number][-1]['content'])
                    self.assertEqual(payload['context']['project_card_reference'], reference)

    def test_directions_use_supplied_text_without_a_project_card(self) -> None:
        input_text = '  旧照片上的站牌换过两次。\n\n把这个细节留到故事中段。  '
        outputs = ('[FAKE] 从照片里的旅客入手。', '[FAKE] 从拆下来的站牌入手。')
        provider = ScriptedProvider(['\n---\n'.join(outputs)])
        with tempfile.TemporaryDirectory() as tmp:
            with Store(pathlib.Path(tmp) / 'book', create=True, test_mode=True) as store:
                store.init_project('[FAKE] 方向交接')
                store.add_brief('该段立项文本与方向输入分开保存。', '')
                adopt_story(store, {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
                                    'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []}, {})
                job = start_job(store, JobRequest(
                    'design', design_scope='book', direction_review=True,
                    budget=Budget(max_calls=5, context_char_limit=150000, output_limit=4096),
                    governance_inputs={'direction_input': {'text': input_text}},
                ))
                result = resume_job(store, job.id, provider, _make_config())
                self.assertEqual(result.status, 'WAITING', result.reason)
                self.assertEqual(provider.calls[0][-1]['content'], input_text)
                self.assertEqual(len(provider.calls), 1)
                self.assertEqual([c['text'] for c in result.outputs['gate']['candidates']], list(outputs))

    def test_directions_wait_for_nonblank_content_before_calling_model(self) -> None:
        provider = ScriptedProvider([])
        with tempfile.TemporaryDirectory() as tmp:
            with Store(pathlib.Path(tmp) / 'book', create=True, test_mode=True) as store:
                store.init_project('[FAKE] 无方向输入')
                store.add_brief('立项信息不作为方向输入的兜底。', '')
                adopt_story(store, {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
                                    'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []}, {})
                job = start_job(store, JobRequest(
                    'design', design_scope='book', direction_review=True,
                    budget=Budget(max_calls=5, context_char_limit=150000, output_limit=4096),
                    governance_inputs={'direction_input': {'text': ' \n\t '}},
                ))
                result = resume_job(store, job.id, provider, _make_config())
                self.assertEqual(result.status, 'BLOCKED', result.reason)
                self.assertIn('DIRECTION_INPUT_REQUIRED', result.reason or '')
                self.assertEqual(provider.calls, [])

    def test_studio_retry_switches_failed_legacy_direction_to_plain_text(self) -> None:
        from nw.studio.api import StudioService
        from nw.studio.library import LibraryService
        from nw.studio.production import ProductionService

        input_text = '一页来历不明的测量笔记被夹在旧照片里。'
        output_text = '[FAKE] 从拍照的时间与笔记记录的时间相互矛盾展开。'
        provider = ScriptedProvider([output_text])
        with tempfile.TemporaryDirectory() as tmp:
            studio = StudioService(pathlib.Path(tmp))
            app = ProductionService(studio, LibraryService(studio.workspace), test_mode=True,
                                    runtime_factory=lambda: (_make_config(), provider))
            ident = 'direction-retry'
            directory = 'book'
            title = '[FAKE] 方向重试'
            self.assertTrue(app.db.add(ident, directory, title, {'direction_review': True}))
            with app.open_store({'project_dir': directory}, create=True) as store:
                project = store.init_project(title)
                app.db.update(ident, project_id=project.id)
                store.add_brief(input_text, '')
                adopt_story(store, {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
                                    'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []}, {})
                job = start_job(store, JobRequest(
                    'design', design_scope='book', direction_review=True,
                    budget=Budget(max_calls=5, context_char_limit=150000, output_limit=4096),
                ))
                old_provider = ScriptedProvider(['[FAKE] 无法按旧格式解析的响应。'])
                failed = resume_job(store, job.id, old_provider, _make_config())
                self.assertEqual(failed.status, 'BLOCKED', failed.reason)
                self.assertEqual(failed.step, 'direction:book:propose')
                app.db.update(ident, job_id=job.id)

                restarted = app.run(ident, {}, retry=True)
                worker = app._workers[ident]
                worker.join(timeout=10)
                self.assertFalse(worker.is_alive())
                self.assertNotEqual(restarted['job_id'], job.id)
                self.assertEqual(show_job(store, job.id).status, 'STALE')
                recovered = show_job(store, restarted['job_id'])
                self.assertEqual(recovered.status, 'WAITING', recovered.reason)
                self.assertEqual(provider.calls[0][-1]['content'], input_text)
                self.assertEqual(recovered.outputs['gate']['candidates'][0]['text'], output_text)

    def test_studio_continues_waiting_direction_when_upstream_content_arrives(self) -> None:
        from nw.studio.api import StudioService
        from nw.studio.library import LibraryService
        from nw.studio.production import ProductionService

        provider = ScriptedProvider(['[FAKE] 从车票上的日期展开。'])
        with tempfile.TemporaryDirectory() as tmp:
            studio = StudioService(pathlib.Path(tmp))
            app = ProductionService(studio, LibraryService(studio.workspace), test_mode=True,
                                    runtime_factory=lambda: (_make_config(), provider))
            ident, directory = 'direction-waiting', 'book'
            app.db.add(ident, directory, '[FAKE] 方向等待内容', {'direction_review': True})
            with app.open_store({'project_dir': directory}, create=True) as store:
                project = store.init_project('[FAKE] 方向等待内容')
                app.db.update(ident, project_id=project.id)
                store.add_brief('  ')
                adopt_story(store, {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
                                    'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []}, {})
                job = start_job(store, JobRequest(
                    'design', design_scope='book', direction_review=True,
                    budget=Budget(max_calls=5, context_char_limit=150000, output_limit=4096),
                    governance_inputs={'direction_input': {'text': '  '}},
                ))
                app.db.update(ident, job_id=job.id)
                app.run(ident, {})
                app._workers[ident].join(timeout=10)
                self.assertEqual(provider.calls, [])
                self.assertIn('DIRECTION_INPUT_REQUIRED', show_job(store, job.id).reason or '')

                source_text = '车票日期是星期四，乘客都以为那天是星期五。'
                store.add_brief(source_text)
                retry = app.run(ident, {}, retry=True)
                app._workers[ident].join(timeout=10)
                self.assertEqual(show_job(store, retry['job_id']).status, 'WAITING')
                self.assertEqual(provider.calls[0][-1]['content'], source_text)

    def test_step_organizer_zero_loss_two_stage_recall_and_blueprint(self) -> None:
        from nw.materials.step_organizer import organize_workspace_materials
        from nw.step_materials_reader import read_step_manifest, retrieve_step_materials
        from nw.studio.api import StudioService

        sample_rows = [
            {
                'id': 'm_pov',
                'key': '视角与知情边界规则',
                'profile': 'knowledge',
                'state': 'approved',
                'sha256': 'aaa',
                'meaning': 'POV 人物不能越界提前知道未获知的秘密，审稿需核查知情边界与信息差。',
            },
            {
                'id': 'm_action',
                'key': '手部动作停顿技法',
                'profile': 'expression',
                'state': 'approved',
                'sha256': 'bbb',
                'meaning': '争执时先写人物手上的动作停顿半拍，再交代对白与潜台词。',
            },
            {
                'id': 'm_ambiguous',
                'key': '奇特的跨题材隐喻手法',
                'profile': 'misc_unclassified',
                'state': 'approved',
                'sha256': 'ccc',
                'meaning': '用天气气压变化暗示局势暗涌的特殊比喻。',
            },
            {
                'id': 'm_bad',
                'key': '损坏条目',
                'profile': 'expression',
                'state': 'quarantined',
                'sha256': 'ddd',
                'meaning': '',
            },
        ]

        with tempfile.TemporaryDirectory() as tmp:
            ws = pathlib.Path(tmp)
            report = organize_workspace_materials(ws, rows_override=sample_rows)
            self.assertTrue(report['zero_loss_verified'])
            self.assertEqual(report['total_source_rows'], 4)
            self.assertEqual(report['general_pool_rows'], 1)
            self.assertEqual(report['unenabled_rows'], 1)
            self.assertGreaterEqual(report['multi_assigned_rows'], 1)

            # Manifest exists for Step 5 and includes execution order, retrieval_order, and usage_rules
            m5 = read_step_manifest(ws, 'draft_chapter')
            self.assertIsNotNone(m5)
            self.assertEqual(m5['step_order'], 5)
            self.assertEqual(m5['usage_policy'], 'on_demand_optional_no_receipt')
            self.assertEqual(m5['execution']['next_step'], 'review_and_update')
            self.assertTrue(len(m5['usage_rules']) >= 3)
            self.assertTrue(len(m5['global_retrieval_rules']) >= 3)
            orders = [f['retrieval_order'] for f in m5['functional_files']]
            self.assertEqual(orders, sorted(orders))
            self.assertTrue(all(f.get('when_to_read') for f in m5['functional_files']))

            # Stage 1 precision recall: action item found in Step 5 functional files
            hits_action = retrieve_step_materials(ws, 'draft_chapter', '手部动作停顿', functional_hint='动作与肢体描写', limit=3)
            self.assertTrue(any(h['id'] == 'm_action' and h['stage'] == 'step_functional' for h in hits_action))

            # Stage 2 fallback recall: ambiguous item still found via _通用与跨步资料.jsonl!
            hits_ambig = retrieve_step_materials(ws, 'draft_chapter', '天气气压变化 隐喻', limit=3)
            self.assertTrue(any(h['id'] == 'm_ambiguous' and h['stage'] == 'general_fallback' for h in hits_ambig))

            # Quarantined item must NEVER be returned
            self.assertFalse(any(h['id'] == 'm_bad' for h in hits_action + hits_ambig))

            # StudioService.pipeline_blueprint works cleanly with 6-step functional files
            svc = StudioService(ws, config_path=ws / 'studio.config.toml')
            bp = svc.pipeline_blueprint('book')
            self.assertEqual([s['stage'] for s in bp['design_steps']], ['book_outline', 'story_cards', 'volume_outline', 'chapter_card'])
            self.assertTrue(all('functional_files' in s for s in bp['design_steps']))

    def test_catalog_stages_use_only_the_current_workflow(self) -> None:
        from nw.materials.phase_routes import ORDER
        from nw.studio import catalog

        root = pathlib.Path(__file__).resolve().parents[1]
        rules = json.loads((root / 'step_material_rules.json').read_text(encoding='utf-8'))
        self.assertEqual(tuple(step['step_id'] for step in rules['steps']), ORDER)
        for slot in catalog.SLOTS:
            rows = catalog.option_map(slot)
            self.assertTrue(rows, slot)
            self.assertTrue(all(set(row.get('stages', ())) <= set(ORDER) for row in rows.values()), slot)

    def test_planning_step_on_demand_kb_lookup(self) -> None:
        from nw.materials.step_organizer import organize_workspace_materials

        sample_rows = [
            {
                'id': 'm_rel_asym',
                'key': '双向非对称信任与防备',
                'profile': 'static_relation',
                'state': 'approved',
                'sha256': 'eee',
                'meaning': '建立人物关系时分开记录甲对乙的信任与乙对甲的防备，制造互动张力。',
            },
        ]
        book_json = json.dumps({
            'title': '测试书',
            'protagonist_want': '查清真相',
            'conflict': '社区账目冲突',
            'cost': '失去体面',
            'ending_direction': '理清边界',
            'single_volume': True,
        }, ensure_ascii=False)
        plan_kb_query = json.dumps({'kb_query': '非对称信任', 'hint': '人物非对称关系与势力'}, ensure_ascii=False)
        cards_json = json.dumps({
            'world_cards': [{'id': 'w1', 'title': '楼顶', 'rule': '限期清理', 'limits': '不得代签'}],
            'character_cards': [{'id': 'c1', 'name': '阿琴', 'role': '主角', 'want': '保住菜箱', 'personality': '隐忍务实'}],
        }, ensure_ascii=False)
        ch1_json = json.dumps({
            'title': '第一章',
            'pov': 'c1',
            'characters': ['c1'],
            'core_event': '清理通道',
            'goal': '撤箱',
            'consequence': '发现账目疑点',
        }, ensure_ascii=False)

        with tempfile.TemporaryDirectory() as tmp:
            ws = pathlib.Path(tmp)
            organize_workspace_materials(ws, rows_override=sample_rows)
            project_dir = ws / 'proj'
            with Store(project_dir, test_mode=True, create=True) as store:
                store.init_project('测试书')
                store.add_brief('社区清理冲突', '克制写实')
                adopt_story(store, {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
                                    'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []}, {})
                provider = ScriptedProvider([book_json, plan_kb_query, cards_json, ch1_json])
                job = start_job(store, JobRequest('design', design_scope='book',
                                                  budget=Budget(max_calls=20, context_char_limit=150000, output_limit=4096, max_revisions=2),
                                                  planning_hierarchy=True, creative_workflow=True))
                res = resume_job(store, job.id, provider, _make_config())
                self.assertEqual(res.status, 'DONE', res.reason)
                # Call #3 (index 2) is story_cards round 2 after receiving the KB lookup reply!
                self.assertEqual(len(provider.calls), 4)
                kb_reply_msg = provider.calls[2][-1]['content']
                self.assertIn('双向非对称信任与防备', kb_reply_msg)

    def test_craft_specs_pacing_table_and_cast_recency(self) -> None:
        from nw.craft_specs import compile_craft_spec, save_craft_spec

        book_json = json.dumps({
            'title': '长卷测试',
            'protagonist_want': '查明旧案并立足江湖',
            'conflict': '门派暗流与旧案追凶',
            'cost': '暴露真实身份',
            'ending_direction': '揭开真相并重塑秩序',
            'single_volume': False,
        }, ensure_ascii=False)
        cards_json = json.dumps({
            'world_cards': [{
                'id': 'w1',
                'title': '门派规矩',
                'rule': '内门禁私斗',
                'limits': '违者废功',
                'factions_and_hierarchy': '内门长老掌卷宗，外门弟子不得夜入藏书阁',
                'time_and_terminology': '子时巡山换班，称内门执事为掌院',
            }],
            'character_cards': [
                {
                    'id': 'c1',
                    'character_tier': 'core',
                    'name': '林沉',
                    'role': '主角',
                    'want': '查明师兄死因',
                    'decision_and_bias': '凡事先留后手，宁可多疑也不轻信口供',
                    'moral_stance': '不伤无辜，但为查真相可破门规',
                    'physical_state': '左肩旧伤未愈，夜寒时发僵',
                    'arc_milestones': [
                        {'stage': '独行戒心', 'trigger': '残页牵连同门', 'status': 'active'},
                        {'stage': '首次托付', 'trigger': '与沈青背水一战', 'status': 'planned'},
                    ],
                },
                {'id': 'c2', 'character_tier': 'supporting', 'name': '沈青', 'role': '重要配角', 'want': '守住卷宗秘密'},
            ],
        }, ensure_ascii=False)
        vol_json = json.dumps({
            'title': '第一卷 · 暗流',
            'goal': '进入内门拿到旧案卷宗',
            'turn': '卷宗被毁，反倒引出幕后真凶',
            'pacing_table': [
                {
                    'chapter_range': '第1章',
                    'tension_level': '中',
                    'beat_role': '开篇破局',
                    'promise_slot': '埋下旧案残页伏笔',
                    'hook_direction': '夜探藏书阁被盯上',
                },
                {
                    'chapter_range': '第2章',
                    'tension_level': '重',
                    'beat_role': '升级试探',
                    'promise_slot': '推进残页线索',
                    'hook_direction': '沈青亮出底牌',
                },
                {
                    'chapter_range': '第3-4章',
                    'tension_level': '爆发',
                    'beat_role': '小高潮对决',
                    'promise_slot': '回收残页伏笔',
                    'hook_direction': '引出更高层黑手',
                },
            ],
        }, ensure_ascii=False)
        ch1_json = json.dumps({
            'title': '夜探残页',
            'time_and_span': '深秋子时（刚过巡山换班）',
            'location': '内门藏书阁三层偏窗与暗架',
            'pov': 'c1',
            'characters': ['c1'],
            'core_event': '林沉夜探藏书阁发现旧案残页',
            'goal': '拿到残页脱身',
            'consequence': '拿到残页但留下脚印',
            'arc_beat': '林沉（c1）发现残页牵连无辜同门，对独行不信任何人首次动摇',
        }, ensure_ascii=False)
        ch1_prose = '夜风掠过屋檐，林沉推开藏书阁偏窗，在最底层案卷里抽出一张焦边残页，转身跃出窗外时鞋底蹭落半片瓦灰。'
        review_pass_json = json.dumps({
            'recommendation': 'pass',
            'notes': '节奏准确，完成开篇破局与残页伏笔。',
            'core_changes': [],
        }, ensure_ascii=False)
        idx_page = ch1_prose.index('抽出一张焦边残页')
        extract_json = json.dumps({
            'operations': [
                {
                    'op': 'set',
                    'entity_id': 'c1',
                    'predicate': 'clue_obtained',
                    'holder': 'WORLD',
                    'claim': 'fact',
                    'story_order': 1,
                    'disclosure_order': [1, 1, 0],
                    'expected_old': None,
                    'new_value': '取得旧案焦边残页',
                    'evidence': [{'draft_id': '__DRAFT_ID__', 'text_sha256': '__DRAFT_SHA__', 'start': idx_page, 'end': idx_page + 8}],
                },
            ],
        }, ensure_ascii=False)
        ch2_json = json.dumps({
            'title': '暗室试探',
            'pov': 'c1',
            'characters': ['c1', 'c2'],
            'core_event': '沈青借盘查试探林沉',
            'goal': '稳住身份并套出情报',
            'consequence': '两人互相试出底细',
        }, ensure_ascii=False)

        with tempfile.TemporaryDirectory() as tmp:
            project_dir = pathlib.Path(tmp) / 'proj'
            with Store(project_dir, test_mode=True, create=True) as store:
                store.init_project('长卷测试')
                store.add_brief('江湖门派旧案追凶', '节奏紧凑')
                for domain in ('world', 'cast', 'plot_pacing', 'voice'):
                    sp = compile_craft_spec(domain, ['GENRE_WUXIA'], target_words=200000)
                    save_craft_spec(store, domain, sp)
                adopt_story(store, {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
                                    'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []}, {})

                # 1. Run Steps 1-4 for Chapter 1
                provider1 = ScriptedProvider([book_json, cards_json, vol_json, ch1_json])
                job1 = start_job(store, JobRequest('design', design_scope='book',
                                                   budget=Budget(max_calls=20, context_char_limit=150000, output_limit=4096, max_revisions=2),
                                                   planning_hierarchy=True, creative_workflow=True))
                res1 = resume_job(store, job1.id, provider1, _make_config())
                self.assertEqual(res1.status, 'DONE', res1.reason)
                self.assertEqual(len(provider1.calls), 4)

                # Verify Step 1-4 received their domain Craft Specs (and NOT voice)
                p1 = json.loads(provider1.calls[0][-1]['content'])
                p2 = json.loads(provider1.calls[1][-1]['content'])
                p3 = json.loads(provider1.calls[2][-1]['content'])
                p4 = json.loads(provider1.calls[3][-1]['content'])
                self.assertIn('craft_plot_pacing_spec', p1)
                self.assertIn('craft_world_spec', p2)
                self.assertIn('craft_cast_spec', p2)
                self.assertIn('craft_relations_spec', p2)
                self.assertIn('craft_plot_pacing_spec', p3)
                self.assertIn('craft_pacing_spec', p4)
                self.assertNotIn('voice_spec', p1)
                self.assertNotIn('voice_spec', p4)

                # Verify Step 4 Ch1 got sliced volume_pacing_window, not raw full pacing_table in volume_outline
                self.assertNotIn('pacing_table', p4['volume_outline'])
                win1 = p4['volume_pacing_window']
                self.assertEqual(len(win1['current']), 1)
                self.assertEqual(win1['current'][0]['chapter_range'], '第1章')
                self.assertEqual(win1['upcoming'][0]['chapter_range'], '第2章')

                # 2. Draft + Review + Accept Chapter 1 (Step 5-6)
                scenes = store.list('scene')
                self.assertEqual(len(scenes), 1)
                scene_id = scenes[0].id

                class _DynamicExtractProvider:
                    name = 'fake'
                    def __init__(self, responses: list[str]) -> None:
                        self._responses = list(responses)
                    def generate(self, messages: list[dict], **params) -> GenResult:
                        txt = self._responses.pop(0)
                        if '__DRAFT_ID__' in txt:
                            payload = json.loads(messages[-1]['content'])
                            d_id = payload['draft']['id']
                            d_sha = payload['evidence_format']['text_sha256']
                            txt = txt.replace('__DRAFT_ID__', d_id).replace('__DRAFT_SHA__', d_sha)
                        return GenResult(text=txt, finish_reason='complete', usage={'total_tokens': 100}, request_id='req', raw={})

                fact_review_json = json.dumps({'findings': []}, ensure_ascii=False)
                w_prov = _DynamicExtractProvider([ch1_prose, review_pass_json, extract_json, fact_review_json])
                job_w = start_job(store, JobRequest('write', scene_ids=[scene_id],
                                                    budget=Budget(max_calls=20, context_char_limit=150000, output_limit=4096, max_revisions=2)))
                res_w = resume_job(store, job_w.id, w_prov, _make_config(), decision=lambda gate, target: {'action': 'accept', 'reason': 'ok'})
                self.assertEqual(res_w.status, 'DONE', res_w.reason)

                # Verify Step 6 acceptance wrote back status='done' & actual_note to volume_1 pacing_table!
                snap = revision_state(store, current_head(store, 'main'))
                vol_entry = next(s for s in snap['settings'] if s['card_id'] == 'volume_1')
                vol_card = read_card(store, CardRef(vol_entry['card_id'], vol_entry['version']))
                pt_after = vol_card['body']['pacing_table']
                self.assertEqual(pt_after[0]['status'], 'done')
                self.assertIn('第1章定稿', pt_after[0]['actual_note'])
                self.assertEqual(pt_after[1]['status'], 'planned')
                c1_entry = next(s for s in snap['settings'] if s['card_id'] == 'c1')
                c1_card = read_card(store, CardRef(c1_entry['card_id'], c1_entry['version']))
                self.assertEqual(c1_card['body']['arc_milestones'][0]['status'], 'done')
                self.assertEqual(c1_card['body']['arc_milestones'][0]['chapter'], 1)
                self.assertEqual(c1_card['body']['arc_milestones'][1]['status'], 'active')

                # 3. Design Chapter 2 and verify previous pacing row + cast_appearance_recency + fact_ledger + volume_summaries
                from nw.context.memory_orchestrator import save_volume_summary
                from nw.fact_ledger import list_fact_entries
                ledger_rows = list_fact_entries(store, branch_id='main', status='active')
                ledger_names = {r['name'] for r in ledger_rows}
                self.assertIn('门派规矩', ledger_names)
                self.assertIn('第1章时间线', ledger_names)
                save_volume_summary(
                    store, branch_id='main', volume_index=1, title='第一卷摘要',
                    chapter_start=1, chapter_end=1, summary_text='第1章夜探拿到焦边残页。',
                )
                provider2 = ScriptedProvider([ch2_json])
                job2 = start_job(store, JobRequest('design', design_scope='chapter',
                                                   budget=Budget(max_calls=10, context_char_limit=150000, output_limit=4096, max_revisions=2),
                                                   planning_hierarchy=True, creative_workflow=True))
                res2 = resume_job(store, job2.id, provider2, _make_config())
                self.assertEqual(res2.status, 'DONE', res2.reason)
                p4_ch2 = json.loads(provider2.calls[0][-1]['content'])
                self.assertIn('fact_ledger', p4_ch2)
                self.assertIn('volume_summaries', p4_ch2)
                self.assertEqual(p4_ch2['volume_summaries'][0]['title'], '第一卷摘要')
                self.assertEqual(p4_ch2['active_character_arcs'][0]['progress'], '1/2')
                self.assertEqual(p4_ch2['active_character_arcs'][0]['current_stage'], '首次托付')
                win2 = p4_ch2['volume_pacing_window']
                self.assertEqual(win2['previous'][0]['status'], 'done')
                self.assertEqual(win2['current'][0]['chapter_range'], '第2章')
                recency = {r['id']: r for r in p4_ch2['cast_appearance_recency']}
                self.assertEqual(recency['c1']['last_appeared_chapter'], 1)
                self.assertEqual(recency['c1']['chapters_since_last'], 1)
                self.assertIsNone(recency['c2']['last_appeared_chapter'])

    def test_golden_three_chapters_material_gating(self) -> None:
        from nw.materials.step_organizer import organize_workspace_materials
        from nw.workflow_v2 import _step_materials

        sample_rows = [
            {
                'id': 'm_g3',
                'key': '123.4_黄金三章规则',
                'profile': 'plot',
                'state': 'approved',
                'sha256': 'g3',
                'meaning': '黄金三章必须在开篇前三章建立核心冲突、规则边界、人物亮点与强追读钩子。',
            },
            {
                'id': 'm_end',
                'key': '112.5_终章设计',
                'profile': 'opening',
                'state': 'approved',
                'sha256': 'end',
                'meaning': '终章设计需要完成全书结局回应与不可逆收束，呼应开篇承诺。',
            },
            {
                'id': 'm_mid',
                'key': '章节冲突升级与转折',
                'profile': 'plot',
                'state': 'approved',
                'sha256': 'mid',
                'meaning': '常规章节推进需在前情基础上制造阻力升级与不可逆代价。',
            },
            {
                'id': 'm_tc',
                'key': '悬疑×都市多题材组合',
                'profile': 'type_combination',
                'state': 'approved',
                'sha256': 'tc',
                'meaning': '多类型融合时注意悬念、伏笔、规则、代价与制度冲突的调和。',
            },
            {
                'id': 'm_meta_rel',
                'key': '123.14_完读率优化 / 112.5_收尾设计 / 绑定',
                'profile': 'static_relation',
                'state': 'approved',
                'sha256': 'mr',
                'meaning': '完读率与收尾设计的结构性绑定关系。',
            },
            {
                'id': 'm_legacy_meta',
                'key': '127.5_各板块设计应用对应表',
                'profile': 'material_conversion',
                'state': 'approved',
                'sha256': 'lm',
                'meaning': '旧流程设计应用对应表，含规则、代价、冲突与伏笔关键词。',
            },
            {
                'id': 'm_struct',
                'key': 'STRUCTURE_FLASHBACK',
                'profile': 'type_expression',
                'state': 'approved',
                'sha256': 'st',
                'meaning': '倒叙结构：先抛结果悬念再回溯因果。',
            },
        ]

        class _DummyJournal:
            def __init__(self, store: Store) -> None:
                self.store = store

        with tempfile.TemporaryDirectory() as tmp:
            ws = pathlib.Path(tmp)
            rep = organize_workspace_materials(ws, rows_override=sample_rows)
            self.assertTrue(rep['zero_loss_verified'])
            self.assertTrue(rep['purity_audit']['all_passed'], rep['purity_audit'])
            self.assertEqual(rep['purity_audit']['stray_profile_count'], 0)
            self.assertEqual(rep['purity_audit']['legacy_meta_leak_count'], 0)
            self.assertEqual(rep['purity_audit']['phase_leak_count'], 0)

            # Anti-leakage verification:
            # 1. type_combination, 123.4, 112.5, and legacy material_conversion must NOT leak into step files
            b_txt = (ws / 'materials_by_step' / '01_定方向写书纲' / '主线结构与开篇承诺.jsonl').read_text(encoding='utf-8')
            w_txt = (ws / 'materials_by_step' / '02_建世界卡和人物卡' / '世界规则与资源权限.jsonl').read_text(encoding='utf-8')
            r_txt = (ws / 'materials_by_step' / '02_建世界卡和人物卡' / '人物非对称关系与势力.jsonl').read_text(encoding='utf-8')
            f_txt = (ws / 'materials_by_step' / '04_写章节卡' / '伏笔埋设与回收.jsonl').read_text(encoding='utf-8')
            self.assertIn('STRUCTURE_FLASHBACK', b_txt)
            self.assertNotIn('m_tc', w_txt)
            self.assertNotIn('m_g3', w_txt)
            self.assertNotIn('m_end', w_txt)
            self.assertNotIn('m_legacy_meta', w_txt)
            self.assertNotIn('m_meta_rel', r_txt)
            self.assertNotIn('m_tc', f_txt)

            with Store(ws / 'proj', test_mode=True, create=True) as store:
                dj = _DummyJournal(store)
                # Blocked legacy profile must NOT leak even through Stage 2 fallback pool!
                no_legacy = _step_materials(dj, 'story_cards', '各板块设计应用对应表 规则 代价', limit=4)
                self.assertFalse(any(item['id'] == 'm_legacy_meta' for item in no_legacy))
                # 2. Opening & ending gating in Step 4
                early = _step_materials(dj, 'chapter_card', '章节 冲突 黄金三章 开篇 终章 结尾', limit=4, exclude_opening_only=False, exclude_ending_only=True)
                late = _step_materials(dj, 'chapter_card', '章节 冲突 黄金三章 开篇 终章 结尾', limit=4, exclude_opening_only=True, exclude_ending_only=True)
                ending = _step_materials(dj, 'chapter_card', '章节 冲突 终章 结尾', limit=4, exclude_opening_only=True, exclude_ending_only=False)
                self.assertTrue(any('123.4_黄金三章规则' in item['key'] for item in early))
                self.assertFalse(any('112.5_终章设计' in item['key'] for item in early))
                self.assertFalse(any('123.4_黄金三章规则' in item['key'] for item in late))
                self.assertFalse(any('112.5_终章设计' in item['key'] for item in late))
                self.assertTrue(any('112.5_终章设计' in item['key'] for item in ending))

                # 3. Single-genre skip in Step 1
                single_g = _step_materials(dj, 'book_outline', '多类型 融合 悬疑 都市', limit=4, exclude_filenames=('多类型组合与冲突.jsonl',))
                multi_g = _step_materials(dj, 'book_outline', '多类型 融合 悬疑 都市', limit=4)
                self.assertFalse(any(item['id'] == 'm_tc' for item in single_g))
                self.assertTrue(any(item['id'] == 'm_tc' for item in multi_g))

    def test_briefing_compiler_situation_card_and_physical_state_routing(self) -> None:
        from nw.card_updater import _is_physical_op
        from nw.context.briefing_compiler import compile_writer_briefing
        from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE, build_situation_card

        self.assertNotIn('16 步', PRE_WRITE_CRAFT_GUIDE)
        self.assertTrue(_is_physical_op('injury_status'))
        self.assertTrue(_is_physical_op('身体伤势'))
        self.assertFalse(_is_physical_op('trust'))

        scene_body = {
            'title': '夜探残页',
            'time_and_span': '深秋子时（刚过巡山换班）',
            'location': '藏书阁三层',
            'goal': '拿到残页脱身',
            'conflict': '巡山执事提前折返',
            'choice': '弃掉袖袋暗器换取脱身时间',
            'planned_result': '脱身但留下脚印',
            'characters': ['c1'],
            'story_time': '1',
        }
        char_card = {
            'card_id': 'c1',
            'kind': 'character',
            'body': {
                'name': '林沉',
                'role': '主角',
                'want': '查明师兄死因',
                'fear_and_bottom_line': '绝不连累无辜同门',
                'decision_and_bias': '凡事先留后手，宁可多疑也不轻信口供',
                'moral_stance': '为查真相可破门规但不伤无辜',
                'physical_state': '左肩旧伤未愈，夜寒时发僵',
                'speech_and_habits': '说话简短，紧张时摩挲袖口',
            },
        }
        world_card = {
            'card_id': 'w_sect',
            'kind': 'world',
            'body': {
                'title': '门派规矩',
                'rule': '内门禁私斗',
                'limits': '违者废功',
                'factions_and_hierarchy': '内门长老掌卷宗',
                'time_and_terminology': '子时巡山换班，称执事为掌院',
            },
        }
        sit = build_situation_card(scene_body, 'c1', [char_card, world_card], [], has_design=True)
        self.assertIsNotNone(sit)
        assert sit is not None
        self.assertEqual(sit['setting']['time_and_span'], '深秋子时（刚过巡山换班）')
        self.assertIn('凡事先留后手', sit['pov_stance']['decision_style'])
        self.assertIn('左肩旧伤未愈', sit['pov_stance']['physical_state'])

        pkg = {
            'items': [
                {'source': 'scene:scene_ch1_1', 'text': json.dumps(scene_body, ensure_ascii=False)},
                {'source': 'situation:scene_ch1_1', 'text': json.dumps(sit, ensure_ascii=False)},
                {'source': 'card:c1', 'text': json.dumps(char_card['body'], ensure_ascii=False)},
                {'source': 'card:w_sect', 'text': json.dumps(world_card['body'], ensure_ascii=False)},
                {'source': 'pov:c1', 'text': '[]'},
            ],
        }
        briefing = compile_writer_briefing(pkg)
        self.assertIn('故事时间与跨度：深秋子时', briefing)
        self.assertIn('最值得展开的核心场面：巡山执事提前折返', briefing)
        self.assertIn('认知偏差与决策风格：凡事先留后手', briefing)
        self.assertIn('道德立场与破戒条件：为查真相可破门规', briefing)
        self.assertIn('身体与精力状态：左肩旧伤未愈', briefing)
        self.assertIn('世界卡「门派规矩」', briefing)
        self.assertIn('势力与阶层：内门长老掌卷宗', briefing)
        self.assertIn('时代历法与术语：子时巡山换班', briefing)

    def test_studio_six_step_connections_and_preview_recall(self) -> None:
        from nw.materials.step_organizer import organize_workspace_materials
        from nw.studio.api import StudioService
        from nw.studio.production import ProductionService
        from nw.workflow_v2 import _studio_signals

        sample_rows = [
            {'id': 'b_r1', 'key': '全书主线结构与开篇承诺', 'profile': 'plot', 'state': 'approved', 'sha256': 'br1',
             'meaning': '搭建长篇主线结构、开篇黄金三章钩子与终局转折代价。'},
            {'id': 'w_r1', 'key': '世界规则与权限边界', 'profile': 'world', 'state': 'approved', 'sha256': 'wr1',
             'meaning': '设定影响故事选择的外部制度、资源与权限规则。'},
            {'id': 'c_r1', 'key': '人物欲望与非对称关系', 'profile': 'character', 'state': 'approved', 'sha256': 'cr1',
             'meaning': '建立角色核心欲望、性格特点与人物关系张力。'},
            {'id': 'p_r1', 'key': '分卷节奏与章节冲突推进', 'profile': 'plot', 'state': 'approved', 'sha256': 'pr1',
             'meaning': '规划分卷节奏轮换与单章冲突转折。'},
            {'id': 'd_r1', 'key': '场景对话节奏与动作描写', 'profile': 'prose_craft', 'state': 'approved', 'sha256': 'dr1',
             'meaning': '正文写作控制对话节奏、环境描写与动作镜头。'},
            {'id': 'r_r1', 'key': '审稿一致性与人物合理性检查', 'profile': 'prose_review', 'state': 'approved', 'sha256': 'rr1',
             'meaning': '审稿检查剧情完成度、人物合理性与文字有效性。'},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            ws = pathlib.Path(tmp)
            organize_workspace_materials(ws, rows_override=sample_rows)
            svc = StudioService(ws)
            for st in ('book_outline', 'story_cards', 'volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'):
                sim = svc.simulate_step_materials(stage=st, brief_text='江湖门派旧案追凶')
                self.assertGreater(sim['sources_count'], 0, f'Expected preview hits for {st}')

            # Verify Studio _design_inputs bridges studio_signals cleanly and satisfies governance_inputs dict contract.
            gov = ProductionService._design_inputs({'genre_ids': ['GENRE_WUXIA'], 'length_mode': 'tiered'}, scope='chapter')
            self.assertTrue(all(isinstance(v, dict) for v in gov.values()))
            self.assertIn('studio_signals', gov)
            self.assertIn('genre_scope_by_step', gov['studio_signals'])

            class _FakeJ:
                def __init__(self, g: dict) -> None:
                    self.request = {'governance_inputs': g}

            gov['studio_signals']['serial_health_corrections'] = ['第4章节奏偏缓，建议拉升冲突']
            gov['studio_signals']['adopted_forecast_plan'] = {'label': '暗线提前暴露', 'beats': ['门派长老介入']}
            sig_ch = _studio_signals(_FakeJ(gov), 'chapter_card')
            self.assertIn('genre_scope', sig_ch)
            self.assertEqual(sig_ch['serial_health_corrections'], ['第4章节奏偏缓，建议拉升冲突'])
            self.assertEqual(sig_ch['adopted_forecast_plan']['label'], '暗线提前暴露')


if __name__ == '__main__':
    unittest.main()

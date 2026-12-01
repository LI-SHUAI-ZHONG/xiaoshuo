"""End-to-end tests for Conceptual Genre Knowledge (`type_concept_knowledge`) extraction,
binding to Type KB, and downstream injection into Steps 1-6 via `project_card.json`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from nw.llm.base import GenResult, LLMProvider
from nw.project_card import project_card_reference
from nw.studio.api import StudioService
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
from nw.studio.production_routes import ProductionRoutes


class _MockConceptProvider(LLMProvider):
    name = 'fake'

    def __init__(self, reply: dict[str, Any]) -> None:
        self.reply = reply

    def generate(self, messages: list[dict], **params: Any) -> GenResult:
        return GenResult(
            text=json.dumps(self.reply, ensure_ascii=False),
            finish_reason='complete',
            usage={},
            request_id='req-concept',
            raw=None,
        )


class _StubHandler:
    def __init__(self) -> None:
        self.status = 0
        self.payload: Any = None

    def _send_json(self, status: int, data: Any) -> None:
        self.status = status
        self.payload = data


class _StubProd:
    def __init__(self, provider: LLMProvider) -> None:
        self._prov = provider

    def _runtime(self) -> tuple[Any, LLMProvider]:
        class _Cfg:
            model = 'fake-model'
            params: dict[str, Any] = {}
            timeout = 300.0
        return _Cfg(), self._prov


def test_sanguo_public_canon_and_xuanhuan_fuzzy_item_concepts_bind_into_type_kb_and_project_card(tmp_path: Path) -> None:
    ws = tmp_path / 'ws'
    studio = StudioService(ws, config_path=tmp_path / 'missing.toml')
    lib = LibraryService(studio.workspace)
    prod = ProductionService(studio, lib)

    # 1. Create a historical novel BEFORE decomposing any Sanguo reference book
    hist_novel = prod.create({
        'title': '汉末粮官录',
        'idea': '在汉末乱世用粮草账本与诸侯周旋',
        'genre_ids': ['GENRE_LISHI'],
    })
    hist_id = hist_novel['novel']['id']
    with prod.open_store(prod.db.get(hist_id)) as store:
        assert 'concept_guide' not in project_card_reference(store)['card']['genres'][0]

    # 2. Import a Sanguo reference novel and extract 0-token conceptual knowledge
    sanguo_text = (
        '第一章 许都议粮\n'
        '建安五年，曹操坐镇许都，荀彧与郭嘉在案前推演官渡粮道。'
        '南面刘备、关羽、张飞与诸葛亮仍在谋划荆州，江东孙权与周瑜虎视眈眈。'
        '各州太守与门阀世家把控税赋名册，一道密信与虎符便足以牵动前线军心。\n'
    )
    sg_book = lib.import_book({'title': '三国演义参考', 'filename': 'sanguo.txt', 'text': sanguo_text}, queue_for_decomposition=True)
    lib.review_book(sg_book['id'], {'decision': 'approve', 'types': ['GENRE_LISHI'], 'grade': 'A'})

    sg_res = lib.extract_book_type_concepts(sg_book['id'], {'use_llm': False})
    assert sg_res['mode'] == 'rule_0token'
    assert sg_res['extracted']['public_canon_reusables']
    assert any('曹操' in x and '可直接' in x for x in sg_res['extracted']['public_canon_reusables'])
    assert sg_res['extracted']['power_factions']

    lishi_kb = lib.get_type('GENRE_LISHI')
    assert lishi_kb['concept_knowledge']['has_concepts'] is True
    assert '公域可直接沿用角色与背景' in lishi_kb['concept_knowledge']['prompt_summary']
    assert any('曹操' in x for x in lishi_kb['includes'])

    # 3. Sync existing historical novel so its project_card.json refreshes with Sanguo concept_guide!
    sync_res = prod.sync_craft_specs_from_corpus(hist_id)
    assert sync_res['type_knowledge_refreshed'] is True
    with prod.open_store(prod.db.get(hist_id)) as store:
        card_hist = project_card_reference(store)['card']
    assert 'concept_guide' in card_hist['genres'][0]
    assert '曹操' in card_hist['genres'][0]['concept_guide']

    # 4. Import a Xuanhuan reference novel and test LLM + rule fuzzy item mechanics via HTTP route
    xh_text = (
        '第一章 灵石与旧符\n'
        '外门杂役弟子攥着半块下品灵石与一张残缺聚气符，盯着执事腰间的储物袋与本命飞剑。'
        '宗门炼气期弟子若想换取筑基丹药，必须靠险地采药上交贡献点，强催高阶法宝则会灵力反噬伤及经脉。\n'
    )
    xh_book = lib.import_book({'title': '玄幻器物样本', 'filename': 'xuanhuan.txt', 'text': xh_text}, queue_for_decomposition=True)
    lib.review_book(xh_book['id'], {'decision': 'approve', 'types': ['GENRE_XUANHUAN'], 'grade': 'A'})

    mock_prov = _MockConceptProvider({
        'public_canon_reusables': [],
        'item_mechanics': [
            '消耗类修炼丹药/灵石：用于加快破境或充能阵法，需靠宗门配额或险地博弈获取，过量使用有丹毒与根基隐患。',
            '保命类一次性符箓与绑定型本命法宝：越阶破局的关键底牌，须满足神识/修为门槛催动且伴随明显冷却或灵力反噬。',
        ],
        'power_factions': ['宗门阶层（外门/内门/执事/长老）与世家商会共同控制修炼资源分配。'],
        'role_archetypes': ['受资源压迫的底层破局者、重体面与私利的宗门执法执事。'],
        'anti_drift_cues': ['玄幻道具必须明确获取门槛、催动条件与代价上限，严禁无成本万能神器。'],
    })
    routes = ProductionRoutes(_StubProd(mock_prov), lib)
    h = _StubHandler()
    assert routes.post(h, ['staging', xh_book['id'], 'extract-type-concepts'], {'use_llm': True})
    assert h.status == 200
    assert h.payload['mode'] == 'llm_plus_rules'
    assert any('一次性符箓' in x for x in h.payload['extracted']['item_mechanics'])

    # 5. Creating a new Xuanhuan novel automatically freezes fuzzy concept_guide into project_card.json!
    xh_novel = prod.create({
        'title': '青冥试剑',
        'idea': '外门杂役借残缺阵盘破局',
        'genre_ids': ['GENRE_XUANHUAN'],
    })
    with prod.open_store(prod.db.get(xh_novel['novel']['id'])) as store:
        card_xh = project_card_reference(store)['card']
    guide = card_xh['genres'][0].get('concept_guide', '')
    assert '道具/器物/资源概念与用法' in guide
    assert '防跑偏概念提示' in guide
    assert len(guide) <= 700

    # 6. Manual save_type with edited concept_knowledge persists cleanly
    cur_xh = lib.get_type('GENRE_XUANHUAN')
    saved_xh = lib.save_type('GENRE_XUANHUAN', {
        'version': cur_xh['version'],
        'concept_knowledge': {
            **cur_xh['concept_knowledge'],
            'anti_drift_cues': [*cur_xh['concept_knowledge']['anti_drift_cues'], '严禁在低阶阶段随意掏出跨大境界灭世秘宝'],
        },
    })
    assert any('灭世秘宝' in x for x in saved_xh['concept_knowledge']['anti_drift_cues'])


def test_concept_guide_reaches_steps_1_to_5_model_prompts(tmp_path: Path) -> None:
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path / 'flow', model)

    # Seed fuzzy Xuanhuan concept knowledge BEFORE starting the book
    from nw.studio.type_concepts import save_type_concepts
    with book.library.connect() as conn:
        save_type_concepts(conn, 'GENRE_XIANXIA', {
            'item_mechanics': ['符箓与法宝须耗灵石与神识催动，严禁零代价万能道具。'],
            'power_factions': ['宗门外门、内门与执事堂按规矩分配丹药与洞府额度。'],
            'anti_drift_cues': ['守住仙侠修行代价与宗门阶层质感，不混入现代网梗。'],
        })

    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    # Steps 1 (book_outline), 2 (story_cards), 3 (volume_outline), 4 (chapter_card) receive concept_guide in project_card_reference!
    for call_idx in (1, 2, 3, 4):
        payload = user_json(model.calls[call_idx])
        genres = payload['project_card_reference']['card']['genres']
        assert '符箓与法宝须耗灵石与神识催动' in genres[0].get('concept_guide', '')

    # Step 5 (draft_chapter) also receives the concept_guide in the compiled prompt!
    step5_text = '\n'.join(str(m.get('content') or '') for m in model.calls[5])
    assert '符箓与法宝须耗灵石与神识催动' in step5_text

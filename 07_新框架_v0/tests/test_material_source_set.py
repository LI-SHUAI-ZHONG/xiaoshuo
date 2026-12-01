"""The selected full version is the only operational source, not an item cap."""
import json
from pathlib import Path
import sqlite3
import tomllib

import pytest

from nw.materials.catalog import build_catalog,list_catalog,show_fragment
from nw.materials.unit_catalog import index_units,list_units
from nw.materials.work_catalog import SourceDesk
from nw.task_models import content_sha256
from test_material_catalog import _manifest

FAMILIES=('library','types','type_links','static','dynamic','anchors')


def test_client_can_open_its_shipped_material_ledger_after_a_workflow_change():
    from tools import materials_baseline

    project = Path(__file__).resolve().parents[1]
    settings = tomllib.loads((project / 'studio.repository.toml').read_text(encoding='utf-8'))
    baseline = project / settings['data']['materials_baseline']
    manifest = materials_baseline.verify(baseline, require_current_core=False)
    assert manifest['originals']
    assert 'materials/active_source_set.json' in {entry['path'] for entry in manifest['entries']}


def test_installed_materials_must_match_the_approved_backup_including_wal(tmp_path, monkeypatch):
    from contextlib import closing
    from tools import materials_baseline as baseline

    monkeypatch.setattr(baseline, 'PROJECT', tmp_path)
    workspace = tmp_path / 'work'
    folder = workspace / 'materials'
    folder.mkdir(parents=True)
    db_path = folder / 'adjudication.db'
    selection = folder / 'active_source_set.json'
    selection.write_text('{}', encoding='utf-8')
    with closing(sqlite3.connect(db_path)) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT)')
        db.execute('INSERT INTO metadata VALUES (?,?)', ('code_sha256', json.dumps('original')))
        db.commit()
        baseline.check_ledger(db, 'original')
        with pytest.raises(ValueError, match='different core'):
            baseline.check_ledger(db, 'changed')
        frozen = tmp_path / 'frozen.db'
        baseline.backup_database(db_path, frozen)
        entries = [baseline.record(frozen, 'materials/adjudication.db'),
                   baseline.record(selection, 'materials/active_source_set.json')]
        assert baseline.matches_snapshot(workspace, {'entries':entries})
        selection.write_text('{"changed":true}', encoding='utf-8')
        assert not baseline.matches_snapshot(workspace, {'entries':entries})
        selection.write_text('{}', encoding='utf-8')
        db.execute('INSERT INTO metadata VALUES (?,?)', ('other', 'committed'))
        db.commit()
        assert not baseline.matches_snapshot(workspace, {'entries':entries})


def catalog(tmp_path, *, extra_library=''):
    bodies={'library':('### 1.1_当前方法\n【定义】当前方法依据真实人物目标设计动作后果。\n'
                       '【指令】在决定前展示调查目标，决定后呈现人物选择的代价。\n' + extra_library),
        'types':'SOURCE: 主类型.json\n=====\n'+json.dumps([{'type_id':'GENRE_CURRENT','canonical_name':'当前类型',
            'definition':'通过真实人物目标推动行动并承担代价'}],ensure_ascii=False),
        'type_links':'SOURCE: 类型静态连接总表.json\n=====\n'+json.dumps([{'connection_id':'CURRENT_1',
            'source_id':'GENRE_CURRENT','target_id':'CONCEPT_CURRENT'}]),
        'anchors':'| A1.1 | 当前锚点 | 低头看向门缝 | 紧张时 | 基础 |\n'}
    edge={'source':'1.1_当前方法','target':'1.2_当前目标','type':'绑定','condition':'人物行动时'}
    bodies['static']=json.dumps({'connections':[edge]},ensure_ascii=False)
    bodies['dynamic']=json.dumps({'connections':[{**edge,'effect':'目标人物改变行动'}]},ensure_ascii=False)
    entries=[(f'current-{family}.txt',family,bodies[family].encode('utf-8')) for family in FAMILIES]
    entries.append(('old-library.txt','library','### 1.1_旧版特有方法\n【定义】旧版动作包含具体目标和后果。\n'.encode('utf-8')))
    manifest=_manifest(tmp_path/'sources',tmp_path,entries)
    raw=json.loads(manifest.read_text(encoding='utf-8'));raw['catalog_inputs'][-1]['layer']='historical'
    manifest.write_text(json.dumps(raw,ensure_ascii=False),encoding='utf-8')
    build_catalog(tmp_path,tmp_path/'sources',manifest);index_units(tmp_path,None)
    sources=list_catalog(tmp_path,None,None)['sources']
    old=next(r for r in sources if r['layer']=='historical')
    old_id=list_catalog(tmp_path,old['source_id'],None)['fragments'][0]['fragment_id']
    units=list_units(tmp_path,source_id=old['source_id'],fragment_id=None,key=None,kind=None,limit=100,offset=0)['units']
    selected=[{'id':r['source_id'],'path':r['path'],'family':r['family'],'file_sha256':r['file_sha256']}
        for r in sources if r['layer']=='baseline']
    data={'policy':'single-material-version-v1','version_name':'[FAKE] 已明确选择的整套版本','sources':selected}
    data['sha256']=content_sha256(data)
    config=tmp_path/'materials/active_source_set.json'
    config.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    with sqlite3.connect(tmp_path/'materials/catalog.db') as db:
        db.execute('CREATE TABLE source_set_selection (singleton INTEGER PRIMARY KEY,policy TEXT NOT NULL,sha256 TEXT NOT NULL)')
        db.execute('INSERT INTO source_set_selection VALUES (1,?,?)',(data['policy'],data['sha256']))
    return config,data,old_id,units


def test_only_the_six_selected_files_are_operational_without_deleting_archives(tmp_path):
    config,data,old_id,units=catalog(tmp_path)
    current=list_catalog(tmp_path,None,None)['sources']
    assert {r['source_id'] for r in current}=={r['id'] for r in data['sources']}
    assert len(current)==6
    with sqlite3.connect(tmp_path/'materials/catalog.db') as db:
        assert db.execute('SELECT count(*) FROM sources').fetchone()[0]==7
    assert (tmp_path/'sources/old-library.txt').is_file()


def test_old_direct_fragment_and_unit_reads_cannot_bypass_source_selection(tmp_path):
    config,data,old_id,units=catalog(tmp_path)
    with pytest.raises(ValueError,match='not found|selected|disabled'):
        show_fragment(tmp_path,old_id)
    if units:
        with pytest.raises(ValueError,match='not found|selected|disabled'):
            show_fragment(tmp_path,units[0]['unit_id'])


def test_method_search_and_read_only_use_items_inside_the_selected_version(tmp_path):
    config,data,old_id,units=catalog(tmp_path);desk=SourceDesk(tmp_path)
    assert not desk.search('旧版特有')['items']
    assert old_id not in desk.by_id
    with pytest.raises(ValueError,match='outside|selected|disabled'):desk.read(old_id)
    assert desk.search('当前')['items']


def test_organizer_and_story_card_only_supply_the_selected_source_version(tmp_path):
    from nw.materials.adjudication import build_adjudications
    from nw.materials.step_organizer import organize_workspace_materials
    from six_step_fixture import BOOK_OUTLINE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    outline = {**BOOK_OUTLINE, 'conflict': '当前方法要求写清人物动机、动作代价和真实选择。'}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(outline=outline) + chapter_replies()))
    workspace = book.studio.workspace
    _, selection, archive_id, _ = catalog(workspace)
    build_adjudications(workspace)
    organize_workspace_materials(workspace, test_mode=True)
    book.start(chapter_count=1)

    desk = SourceDesk(workspace)
    assert archive_id not in desk.by_id
    assert {row['source_id'] for row in list_catalog(workspace, None, None)['sources']} == {
        row['id'] for row in selection['sources']
    }
    refs = user_json(book.model.calls[2])['step_materials']
    current = next(row for row in refs if '当前方法' in row['key'])
    original = desk.read(current['id'])['original_text']
    assert '当前方法依据真实人物目标设计动作后果' in current['excerpt']
    assert current['excerpt'] in original
    assert '旧版特有方法' not in book.model.calls[2][-1]['content']


@pytest.mark.parametrize('defect',['missing','modified','wrong_source_hash','missing_family','invalid_source_shape'])
def test_selection_cannot_fall_back_to_all_versions_on_missing_or_invalid_configuration(tmp_path,defect):
    config,data,old_id,units=catalog(tmp_path)
    if defect=='missing':
        config.rename(config.with_suffix('.missing-fixture'))
    else:
        if defect=='modified':data['version_name']='[FAKE] 被修改的版本'
        elif defect=='wrong_source_hash':data['sources'][0]['file_sha256']='f'*64
        elif defect=='invalid_source_shape':data['sources'][0]['id']=[]
        else:data['sources'].pop()
        if defect!='modified':
            data['sha256']=content_sha256({k:v for k,v in data.items() if k!='sha256'})
            with sqlite3.connect(tmp_path/'materials/catalog.db') as db:
                db.execute('UPDATE source_set_selection SET sha256=?',(data['sha256'],))
        config.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    with pytest.raises(ValueError,match='MATERIAL_SOURCE_SET'):
        list_catalog(tmp_path,None,None)

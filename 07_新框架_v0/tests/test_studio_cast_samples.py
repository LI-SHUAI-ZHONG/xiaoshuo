"""Isolated, manually reviewed reference fixtures exercise the real library and planning input."""
from copy import deepcopy
import json

from nw.studio.cast_samples import design_reference, genre_cast_samples
from nw.studio.corpus_catalog import DOMAINS, FIELDS, OVERVIEW
from nw.studio.corpus_cast import cast_distribution
from nw.studio.corpus_index import empty_document
from nw.studio.library import LibraryService
from nw.studio.production_inputs import freeze_wizard, governance


def add_reference(library, title, types, extent='complete', *, approve=True):
    passages = ['阿霜递过路引，老许接了，又提到从未见面的秦师傅。', '被称作小霜的阿霜独自登舟。']
    text = f'# 第一章 {title}\n{passages[0]}\n# 第二章\n{passages[1]}'
    book = library.import_book({'title':title, 'filename':title+'.md', 'text':text})['id']
    library.review_book(book, {'types':types, 'decompose':False})
    doc = empty_document(text, extent=extent, note='隔离测试核过来源范围')
    doc['overview'] = dict.fromkeys(OVERVIEW, '送出路引再登舟')
    for no, passage in enumerate(passages, 1):
        start = text.index(passage)
        doc['evidence'].append({'id':f'q{no}', 'start':start, 'end':start+len(passage),
                                'quote':passage, 'explanation':'本章行动和称呼的依据'})
    for key,name,alias,quote in [('a','阿霜',None,'q1'),('x','小霜','a','q2'),('b','老许',None,'q1'),('c','秦师傅',None,'q1')]:
        doc['characters'].append({**dict.fromkeys(FIELDS['characters'],''), 'id':key, 'name':name,
                                  'canonical_id':alias, 'evidence_ids':[quote]})
    for key, chapter, level, people, quote in [('o',1,'overview',[],'q1'), ('e1',1,'detail',['a','b'],'q1'),
                                                ('e2',2,'detail',['x'],'q2')]:
        doc['events'].append({**dict.fromkeys(FIELDS['events'],''), 'id':key, 'unit_id':f'c{chapter:05}',
                              'granularity':level, 'parent_event_ids':[] if key=='o' else ['o'], 'story_order':chapter,
                              'summary':passages[chapter-1], 'result':'交出凭证' if chapter==1 else '登船',
                              'characters':people, 'evidence_ids':[quote]})
    for person,event,presence,standing,function in [('a',1,'onstage','protagonist','driver'),
            ('b',1,'onstage','supporting','handoff'),('c',1,'mentioned','unknown','unknown'),
            ('x',2,'onstage','protagonist','driver')]:
        q = f'q{event}'
        doc['threads'].append({'id':'r'+person, 'domain':'cast_roster', 'title':'核对'+person,'status':'resolved',
            'characters':[person], 'node_ids':[f'e{event}'], 'initial_state':'进入事件','final_state':'登记称呼',
            'explanation':'对照本段原句','evidence_ids':[q], 'details':{'presence':presence,
            'subject_kind':'individual','standing':standing,'function_kind':function,'chapter_function':passages[event-1],
            'appearance_evidence':q,'standing_evidence':q if standing!='unknown' else ''}})
    doc['domains']=[{'domain':key,'status':'observed' if key=='cast_roster' else 'uncertain',
                     'explanation':'只核对了本次两章人物证据','evidence_ids':['q1']} for key in DOMAINS]
    library.save_corpus(book, {'expected_version':0,'body':doc,'reviewed_units':['c00001','c00002']})
    if approve:
        library.review_corpus(book, {'version':1,'decision':'approve','note':'已按测试文本逐项核对','accept_limitations':True})
    return book


def test_unique_people_and_genre_ranges_survive_review_and_reopen(tmp_path):
    library = LibraryService(tmp_path)
    genre = ['GENRE_XUANYI']
    whole = add_reference(library,'渡口',genre)
    add_reference(library,'摘录',genre,'excerpt')
    add_reference(library,'未批准的稿',genre,approve=False)
    library = LibraryService(tmp_path)
    row = library.get_corpus(whole)
    stats = row['statistics']['cast_distribution']
    assert (stats['unique_count'], stats['mentioned_only_count']) == (2,1)
    assert stats['positions'] == {'protagonist':1,'supporting':1}
    assert [s['appearing_count'] for s in stats['chapters']] == [2,1]
    assert [s['first_count'] for s in stats['chapters']] == [2,0]
    assert stats['chapters'][1]['returning_count'] == 1 and stats['chapters'][1]['appearing_ids'] == ['a']
    sample = genre_cast_samples(library, genre)
    assert (sample['sample_count'],sample['complete_count'],sample['chapter_count']) == (2,1,4)
    assert sample['book_range'] == {'min':2,'max':2}
    assert sample['function_ranges']['handoff'] == {'min':1,'max':1}
    assert sample['chapter_bands']['ending']['first'] == {'min':0,'max':0}
    assert sample['chapter_bands']['opening']['chapter_count'] == 1
    assert sample['position_labels']['protagonist']=='主角'
    wizard = freeze_wizard({'title':'空印','idea':'追查空印','genre_ids':genre},library)
    frozen = governance(wizard)['story_cards']['cast_sample_reference']
    assert frozen['book_range']==sample['book_range'] and len(frozen['sources'])==2
    library.review_book(whole, {'decision':'reject'})
    refreshed = governance(wizard,library=library)['story_cards']['cast_sample_reference']
    assert refreshed['book_range'] is None and refreshed['sample_count']==1
    assert frozen['source_set_sha256'] != refreshed['source_set_sha256']
    assert genre_cast_samples(library,[])['chapter_ranges']['first'] is None
    other = next(g['id'] for g in library.genres()['genres'] if g['id'] not in genre)
    assert genre_cast_samples(library,[other])['sample_count'] == 0

    draft = deepcopy(row['body'])
    extra = deepcopy(draft['threads'][1])
    extra['id'] = 'crowd'
    extra['details']['subject_kind'] = 'group'
    draft['threads'].append(extra)
    assert 'crowd' not in cast_distribution(draft)['chapters'][0]['observation_ids']
    draft['threads'].pop()
    draft['threads'][-1]['details']['appearance_evidence']='q1'
    assert cast_distribution(draft)['chapters'][1]['appearing_count'] is None
    draft['schema_version']=4
    assert cast_distribution(draft) is None


def test_pending_appearance_is_a_traced_lower_bound_before_and_after_reapproval(tmp_path):
    library = LibraryService(tmp_path)
    genre = ['GENRE_XUANYI']
    book = add_reference(library, '待核的渡口', genre)
    body = library.get_corpus(book)['body']
    older_man = next(t for t in body['threads'] if t['id'] == 'rb')
    older_man['status'] = 'uncertain'
    def approve(version):
        library.save_corpus(book, {'expected_version': version-1, 'body': body, 'reviewed_units':['c00001','c00002']})
        library.review_corpus(book, {'version':version, 'decision':'approve', 'note':'核对两章观察状态',
                                     'accept_limitations':True})
    approve(2)
    sample = genre_cast_samples(LibraryService(tmp_path), genre)
    assert (sample['sample_count'], sample['complete_count'], sample['chapter_count']) == (1, 0, 1)
    assert sample['book_range'] is None and sample['function_ranges'] == {}
    assert sample['chapter_bands']['opening']['appearing'] is None
    assert sample['chapter_bands']['ending']['returning'] == {'min':1, 'max':1}
    first = library.get_corpus(book)['statistics']['cast_distribution']['chapters'][0]
    assert (first['coverage'], first['pending_person_ids'], first['pending_observation_ids']) == ('pending', ['b'], ['rb'])
    hint = design_reference(sample)
    assert hint['uncertainty'] == {'source_count':1, 'chapter_count':1,
        'band_chapter_counts':{'opening':1,'middle':0,'ending':0}, 'examples':[
        {'book_id':book, 'version':2, 'chapter_index':1, 'coverage':'pending', 'band':'opening','confirmed_book_people':1,
         'confirmed_appearing':1, 'pending_individual_count':1, 'pending_observation_count':1,
         'unidentified_observation_count':0}]}
    assert not any(name in json.dumps(hint,ensure_ascii=False) for name in ('渡口','阿霜','老许'))
    older_man['status'] = 'resolved'
    approve(3)
    fixed = design_reference(genre_cast_samples(LibraryService(tmp_path), genre))
    assert fixed['book_range'] == {'min':2,'max':2} and not fixed['uncertainty']['source_count']
    assert fixed['source_set_sha256'] != hint['source_set_sha256']


def test_uncertain_alias_in_earlier_chapter_prevents_false_first_and_returning_ranges(tmp_path):
    library = LibraryService(tmp_path)
    book = add_reference(library, '异名', ['GENRE_XUANYI'])
    body = library.get_corpus(book)['body']
    first = next(t for t in body['threads'] if t['id']=='ra')
    first['status'] = 'uncertain'
    extra = deepcopy(first)
    extra.update(id='alias_at_first_encounter', characters=['x'])
    body['threads'].append(extra)
    library.save_corpus(book, {'expected_version':1, 'body':body, 'reviewed_units':['c00001','c00002']})
    library.review_corpus(book, {'version':2, 'decision':'approve', 'note':'首章人物归属待核', 'accept_limitations':True})
    first_chapter, later = library.get_corpus(book)['statistics']['cast_distribution']['chapters']
    assert first_chapter['pending_person_ids'] == ['a'] and len(first_chapter['pending_observation_ids']) == 2
    assert later['appearing_count'] == 1 and later['prior_appearance_unresolved_ids'] == ['a']
    assert later['first_count'] is None and later['returning_count'] is None
    sample = genre_cast_samples(library,['GENRE_XUANYI'])
    assert sample['chapter_ranges'] == {'appearing':{'min':1,'max':1}, 'first':None, 'returning':None}
    assert sample['chapter_bands']['ending']['first'] is None


def test_only_pending_records_are_reported_without_a_zero_person_recommendation(tmp_path):
    library = LibraryService(tmp_path)
    genre = ['GENRE_XUANYI']
    book = add_reference(library, '存疑出处', genre)
    body = library.get_corpus(book)['body']
    next(d for d in body['domains'] if d['domain']=='cast_roster')['status']='uncertain'
    for t in body['threads']:
        t['status']='uncertain'
    library.save_corpus(book, {'expected_version':1, 'body':body, 'reviewed_units':['c00001','c00002']})
    library.review_corpus(book, {'version':2, 'decision':'approve', 'note':'保留两章争议', 'accept_limitations':True})
    hint = design_reference(genre_cast_samples(library,genre))
    assert hint['sample_count'] == 1 and hint['chapter_count'] == 0
    assert hint['chapter_ranges']['appearing'] is None and hint['book_range'] is None and hint['chapter_bands'] == {}
    assert hint['uncertainty']['chapter_count'] == 2
    assert hint['uncertainty']['examples'][0]['confirmed_book_people'] == 0
    # A verified book in the same genre can still supply reliable ranges.
    add_reference(library, '另书', genre)
    mixed = genre_cast_samples(library, genre)
    assert mixed['sample_count'] == 2 and mixed['complete_count'] == 1
    assert mixed['book_range'] == {'min':2,'max':2} and mixed['uncertainty']['source_count'] == 1


def test_unknown_standing_preserves_verified_headcount_without_zeroing_a_role(tmp_path):
    library = LibraryService(tmp_path)
    genre = ['GENRE_XUANYI']
    book = add_reference(library, '地位待核', genre)
    add_reference(library, '地位已核', genre)
    body = library.get_corpus(book)['body']
    next(t for t in body['threads'] if t['id']=='rb')['details'].update(standing='unknown', standing_evidence='')
    library.save_corpus(book, {'expected_version':1,'body':body,'reviewed_units':['c00001','c00002']})
    library.review_corpus(book, {'version':2,'decision':'approve','note':'已核实出场，地位未知','accept_limitations':True})
    hint = design_reference(genre_cast_samples(library,genre))
    assert hint['book_range'] == {'min':2,'max':2} and hint['complete_count'] == 2
    assert hint['position_ranges']['supporting'] == {'min':1,'max':1}
    assert hint['category_sample_counts'] == {'positions':1,'functions':2}
    assert hint['chapter_bands']['opening']['category_sample_counts'] == {'positions':1,'functions':2}


def test_cast_observations_do_not_copy_reference_characters_into_the_new_book(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    add_reference(book.library, '渡口证据', ['GENRE_XUANYI'])
    book.start(chapter_count=1, genre_ids=['GENRE_XUANYI'])

    story_cards_request = book.model.calls[2][-1]['content']
    assert '阿霜' not in story_cards_request and '渡口证据' not in story_cards_request
    cast = user_json(book.model.calls[4])['character_cards']
    assert [(row['id'], row['name']) for row in cast] == [('ren', '小任'), ('qiao', '老乔')]

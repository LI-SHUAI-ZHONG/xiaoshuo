"""[FAKE] Named participants for isolated workflow tests. Each has a private reason for the vote."""
from copy import deepcopy


def enrich_cast(card: dict) -> dict:
    hero = card.get('character_tier') == 'protagonist'
    common = dict(
        role='值夜员' if hero else '船户', identity_and_appearance='穿褪色的值夜服' if hero else '掌上有缆绳磨出的旧茧',
        personality='越慌越想独自扛事' if hero else '慢热，肯替晚辈冒险', life_background='曾代不识字的船户签字' if hero else '少年时在河上讨生活',
        daily_life_and_routine='白天抄契，晚上值夜' if hero else '修旧船带徒弟', situation='夜航停了，饭钱没有着落。',
        ongoing_affairs='在找原始签字' if hero else '替徒弟办船籍', fear_and_bottom_line='不让别人替自己背债',
        values_and_worldview_scale='收入可以少，船户得有自主权', character_depth='盼有人帮忙又怕连累人',
        world_binding='船籍决定谁有权投票', ability_limits='能比对笔迹，无权改契' if hero else '会修船，不能替徒弟签字',
        world_cognition='认为船契是认定船籍的唯一证据', advancement_cognition='通过夜考可以取得独立值更资格',
        resource_cognition='老契能换回表决资格，副本需找原经手人签字', goal_cognition='以为商会只想防人冒领',
        identity_expertise='能辨别经手人的笔迹' if hero else '凭钉眼能认出自己修过的船',
        cognitive_ceiling='没见过商会底册，不能断定是谁改了账', knowledge_scope='见过停航告示，不知道谁改的票数',
        public_knowledge_scope='行会有人知道两人一起验过船', speech_and_habits='一着急便改用家乡话' if hero else '惯用旧船名叫人',
        decision_and_bias='先信有印记的原件，常低估口证', attitudes_by_tier='对有船籍的人更信任，学徒说的会再查',
        operating_code='先验原件再说情', memory_anchor='用船名记人', ooc_redline='未核对前不会承诺结果',
        story_function='争取重查' if hero else '旧契能证实船籍', arc_type='positive', arc_start='只信亲笔签字',
        arc_direction='接受共同作证', arc_milestones=[{'stage':'想独自查完', 'trigger':'发现错票','status':'active'},
        {'stage':'愿意和船户联署', 'trigger':'孤证不被承认','status':'planned'}],
    )
    if not hero:
        common['initial_distance_to_protagonist'] = '曾一起验船'
    return {**common, **deepcopy(card)}


def ferry_relations() -> list[dict]:
    return [
        {'character_id': source, 'asymmetric_relations': [
            dict(target_id=target, target_name=name, initial_status='existing_allies', shared_history='曾一起验船',
                 connection_event='重核船籍', perceived_tier='熟悉船务的同行', surface_attitude='愿联署',
                 true_attitude=belief, trust='相信对方认得原件', knows_about_target='知道对方验过船',
                 knowledge_source='当年一同在场', evolution_path='联署能过，再托付原件')]}
        for source, target, name, belief in [('ren','qiao','老乔','担心害他丢船'),('qiao','ren','小任','感激她肯冒险')]
    ]


def split_cast(cards, relationships=()):
    people, updates = [], []
    for source in cards:
        person = deepcopy(source)
        change = {k: person.pop(k) for k in ('arc_type', 'arc_direction', 'arc_milestones', 'character_outline',
                                              'appear_stage', 'story_function') if k in person}
        people.append(person)
        updates.append({'character_id': person['id'], **change})
    before, after = [], []
    for row in deepcopy(list(relationships)):
        links, changes = [], []
        for link in row['asymmetric_relations']:
            change = {k: link.pop(k) for k in ('evolution_path','attitude_evolution_stages','connection_event') if k in link}
            links.append(link)
            if change:
                changes.append({'target_id': link['target_id'], **change})
        before.append(dict(character_id=row['character_id'], asymmetric_relations=links))
        if changes:
            after.append(dict(character_id=row['character_id'], asymmetric_relations=changes))
    return ({'character_cards': people}, {'character_relations': before},
            {'character_outline_updates': updates, 'character_relations': after})


def opening_inputs():
    world = {'world_outline':'旧市依靠行会担保交易，凭寄卖单认领，遗失时须有人作保。', 'world_secrets':[],
             'world_cards':[dict(id='market', title='寄卖行', rule='取货凭寄卖单',text='失单须由经手人具保。')]}
    people, _, _ = split_cast([
        enrich_cast(dict(id='char_xu', name='许安', role='修瓷学徒', want='找回白瓷盏', character_tier='protagonist',
                         identity_expertise='能认出补过两次的旧釉', knowledge_scope='只见过母亲的半张寄卖单')),
        enrich_cast(dict(id='char_lin', name='林和', role='寄卖行掌柜', want='结清欠账', character_tier='core',
                         identity_expertise='能查验商号押印', initial_distance_to_protagonist='尚无往来')),
    ])
    return [world, people, {'character_relations': []}]


def freeze_legacy_design(store, job, model, config):
    """Record pre-migration 1A with its old input schema, then let resume_job choose the protocol."""
    from nw.novel_calls import JobCalls
    from nw.novel_store import Journal
    from nw.substep_pipeline import SUB1A_PROPOSAL_PROMPT, compile_sub1a_briefing, validate_sub1a_contract
    from nw.workflow_v2 import _run_json_step
    brief = store.briefs()[-1]
    calls = JobCalls(Journal(store, job.id), model, config, False)
    _run_json_step(calls, 'sixstep:book_outline:sub1_contract', SUB1A_PROPOSAL_PROMPT,
                   {'brief': {'text': brief.text, 'constraints': brief.constraints}, 'approved_direction': {}},
                   validate_sub1a_contract, 'sixstep-book-outline-1a-v5', step_id='book_outline',
                   include_stage_handoff=False, max_kb_lookups=0, briefing_compiler=compile_sub1a_briefing,
                   include_corpus_refs=False)

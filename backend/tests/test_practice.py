import pytest


def find(client, headers, code='RUN-01', start='BEAT-01', target='斜纹'):
    response = client.post('/practice_runs/find-route', headers=headers,
                           json={'code': code, 'loom': 'LM-EAST',
                                 'start_beat': start, 'target_pattern': target})
    assert response.status_code == 200, response.text
    return response.json()


def sign(client, headers, code, **values):
    body = {'code': code, 'loom': 'LM-EAST', **values}
    response = client.post('/beats/sign-beat', headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def issue(client, headers, code='RUN-01'):
    return client.post('/practice_runs/issue-route', headers=headers, json={'code': code})


def confirm(client, headers, code, beat):
    return client.post('/practice_runs/confirm-step', headers=headers,
                       json={'code': code, 'beat': beat})


def runs(client, headers):
    return client.get('/practice_runs', headers=headers).json()


def test_route_is_shortest_and_issue_then_walk(client, reviewer):
    run = find(client, reviewer)
    plan = run['run']['plan']
    assert plan['found'] and plan['steps'] == 1
    assert plan['route'][0]['code'] == 'BEAT-01'
    assert plan['route'][-1]['label'] == '斜纹'
    assert run['run']['model']['holdout_accuracy'] >= .66

    issued = issue(client, reviewer)
    assert issued.status_code == 200, issued.text
    assert issued.json()['run']['state'] == '练习中'

    first = confirm(client, reviewer, 'RUN-01', plan['route'][0]['code'])
    assert first.status_code == 200, first.text
    assert first.json()['completed'] == 1

    second = confirm(client, reviewer, 'RUN-01', plan['route'][-1]['code'])
    assert second.status_code == 200, second.text
    assert second.json()['run']['state'] == '已完成'


def test_confirm_cannot_skip_a_step(client, reviewer):
    plan = find(client, reviewer, code='RUN-SKIP')['run']['plan']
    issue(client, reviewer, 'RUN-SKIP')
    skipped = confirm(client, reviewer, 'RUN-SKIP', plan['route'][-1]['code'])
    assert skipped.status_code == 409
    assert plan['route'][0]['code'] in skipped.json()['detail']


def test_resign_before_issue_blocks_old_route(client, reviewer):
    plan = find(client, reviewer, code='RUN-STALE')['run']['plan']
    later = plan['route'][-1]['code']
    # Re-sign a later step before release: the frozen plan is now stale.
    sign(client, reviewer, later)
    refused = issue(client, reviewer, 'RUN-STALE')
    assert refused.status_code == 409
    assert later in refused.json()['detail']


def test_combined_resign_and_release_refuses_when_resign_first(client, reviewer):
    plan = find(client, reviewer, code='RUN-BOTH')['run']['plan']
    later = plan['route'][-1]['code']
    response = client.post('/practice_runs/release-route', headers=reviewer,
                           json={'code': 'RUN-BOTH',
                                 'sign': {'code': later, 'loom': 'LM-EAST', 'signed': False}})
    assert response.status_code == 409
    assert later in response.json()['detail']
    # The withdrawal stays in force even though the release was refused.
    beat = next(row for row in client.get('/beats', headers=reviewer).json()
                if row['code'] == later)
    assert beat['signed'] is False


def test_combined_resign_and_release_blocks_even_for_same_values(client, reviewer):
    plan = find(client, reviewer, code='RUN-BOTH-OK')['run']['plan']
    later = plan['route'][-1]['code']
    beat = next(row for row in client.get('/beats', headers=reviewer).json()
                if row['code'] == later)
    # The re-sign is committed first, so the release must refuse the old route:
    # a new signature, even with the same values, is a new approval basis.
    response = client.post('/practice_runs/release-route', headers=reviewer,
                           json={'code': 'RUN-BOTH-OK',
                                 'sign': {'code': later, 'loom': 'LM-EAST', 'signed': True,
                                          'right_rate': beat['right_rate'],
                                          'left_rate': beat['left_rate'], 'pause': beat['pause']}})
    assert response.status_code == 409
    assert later in response.json()['detail']
    # Re-finding against the current signatures then releasing succeeds.
    replanned = client.post('/practice_runs/replan-route', headers=reviewer,
                            json={'code': 'RUN-BOTH-OK'})
    assert replanned.status_code == 200, replanned.text
    released = issue(client, reviewer, 'RUN-BOTH-OK')
    assert released.status_code == 200, released.text
    assert released.json()['run']['state'] == '练习中'


def test_withdraw_current_step_stops_practice(client, reviewer):
    plan = find(client, reviewer, code='RUN-STOP')['run']['plan']
    issue(client, reviewer, 'RUN-STOP')
    current = plan['route'][0]['code']
    signed = sign(client, reviewer, current, signed=False)
    assert 'RUN-STOP' in signed['affected_runs']
    run = next(row for row in runs(client, reviewer) if row['code'] == 'RUN-STOP')
    assert run['state'] == '已撤销'


def test_withdraw_later_step_replans_from_current(client, reviewer):
    run = find(client, reviewer, code='RUN-LATER')
    plan = run['run']['plan']
    assert plan['steps'] >= 1
    issue(client, reviewer, 'RUN-LATER')
    # Nothing confirmed yet, so the start is the current step and the final
    # beat is a later step.  Withdrawing it must replan from the current step.
    later = plan['route'][-1]['code']
    sign(client, reviewer, later, signed=False)
    after = next(row for row in runs(client, reviewer) if row['code'] == 'RUN-LATER')
    assert after['state'] == '练习中'
    assert after['completed'] == 0
    assert after['plan']['route'][0]['code'] == plan['route'][0]['code']
    assert later not in [step['code'] for step in after['plan']['route']]
    assert '重找' in after['explanation']


def test_interrupted_search_resumes_from_snapshot(client, reviewer):
    from core.db import transaction
    from domain import practice_service
    from domain.practice_schemas import FindRoute
    # Freeze the run exactly as the first transaction does, then never search:
    # this is the state an interrupted search leaves behind.
    with transaction() as conn:
        practice_service.open_find(conn, FindRoute(code='RUN-RESUME', loom='LM-EAST',
                                                     start_beat='BEAT-01', target_pattern='斜纹'))
    frozen = next(row for row in runs(client, reviewer) if row['code'] == 'RUN-RESUME')
    assert frozen['state'] == '找路中'
    resumed = client.post('/practice_runs/resume-route', headers=reviewer,
                          json={'code': 'RUN-RESUME'})
    assert resumed.status_code == 200, resumed.text
    output = resumed.json()
    assert output['run']['state'] in ('待发放', '走不通')
    assert output['run']['model'] == frozen['model']
    # Resuming replays the frozen snapshot, so the route is unchanged.
    if output['run']['plan'].get('found'):
        assert output['run']['plan']['route'][0]['code'] == 'BEAT-01'


def test_failed_resume_needs_pending_context(client, reviewer):
    find(client, reviewer, code='RUN-NOPENDING')
    from core.db import transaction
    from domain.practice_model import practice_runs
    with transaction() as conn:
        conn.execute(practice_runs.update().where(practice_runs.c.code == 'RUN-NOPENDING')
                     .values(state='找路中', pending=None))
    responses = client.post('/practice_runs/resume-route', headers=reviewer,
                            json={'code': 'RUN-NOPENDING'})
    assert responses.status_code == 409


def test_no_route_is_explained(client, reviewer):
    from core.db import transaction
    from domain.beats_model import beats
    # Leave only the start beat signed: there is no neighbour, so no route.
    with transaction() as conn:
        conn.execute(beats.update().values(signed=False))
        conn.execute(beats.update().where(beats.c.code == 'BEAT-01').values(signed=True))
    run = find(client, reviewer, code='RUN-NONE')
    assert run['run']['state'] == '走不通'
    assert run['run']['plan']['found'] is False
    assert '走不通' in run['run']['explanation']
    assert run['route'] == []


def test_no_same_loom_reference_is_refused(client, reviewer):
    response = client.post('/practice_runs/find-route', headers=reviewer,
                           json={'code': 'RUN-WEST', 'loom': 'LM-WEST',
                                 'start_beat': 'BEAT-01', 'target_pattern': '斜纹'})
    assert response.status_code == 409


def test_replan_from_current_step_keeps_confirmed_prefix(client, reviewer):
    plan = find(client, reviewer, code='RUN-REPLAN')['run']['plan']
    issue(client, reviewer, 'RUN-REPLAN')
    if plan['steps'] < 1:
        pytest.skip('demo route is a single beat')
    confirm(client, reviewer, 'RUN-REPLAN', plan['route'][0]['code'])
    response = client.post('/practice_runs/replan-route', headers=reviewer,
                           json={'code': 'RUN-REPLAN'})
    assert response.status_code == 200, response.text
    output = response.json()
    assert output['completed'] == 1
    assert output['run']['state'] in ('练习中', '已撤销')
    assert output['route'][0]['code'] == plan['route'][0]['code']

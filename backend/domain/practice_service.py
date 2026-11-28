from sqlalchemy import select

from core.records import find, get, insert, need, scan, update
from domain import learning
from domain.beats_model import beats
from domain.looms_model import looms
from domain.practice_model import practice_runs
from domain.segments_model import segments


TARGETS = learning.PATTERNS


def archive_for(conn, loom_code):
    """Checked, same-loom reference samples used to fit the same-loom model."""
    rows = [x for x in scan(conn, segments)
            if x['loom'] == loom_code and x['checked'] and x['pattern'] in TARGETS]
    need(all(sum(x['pattern'] == kind for x in rows) >= 4 for kind in TARGETS),
         '同架已对拍的三类参考样段不足，无法建立同架模型')
    return rows


def signed_beats(conn, loom_code):
    return [row for row in scan(conn, beats) if row['loom'] == loom_code and row['signed']]


def lock_run(conn, code):
    """Lock the loom row before the run row.

    Re-signing locks loom then beat; releasing, confirming and searching lock
    loom then run.  Keeping one order stops a re-sign and a practice update for
    the same loom from deadlocking.
    """
    peek = get(conn, practice_runs, code)
    get(conn, looms, peek['loom'], lock=True)
    return get(conn, practice_runs, code, lock=True)


def open_find(conn, data):
    """Create the run and freeze its model and combination snapshot.

    Called in its own transaction before the search runs.  If the search is
    interrupted, the run stays 找路中 with the frozen model, snapshot and
    pending search context, so 续跑 replays exactly those.
    """
    get(conn, looms, data.loom, lock=True)
    need(data.target_pattern in TARGETS, '目标纹样须是三种课堂纹样之一')
    start = find(conn, beats, data.start_beat)
    need(start is not None, f'找不到起点节拍组合 {data.start_beat}')
    need(start['loom'] == data.loom and start['signed'], '起点节拍组合须是本织架已签认的组合')
    need(find(conn, practice_runs, data.code) is None, f'练法编号 {data.code} 已存在')
    model = learning.train(archive_for(conn, data.loom))
    snapshot = signed_beats(conn, data.loom)
    insert(conn, practice_runs, code=data.code, loom=data.loom, start_beat=data.start_beat,
           target_pattern=data.target_pattern, state='找路中', plan={}, model=model,
           beats=snapshot, pending={'start': start, 'done': 0, 'original': None,
                                    'beats': snapshot, 'reason': '首次找路'},
           completed=0, explanation='正在找路')
    return data.code


def reopen(conn, data):
    """Set up another search for an existing run.

    While waiting for release or after a failed search it searches from the
    start; while practising it searches from the current step and keeps the
    confirmed steps.  The model stays the one fixed when finding began, while
    the signed combinations are taken as they are now, because a re-sign may
    have withdrawn or altered them.  The search context is committed before
    searching, so an interrupted search can be continued with 续跑.
    """
    run = lock_run(conn, data.code)
    need(run['state'] in ('走不通', '待发放', '练习中'), '只有走不通、待发放或练习中的练法可以重找')
    active = run['state'] == '练习中'
    done = run['completed'] if active else 0
    start_code = run['plan']['route'][done]['code'] if active else run['start_beat']
    live = signed_beats(conn, run['loom'])
    need(any(row['code'] == start_code for row in live), f'当前节拍 {start_code} 已不在签认组合内')
    start = next(row for row in live if row['code'] == start_code)
    update(conn, practice_runs, run['code'], state='找路中',
           pending={'start': start, 'done': done,
                    'original': run['plan']['route'] if active else None,
                    'beats': live, 'reason': '按原模型重找'},
           explanation=f'正在按原模型从 {start_code} 重找')
    return data.code


def execute(conn, data):
    """Run the queued search from the pending context, then settle the run.

    For the initial search the goal is release (待发放 or 走不通).  For a
    replan that started from a current step, the confirmed prefix is kept and
    a failed replan stops the run instead of pretending practice can continue.
    """
    run = lock_run(conn, data.code)
    need(run['state'] == '找路中' and run['pending'], '没有待续的找路任务')
    pending = run['pending']
    plan = learning.plan_route(run['model'], pending['beats'], pending['start'],
                               run['target_pattern'])
    original = pending['original']
    done = pending['done']
    if original is None:
        stored = plan
        state = '待发放' if plan['found'] else '走不通'
        explanation = plan['explanation']
    elif plan['found']:
        route = original[:done] + plan['route']
        stored = dict(plan, route=route, steps=len(route) - 1)
        state = '练习中'
        explanation = f'从 {pending["start"]["code"]} 照开算时的模型重找：{plan["explanation"]}'
    else:
        stored = dict(plan, route=original, steps=len(original) - 1)
        state = '已撤销'
        explanation = (f'当前节拍之后的组合已重签撤除，按原模型从 {pending["start"]["code"]} '
                       f'重找走不通：{plan["explanation"]}')
    update(conn, practice_runs, run['code'], plan=stored, state=state, pending=None,
           explanation=explanation)
    return run_with_state(conn, run['code'])


def issue(conn, data):
    """Release a route for practice.

    Re-sign and release are submitted together and both lock the same loom row
    first, so whichever commits first is seen by the other.  If a re-sign went
    first, some step's revision has moved on and the old route is refused; if
    the release went first, the re-sign then stops or replans the active run.
    """
    run = lock_run(conn, data.code)
    need(run['state'] == '待发放', '只有待发放的练法可以开练')
    need(run['plan'].get('found'), f"该练法未能走通：{run['explanation']}")
    stale = [step['code'] for step in run['plan']['route']
             if (row := find(conn, beats, step['code'])) is None
             or not row['signed'] or row['revision'] != step.get('revision')]
    need(not stale, f"沿途组合已重签，旧练法被拦下，须按当前签认重找：{'、'.join(stale)}")
    update(conn, practice_runs, run['code'], state='练习中',
           explanation='已发放，按练法逐步确认。')
    return run_with_state(conn, run['code'])


def confirm_step(conn, data):
    """Confirm one practised beat, in order, so the workbench can walk the route."""
    run = lock_run(conn, data.code)
    need(run['state'] == '练习中', '只有练习中的练法可以逐步确认')
    route = run['plan']['route']
    done = run['completed']
    need(done < len(route), '该练法已全部确认')
    expected = route[done]['code']
    need(data.beat == expected, f'当前应确认 {expected}，不能越过前一步')
    if done + 1 == len(route):
        update(conn, practice_runs, data.code, completed=done + 1, state='已完成',
               explanation='练法全部确认，已完成。')
    else:
        update(conn, practice_runs, data.code, completed=done + 1)
    return run_with_state(conn, data.code)


def on_beat_changed(conn, row):
    """React to a re-sign of one combination.

    Runs awaiting release are left alone: their frozen steps no longer match
    the new revision, so 发放 refuses them.  An active run stops when its
    current beat was withdrawn or altered; when only a later beat changed it is
    replanned from the current step with the model frozen at the start.
    """
    affected = []
    rows = [dict(x) for x in conn.execute(
        select(practice_runs).where(practice_runs.c.loom == row['loom'],
                                    practice_runs.c.state == '练习中')).mappings()]
    for run in rows:
        route = run['plan']['route']
        done = run['completed']
        hit = [index for index in range(done, len(route))
               if route[index]['code'] == row['code'] and _altered(route[index], row)]
        if not hit:
            continue
        affected.append(run['code'])
        if done in hit:
            update(conn, practice_runs, run['code'], state='已撤销',
                   explanation=f'当前节拍 {row["code"]} 已重签撤除，停止练习。')
        else:
            _replan_active(conn, run, done)
    return affected


def _altered(step, row):
    # A renewal with the same values changes no pedal combination; only a
    # withdrawal or a changed combination invalidates an active route.
    return (not row['signed']
            or any(abs(float(step[key]) - float(row[key])) >= 1e-9 for key in learning.COORDS))


def _replan_active(conn, run, done):
    route = run['plan']['route']
    current = route[done]['code']
    live = signed_beats(conn, run['loom'])
    if not any(row['code'] == current for row in live):
        update(conn, practice_runs, run['code'], state='已撤销',
               explanation=f'当前节拍 {current} 已不在签认组合内，停止练习。')
        return
    start = next(row for row in live if row['code'] == current)
    plan = learning.plan_route(run['model'], live, start, run['target_pattern'])
    if not plan['found']:
        update(conn, practice_runs, run['code'], state='已撤销',
               plan=dict(plan, route=route, steps=len(route) - 1),
               explanation=f'当前节拍之后的组合已撤除，按原模型从 {current} 重找走不通：'
                           f'{plan["explanation"]}')
        return
    merged = route[:done] + plan['route']
    stored = dict(plan, route=merged, steps=len(merged) - 1)
    update(conn, practice_runs, run['code'], plan=stored, state='练习中',
           explanation=f'当前节拍之后的组合被撤除，已从 {current} 照原模型重找：{plan["explanation"]}')


def run_with_state(conn, code):
    run = get(conn, practice_runs, code)
    return {'run': run, 'route': run['plan'].get('route', []), 'completed': run['completed']}


def list_runs(conn):
    return scan(conn, practice_runs)

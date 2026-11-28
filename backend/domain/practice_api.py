from fastapi import APIRouter, Depends

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from domain import beats_service
from domain import practice_service as service
from domain.practice_schemas import (ConfirmStep, FindRoute, ReleaseRoute, ReplanRoute,
                                     ResumeRoute, RunCode)

router = APIRouter()


@router.get('/practice_runs')
def list_runs(user=Depends(actor)):
    with transaction() as conn:
        return service.list_runs(conn)


def _settle(data, user, operation):
    """Run a search that was set up in an earlier transaction.

    The run and its frozen model, snapshot and pending context are committed
    first.  If this transaction is interrupted, the run stays 找路中 and
    续跑 replays the same search.  Doing the search in a separate transaction
    is what makes the interruption recoverable.
    """
    with transaction() as conn:
        output = service.execute(conn, data)
        record(conn, user, operation)
        return output


@router.post('/practice_runs/find-route')
def find_route(data: FindRoute, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        service.open_find(conn, data)
        record(conn, user, 'practice_runs.open_find')
    return _settle(data, user, 'practice_runs.find_route')


@router.post('/practice_runs/resume-route')
def resume_route(data: ResumeRoute, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    return _settle(data, user, 'practice_runs.resume_route')


@router.post('/practice_runs/replan-route')
def replan_route(data: ReplanRoute, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        service.reopen(conn, data)
        record(conn, user, 'practice_runs.reopen')
    return _settle(data, user, 'practice_runs.replan_route')


@router.post('/practice_runs/issue-route')
def issue_route(data: RunCode, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.issue(conn, data)
        record(conn, user, 'practice_runs.issue_route')
        return output


@router.post('/practice_runs/release-route')
def release_route(data: ReleaseRoute, user=Depends(actor)):
    """Re-sign and release submitted together.

    The re-sign is committed first, in its own transaction.  If it withdrew or
    changed a step, the release then sees the moved signature and refuses the
    old route, leaving the re-sign in force.  If the caller sends no sign, this
    is just a release.
    """
    allow(user, ('reviewer',))
    if data.sign is not None:
        with transaction() as conn:
            beats_service.sign_beat(conn, user, data.sign)
            record(conn, user, 'beats.sign_beat')
    with transaction() as conn:
        output = service.issue(conn, data)
        record(conn, user, 'practice_runs.release_route')
        return output


@router.post('/practice_runs/confirm-step')
def confirm_step(data: ConfirmStep, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.confirm_step(conn, data)
        record(conn, user, 'practice_runs.confirm_step')
        return output

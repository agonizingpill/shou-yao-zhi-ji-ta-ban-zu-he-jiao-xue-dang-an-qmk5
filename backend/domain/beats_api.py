from fastapi import APIRouter, Depends

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from core.records import scan
from domain import beats_service as service
from domain.beats_model import beats
from domain.practice_schemas import SignBeat

router = APIRouter()


@router.get('/beats')
def list_beats(user=Depends(actor)):
    with transaction() as conn:
        return scan(conn, beats)


@router.post('/beats/sign-beat')
def sign_beat(data: SignBeat, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.sign_beat(conn, user, data)
        record(conn, user, 'beats.sign_beat')
        return output

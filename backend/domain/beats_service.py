from core.records import find, get, insert, need, update
from domain.beats_model import beats
from domain.looms_model import looms
from domain.practice_service import on_beat_changed


REQUIRED = ('right_rate', 'left_rate', 'pause')


def _validate(values):
    need(0 <= values['right_rate'] <= 10 and 0 <= values['left_rate'] <= 10
         and .1 <= values['pause'] <= 5, '课上踏板频次或停顿超出记录范围')


def sign_beat(conn, user, data):
    """Sign or re-sign one beat combination.

    The loom row is locked before the beat row, the same order used when
    releasing or practising a route.  That one lock order serialises a re-sign
    against a release: whichever commits first is seen by the other.  Every
    signature bumps `revision`, so a route drawn from an older signature can be
    told apart even when the values did not change.
    """
    get(conn, looms, data.loom, lock=True)
    present = find(conn, beats, data.code, lock=True)
    supplied = {key: getattr(data, key) for key in REQUIRED}
    touched = any(value is not None for value in supplied.values())
    if present is None:
        need(data.signed, '新节拍组合须直接签认')
        need(all(value is not None for value in supplied.values()), '签认节拍组合须填全左右脚频和停顿')
        _validate(supplied)
        row = insert(conn, beats, code=data.code, loom=data.loom, signed=True, revision=1,
                     note=data.note, **supplied)
    else:
        need(present['loom'] == data.loom, '节拍组合不属于该织架')
        need(not touched or all(value is not None for value in supplied.values()),
             '改动节拍组合须同时给出左右脚频和停顿')
        if touched:
            _validate(supplied)
        values = supplied if touched else {key: present[key] for key in REQUIRED}
        row = update(conn, beats, data.code, loom=data.loom, signed=data.signed,
                     revision=present['revision'] + 1, note=data.note or present['note'], **values)
    affected = on_beat_changed(conn, row)
    return {'beat': row, 'affected_runs': affected}

import pytest

from domain.beats_model import beats
from domain.demo import FIXTURES
from domain.segments_model import segments
from domain import learning


def seed_model():
    return learning.train([r for table, rows in FIXTURES if table is segments for r in rows])


def seed_beats():
    return [r for table, rows in FIXTURES if table is beats for r in rows]


def test_shortest_route_is_fewest_steps_and_steps_are_adjacent():
    model = seed_model()
    snapshot = seed_beats()
    start = next(r for r in snapshot if r['code'] == 'BEAT-01')
    plan = learning.plan_route(model, snapshot, start, '斜纹')
    assert plan['found']
    route = plan['route']
    assert route[0]['code'] == 'BEAT-01'
    assert route[-1]['label'] == '斜纹'
    for left, right in zip(route, route[1:]):
        axes = [key for key in ('right_rate', 'left_rate', 'pause')
                if abs(left[key] - right[key]) >= 1e-9]
        assert len(axes) == 1
    assert all(step['label'] != '缎纹' for step in route)


def test_satin_is_never_used_even_as_a_goal():
    model = seed_model()
    snapshot = seed_beats()
    start = next(r for r in snapshot if r['code'] == 'BEAT-01')
    plan = learning.plan_route(model, snapshot, start, '缎纹')
    assert not plan['found']
    assert '缎纹' in plan['explanation']


def test_satin_start_is_refused():
    model = seed_model()
    snapshot = seed_beats()
    satin = next(r for r in snapshot if learning.classify(model, learning.point(r))[0] == '缎纹')
    plan = learning.plan_route(model, snapshot, satin, '斜纹')
    assert not plan['found']
    assert '缎纹' in plan['explanation']


def test_no_route_is_explained():
    model = seed_model()
    start = {'code': 'BEAT-01', 'right_rate': 1.2, 'left_rate': 3.2, 'pause': .5}
    # Only the start is signed and it is already 平纹; 斜纹 is unreachable.
    plan = learning.plan_route(model, [start], start, '斜纹')
    assert not plan['found']
    assert plan['explanation']
    assert plan['route'] == []


def test_same_snapshot_gives_same_route():
    model = seed_model()
    snapshot = seed_beats()
    start = next(r for r in snapshot if r['code'] == 'BEAT-01')
    first = learning.plan_route(model, snapshot, start, '斜纹')
    second = learning.plan_route(model, list(reversed(snapshot)), start, '斜纹')
    assert [s['code'] for s in first['route']] == [s['code'] for s in second['route']]


def test_route_is_minimal_against_exhaustive_search():
    from itertools import permutations
    model = seed_model()
    snapshot = seed_beats()
    start = next(r for r in snapshot if r['code'] == 'BEAT-01')
    plan = learning.plan_route(model, snapshot, start, '斜纹')
    labels = {row['code']: learning.classify(model, learning.point(row))[0] for row in snapshot}

    def reachable(code_route):
        return all(labels[code] != '缎纹' for code in code_route) and labels[code_route[-1]] == '斜纹'

    # Any valid route must have every consecutive pair adjacent and avoid satin.
    assert reachable([step['code'] for step in plan['route']])
    # Shorter routes cannot exist: try every shorter ordered walk from start.
    nodes = {row['code']: row for row in snapshot}
    for length in range(0, plan['steps']):
        for path in permutations([code for code in nodes if code != start['code']], length):
            code_path = [start['code'], *path]
            if all(learning.one_change(nodes[a], nodes[b])
                   for a, b in zip(code_path, code_path[1:])) and reachable(code_path):
                pytest.fail(f'found shorter route {code_path}')


def test_longer_route_after_removing_shortcut():
    model = seed_model()
    snapshot = seed_beats()
    shortcut = learning.plan_route(model, snapshot,
                                   next(r for r in snapshot if r['code'] == 'BEAT-01'), '斜纹')
    blocked = {step['code'] for step in shortcut['route'][1:]}
    trimmed = [row for row in snapshot if row['code'] not in blocked]
    plan = learning.plan_route(model, trimmed, next(r for r in snapshot if r['code'] == 'BEAT-01'), '斜纹')
    if plan['found']:
        assert plan['steps'] >= shortcut['steps']
        assert not blocked & {step['code'] for step in plan['route'][1:]}
    else:
        assert plan['explanation']


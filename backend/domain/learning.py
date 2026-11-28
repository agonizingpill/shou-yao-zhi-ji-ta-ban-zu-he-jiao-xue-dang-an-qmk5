from collections import deque

import numpy as np
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

PATTERNS = ('平纹', '斜纹', '缎纹')
SATIN = '缎纹'
COORDS = ('right_rate', 'left_rate', 'pause')
COORD_LABELS = {'right_rate': '右脚频次', 'left_rate': '左脚频次', 'pause': '踏间停顿'}


def vectors(rows):
    return [[r['right_rate'], r['left_rate'], r['pause']] for r in rows]


def calculate(data):
    candidates = data['archive']
    x_train, x_hold = train_test_split(candidates, test_size=1/3, random_state=24,
                                      stratify=[r['pattern'] for r in candidates])
    scaler = StandardScaler().fit(vectors(x_train))
    model = LinearDiscriminantAnalysis(n_components=2)
    model.fit(scaler.transform(vectors(x_train)), [r['pattern'] for r in x_train])
    query = scaler.transform(vectors([data['target']]))
    scores = model.predict_proba(query)[0]
    return {'label': str(model.classes_[np.argmax(scores)]), 'confidence': round(float(max(scores)), 4),
            'coordinates': model.transform(query)[0].round(4).tolist(),
            'holdout_accuracy': round(float(model.score(scaler.transform(vectors(x_hold)),
                                          [r['pattern'] for r in x_hold])), 4), 'held_out': len(x_hold)}


def train(archive):
    """Fit the same-loom classifier and return a JSON-safe snapshot of it.

    The snapshot freezes the model that was in force when route finding began,
    so an interrupted search, a resumed search and any replanning after a
    revocation all keep using the same model instead of silently refitting on
    newer samples.
    """
    x_train, x_hold = train_test_split(archive, test_size=1/3, random_state=24,
                                       stratify=[r['pattern'] for r in archive])
    scaler = StandardScaler().fit(vectors(x_train))
    model = LinearDiscriminantAnalysis(n_components=2)
    model.fit(scaler.transform(vectors(x_train)), [r['pattern'] for r in x_train])
    return {'classes': [str(x) for x in model.classes_],
            'mean': [float(x) for x in scaler.mean_],
            'scale': [float(x) for x in scaler.scale_],
            'coef': [[float(x) for x in row] for row in np.atleast_2d(model.coef_)],
            'intercept': [float(x) for x in np.atleast_1d(model.intercept_)],
            'holdout_accuracy': round(float(model.score(scaler.transform(vectors(x_hold)),
                                          [r['pattern'] for r in x_hold])), 4),
            'held_out': len(x_hold),
            'trained_on': len(x_train)}


def classify(model, point):
    mean = np.asarray(model['mean'])
    scale = np.asarray(model['scale'])
    coef = np.asarray(model['coef'])
    intercept = np.asarray(model['intercept'])
    z = (np.asarray(point, dtype=float) - mean) / scale
    decision = coef @ z + intercept
    exp = np.exp(decision - decision.max())
    scores = exp / exp.sum()
    return model['classes'][int(scores.argmax())], round(float(scores.max()), 4)


def one_change(left, right):
    """True when exactly one of right rate, left rate or pause differs."""
    return sum(abs(float(left[key]) - float(right[key])) >= 1e-9 for key in COORDS) == 1


def changed_axis(left, right):
    for key in COORDS:
        if abs(float(left[key]) - float(right[key])) >= 1e-9:
            return COORD_LABELS[key]
    return ''


def point(row):
    return [row['right_rate'], row['left_rate'], row['pause']]


def summarized(labels):
    return {code: {'label': label, 'confidence': confidence}
            for code, (label, confidence) in sorted(labels.items())}


def plan_route(model, beat_rows, start, target):
    """Find the fewest-step practice route over signed beat combinations.

    Nodes are the signed combinations captured with the model.  Two nodes are
    neighbours when exactly one of right-foot rate, left-foot rate or pause
    differs.  Combinations the same-loom model judges as satin are stepped
    around.  Breadth-first search therefore yields a shortest route, with ties
    broken by beat code so the same model and combination snapshot always give
    the same route.
    """
    nodes = {row['code']: dict(row) for row in beat_rows}
    start = dict(start)
    if start['code'] not in nodes:
        nodes[start['code']] = start
    else:
        nodes[start['code']].setdefault('revision', start.get('revision'))
    labels = {code: classify(model, point(row)) for code, row in nodes.items()}
    blocked = sorted(code for code, (label, _) in labels.items() if label == SATIN)

    if labels[start['code']][0] == SATIN:
        return {'found': False, 'route': [], 'steps': 0, 'target': target, 'blocked_satin': blocked,
                'reachable': [], 'labels': summarized(labels),
                'explanation': f'起点 {start["code"]} 被判成缎纹，按规则绕开，不能作为练法起点。'}
    if labels[start['code']][0] == target:
        return found_route([start['code']], nodes, labels, blocked, target)

    neighbours = {code: [] for code in nodes}
    codes = sorted(nodes)
    for index, left in enumerate(codes):
        for right in codes[index + 1:]:
            if one_change(nodes[left], nodes[right]):
                neighbours[left].append(right)
                neighbours[right].append(left)

    previous = {start['code']: None}
    queue = deque([start['code']])
    while queue:
        current = queue.popleft()
        for nxt in neighbours[current]:
            if nxt in previous:
                continue
            label = labels[nxt][0]
            if label == SATIN:
                continue
            previous[nxt] = current
            if label == target:
                path = [nxt]
                while previous[path[-1]] is not None:
                    path.append(previous[path[-1]])
                path.reverse()
                return found_route(path, nodes, labels, blocked, target)
            queue.append(nxt)

    reachable = sorted(code for code in previous if code != start['code'])
    if not neighbours[start['code']]:
        explanation = f'起点 {start["code"]} 没有只改一边脚频或停顿的已签相邻组合，走不通。'
    elif not reachable:
        explanation = (f'起点 {start["code"]} 的相邻组合都未签认或判成缎纹，第一步就走不出去。'
                       f'被判成缎纹而绕开：{"、".join(blocked) or "无"}。')
    else:
        short = '、'.join(reachable[:8]) + ('等' if len(reachable) > 8 else '')
        explanation = (f'从 {start["code"]} 出发，沿已签且不判成缎纹的组合能落脚 {len(reachable)} 个'
                       f'（{short}），但都接不上被判成{target}的组合；'
                       f'被判成缎纹而绕开：{"、".join(blocked) or "无"}。')
    return {'found': False, 'route': [], 'steps': 0, 'target': target, 'blocked_satin': blocked,
            'reachable': reachable, 'labels': summarized(labels), 'explanation': explanation}


def found_route(path, nodes, labels, blocked, target):
    route = []
    previous = None
    for code in path:
        row = nodes[code]
        entry = {'code': code, 'right_rate': row['right_rate'], 'left_rate': row['left_rate'],
                 'pause': row['pause'], 'label': labels[code][0], 'confidence': labels[code][1],
                 'revision': row.get('revision'), 'changed': ''}
        if previous is not None:
            entry['changed'] = changed_axis(previous, row)
        route.append(entry)
        previous = row
    return {'found': True, 'route': route, 'steps': len(route) - 1, 'target': target,
            'blocked_satin': blocked, 'reachable': [], 'labels': summarized(labels),
            'explanation': f'找到 {len(route) - 1} 步的最少步数练法，终点为{target}。'}

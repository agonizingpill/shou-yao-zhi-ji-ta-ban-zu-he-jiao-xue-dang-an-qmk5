import os
import sys
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault('DATABASE_URL', 'sqlite://')
os.environ.setdefault('REDIS_URL', 'redis://localhost:6379/0')
os.environ.setdefault('JWT_SECRET', 'test-secret')

from core import db, queueing  # noqa: E402
from core.app import app  # noqa: E402

engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                       poolclass=StaticPool)
db.engine = engine
db.metadata.create_all(engine)
queueing.broker = fakeredis.FakeRedis(decode_responses=True)

from scripts.seed_demo import seed  # noqa: E402


@pytest.fixture(scope='session', autouse=True)
def seeded():
    seed()


@pytest.fixture(autouse=True)
def reset_practice():
    """Restore signed beats and clear runs so each test starts from the demo."""
    from domain.beats_model import beats
    from domain.practice_model import practice_runs
    from domain.demo import FIXTURES
    with db.transaction() as conn:
        conn.execute(practice_runs.delete())
        conn.execute(beats.delete())
    with db.transaction() as conn:
        for table, rows in FIXTURES:
            if table is beats:
                for row in rows:
                    conn.execute(table.insert().values(**row))
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def login(client, role):
    response = client.post('/auth/login', json={'email': f'{role}@demo.test',
                                                'password': 'DemoC0de!2026'})
    assert response.status_code == 200, response.text
    token = response.json()['token']
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture()
def reviewer(client):
    return login(client, 'reviewer')


@pytest.fixture()
def operator(client):
    return login(client, 'operator')


def beats(client, headers, loom='LM-EAST'):
    rows = client.get('/beats', headers=headers).json()
    return [row for row in rows if row['loom'] == loom]

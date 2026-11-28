from sqlalchemy import CheckConstraint, Column, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


# A practice run keeps the model and signed-combination snapshot that were in
# force when route finding began, plus an optional `pending` search context.
# Resuming an interrupted search replays the frozen model and snapshot instead
# of refitting on samples that may have changed since.
practice_runs = Table('practice_runs', metadata,
    Column('code', String(64), primary_key=True),
    Column('loom', String(160), ForeignKey('looms.code'), nullable=False),
    Column('start_beat', String(160), nullable=False),
    Column('target_pattern', String(160), nullable=False),
    Column('state', String(160), nullable=False),
    Column('plan', JSON, nullable=False),
    Column('model', JSON, nullable=False),
    Column('beats', JSON, nullable=False),
    Column('pending', JSON, nullable=True),
    Column('completed', Integer, nullable=False),
    Column('explanation', String(500), nullable=False),
    CheckConstraint('completed >= 0'),
)

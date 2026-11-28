from sqlalchemy import Boolean, CheckConstraint, Column, Float, ForeignKey, Integer, String, Table

from core.db import metadata


# Signed beat combinations a reviewer has approved for practice.  Every
# signature, including a re-sign, bumps `revision`; a route remembers the
# revision of each step so a stale route can be refused when it is released.
beats = Table('beats', metadata,
    Column('code', String(64), primary_key=True),
    Column('loom', String(160), ForeignKey('looms.code'), nullable=False),
    Column('right_rate', Float, nullable=False),
    Column('left_rate', Float, nullable=False),
    Column('pause', Float, nullable=False),
    Column('signed', Boolean, nullable=False),
    Column('revision', Integer, nullable=False),
    Column('note', String(160), nullable=False),
    CheckConstraint('right_rate >= 0'),
    CheckConstraint('left_rate >= 0'),
    CheckConstraint('pause >= 0'),
    CheckConstraint('revision >= 1'),
)

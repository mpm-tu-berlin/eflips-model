"""Store Temperatures.datetimes as JSON on SQLite (it was a Python pickle).

Revision ID: 845fb6813473
Revises: a1b2c3d4e5f6
Create Date: 2026-11-05 00:00:00.000000

PostgreSQL keeps its ``timestamptz[]`` column and is not touched. On SQLite the pickled list of
datetimes becomes a JSON array of ISO 8601 strings in UTC (see ``TimeStampListWithTz``), so that
tools other than Python can read the column, and the table gets the same ``equal_array_lengths``
check that PostgreSQL has. Pickled naive datetimes are taken as UTC.

SQLite files created by ``setup_database()`` before 11.5.0 carry no ``alembic_version`` table
(the stamp went to whatever DATABASE_URL pointed at). Stamp them at ``a1b2c3d4e5f6`` before
upgrading: ``alembic stamp a1b2c3d4e5f6``.

Unpickling needs the tzinfo classes of the stored datetimes to be importable (``datetime.timezone``
and ``zoneinfo`` always are; ``pytz`` only if it is installed). Rows whose ``datetimes`` and ``data``
differ in length cannot pass the new check; the upgrade names them and stops before changing anything.
The downgrade restores pickles of the same instants, all with ``datetime.timezone.utc`` as tzinfo.
"""

import datetime
import json
import pickle
from typing import Any, Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "845fb6813473"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _to_utc_iso(value: Any) -> str:
    if not isinstance(value, datetime.datetime):
        raise ValueError(
            f"Temperatures.datetimes holds a {type(value).__name__}, expected datetime."
        )
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    return str(value.astimezone(datetime.timezone.utc).isoformat())


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return

    rows = bind.execute(sa.text('SELECT id, datetimes, data FROM "Temperatures"')).all()
    converted = {}
    mismatched = []
    for row_id, stored, data in rows:
        if stored is None:
            continue
        if isinstance(stored, str):
            count = len(json.loads(stored))  # already JSON
        else:
            values = pickle.loads(bytes(stored))
            converted[row_id] = json.dumps([_to_utc_iso(v) for v in values])
            count = len(values)
        if data is not None and count != len(json.loads(data)):
            mismatched.append(row_id)
    if mismatched:
        raise ValueError(
            "Temperatures rows with different numbers of datetimes and data values cannot pass the "
            f"equal_array_lengths check this migration adds; repair them first: ids {mismatched}"
        )
    for row_id, datetimes in converted.items():
        bind.execute(
            sa.text('UPDATE "Temperatures" SET datetimes = :datetimes WHERE id = :id'),
            {"datetimes": datetimes, "id": row_id},
        )

    with op.batch_alter_table("Temperatures") as batch_op:
        batch_op.alter_column(
            "datetimes",
            existing_type=sa.LargeBinary(),
            type_=sa.JSON(),
            existing_nullable=False,
        )
        batch_op.create_check_constraint(
            "equal_array_lengths",
            "json_array_length(datetimes) = json_array_length(data)",
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return

    # The check constraint has to go before any pickle is written (it would fail on non-JSON).
    # The table copy of the batch operation casts the JSON text to BLOB, so the rows are converted
    # afterwards, from those bytes.
    with op.batch_alter_table("Temperatures") as batch_op:
        batch_op.drop_constraint("equal_array_lengths", type_="check")
        batch_op.alter_column(
            "datetimes",
            existing_type=sa.JSON(),
            type_=sa.LargeBinary(),
            existing_nullable=False,
        )

    rows = bind.execute(sa.text('SELECT id, datetimes FROM "Temperatures"')).all()
    for row_id, stored in rows:
        if isinstance(stored, (bytes, memoryview)):
            stored = bytes(stored).decode("utf-8", errors="replace")
        if stored is None or not stored.startswith("["):
            continue  # NULL or still a pickle
        values = [datetime.datetime.fromisoformat(item) for item in json.loads(stored)]
        bind.execute(
            sa.text('UPDATE "Temperatures" SET datetimes = :datetimes WHERE id = :id'),
            {
                "datetimes": pickle.dumps(values, protocol=pickle.HIGHEST_PROTOCOL),
                "id": row_id,
            },
        )

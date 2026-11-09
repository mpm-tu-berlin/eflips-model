import importlib.resources
import logging
import os
import pickle
from datetime import datetime, timedelta, timezone

import pytest
import sqlalchemy
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.orm import Session

from eflips.model import Base, Scenario, Temperatures, create_engine, setup_database


def _alembic_config(connection=None):
    """The package's Alembic configuration, bound to ``connection`` when one is given."""
    alembic_cfg = Config(
        str(importlib.resources.files("eflips.model").joinpath("alembic.ini"))
    )
    alembic_cfg.set_main_option(
        "script_location",
        str(importlib.resources.files("eflips.model").joinpath("migrations")),
    )
    alembic_cfg.attributes["configure_logger"] = False
    if connection is not None:
        alembic_cfg.attributes["connection"] = connection
    return alembic_cfg


class TestSetupDatabase:
    def test_setup_database_leaves_logging_alone(self):
        """
        setup_database() runs alembic's stamp command internally. Alembic's env.py must not
        apply alembic.ini's logging config to the calling process, or it silences every logger
        the host application already configured.
        """
        logger = logging.getLogger("host.application")
        root_level = logging.root.level
        root_handlers = list(logging.root.handlers)

        url = os.environ["DATABASE_URL"]
        engine = create_engine(url, echo=False)
        Base.metadata.drop_all(engine)
        try:
            setup_database(engine)

            assert not logger.disabled
            assert logging.root.level == root_level
            assert logging.root.handlers == root_handlers
        finally:
            Base.metadata.drop_all(engine)

    def test_setup_database_stamps_the_given_engine(self, monkeypatch):
        """
        setup_database() must stamp the database of the engine it is given. Alembic's env.py
        prefers DATABASE_URL when it has to open its own connection, which used to send the stamp
        to a different database (and left SQLite files without an alembic_version table).
        """
        url = os.environ["DATABASE_URL"]
        engine = create_engine(url, echo=False)
        Base.metadata.drop_all(engine)
        with engine.begin() as connection:
            connection.execute(sqlalchemy.text("DROP TABLE IF EXISTS alembic_version"))

        monkeypatch.setenv("DATABASE_URL", "sqlite:////nonexistent-directory/other.db")
        try:
            setup_database(engine)

            head = ScriptDirectory.from_config(_alembic_config()).get_current_head()
            with engine.connect() as connection:
                stamped = (
                    connection.execute(
                        sqlalchemy.text("SELECT version_num FROM alembic_version")
                    )
                    .scalars()
                    .all()
                )
            assert stamped == [head]
        finally:
            Base.metadata.drop_all(engine)

    def test_sqlite_migration_converts_pickled_datetimes(self):
        """
        845fb6813473 turns the pickled ``Temperatures.datetimes`` of SQLite files from before
        11.5.0 into JSON, refuses rows that could not pass the new length check, and its downgrade
        restores pickles.
        """
        url = os.environ["DATABASE_URL"]
        engine = create_engine(url, echo=False)
        if engine.dialect.name != "sqlite":
            pytest.skip("Only SQLite stored Temperatures.datetimes as a pickle")
        Base.metadata.drop_all(engine)
        setup_database(engine)
        try:
            berlin = timezone(timedelta(hours=1))
            with Session(engine) as session:
                scenario = Scenario(name="Migration")
                session.add(
                    Temperatures(
                        scenario=scenario,
                        name="json",
                        use_only_time=True,
                        datetimes=[datetime(2023, 1, 1, 1, tzinfo=berlin)],
                        data=[1.0],
                    )
                )
                session.commit()
                scenario_id = scenario.id

            def table_sql() -> str:
                with engine.connect() as connection:
                    return connection.execute(
                        sqlalchemy.text(
                            "SELECT sql FROM sqlite_master WHERE name = 'Temperatures'"
                        )
                    ).scalar_one()

            # Downgrade: the check goes away and the row becomes a pickle of the same instant
            with engine.begin() as connection:
                command.downgrade(_alembic_config(connection), "a1b2c3d4e5f6")
            assert "equal_array_lengths" not in table_sql()
            with engine.connect() as connection:
                stored = connection.execute(
                    sqlalchemy.text('SELECT datetimes FROM "Temperatures"')
                ).scalar_one()
            assert pickle.loads(stored) == [datetime(2023, 1, 1, tzinfo=timezone.utc)]

            # Pre-11.5.0 rows: a naive pickled datetime and one with mismatched lengths
            insert = sqlalchemy.text(
                'INSERT INTO "Temperatures" (scenario_id, name, use_only_time, datetimes, data) '
                "VALUES (:scenario_id, :name, 1, :datetimes, :data)"
            )
            with engine.begin() as connection:
                connection.execute(
                    insert,
                    [
                        {
                            "scenario_id": scenario_id,
                            "name": "naive",
                            "datetimes": pickle.dumps([datetime(2023, 1, 2, 3)]),
                            "data": "[2.0]",
                        },
                        {
                            "scenario_id": scenario_id,
                            "name": "mismatch",
                            "datetimes": pickle.dumps(
                                [datetime(2023, 1, 2, 3, tzinfo=timezone.utc)]
                            ),
                            "data": "[2.0, 3.0]",
                        },
                    ],
                )

            with pytest.raises(ValueError, match="equal_array_lengths"):
                with engine.begin() as connection:
                    command.upgrade(_alembic_config(connection), "head")
            with engine.connect() as connection:
                assert connection.execute(
                    sqlalchemy.text("SELECT version_num FROM alembic_version")
                ).scalars().all() == ["a1b2c3d4e5f6"]
            assert "equal_array_lengths" not in table_sql()

            with engine.begin() as connection:
                connection.execute(
                    sqlalchemy.text('DELETE FROM "Temperatures" WHERE name = :name'),
                    {"name": "mismatch"},
                )
            with engine.begin() as connection:
                command.upgrade(_alembic_config(connection), "head")

            assert table_sql().count("equal_array_lengths") == 1
            with engine.connect() as connection:
                stored_by_name = dict(
                    connection.execute(
                        sqlalchemy.text('SELECT name, datetimes FROM "Temperatures"')
                    ).all()
                )
            assert stored_by_name == {
                "json": '["2023-01-01T00:00:00+00:00"]',
                "naive": '["2023-01-02T03:00:00+00:00"]',
            }
            with Session(engine) as session:
                loaded = {t.name: t.datetimes for t in session.query(Temperatures)}
                assert loaded["naive"] == [datetime(2023, 1, 2, 3, tzinfo=timezone.utc)]
                session.add(
                    Temperatures(
                        scenario_id=scenario_id,
                        name="mismatch",
                        use_only_time=True,
                        datetimes=[datetime(2023, 1, 1, 1, tzinfo=berlin)],
                        data=[1.0, 2.0],
                    )
                )
                with pytest.raises(sqlalchemy.exc.IntegrityError):
                    session.commit()
        finally:
            Base.metadata.drop_all(engine)

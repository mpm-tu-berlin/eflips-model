import logging
import os

import sqlalchemy

from eflips.model import Base, create_engine, setup_database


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
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        import importlib.resources

        url = os.environ["DATABASE_URL"]
        engine = create_engine(url, echo=False)
        Base.metadata.drop_all(engine)
        with engine.begin() as connection:
            connection.execute(sqlalchemy.text("DROP TABLE IF EXISTS alembic_version"))

        monkeypatch.setenv("DATABASE_URL", "sqlite:////nonexistent-directory/other.db")
        try:
            setup_database(engine)

            alembic_cfg = Config()
            alembic_cfg.set_main_option(
                "script_location",
                str(importlib.resources.files("eflips.model").joinpath("migrations")),
            )
            head = ScriptDirectory.from_config(alembic_cfg).get_current_head()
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

from logging.config import fileConfig

from alembic import context

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.database import Base, engine

config = context.config
if config.config_file_name is not None and not config.attributes.get("skip_logging"):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _configure_and_run(**kwargs) -> None:
    # render_as_batch lets ALTER TABLE work on SQLite.
    context.configure(target_metadata=target_metadata, render_as_batch=True, **kwargs)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    _configure_and_run(url=str(engine.url), literal_binds=True)
else:
    connection = config.attributes.get("connection")
    if connection is not None:
        _configure_and_run(connection=connection)
    else:
        with engine.connect() as conn:
            _configure_and_run(connection=conn)
            conn.commit()

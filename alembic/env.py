# alembic/env.py: Alembic ejecuta este archivo en cada comando (revision, upgrade,
# current...)
"""
Alembic env.py: Configurado para async SQLAlchemy.
"""

# asyncio corre la migración async; fileConfig carga el logging de alembic.ini
import asyncio
from logging.config import fileConfig

# context: el objeto de Alembic con la config y la migración en curso
from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

# la URL real y la Base con el metadata de todas las tablas
from app.core.config import settings
from app.core.database import Base

# importa todos los modelos para que registren sus tablas en Base.metadata
from app.models import *  # noqa: F403

# inyecta la URL de .env en la config de Alembic
config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

# activa el logging configurado en alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# lo que tus modelos definen: Alembic lo compara contra la base real
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Genera SQL sin conectarse a la DB."""
    # modo offline: no hay conexión, solo escribe el SQL con los valores literales
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        # escribe los valores dentro del SQL en vez de usar parámetros
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    # ejecuta las migraciones dentro de una transacción
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    """Ejecuta las migraciones con una conexión activa."""
    # modo online: se configura con una conexión ya abierta
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )

    # corre las migraciones pendientes dentro de una transacción
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Ejecuta migraciones contra la DB real (async)."""
    # engine async propio para migrar, separado del de la app
    connectable = create_async_engine(
        settings.database_url,  # la misma URL de .env que usa la app
        pool_pre_ping=True,
    )

    # abre la conexión async y corre la parte síncrona de Alembic dentro de ella
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    # libera las conexiones al terminar
    await connectable.dispose()


# alembic decide el modo: con --sql es offline; normalmente es online
if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())

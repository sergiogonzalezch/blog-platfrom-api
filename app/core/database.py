"""
Configuración de base de datos async con SQLAlchemy 2.0.
"""

# datetime: el tipo de Python para las columnas de fecha
from datetime import datetime

# func.now() se traduce al NOW() de PostgreSQL
from sqlalchemy import func

# AsyncSession: la sesión async; async_sessionmaker: la fábrica; create_async_engine: el
# pool de conexiones
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Mapped y mapped_column declaran columnas con tipo, ahora también en el mixin
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# la URL de la base sale de settings, nunca escrita en el código
from app.core.config import settings

# el engine guarda el pool de conexiones a PostgreSQL (una sola instancia para toda la
# app)
engine = create_async_engine(
    settings.database_url,
    # con DEBUG=true imprime cada query SQL: solo para diagnosticar (N+1), luego vuelve
    # a false
    echo=settings.debug,
    # 20 conexiones fijas más 10 extra en picos de carga
    pool_size=20,
    max_overflow=10,
    # prueba cada conexión antes de usarla y descarta las muertas
    pool_pre_ping=True,
)

# la fábrica que crea una AsyncSession nueva por request
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    # los objetos siguen legibles después del commit (sin lazy load, que en async falla)
    expire_on_commit=False,
)


# todos los modelos heredan de Base: así Alembic encuentra sus tablas en Base.metadata
class Base(DeclarativeBase):
    pass


# mixin: una clase sin tabla propia; sus columnas se copian a cada modelo que la herede
class TimestampMixin:
    """Mixin que agrega created_at y updated_at a cualquier modelo."""

    # PostgreSQL pone la fecha al insertar la fila
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
    )
    # igual al insertar, y SQLAlchemy la renueva en cada UPDATE
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        onupdate=func.now(),
    )


# dependency de FastAPI: una sesión por request, que se cierra sola al salir del with
async def get_db():
    """Dependency que provee una async session por request."""
    async with async_session_factory() as session:
        try:
            # entrega la sesión al endpoint; aquí se pausa hasta que el endpoint termina
            yield session
            # el endpoint terminó sin errores: guarda todos los cambios de una vez
            await session.commit()
        # hubo una excepción: deshace todo y la deja subir para que FastAPI responda el
        # error
        except Exception:
            await session.rollback()
            raise

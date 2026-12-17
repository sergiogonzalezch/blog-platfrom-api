"""
Configuración de base de datos async con SQLAlchemy 2.0.
"""

# AsyncSession: la sesión async; async_sessionmaker: la fábrica; create_async_engine: el pool de conexiones
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
# DeclarativeBase: la clase madre de todos los modelos
from sqlalchemy.orm import DeclarativeBase

# la URL de la base sale de settings, nunca escrita en el código
from app.core.config import settings


# el engine guarda el pool de conexiones a PostgreSQL (una sola instancia para toda la app)
engine = create_async_engine(
    settings.database_url,
    # con DEBUG=true imprime cada query SQL en la terminal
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


# dependency de FastAPI: una sesión por request, que se cierra sola al salir del with
async def get_db():
    """Dependency que provee una async session por request."""
    async with async_session_factory() as session:
        try:
            # entrega la sesión al endpoint; aquí se pausa hasta que el endpoint termina
            yield session
            # el endpoint terminó sin errores: guarda todos los cambios de una vez
            await session.commit()
        # hubo una excepción: deshace todo y la deja subir para que FastAPI responda el error
        except Exception:
            await session.rollback()
            raise
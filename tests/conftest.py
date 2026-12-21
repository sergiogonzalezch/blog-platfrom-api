# Tipo de retorno de los generadores async (fixtures con yield)
from collections.abc import AsyncGenerator

# pytest para los fixtures; httpx para el cliente que habla con la app en memoria
import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis

# Engine y sesiones async propios de los tests; NullPool: sin conexiones reutilizadas
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

# La config, las dependencies que se van a reemplazar, la app y la Base de los modelos
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.redis import get_redis
from app.main import app

# La misma URL, pero apuntando a la base de test
TEST_DATABASE_URL = settings.database_url.replace(
    "/blog_platform", "/blog_platform_test"
)
# Redis: la base 1 del mismo servidor (la app usa la 0)
TEST_REDIS_URL = settings.redis_url.rsplit("/", 1)[0] + "/1"

# NullPool: cada test abre y cierra sus conexiones (cada test tiene su propio event
# loop, y una conexión de asyncpg queda atada al loop que la abrió)
test_engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
# La fábrica de sesiones de test
TestSessionLocal = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False
)


async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    # Una sesión por request, contra la base de test
    async with TestSessionLocal() as session:
        try:
            yield session
        # Al terminar, descartar lo que haya quedado sin confirmar (lo confirmado con
        # commit() lo limpia setup_database)
        finally:
            await session.rollback()


# autouse: corre alrededor de CADA test sin pedirlo
@pytest.fixture(autouse=True)
async def setup_database() -> AsyncGenerator[None, None]:
    # Antes del test: crear todas las tablas desde los modelos
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Después del test: borrarlas, así el siguiente arranca de cero
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# Un cliente de Redis contra la base 1, vacía al empezar cada test
@pytest.fixture
async def redis_client() -> AsyncGenerator[Redis, None]:
    redis = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    # Sin cache de un test anterior: los ids se repiten entre tests
    await redis.flushdb()
    yield redis
    await redis.aclose()


@pytest.fixture
async def client(redis_client: Redis) -> AsyncGenerator[AsyncClient, None]:
    # get_redis de test: devuelve el cliente del fixture de arriba
    async def override_get_redis() -> Redis:
        return redis_client

    # Reemplazar las dependencies reales por las de test
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis

    # Cliente HTTP que llama a la app en memoria, sin servidor (ASGITransport no
    # corre el lifespan: el rate limiter ve redis_client = None y no limita)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    # Quitar los overrides para no contaminar otros tests
    app.dependency_overrides.clear()

"""
Configuración de Redis async.
"""

# el cliente async de redis-py
from redis.asyncio import Redis

# la URL de Redis sale de settings
from app.core.config import settings


# el cliente global: None hasta que el lifespan lo inicializa
redis_client: Redis | None = None


# se llama una vez, al arrancar la app
async def init_redis() -> Redis:
    """Inicializa la conexión a Redis."""
    # global: vamos a reasignar la variable del módulo, no a crear una local
    global redis_client
    # crea el cliente desde la URL; decode_responses devuelve str en vez de bytes
    redis_client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
    )
    # PING de prueba: si Redis no responde, la app no arranca
    await redis_client.ping()
    return redis_client


# se llama una vez, al apagar la app
async def close_redis() -> None:
    """Cierra la conexión a Redis."""
    global redis_client
    # cierra las conexiones solo si había cliente, y lo deja en None
    if redis_client:
        await redis_client.aclose()
        redis_client = None


# dependency: los endpoints reciben el mismo cliente compartido
async def get_redis() -> Redis:
    """Dependency que provee el cliente Redis."""
    # si alguien la usa antes del lifespan, falla con un mensaje claro
    if redis_client is None:
        raise RuntimeError("Redis not initialized")
    return redis_client
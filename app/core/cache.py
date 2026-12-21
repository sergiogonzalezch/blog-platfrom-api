# app/core/cache.py
# logging para avisar cuando Redis falla
import logging

# el tipo del cliente y la excepción base de redis-py
import redis.asyncio as aioredis
from redis.exceptions import RedisError

# un logger con el nombre del módulo
logger = logging.getLogger(__name__)


# lee una key; None si no existe o si Redis falla
async def cache_get(redis: aioredis.Redis, key: str) -> str | None:
    """Leer de cache. Retorna None si Redis falla."""
    try:
        # redis-py tipa get() como bytes | str | None; con decode_responses=True
        # llega str, pero si algún día cambia el cliente se decodifica aquí
        value = await redis.get(key)
        return value.decode() if isinstance(value, bytes) else value

    # Redis caído: avisa en el log y responde como cache miss
    except RedisError:
        logger.warning(f"Redis GET failed: {key}")
        return None


# escribe una key con vida limitada
async def cache_set(
    redis: aioredis.Redis,
    key: str,
    value: str,
    ttl: int,  # segundos de vida
) -> None:
    """Escribir en cache. No-op si Redis falla."""
    try:
        # SETEX: guarda el valor y su TTL en un solo comando
        await redis.setex(key, ttl, value)
    # si falla, la app sigue: solo se pierde el cache
    except RedisError:
        logger.warning(f"Redis SET failed: {key}")


# borra una o varias keys exactas
async def cache_delete(redis: aioredis.Redis, *keys: str) -> None:
    """Borrar keys de cache. No-op si Redis falla."""
    try:
        # * desempaca la tupla: DEL key1 key2 ...
        await redis.delete(*keys)
    # si falla, solo avisa
    except RedisError:
        logger.warning(f"Redis DELETE failed: {keys}")


# borra todas las keys que coincidan con un patrón (posts:list:*)
async def cache_delete_pattern(redis: aioredis.Redis, pattern: str) -> None:
    """Borrar todas las keys que matchean un patrón.

    Usa SCAN para no bloquear Redis (a diferencia de KEYS *).
    """
    try:
        # SCAN recorre por tandas con un cursor; empieza en 0
        cursor = 0
        while True:
            # trae hasta 100 keys que coinciden y el cursor siguiente
            cursor, keys = await redis.scan(cursor, match=pattern, count=100)
            # borra la tanda, si trajo algo
            if keys:
                await redis.delete(*keys)
            # cursor 0 otra vez: ya recorrió todo
            if cursor == 0:
                break
    # si falla, solo avisa
    except RedisError:
        logger.warning(f"Redis pattern delete failed: {pattern}")

# app/routers/health.py
# Any para los valores de cada servicio; el cliente, router, la respuesta con status
# propio y la excepción de Redis
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

# text() para el SELECT 1 y la sesión async
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# las dos dependencies: sesión y cliente Redis
from app.core.database import get_db
from app.core.redis import get_redis

# sin prefix: la ruta es /health
router = APIRouter(tags=["system"])


# GET /health: el estado de los dos servicios
@router.get("/health")
async def health_check(
    db: AsyncSession = Depends(get_db),  # una sesión de PostgreSQL
    redis: aioredis.Redis = Depends(get_redis),  # el cliente compartido de Redis
):
    """
    Check PostgreSQL and Redis.

    Returns 200 with `healthy` when both respond, or 503 with `degraded` and the
    error of the service that is down.
    """
    # arranca optimista; cada servicio caído lo cambia a degraded
    # (services tipado aparte: mypy infería el dict como Collection[str])
    services: dict[str, dict[str, Any]] = {}
    health: dict[str, Any] = {
        "status": "healthy",
        "services": services,  # un dict por servicio
    }

    # Revisa PostgreSQL
    try:
        # la consulta más barata posible
        await db.execute(text("SELECT 1"))
        # respondió: up
        services["database"] = {"status": "up"}
    except Exception as e:
        # falló: down, con los primeros 100 caracteres del error
        services["database"] = {
            "status": "down",
            "error": str(e)[:100],
        }
        # basta un servicio caído para degraded
        health["status"] = "degraded"

    # Revisa Redis
    try:
        # PING de prueba
        await redis.ping()
        # INFO memory: cuánta memoria usa Redis
        info = await redis.info(section="memory")
        services["redis"] = {
            "status": "up",
            "used_memory_human": info.get(
                "used_memory_human", "unknown"
            ),  # p. ej. "1.23M"
        }
    # Redis no responde: down
    except RedisError as e:
        services["redis"] = {
            "status": "down",
            "error": str(e)[:100],
        }
        health["status"] = "degraded"

    # 200 si todo está bien; 503 para que un load balancer saque esta instancia
    status_code = 200 if health["status"] == "healthy" else 503
    # JSONResponse permite elegir el status code
    return JSONResponse(content=health, status_code=status_code)

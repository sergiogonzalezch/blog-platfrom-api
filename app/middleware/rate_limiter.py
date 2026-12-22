# app/middleware/rate_limiter.py
# logging para avisar si Redis cae; time para calcular la ventana
import logging
import time

# el cliente, Request, la respuesta 429 y la excepción de Redis
import redis.asyncio as aioredis
from fastapi import Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

# la clase base para middlewares que reciben cada request HTTP
from starlette.middleware.base import BaseHTTPMiddleware

# el módulo de redis.py: se lee redis_client en cada request (ya inicializado por el
# lifespan)
from app.core import redis as core_redis

# RATE_LIMIT_DEFAULT del .env
from app.core.config import settings

# un logger con el nombre del módulo
logger = logging.getLogger(__name__)

# límites especiales por prefijo de path: requests por ventana de segundos
RATE_LIMITS: dict[str, dict[str, int]] = {
    "/auth/token": {
        "limit": 5,
        "window": 300,
    },  # 5 logins cada 5 minutos: frena fuerza bruta
    "/auth/register": {"limit": 3, "window": 3600},  # 3 registros por hora: frena spam
    # más permisivo: ya exige un refresh token válido
    "/auth/refresh": {"limit": 10, "window": 60},
}

# el resto: RATE_LIMIT_DEFAULT (60) requests por minuto
DEFAULT_LIMIT = settings.rate_limit_default
DEFAULT_WINDOW = 60

# paths sin límite: salud, documentación y archivos estáticos
EXCLUDED_PATHS = {"/health", "/docs", "/openapi.json", "/redoc", "/static"}


# busca el primer prefijo que coincida; si no hay, el default
def _get_rate_config(path: str) -> tuple[int, int]:
    """Retorna (limit, window) para un path dado."""
    for prefix, config in RATE_LIMITS.items():
        if path.startswith(prefix):
            return config["limit"], config["window"]  # (limit, window) del prefijo
    return DEFAULT_LIMIT, DEFAULT_WINDOW


class RateLimitMiddleware(BaseHTTPMiddleware):
    # se ejecuta en cada request HTTP, antes del endpoint
    async def dispatch(self, request: Request, call_next):
        # el path sin query string
        path = request.url.path

        # paths excluidos: pasan directo
        if any(path.startswith(excluded) for excluded in EXCLUDED_PATHS):
            return await call_next(request)

        redis: aioredis.Redis | None = core_redis.redis_client
        # Redis todavía no existe: no limita
        if redis is None:
            return await call_next(request)

        client_ip = (
            request.client.host if request.client else "unknown"
        )  # IP del cliente
        limit, window = _get_rate_config(path)  # límite y ventana de este path
        # la ventana fija: el número de ventana cambia cada window segundos
        current_window = int(time.time()) // window
        # una key por IP, path y ventana: al cambiar la ventana, el conteo arranca de
        # cero
        key = f"ratelimit:{client_ip}:{path}:{current_window}"

        try:
            # INCR suma 1 y devuelve el total (crea la key en 1 si no existía)
            current = await redis.incr(key)
            # el primer request de la ventana le pone TTL: la key se borra sola
            if current == 1:
                await redis.expire(key, window)

            # lo que queda y cuándo se reinicia (timestamp Unix)
            remaining = max(0, limit - current)
            reset_at = (current_window + 1) * window

            # pasó el límite: 429 sin llegar al endpoint. > y no >=: el request número
            # `limit` todavía pasa; con >= el límite real sería limit - 1
            if current > limit:
                ttl = await redis.ttl(key)  # segundos que le quedan a la key
                # la misma forma que los demás errores, más el límite y el reintento
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": f"Too many requests: limit is {limit} per "
                        f"{window} seconds",
                        "status_code": 429,
                        "limit": limit,
                        "window_seconds": window,
                        "retry_after": ttl,
                    },
                    # los headers estándar de rate limiting
                    headers={
                        "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0",
                        "X-RateLimit-Reset": str(reset_at),
                        "Retry-After": str(ttl),  # cuándo reintentar, en segundos
                    },
                )

            # dentro del límite: deja pasar el request
            response = await call_next(request)
            # y agrega los headers a la respuesta
            response.headers["X-RateLimit-Limit"] = str(limit)
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            response.headers["X-RateLimit-Reset"] = str(reset_at)
            return response

        # Redis caído: fail-open, el request pasa sin límite
        except RedisError:
            logger.warning("Rate limiter unavailable (Redis down), allowing request")
            return await call_next(request)

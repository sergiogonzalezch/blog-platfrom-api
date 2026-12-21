# app/middleware/timing.py
# perf_counter: reloj de alta precisión para medir intervalos
import time

# la base de middleware de Starlette y el tipo Request
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware


# pone en cada respuesta cuánto tardó la app en armarla
class TimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # marca el inicio y deja pasar el request al resto de la app
        start = time.perf_counter()
        response = await call_next(request)
        # tiempo transcurrido en milisegundos: endpoint, PostgreSQL y Redis, sin la red
        elapsed_ms = (time.perf_counter() - start) * 1000
        # lo expone en un header para medir desde curl (Starlette lo manda en
        # minúsculas)
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
        return response

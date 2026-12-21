"""
Blog Platform API: Aplicación principal.
"""

# logging para ver los logger.info de los módulos (email, actividad, WebSocket)
import logging

# asynccontextmanager: convierte la función lifespan en un context manager
from contextlib import asynccontextmanager

# la app, el middleware de CORS y text() para escribir SQL crudo
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# StaticFiles sirve la carpeta app/static (el cliente HTML de prueba)
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

# settings, el engine de PostgreSQL y las funciones del cliente Redis
from app.core.config import settings
from app.core.database import engine
from app.core.redis import close_redis, init_redis

# el middleware de rate limiting (usa Redis) y el de timing
from app.middleware.rate_limiter import RateLimitMiddleware
from app.middleware.timing import TimingMiddleware

# los routers: health es el nuevo (reemplaza el /health de la cápsula 02)
from app.routers import auth, categories, comments, health, posts, tags, users, ws

# muestra los logger.info de tus módulos (sin esto, solo se ven los logs de uvicorn)
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")


# todo lo que va antes del yield corre al arrancar; lo de después, al apagar
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa y cierra conexiones al iniciar/detener la app."""
    # Arranque
    # prueba PostgreSQL con un SELECT 1: si falla, la app no arranca
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
    print("✓ PostgreSQL connected")

    # inicializa el cliente global de Redis (hace PING por dentro)
    await init_redis()
    print("✓ Redis connected")

    # aquí la app atiende requests hasta que la detienes
    yield

    # Apagado
    # cierra Redis y luego devuelve todas las conexiones del pool
    await close_redis()
    print("✓ Redis disconnected")

    await engine.dispose()
    print("✓ PostgreSQL disconnected")


# crea la app con el título de settings y el lifespan de arriba
app = FastAPI(
    title=settings.app_name,
    description=(
        "API completa para una plataforma de blog con auth, real-time y caching."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS abierto para desarrollo: cualquier origen, método y header
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# registra el middleware: corre en cada request HTTP
app.add_middleware(RateLimitMiddleware)

# el último que se agrega es el más externo: así el tiempo incluye también el rate
# limiting
app.add_middleware(TimingMiddleware)

# auth y users primero: así aparecen arriba en Swagger
app.include_router(auth.router)
app.include_router(users.router)
# los cuatro de la cápsula 04
app.include_router(posts.router)
app.include_router(comments.router)
app.include_router(tags.router)
app.include_router(categories.router)
# el WebSocket de notificaciones y GET /ws/stats
app.include_router(ws.router)
# GET /health: 200 healthy o 503 degraded
app.include_router(health.router)

# /static/ws_test.html: el cliente de prueba, servido desde el mismo origen que la API
app.mount("/static", StaticFiles(directory="app/static"), name="static")

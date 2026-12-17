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
from app.core.redis import init_redis, close_redis, get_redis
# los siete routers: ws es el nuevo (WebSocket + stats)
from app.routers import auth, categories, comments, posts, tags, users, ws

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
    description="API completa para una plataforma de blog con auth, real-time y caching.",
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

# /static/ws_test.html: el cliente de prueba, servido desde el mismo origen que la API
app.mount("/static", StaticFiles(directory="app/static"), name="static")


# endpoint público de salud, agrupado en Swagger bajo "Health"
@app.get("/health", tags=["Health"])
async def health_check():
    """Verifica el estado de la base de datos y Redis."""
    # arranca optimista: cada chequeo que falle lo cambia a unhealthy
    health = {"status": "healthy", "database": "unknown", "redis": "unknown"}

    # Revisa la base de datos
    try:
        # abre una conexión y ejecuta SELECT 1
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        health["database"] = "connected"
    # guarda el error como texto en vez de romper el endpoint
    except Exception as e:
        health["status"] = "unhealthy"
        health["database"] = f"error: {str(e)}"

    # Revisa Redis
    try:
        # pide el cliente global y le manda un PING
        redis = await get_redis()
        await redis.ping()
        health["redis"] = "connected"
    # igual que con la DB: registra el error y sigue
    except Exception as e:
        health["status"] = "unhealthy"
        health["redis"] = f"error: {str(e)}"

    # FastAPI convierte el dict en JSON
    return health
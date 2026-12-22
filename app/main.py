"""
Blog Platform API: Aplicación principal.
"""

# logging para ver los logger.info de los módulos (email, actividad, WebSocket)
import logging

# asynccontextmanager: convierte la función lifespan en un context manager
from contextlib import asynccontextmanager

# la app, el middleware de CORS y text() para escribir SQL crudo
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

# StaticFiles sirve la carpeta app/static (el cliente HTML de prueba)
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

# la HTTPException de Starlette: cubre también los 404/405 de rutas que no existen
from starlette.exceptions import HTTPException as StarletteHTTPException

# settings, el engine de PostgreSQL y las funciones del cliente Redis
from app.core.config import settings
from app.core.database import engine

# los handlers que dan la misma forma JSON a todos los errores
from app.core.exceptions import (
    ConflictError,
    conflict_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from app.core.redis import close_redis, init_redis

# el middleware de rate limiting (usa Redis) y el de timing
from app.middleware.rate_limiter import RateLimitMiddleware
from app.middleware.timing import TimingMiddleware

# los routers: health es el nuevo (reemplaza el /health de la cápsula 02)
from app.routers import auth, categories, comments, health, posts, tags, users, ws

# muestra los logger.info de tus módulos (sin esto, solo se ven los logs de uvicorn)
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")

# el logger de este módulo: reemplaza los print del arranque y el apagado
logger = logging.getLogger(__name__)


# todo lo que va antes del yield corre al arrancar; lo de después, al apagar
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa y cierra conexiones al iniciar/detener la app."""
    # Arranque
    # prueba PostgreSQL con un SELECT 1: si falla, la app no arranca
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
    logger.info("✓ PostgreSQL connected")

    # inicializa el cliente global de Redis (hace PING por dentro)
    await init_redis()
    logger.info("✓ Redis connected")

    # aquí la app atiende requests hasta que la detienes
    yield

    # Apagado
    # cierra Redis y luego devuelve todas las conexiones del pool
    await close_redis()
    logger.info("✓ Redis disconnected")

    await engine.dispose()
    logger.info("✓ PostgreSQL disconnected")


# la descripción que Swagger pinta arriba de los endpoints (acepta markdown)
API_DESCRIPTION = """
REST API for a blogging platform with authentication,
role-based access control, and real-time features.

## Features
- **Auth:** JWT authentication with refresh token rotation and logout
- **Roles:** admin, editor and user, with ownership checks
- **Posts:** Full CRUD with categories, tags, filtering and pagination
- **Comments:** Comments on posts, with author tracking
- **Real-time:** WebSocket notifications when a post gets a new comment
- **Caching:** Redis-based response caching with automatic invalidation

## Authentication
Most write endpoints require a JWT token. Get one via `POST /auth/token`
(use the **Authorize** button: the username field takes your email).
Include it in the `Authorization: Bearer <token>` header.
"""

# una entrada por tag: el name debe coincidir con el tags=[...] de cada router, y el
# orden de esta lista es el orden de las secciones en Swagger
tags_metadata = [
    # auth y usuarios
    {
        "name": "auth",
        "description": "Authentication endpoints: register, login, token refresh, "
        "and logout.",
    },
    {
        "name": "users",
        "description": "User profile management. Requires authentication.",
    },
    # el contenido del blog
    {
        "name": "posts",
        "description": "Blog post CRUD operations. Public reads, authenticated writes.",
    },
    {
        "name": "comments",
        "description": "Comment management for blog posts.",
    },
    # la taxonomía
    {
        "name": "tags",
        "description": "Post tags. Admins and editors can create them.",
    },
    {
        "name": "categories",
        "description": "Post categories. Admin-only creation.",
    },
    # tiempo real y operación
    {
        "name": "websocket",
        "description": "Real-time notifications. The socket itself lives at "
        "`/ws/posts/{post_id}?token=<access_token>` (OpenAPI does not describe "
        "WebSockets).",
    },
    {
        "name": "system",
        "description": "Health check and system status endpoints.",
    },
]

# crea la app con la metadata de Swagger y el lifespan de arriba
app = FastAPI(
    title=settings.app_name,  # "Blog Platform API" salvo que el .env diga otra cosa
    description=API_DESCRIPTION,
    version="1.0.0",  # la versión de la API, no la de FastAPI
    contact={
        "name": "serchgonzalez",
        "url": "https://github.com/sergiogonzalezch",
    },
    license_info={
        "name": "MIT",  # la misma del archivo LICENSE
    },
    openapi_tags=tags_metadata,
    lifespan=lifespan,
)

# CORS: solo los orígenes del .env (Swagger y /static son del mismo origen y no lo
# necesitan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    # solo los métodos y headers que la API usa de verdad
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

# cada tipo de excepción con su handler; FastAPI elige el más específico, así que una
# HTTPException nunca cae en el genérico
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(ConflictError, conflict_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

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

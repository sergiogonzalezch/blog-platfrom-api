"""
Seed script: Carga datos iniciales en la base de datos.

Uso:
    python -m scripts.seed
"""

# asyncio corre el seed async; sys y Path ajustan la ruta de imports
import asyncio
import sys
from pathlib import Path

# agrega la raíz del proyecto al path para que "app" se pueda importar
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# pwdlib con bcrypt para hashear los passwords de prueba
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

# select para revisar si ya hay datos
from sqlalchemy import select

# la fábrica de sesiones, el engine y los modelos que se van a llenar
from app.core.database import async_session_factory, engine
from app.models.category import Category
from app.models.tag import Tag
from app.models.user import User, UserRole

# el hasher de passwords: solo bcrypt
pwd_context = PasswordHash((BcryptHasher(),))


# tres usuarios, uno por rol, con el password ya hasheado
USERS = [
    {
        "email": "admin@blogplatform.com",
        "username": "admin",
        "hashed_password": pwd_context.hash(
            "admin123"
        ),  # se hashea aquí: en la base nunca queda el texto plano
        "role": UserRole.ADMIN,
        "is_active": True,
    },
    {
        "email": "editor@blogplatform.com",
        "username": "editor",
        "hashed_password": pwd_context.hash("editor123"),  # lo mismo para cada usuario
        "role": UserRole.EDITOR,
        "is_active": True,
    },
    {
        "email": "user@blogplatform.com",
        "username": "johndoe",
        "hashed_password": pwd_context.hash("user123"),  # lo mismo para cada usuario
        "role": UserRole.USER,
        "is_active": True,
    },
]

# cinco categorías con su slug ya calculado
CATEGORIES = [
    {
        "name": "Technology",
        "slug": "technology",
        "description": "Posts about software, hardware, and tech trends",
    },
    {
        "name": "Python",
        "slug": "python",
        "description": "Everything Python: tips, tutorials, libraries",
    },
    {
        "name": "Web Development",
        "slug": "web-development",
        "description": "Frontend, backend, and full-stack topics",
    },
    {
        "name": "Data Science",
        "slug": "data-science",
        "description": "ML, AI, analytics, and data engineering",
    },
    {
        "name": "DevOps",
        "slug": "devops",
        "description": "CI/CD, containers, infrastructure, monitoring",
    },
]

# diez tags con su slug
TAGS = [
    {"name": "FastAPI", "slug": "fastapi"},
    {"name": "SQLAlchemy", "slug": "sqlalchemy"},
    {"name": "PostgreSQL", "slug": "postgresql"},
    {"name": "Redis", "slug": "redis"},
    {"name": "Docker", "slug": "docker"},
    {"name": "REST API", "slug": "rest-api"},
    {"name": "Authentication", "slug": "authentication"},
    {"name": "Tutorial", "slug": "tutorial"},
    {"name": "Best Practices", "slug": "best-practices"},
    {"name": "Async", "slug": "async"},
]


# carga todo en una sola sesión y un solo commit
async def seed():
    async with async_session_factory() as session:
        # Revisa si ya hay datos
        result = await session.execute(select(User).limit(1))
        # si ya hay usuarios, no duplica nada y sale
        if result.scalar_one_or_none():
            print("⚠ Database already has data. Skipping seed.")
            print(
                "  To re-seed, drop and recreate the DB, then run alembic upgrade head."
            )
            return

        # Crea los usuarios
        # crea un User por cada dict; ** pasa las claves como argumentos
        for user_data in USERS:
            user = User(**user_data)
            # add solo los agrega a la sesión: nada se escribe hasta el commit
            session.add(user)
        print(
            f"✓ Created {len(USERS)} users"
        )  # confirma en la terminal cuántos se agregaron

        # Crea las categorías
        # lo mismo para las categorías
        for cat_data in CATEGORIES:
            category = Category(**cat_data)
            session.add(category)
        print(f"✓ Created {len(CATEGORIES)} categories")  # lo mismo para las categorías

        # Crea los tags
        # lo mismo para los tags
        for tag_data in TAGS:
            tag = Tag(**tag_data)
            session.add(tag)
        print(f"✓ Created {len(TAGS)} tags")  # lo mismo para los tags

        # escribe todo en PostgreSQL de una vez
        await session.commit()
        print(
            "\n✓ Seed completed successfully!"
        )  # solo se imprime si el commit no falló
        # imprime las cuentas de prueba para usarlas en las siguientes cápsulas
        print("\nTest accounts:")
        print("  admin@blogplatform.com / admin123  (role: admin)")
        print("  editor@blogplatform.com / editor123 (role: editor)")
        print("  user@blogplatform.com / user123     (role: user)")


# corre el seed y, pase lo que pase, cierra el pool de conexiones
async def main():
    try:
        await seed()
    finally:
        await (
            engine.dispose()
        )  # devuelve las conexiones antes de que el loop de asyncio se cierre


# solo corre al ejecutarlo como script (python -m scripts.seed)
if __name__ == "__main__":
    asyncio.run(main())

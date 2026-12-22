# select arma la query; AsyncSession es la sesión que inyecta get_db
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# slugify para la columna slug; Category es el modelo; la base con el CRUD genérico
from app.core.slugs import slugify
from app.models.category import Category
from app.repositories.base import BaseRepository


# todo el acceso a la tabla categories pasa por aquí
class CategoryRepository(BaseRepository[Category]):
    # fija el modelo y el orden: get_by_id, get_all, save y delete vienen heredados
    def __init__(self, db: AsyncSession):
        super().__init__(Category, db, order_by=Category.name)

    # busca por nombre exacto: el router lo usa para el 409
    async def get_by_name(self, name: str) -> Category | None:
        result = await self.db.execute(select(Category).where(Category.name == name))
        # el objeto o None; falla si hubiera dos (el nombre es único)
        return result.scalar_one_or_none()

    # crea la fila; el slug se calcula del nombre y save() hace add + commit + refresh
    async def create(self, name: str, description: str | None = None) -> Category:
        return await self.save(
            Category(name=name, slug=slugify(name), description=description),
            # el nombre o su slug ("Web Dev" y "web-dev" comparten slug)
            conflict_detail=f"Category '{name}' already exists",
        )

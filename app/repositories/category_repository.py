# select arma la query; AsyncSession es la sesión que inyecta get_db
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# slugify para la columna slug; Category es el modelo
from app.core.slugs import slugify
from app.models.category import Category


# todo el acceso a la tabla categories pasa por aquí
class CategoryRepository:
    # recibe la sesión del request; cada método la usa
    def __init__(self, db: AsyncSession):
        self.db = db

    # todas las categorías, ordenadas por nombre
    async def get_all(self) -> list[Category]:
        result = await self.db.execute(
            select(Category).order_by(Category.name)
        )
        # scalars() devuelve objetos Category en vez de filas
        return list(result.scalars().all())

    # busca por primary key; None si no existe
    async def get_by_id(self, category_id: int) -> Category | None:
        return await self.db.get(Category, category_id)

    # busca por nombre exacto: el router lo usa para el 409
    async def get_by_name(self, name: str) -> Category | None:
        result = await self.db.execute(
            select(Category).where(Category.name == name)
        )
        # el objeto o None; falla si hubiera dos (el nombre es único)
        return result.scalar_one_or_none()

    # crea la fila; el slug se calcula del nombre
    async def create(self, name: str, description: str | None = None) -> Category:
        category = Category(name=name, slug=slugify(name), description=description)
        # agrega, guarda y recarga para traer id y created_at
        self.db.add(category)
        await self.db.commit()
        await self.db.refresh(category)
        return category

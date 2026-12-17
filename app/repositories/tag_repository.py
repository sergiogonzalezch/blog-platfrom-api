# select arma la query; AsyncSession es la sesión que inyecta get_db
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# slugify para la columna slug; Tag es el modelo
from app.core.slugs import slugify
from app.models.tag import Tag


# todo el acceso a la tabla tags pasa por aquí
class TagRepository:
    # recibe la sesión del request
    def __init__(self, db: AsyncSession):
        self.db = db

    # todos los tags, ordenados por nombre
    async def get_all(self) -> list[Tag]:
        result = await self.db.execute(
            select(Tag).order_by(Tag.name)
        )
        # scalars() devuelve objetos Tag
        return list(result.scalars().all())

    # busca por primary key
    async def get_by_id(self, tag_id: int) -> Tag | None:
        return await self.db.get(Tag, tag_id)

    # varios tags de una vez: WHERE id IN (...)
    async def get_by_ids(self, tag_ids: list[int]) -> list[Tag]:
        # lista vacía: ni siquiera va a la base
        if not tag_ids:
            return []
        result = await self.db.execute(
            select(Tag).where(Tag.id.in_(tag_ids))
        )
        # solo devuelve los que existen; el router compara cuántos pidió
        return list(result.scalars().all())

    # busca por nombre exacto: el router lo usa para el 409
    async def get_by_name(self, name: str) -> Tag | None:
        result = await self.db.execute(
            select(Tag).where(Tag.name == name)
        )
        # el objeto o None
        return result.scalar_one_or_none()

    # crea la fila con su slug
    async def create(self, name: str) -> Tag:
        tag = Tag(name=name, slug=slugify(name))
        # agrega, guarda y recarga para traer id y created_at
        self.db.add(tag)
        await self.db.commit()
        await self.db.refresh(tag)
        return tag

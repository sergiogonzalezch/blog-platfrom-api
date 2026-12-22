# select arma la query; AsyncSession es la sesión que inyecta get_db
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# slugify para la columna slug; Tag es el modelo; la base con el CRUD genérico
from app.core.slugs import slugify
from app.models.tag import Tag
from app.repositories.base import BaseRepository


# todo el acceso a la tabla tags pasa por aquí
class TagRepository(BaseRepository[Tag]):
    # fija el modelo y el orden: get_by_id, get_all, save y delete vienen heredados
    def __init__(self, db: AsyncSession):
        super().__init__(Tag, db, order_by=Tag.name)

    # varios tags de una vez: WHERE id IN (...)
    async def get_by_ids(self, tag_ids: list[int]) -> list[Tag]:
        # lista vacía: ni siquiera va a la base
        if not tag_ids:
            return []
        result = await self.db.execute(select(Tag).where(Tag.id.in_(tag_ids)))
        # solo devuelve los que existen; el service compara cuántos pidió
        return list(result.scalars().all())

    # busca por nombre exacto: el router lo usa para el 409
    async def get_by_name(self, name: str) -> Tag | None:
        result = await self.db.execute(select(Tag).where(Tag.name == name))
        # el objeto o None
        return result.scalar_one_or_none()

    # crea la fila con su slug
    async def create(self, name: str) -> Tag:
        return await self.save(
            Tag(name=name, slug=slugify(name)),
            # el nombre o su slug ("Fast API" y "fast-api" comparten slug)
            conflict_detail=f"Tag '{name}' already exists",
        )

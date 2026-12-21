# app/repositories/base.py
# Generic y TypeVar: un repository que sirve para cualquier modelo
from typing import Any, Generic, TypeVar

# select para las queries y la sesión async
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base

# ModelType: cualquier clase que herede de Base
ModelType = TypeVar("ModelType", bound=Base)


# el CRUD genérico; solo para modelos cuyas respuestas no necesitan relaciones
# (db.get no hace selectinload: PostRepository y CommentRepository tienen el suyo)
class BaseRepository(Generic[ModelType]):
    # guarda qué modelo maneja, la sesión y el orden de los listados
    def __init__(self, model: type[ModelType], db: AsyncSession, order_by: Any = None):
        self.model = model
        self.db = db
        # sin orden explícito la paginación podría repetir o saltar filas: por default, el id
        self.order_by = order_by if order_by is not None else model.id

    # buscar por PK: db.get usa el identity map antes de ir a la base
    async def get_by_id(self, id: int) -> ModelType | None:
        return await self.db.get(self.model, id)

    # lista paginada genérica, con el orden del repository
    async def get_all(self, skip: int = 0, limit: int = 100) -> list[ModelType]:
        result = await self.db.execute(
            select(self.model).order_by(self.order_by).offset(skip).limit(limit)
        )
        return list(result.scalars().all())

    # guardar: agregar, confirmar y recargar (para tener el id y los defaults de la base)
    async def save(self, obj: ModelType) -> ModelType:
        self.db.add(obj)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    # borrar y confirmar
    async def delete(self, obj: ModelType) -> None:
        await self.db.delete(obj)
        await self.db.commit()

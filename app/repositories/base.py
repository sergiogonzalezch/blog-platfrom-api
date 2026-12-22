# app/repositories/base.py
# Any para el orden; el genérico usa la sintaxis de Python 3.12 (PEP 695)
from typing import Any

# select para las queries y la sesión async
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base
from app.core.exceptions import ConflictError


# el CRUD genérico; solo para modelos cuyas respuestas no necesitan relaciones
# (db.get no hace selectinload: PostRepository y CommentRepository tienen el suyo)
# [ModelType: Base]: ModelType es cualquier clase que herede de Base
class BaseRepository[ModelType: Base]:
    # guarda qué modelo maneja, la sesión y el orden de los listados
    def __init__(self, model: type[ModelType], db: AsyncSession, order_by: Any = None):
        self.model = model
        self.db = db
        # sin orden explícito la paginación podría repetir o saltar filas; por
        # default, la PK (inspect la lee del mapper: Base no declara un id)
        self.order_by = (
            order_by if order_by is not None else inspect(model).primary_key[0]
        )

    # buscar por PK: db.get usa el identity map antes de ir a la base
    async def get_by_id(self, id: int) -> ModelType | None:
        return await self.db.get(self.model, id)

    # lista paginada genérica, con el orden del repository
    async def get_all(self, skip: int = 0, limit: int = 100) -> list[ModelType]:
        result = await self.db.execute(
            select(self.model).order_by(self.order_by).offset(skip).limit(limit)
        )
        return list(result.scalars().all())

    # guardar: agregar, confirmar y recargar (para tener el id y los defaults)
    async def save(
        self, obj: ModelType, conflict_detail: str = "Resource already exists"
    ) -> ModelType:
        self.db.add(obj)
        await self.commit_or_conflict(conflict_detail)
        await self.db.refresh(obj)
        return obj

    # el UNIQUE lo revisa PostgreSQL en el commit: los routers ya buscan duplicados
    # antes, pero dos requests simultáneos pueden pasar los dos esa revisión
    async def commit_or_conflict(self, conflict_detail: str) -> None:
        try:
            await self.db.commit()
        except IntegrityError:
            # sin el rollback la sesión queda inservible para el resto del request
            await self.db.rollback()
            # el handler lo responde como 409; from None: el SQL no viaja en la cadena
            raise ConflictError(conflict_detail) from None

    # borrar y confirmar
    async def delete(self, obj: ModelType) -> None:
        await self.db.delete(obj)
        await self.db.commit()

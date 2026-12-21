# func.count para contar; select para las queries
from sqlalchemy import func, select

# la sesión async y selectinload para cargar relaciones
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

# el modelo Comment
from app.models.comment import Comment


# todo el acceso a la tabla comments pasa por aquí
class CommentRepository:
    # recibe la sesión del request
    def __init__(self, db: AsyncSession):
        self.db = db

    # los comentarios de un post, paginados
    async def get_by_post_id(
        self, post_id: int, skip: int = 0, limit: int = 20
    ) -> list[Comment]:
        # carga el autor de todos en una sola query extra (evita N+1)
        result = await self.db.execute(
            select(Comment)
            .options(selectinload(Comment.author))
            .where(Comment.post_id == post_id)  # solo los de este post
            .order_by(Comment.created_at.desc())  # los más nuevos primero
            .offset(skip)  # paginación: cuántos saltar y cuántos traer
            .limit(limit)
        )
        # la lista de objetos Comment
        return list(result.scalars().all())

    # un comentario por id, con su autor ya cargado
    async def get_by_id(self, comment_id: int) -> Comment | None:
        result = await self.db.execute(
            select(Comment)
            .options(selectinload(Comment.author))
            .where(Comment.id == comment_id)
        )
        # el objeto o None
        return result.scalar_one_or_none()

    # SELECT COUNT(id) de los comentarios de un post
    async def count_by_post_id(self, post_id: int) -> int:
        result = await self.db.execute(
            select(func.count(Comment.id)).where(Comment.post_id == post_id)
        )
        # scalar_one: un solo número
        return result.scalar_one()

    # crea un comentario
    async def create(self, content: str, post_id: int, user_id: int) -> Comment:
        # arma el objeto con sus tres campos
        comment = Comment(
            content=content,
            post_id=post_id,
            user_id=user_id,
        )
        # agrega y guarda
        self.db.add(comment)
        await self.db.commit()
        # vuelve a leerlo con el autor cargado (sin esto, comment.author daría
        # MissingGreenlet)
        return await self._reload(comment.id)

    # cambia el texto, guarda y recarga
    async def update(self, comment: Comment, content: str) -> Comment:
        comment.content = content
        await self.db.commit()
        # refresh() dejaría author sin cargar: se relee con selectinload
        return await self._reload(comment.id)

    # relee un comentario recién escrito: updated_at fresco y el autor cargado
    async def _reload(self, comment_id: int) -> Comment:
        result = await self.db.execute(
            select(Comment)
            .options(selectinload(Comment.author))
            .where(Comment.id == comment_id)
            # populate_existing: pisa el objeto del identity map con lo que hay en la
            # base
            .execution_options(populate_existing=True)
        )
        # el comentario listo para la respuesta
        return result.scalar_one()

    # borra la fila y confirma
    async def delete(self, comment: Comment) -> None:
        await self.db.delete(comment)
        await self.db.commit()

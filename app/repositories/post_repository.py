# func.count para contar; select para las queries
from sqlalchemy import Select, func, select

# la sesión async y selectinload para cargar relaciones
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

# unique_slug para el slug; Post y Tag son los modelos
from app.core.slugs import unique_slug
from app.models.post import Post, PostStatus
from app.models.tag import Tag

# los órdenes permitidos como datos: agregar uno es agregar una línea, no otro elif
ORDER_BY = {
    "newest": Post.created_at.desc(),
    "oldest": Post.created_at.asc(),
}


# todo el acceso a la tabla posts pasa por aquí
class PostRepository:
    # recibe la sesión del request
    def __init__(self, db: AsyncSession):
        self.db = db

    # la query base: cada post sale con sus cuatro relaciones cargadas
    def _base_query(self) -> Select[tuple[Post]]:
        # selectinload en las colecciones (tags M2M, comments O2M): con joinedload el
        # JOIN devolvería una fila por cada combinación tag x comentario de cada post
        # (producto cartesiano). En author y category (many-to-one) joinedload no
        # multiplicaría filas; se deja selectinload para usar una sola estrategia y
        # no depender de .unique()
        return select(Post).options(
            # una query extra por relación, no una por post
            selectinload(Post.author),
            selectinload(Post.category),
            selectinload(Post.tags),  # los tags pasan por post_tags
            selectinload(Post.comments),  # se usan para comment_count
        )

    # un post por id, con todo cargado
    async def get_by_id(self, post_id: int) -> Post | None:
        result = await self.db.execute(self._base_query().where(Post.id == post_id))
        # el objeto o None
        return result.scalar_one_or_none()

    # la lista con filtros opcionales, orden y paginación
    async def get_all(
        self,
        skip: int = 0,
        limit: int = 20,
        status: str | None = None,  # draft o published
        category_id: int | None = None,
        tag: str | None = None,  # nombre exacto del tag
        author_id: int | None = None,
        search: str | None = None,  # texto a buscar en título y contenido
        order_by: str = "newest",
    ) -> list[Post]:
        """
        Retrieve posts with optional filtering, ordering and pagination.

        Returns posts with eager-loaded relationships (author, category, tags,
        comments), so callers can read them without extra queries or lazy loads.
        Without a status filter it returns drafts too: public callers must pass
        status=PUBLISHED. Results are ordered by created_at descending unless
        order_by is "oldest"; unknown values fall back to "newest".
        """
        # arranca de la query base y le va sumando un WHERE por filtro
        query = self._base_query()

        # cada if solo agrega su filtro si el cliente lo mandó
        if status:
            query = query.where(Post.status == status)

        # filtro por categoría
        if category_id:
            query = query.where(Post.category_id == category_id)

        # filtro por autor
        if author_id:
            query = query.where(Post.author_id == author_id)

        # any(): posts con al menos un tag con ese nombre (subquery EXISTS)
        if tag:
            query = query.where(Post.tags.any(Tag.name == tag))

        # % alrededor: el texto puede estar en cualquier parte
        if search:
            search_filter = f"%{search}%"
            # ilike no distingue mayúsculas
            query = query.where(
                Post.title.ilike(search_filter) | Post.content.ilike(search_filter)
            )

        # un valor desconocido cae en newest, como antes
        query = query.order_by(ORDER_BY.get(order_by, ORDER_BY["newest"]))

        # paginación al final, después de filtrar y ordenar
        query = query.offset(skip).limit(limit)

        # unique(): un objeto por post; obligatorio si algún día cargas tags con
        # joinedload
        result = await self.db.execute(query)
        return list(result.scalars().unique().all())

    # cuenta posts con los mismos filtros (útil para el total de una paginación)
    async def count(
        self,
        status: str | None = None,
        category_id: int | None = None,
        author_id: int | None = None,
    ) -> int:
        # SELECT COUNT(id) FROM posts
        query = select(func.count(Post.id))

        # los mismos filtros opcionales que get_all
        if status:
            query = query.where(Post.status == status)
        if category_id:
            query = query.where(Post.category_id == category_id)
        if author_id:
            query = query.where(Post.author_id == author_id)

        # un solo número
        result = await self.db.execute(query)
        return result.scalar_one()

    # crea un post con sus tags
    async def create(
        self,
        title: str,
        content: str,
        status: str,
        author_id: int,
        category_id: int | None = None,
        tags: list[Tag] | None = None,
    ) -> Post:
        # arma el objeto; el slug lleva sufijo aleatorio para no repetirse
        post = Post(
            title=title,
            slug=unique_slug(title),
            content=content,
            status=status,
            author_id=author_id,
            category_id=category_id,
        )
        # asignar la lista llena post_tags al hacer commit
        if tags:
            post.tags = tags

        # agrega, guarda y lo relee con todas sus relaciones
        self.db.add(post)
        await self.db.commit()
        return await self._reload(post.id)

    # edición parcial: None significa "no tocar este campo"
    async def update(
        self,
        post: Post,
        title: str | None = None,
        content: str | None = None,
        status: str | None = None,
        category_id: int | None = None,
        tags: list[Tag] | None = None,
    ) -> Post:
        # solo cambia los campos que llegaron
        if title is not None:
            post.title = title
        if content is not None:
            post.content = content
        # status nuevo, si llegó: del texto al enum de la columna
        if status is not None:
            post.status = PostStatus(status)

        if category_id is not None:  # categoría nueva, si llegó
            post.category_id = category_id
        if tags is not None:  # reemplaza la lista completa de tags
            post.tags = tags

        # guarda y lo relee con todas sus relaciones
        await self.db.commit()
        return await self._reload(post.id)

    # relee un post recién escrito: columnas frescas (updated_at) y relaciones cargadas
    async def _reload(self, post_id: int) -> Post:
        # populate_existing pisa el objeto del identity map; reemplaza al refresh() +
        # otra query
        result = await self.db.execute(
            self._base_query()
            .where(Post.id == post_id)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one()

    # borra el post; sus comentarios caen por el cascade
    async def delete(self, post: Post) -> None:
        await self.db.delete(post)
        await self.db.commit()

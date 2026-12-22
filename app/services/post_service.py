# app/services/post_service.py
# Redis para el tipo del cliente; la sesión async
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

# los helpers de cache, el modelo, los repositories y los schemas de entrada
from app.core.cache import cache_delete, cache_delete_pattern
from app.models.post import Post
from app.models.tag import Tag
from app.repositories.category_repository import CategoryRepository
from app.repositories.post_repository import PostRepository
from app.repositories.tag_repository import TagRepository
from app.schemas.post import PostCreate, PostUpdate

# el patrón de todas las listas cacheadas en GET /posts
POST_LIST_CACHE_PATTERN = "posts:list:*"


# el detalle cacheado de un post (la misma key que usa GET /posts/{post_id})
def post_detail_cache_key(post_id: int) -> str:
    return f"post:{post_id}:details"


# error de negocio: el service no sabe de HTTP, el router decide que es un 400
class TagsNotFoundError(Exception):
    def __init__(self, missing: list[int]):
        self.missing = missing
        super().__init__(f"Tags not found: {missing}")


# lo mismo para la categoría: sin esta revisión, la FK falla en el INSERT y sale un 500
class CategoryNotFoundError(Exception):
    def __init__(self, category_id: int):
        self.category_id = category_id
        super().__init__(f"Category with id {category_id} not found")


# la lógica de escritura de posts: tags, creación, edición, borrado y cache
class PostService:
    # guarda la sesión, Redis y los repositories que usa
    def __init__(self, db: AsyncSession, redis: Redis):
        self.redis = redis
        self.post_repo = PostRepository(db)
        self.tag_repo = TagRepository(db)
        self.category_repo = CategoryRepository(db)

    # carga los tags pedidos; si falta alguno, TagsNotFoundError con los ids que no
    # existen
    async def _resolve_tags(self, tag_ids: list[int]) -> list[Tag]:
        tags = await self.tag_repo.get_by_ids(tag_ids)
        if len(tags) != len(tag_ids):
            found_ids = {t.id for t in tags}
            raise TagsNotFoundError([tid for tid in tag_ids if tid not in found_ids])
        return tags

    # la categoría tiene que existir; None es válido (post sin categoría)
    async def _check_category(self, category_id: int | None) -> None:
        if category_id is not None and not await self.category_repo.get_by_id(
            category_id
        ):
            raise CategoryNotFoundError(category_id)

    # un post nuevo cambia todas las listas; uno editado o borrado, también su detalle
    async def _invalidate_cache(self, post_id: int | None = None) -> None:
        if post_id is not None:
            await cache_delete(self.redis, post_detail_cache_key(post_id))
        await cache_delete_pattern(self.redis, POST_LIST_CACHE_PATTERN)

    # crea un post; el autor llega del token, nunca del body
    async def create_post(self, data: PostCreate, author_id: int) -> Post:
        await self._check_category(data.category_id)
        tags = await self._resolve_tags(data.tag_ids) if data.tag_ids else []
        post = await self.post_repo.create(
            title=data.title,
            content=data.content,
            status=data.status.value,  # .value: el texto del enum
            author_id=author_id,
            category_id=data.category_id,
            tags=tags,
        )
        await self._invalidate_cache()
        return post

    # edición parcial: solo cambia lo que el cliente mandó
    async def update_post(self, post: Post, data: PostUpdate) -> Post:
        update_data = data.model_dump(exclude_unset=True)
        await self._check_category(update_data.get("category_id"))

        # tags: None significa "no tocarlos"; [] los quita todos
        tag_ids = update_data.get("tag_ids")
        tags = await self._resolve_tags(tag_ids) if tag_ids is not None else None

        # status: del enum al texto, si vino
        new_status = update_data.get("status")

        updated = await self.post_repo.update(
            post=post,
            title=update_data.get("title"),
            content=update_data.get("content"),
            status=new_status.value if new_status is not None else None,
            category_id=update_data.get("category_id"),
            tags=tags,
        )
        await self._invalidate_cache(post.id)
        return updated

    # borra el post (sus comentarios caen por el cascade) e invalida su cache
    async def delete_post(self, post: Post) -> None:
        post_id = post.id
        await self.post_repo.delete(post)
        await self._invalidate_cache(post_id)

# json para leer lo que viene del cache
import json

# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, status

# Redis para el tipo de la dependency
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

# los helpers con fallback y la dependency de Redis
from app.core.cache import cache_get, cache_set

# sesión, las dependencies de auth y los helpers de 404 y 403
from app.core.database import get_db
from app.core.redis import get_redis
from app.dependencies.auth import (
    get_current_active_user,
    get_optional_user,
    require_role,
)
from app.dependencies.common import check_ownership, get_or_404

# filtros y paginación de la cápsula 04
from app.dependencies.filters import PostFilterParams
from app.dependencies.pagination import PaginationParams

# modelo, repository, schemas y el service con la lógica de escritura
from app.models.post import Post
from app.models.user import User
from app.repositories.post_repository import PostRepository
from app.schemas.post import (
    PostCreate,
    PostListResponse,
    PostResponse,
    PostStatus,
    PostUpdate,
)
from app.services.post_service import (
    CategoryNotFoundError,
    PostService,
    TagsNotFoundError,
    post_detail_cache_key,
)

# todas las rutas de este archivo empiezan con /posts
router = APIRouter(prefix="/posts", tags=["posts"])

# vida de cada tipo de cache, en segundos
POST_CACHE_TTL = 300  # 5 minutos: un post cambia poco
POST_LIST_CACHE_TTL = 120  # 2 minutos: la lista cambia cuando cambia cualquier post


# convierte un Post en el dict de PostListResponse (las relaciones ya vienen cargadas)
def _build_post_list_item(post) -> dict:
    return {
        # los campos de la tabla tal cual
        "id": post.id,
        "title": post.title,
        "status": post.status,
        "author_id": post.author_id,
        "author_name": post.author.username
        if post.author
        else None,  # nombre del autor desde la relación cargada
        "category_name": post.category.name
        if post.category
        else None,  # nombre de la categoría, o None
        "tags": [tag.name for tag in post.tags],  # solo los nombres de los tags
        "comment_count": len(
            post.comments
        ),  # cuenta la lista ya cargada; no hace otra query
        "created_at": post.created_at,
    }


# el detalle: lo mismo que el listado más content, category_id y updated_at
def _build_post_response(post) -> dict:
    return {
        **_build_post_list_item(post),
        "content": post.content,
        "category_id": post.category_id,
        "updated_at": post.updated_at,
    }


# un borrador solo lo ven su autor y los admin
def _can_see_draft(post: Post, user: User | None) -> bool:

    # anónimo: nunca
    if user is None:
        return False
    # el autor o un admin: sí
    return post.author_id == user.id or user.role == "admin"


# los errores de negocio del service, traducidos a HTTP: 400 y no 404, porque lo que
# falta no es el recurso de la URL sino algo a lo que apunta el body
def _reference_not_found(
    error: TagsNotFoundError | CategoryNotFoundError,
) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


# GET /posts: público, con cache por combinación de parámetros
@router.get("", response_model=list[PostListResponse])
async def list_posts(
    pagination: PaginationParams = Depends(),  # ?skip y ?limit
    # ?category_id, ?tag, ?author_id, ?search, ?order_by
    filters: PostFilterParams = Depends(),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),  # el cliente compartido
):
    """
    List published blog posts with optional filtering.

    - **skip** / **limit**: Pagination (limit between 1 and 100, default 20)
    - **category_id**: Filter by category (optional)
    - **tag**: Filter by exact tag name (optional)
    - **author_id**: Filter by author (optional)
    - **search**: Case-insensitive search in title and content (optional)
    - **order_by**: `newest` (default) or `oldest`

    Drafts never appear here; authors see their own drafts in `GET /users/me/posts`.
    Results are cached in Redis for 2 minutes per combination of parameters.
    """
    # la key lleva TODOS los parámetros: cada combinación tiene su propio cache (el
    # status no, siempre es published)
    cache_key = (
        f"posts:list:page:{pagination.skip}:limit:{pagination.limit}"
        f":cat:{filters.category_id or 'all'}"
        f":tag:{filters.tag or 'all'}:author:{filters.author_id or 'all'}"
        f":search:{filters.search or 'all'}:order:{filters.order_by}"
    )

    # 1. Intentar cache
    cached = await cache_get(redis, cache_key)
    if cached:
        return json.loads(cached)

    # 2. Cache miss: 5 queries fijas (posts + una por relación), haya 10 o 1000 posts
    repo = PostRepository(db)
    posts = await repo.get_all(
        skip=pagination.skip,
        limit=pagination.limit,
        # público: solo publicados; un borrador nunca sale en el listado
        status=PostStatus.PUBLISHED,
        category_id=filters.category_id,
        tag=filters.tag,
        author_id=filters.author_id,
        search=filters.search,
        order_by=filters.order_by,
    )

    # 3. Serializar cada item y armar el arreglo JSON a mano
    items = [PostListResponse.model_validate(_build_post_list_item(p)) for p in posts]
    serialized = "[" + ",".join(item.model_dump_json() for item in items) + "]"

    # guarda la página con su TTL corto
    await cache_set(redis, cache_key, serialized, POST_LIST_CACHE_TTL)

    # la primera respuesta sale de la DB
    return items


# GET /posts/{post_id}: cache-aside; un borrador nunca se cachea
@router.get("/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: int,
    current_user: User | None = Depends(get_optional_user),  # None si llega sin token
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),  # el cliente compartido
):
    """
    Get the full detail of a post, including its content.

    Public for published posts. A draft is only visible to its author or an admin
    (send the token); anyone else gets 404, as if it did not exist.
    """
    # una key por post: post:1:details, post:2:details...
    cache_key = post_detail_cache_key(post_id)

    # 1. Intentar cache: si está, responde sin tocar PostgreSQL
    cached = await cache_get(redis, cache_key)
    if cached:
        return json.loads(cached)

    # 2. Cache miss: consultar la DB (404 si no existe; no se cachea nada)
    post = get_or_404(await PostRepository(db).get_by_id(post_id), "Post not found")

    # borrador: solo su autor o un admin lo ven, directo de la DB y sin cachear
    if post.status != PostStatus.PUBLISHED:
        if not _can_see_draft(post, current_user):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Post not found",
            )
        return _build_post_response(post)

    # 3. Serializar y cachear: model_dump_json convierte fechas y enums a texto
    post_response = PostResponse.model_validate(_build_post_response(post))
    await cache_set(redis, cache_key, post_response.model_dump_json(), POST_CACHE_TTL)

    # la primera respuesta sale de la DB
    return post_response


# POST /posts: solo admin o editor
@router.post(
    "",
    response_model=PostResponse,
    status_code=status.HTTP_201_CREATED,
    # un ejemplo por código: FastAPI no puede adivinar los errores que lanza el código
    responses={
        201: {
            "description": "Post created successfully",
            "content": {
                "application/json": {
                    # el mismo formato que arma _build_post_response
                    "example": {
                        "id": 1,
                        "title": "My First Post",
                        "content": "Hello world, this is my first post.",
                        "status": "published",
                        "author_id": 2,
                        "author_name": "editor",
                        "category_id": 1,
                        "category_name": "Technology",
                        "tags": ["python", "fastapi"],
                        "comment_count": 0,
                        "created_at": "2026-01-15T10:30:00Z",
                        "updated_at": "2026-01-15T10:30:00Z",
                    }
                }
            },
        },
        400: {"description": "category_id or one of the tag_ids does not exist"},
        401: {"description": "Not authenticated"},
        403: {"description": "Only admins and editors can create posts"},
        422: {"description": "Validation error: check required fields"},
    },
)
async def create_post(
    body: PostCreate,
    current_user: User = Depends(require_role("admin", "editor")),  # admin o editor
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    """Create a new blog post. Requires the admin or editor role."""
    # el service valida los tags, crea el post e invalida las listas
    service = PostService(db, redis)
    try:
        post = await service.create_post(body, current_user.id)
    except (TagsNotFoundError, CategoryNotFoundError) as error:
        raise _reference_not_found(error) from error
    # el router solo traduce el resultado a la respuesta HTTP
    return _build_post_response(post)


# PUT /posts/{post_id}: dueño o admin
@router.put("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: int,
    body: PostUpdate,
    current_user: User = Depends(get_current_active_user),  # el dueño se revisa adentro
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    """
    Update a post. Only the fields sent are changed.

    Only the author or an admin can edit it. Sending `tag_ids` replaces the whole
    list of tags; `[]` removes them all.
    """
    # 404 si no existe; 403 si no es tuyo y no eres admin
    post = get_or_404(await PostRepository(db).get_by_id(post_id), "Post not found")
    check_ownership(post.author_id, current_user, "post")

    # el service aplica los cambios e invalida el detalle y las listas
    service = PostService(db, redis)
    try:
        updated = await service.update_post(post, body)
    except (TagsNotFoundError, CategoryNotFoundError) as error:
        raise _reference_not_found(error) from error

    return _build_post_response(updated)


# DELETE /posts/{post_id}: dueño o admin
@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_active_user),  # el dueño se revisa adentro
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    """Delete a post and its comments. Only the author or an admin can delete it."""
    # las mismas reglas que en PUT
    post = get_or_404(await PostRepository(db).get_by_id(post_id), "Post not found")
    check_ownership(post.author_id, current_user, "post")

    # lo borra (los comentarios caen por el cascade) e invalida su cache
    await PostService(db, redis).delete_post(post)

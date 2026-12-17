# json para leer lo que viene del cache
import json

# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, status
# Redis para el tipo de la dependency
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

# los helpers con fallback y la dependency de Redis
from app.core.cache import cache_delete, cache_delete_pattern, cache_get, cache_set
from app.core.redis import get_redis

# sesión y las dependencies nuevas de auth
from app.core.database import get_db
from app.dependencies.auth import get_current_active_user, get_optional_user, require_role
# filtros y paginación de la cápsula 04
from app.dependencies.filters import PostFilterParams
from app.dependencies.pagination import PaginationParams
# modelo, repositories y schemas
from app.models.user import User
from app.repositories.post_repository import PostRepository
from app.repositories.tag_repository import TagRepository
from app.schemas.post import PostCreate, PostListResponse, PostResponse, PostStatus, PostUpdate

# todas las rutas de este archivo empiezan con /posts
router = APIRouter(prefix="/posts", tags=["Posts"])

# vida de cada tipo de cache, en segundos
POST_CACHE_TTL = 300      # 5 minutos
POST_LIST_CACHE_TTL = 120  # 2 minutos


# convierte un Post en el dict de PostResponse
def _build_post_response(post) -> dict:
    return {
        # los campos de la tabla tal cual
        "id": post.id,
        "title": post.title,
        "content": post.content,
        "status": post.status,
        "author_id": post.author_id,
        "author_name": post.author.username if post.author else None,  # nombre del autor desde la relación cargada
        "category_id": post.category_id,
        "category_name": post.category.name if post.category else None,  # nombre de la categoría, o None
        "tags": [tag.name for tag in post.tags] if post.tags else [],  # solo los nombres de los tags
        "comment_count": len(post.comments) if post.comments else 0,  # cuenta la lista ya cargada; no hace otra query
        # fechas de creación y edición
        "created_at": post.created_at,
        "updated_at": post.updated_at,
    }


# lo mismo para los listados, sin content
def _build_post_list_item(post) -> dict:
    return {
        # los campos de la tabla tal cual
        "id": post.id,
        "title": post.title,
        "status": post.status,
        "author_id": post.author_id,
        "author_name": post.author.username if post.author else None,  # los mismos campos armados desde relaciones
        "category_name": post.category.name if post.category else None,
        "tags": [tag.name for tag in post.tags] if post.tags else [],
        "comment_count": len(post.comments) if post.comments else 0,
        # solo la fecha de creación
        "created_at": post.created_at,
    }


# un borrador solo lo ven su autor y los admin
def _can_see_draft(post, user) -> bool:
    # anónimo: nunca
    if user is None:
        return False
    # el autor o un admin: sí
    return post.author_id == user.id or user.role == "admin"


# GET /posts: público, con cache por combinación de parámetros
@router.get("", response_model=list[PostListResponse])
async def list_posts(
    pagination: PaginationParams = Depends(),  # ?skip y ?limit
    filters: PostFilterParams = Depends(),  # ?category_id, ?tag, ?author_id, ?search, ?order_by
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),  # el cliente compartido
):
    # la key lleva TODOS los parámetros: cada combinación tiene su propio cache (el status no, siempre es published)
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

    # 2. Cache miss: la misma consulta de la cápsula 04
    repo = PostRepository(db)
    posts = await repo.get_all(  # la misma consulta con filtros de la cápsula 04
        skip=pagination.skip,
        limit=pagination.limit,
        status=PostStatus.PUBLISHED,  # público: solo publicados; un borrador nunca sale en el listado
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
    # una key por post: post:1:details, post:2:details...
    cache_key = f"post:{post_id}:details"

    # 1. Intentar cache: si está, responde sin tocar PostgreSQL
    cached = await cache_get(redis, cache_key)
    if cached:
        return json.loads(cached)

    # 2. Cache miss: consultar la DB con el repository de siempre
    repo = PostRepository(db)
    post = await repo.get_by_id(post_id)
    # 404 si no existe (no se cachea nada)
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # borrador: las mismas reglas de la cápsula 05, y nunca se cachea
    if post.status != PostStatus.PUBLISHED:
        if not _can_see_draft(post, current_user):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Post not found",
            )
        # el autor o un admin lo ven, directo de la DB
        return _build_post_response(post)

    # 3. Serializar y cachear: el mismo dict que arma _build_post_response
    post_response = PostResponse.model_validate(_build_post_response(post))
    # model_dump_json convierte fechas y enums a texto; SETEX guarda con TTL
    await cache_set(redis, cache_key, post_response.model_dump_json(), POST_CACHE_TTL)

    # la primera respuesta sale de la DB
    return post_response


# POST /posts: solo admin o editor; invalida las listas
@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    body: PostCreate,
    current_user: User = Depends(require_role("admin", "editor")),  # admin o editor
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),  # nuevo
):
    # carga los tags pedidos en una sola query
    tag_repo = TagRepository(db)
    tags = await tag_repo.get_by_ids(body.tag_ids) if body.tag_ids else []

    # si faltan tags, 400 con los ids que no existen
    if body.tag_ids and len(tags) != len(body.tag_ids):
        found_ids = {t.id for t in tags}
        missing = [tid for tid in body.tag_ids if tid not in found_ids]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tags not found: {missing}",
        )

    # crea el post; el autor sale del token
    post_repo = PostRepository(db)
    post = await post_repo.create(  # crea la fila y recarga sus relaciones
        title=body.title,
        content=body.content,
        status=body.status.value,  # .value: el texto del enum
        author_id=current_user.id,  # el id del usuario autenticado
        category_id=body.category_id,
        tags=tags,
    )

    # nuevo: un post nuevo cambia todas las listas
    await cache_delete_pattern(redis, "posts:list:*")

    # responde con el formato completo
    return _build_post_response(post)


# PUT /posts/{post_id}: dueño o admin; invalida el detalle y las listas
@router.put("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: int,
    body: PostUpdate,
    current_user: User = Depends(get_current_active_user),  # el dueño se revisa adentro
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),  # nuevo
):
    # el post tiene que existir
    post_repo = PostRepository(db)  # el post con sus relaciones
    post = await post_repo.get_by_id(post_id)
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # ownership: si no es tuyo y no eres admin, 403
    if post.author_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own posts",
        )

    # solo los campos que el cliente mandó
    update_data = body.model_dump(exclude_unset=True)
    tags = None

    # tags: solo si vinieron, y se cargan por id
    if "tag_ids" in update_data:
        tag_ids = update_data.pop("tag_ids")
        if tag_ids is not None:
            tag_repo = TagRepository(db)
            tags = await tag_repo.get_by_ids(tag_ids)
            # el mismo 400 que en create_post: un id que no existe no se ignora en silencio
            if len(tags) != len(tag_ids):
                found_ids = {t.id for t in tags}
                missing = [tid for tid in tag_ids if tid not in found_ids]
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Tags not found: {missing}",
                )

    # status: del enum al texto, si vino
    status_value = None
    if "status" in update_data and update_data["status"] is not None:
        status_value = update_data["status"].value

    # aplica los cambios; los None no se tocan
    updated = await post_repo.update(
        post=post,
        title=update_data.get("title"),
        content=update_data.get("content"),
        status=status_value,
        category_id=update_data.get("category_id"),
        tags=tags,
    )

    # nuevo: invalida el detalle de este post y todas las listas
    await cache_delete(redis, f"post:{post_id}:details")
    await cache_delete_pattern(redis, "posts:list:*")

    # responde con el post actualizado
    return _build_post_response(updated)


# DELETE /posts/{post_id}: dueño o admin; invalida el detalle y las listas
@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_active_user),  # el dueño se revisa adentro
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),  # nuevo
):
    # el post tiene que existir
    post_repo = PostRepository(db)  # el post con sus relaciones
    post = await post_repo.get_by_id(post_id)
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # la misma regla de ownership que en PUT
    if post.author_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own posts",
        )

    # lo borra; los comentarios caen por el cascade
    await post_repo.delete(post)

    # nuevo: invalida el detalle del post y todas las listas
    await cache_delete(redis, f"post:{post_id}:details")
    await cache_delete_pattern(redis, "posts:list:*")

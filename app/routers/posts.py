# piezas de FastAPI: router, Depends, errores HTTP y códigos de status
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

# sesión, filtros, paginación, repositories y schemas
from app.core.database import get_db
from app.dependencies.filters import PostFilterParams
from app.dependencies.pagination import PaginationParams
from app.repositories.post_repository import PostRepository
from app.repositories.tag_repository import TagRepository
from app.schemas.post import PostCreate, PostListResponse, PostResponse, PostStatus, PostUpdate

# todas las rutas de este archivo empiezan con /posts
router = APIRouter(prefix="/posts", tags=["Posts"])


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


# GET /posts: listado con paginación y filtros
@router.get("", response_model=list[PostListResponse])
async def list_posts(
    pagination: PaginationParams = Depends(),  # ?skip y ?limit
    filters: PostFilterParams = Depends(),  # ?category_id, ?tag, ?author_id, ?search, ?order_by
    db: AsyncSession = Depends(get_db),
):
    # pasa cada filtro al repository
    repo = PostRepository(db)
    posts = await repo.get_all(
        skip=pagination.skip,
        limit=pagination.limit,
        status=PostStatus.PUBLISHED,  # público: solo publicados; un borrador nunca sale en el listado
        category_id=filters.category_id,
        tag=filters.tag,
        author_id=filters.author_id,
        search=filters.search,
        order_by=filters.order_by,
    )
    # cada Post se convierte al formato ligero
    return [_build_post_list_item(p) for p in posts]


# GET /posts/{post_id}: el detalle completo
@router.get("/{post_id}", response_model=PostResponse)
async def get_post(post_id: int, db: AsyncSession = Depends(get_db)):
    # busca el post con sus relaciones
    repo = PostRepository(db)
    post = await repo.get_by_id(post_id)

    # 404 si no existe o si es borrador: sin auth todavía, un borrador no se muestra a nadie
    if not post or post.status != PostStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # lo convierte al formato completo
    return _build_post_response(post)


# POST /posts: crea un post
@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    body: PostCreate,
    db: AsyncSession = Depends(get_db),
):
    # carga los tags pedidos en una sola query
    tag_repo = TagRepository(db)
    tags = await tag_repo.get_by_ids(body.tag_ids) if body.tag_ids else []

    # si faltan tags, 400 con los ids que no existen
    if body.tag_ids and len(tags) != len(body.tag_ids):
        found_ids = {t.id for t in tags}
        missing = [tid for tid in body.tag_ids if tid not in found_ids]  # los ids pedidos que no volvieron
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tags not found: {missing}",
        )

    # crea el post con sus tags
    post_repo = PostRepository(db)
    post = await post_repo.create(
        title=body.title,
        content=body.content,
        status=body.status.value,  # .value: el texto del enum ("draft" o "published")
        author_id=body.author_id,
        category_id=body.category_id,
        tags=tags,
    )
    # responde con el formato completo
    return _build_post_response(post)


# PUT /posts/{post_id}: edición parcial
@router.put("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: int,
    body: PostUpdate,
    db: AsyncSession = Depends(get_db),
):
    # el post tiene que existir
    post_repo = PostRepository(db)
    post = await post_repo.get_by_id(post_id)

    # 404 si no existe
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # exclude_unset: solo los campos que el cliente mandó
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
        tags=tags,  # None si no vinieron: la lista no cambia
    )
    # responde con el post actualizado
    return _build_post_response(updated)


# DELETE /posts/{post_id}: 204 sin cuerpo
@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(post_id: int, db: AsyncSession = Depends(get_db)):
    # el post tiene que existir
    post_repo = PostRepository(db)
    post = await post_repo.get_by_id(post_id)

    # 404 si no existe
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # lo borra; los comentarios caen por el cascade
    await post_repo.delete(post)

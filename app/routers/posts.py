# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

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


# GET /posts: público, igual que en la cápsula 04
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


# GET /posts/{post_id}: público si está publicado; un borrador solo para su autor o un admin
@router.get("/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: int,
    current_user: User | None = Depends(get_optional_user),  # None si llega sin token
    db: AsyncSession = Depends(get_db),
):
    # busca el post con sus relaciones
    repo = PostRepository(db)
    post = await repo.get_by_id(post_id)
    # 404 si no existe
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )
    # borrador ajeno o anónimo: 404 (ni siquiera confirma que existe)
    if post.status != PostStatus.PUBLISHED and not _can_see_draft(post, current_user):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )
    # lo convierte al formato completo
    return _build_post_response(post)


# POST /posts: solo admin o editor
@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    body: PostCreate,
    current_user: User = Depends(require_role("admin", "editor")),  # user recibe 403 antes de entrar a la función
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

    # crea el post; el autor sale del token, no del body
    post_repo = PostRepository(db)
    post = await post_repo.create(
        title=body.title,
        content=body.content,
        status=body.status.value,  # .value: el texto del enum
        author_id=current_user.id,  # el id del usuario autenticado
        category_id=body.category_id,
        tags=tags,
    )
    # responde con el formato completo
    return _build_post_response(post)


# PUT /posts/{post_id}: dueño o admin
@router.put("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: int,
    body: PostUpdate,
    current_user: User = Depends(get_current_active_user),  # cualquier usuario autenticado entra; el dueño se revisa adentro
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

    # ownership: si no es tuyo y no eres admin, 403
    if post.author_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own posts",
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


# DELETE /posts/{post_id}: dueño o admin
@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_active_user),  # cualquier usuario autenticado entra; el dueño se revisa adentro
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

    # la misma regla de ownership que en PUT
    if post.author_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own posts",
        )

    # lo borra; los comentarios caen por el cascade
    await post_repo.delete(post)

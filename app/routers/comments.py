# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

# sesión, dependency de usuario activo y paginación
from app.core.database import get_db
from app.dependencies.auth import get_current_active_user
from app.dependencies.pagination import PaginationParams
# modelo, repositories y schemas
from app.models.user import User
from app.repositories.comment_repository import CommentRepository
from app.repositories.post_repository import PostRepository
from app.schemas.comment import CommentCreate, CommentResponse, CommentUpdate
from app.schemas.post import PostStatus

# recurso anidado: el post_id de la URL llega a cada endpoint
router = APIRouter(prefix="/posts/{post_id}/comments", tags=["Comments"])


# convierte un Comment en el dict que espera CommentResponse
def _build_comment_response(comment) -> dict:
    return {
        # los campos de la tabla tal cual
        "id": comment.id,
        "content": comment.content,
        "post_id": comment.post_id,
        "user_id": comment.user_id,  # el id del autor, tal como está en la tabla
        "author_name": comment.author.username if comment.author else None,  # el autor ya viene cargado por el repository
        "created_at": comment.created_at,  # fechas de creación y edición
        "updated_at": comment.updated_at,
    }


# GET /posts/{post_id}/comments: público
@router.get("", response_model=list[CommentResponse])
async def list_comments(
    post_id: int,
    pagination: PaginationParams = Depends(),  # ?skip y ?limit
    db: AsyncSession = Depends(get_db),  # la sesión del request
):
    # primero confirma que el post existe
    post_repo = PostRepository(db)
    post = await post_repo.get_by_id(post_id)
    # sin post, 404
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # trae la página de comentarios
    comment_repo = CommentRepository(db)
    comments = await comment_repo.get_by_post_id(
        post_id=post_id,
        skip=pagination.skip,
        limit=pagination.limit,
    )
    # cada Comment se convierte a dict
    return [_build_comment_response(c) for c in comments]


# POST /posts/{post_id}/comments: cualquier usuario autenticado
@router.post("", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: int,
    body: CommentCreate,
    current_user: User = Depends(get_current_active_user),  # sin token, 401
    db: AsyncSession = Depends(get_db),
):
    # el post tiene que existir
    post_repo = PostRepository(db)
    post = await post_repo.get_by_id(post_id)
    # sin post, o en borrador: 404 (un borrador no es público y no recibe comentarios)
    if not post or post.status != PostStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # el autor ahora sale del token, no de un valor fijo
    comment_repo = CommentRepository(db)
    comment = await comment_repo.create(
        content=body.content,
        post_id=post_id,
        user_id=current_user.id,  # el id del usuario autenticado
    )
    # lo devuelve con author_name
    return _build_comment_response(comment)


# PUT: dueño del comentario o admin
@router.put("/{comment_id}", response_model=CommentResponse)
async def update_comment(
    post_id: int,
    comment_id: int,
    body: CommentUpdate,
    current_user: User = Depends(get_current_active_user),  # cualquier usuario autenticado entra; el dueño se revisa adentro
    db: AsyncSession = Depends(get_db),
):
    # busca el comentario por id
    comment_repo = CommentRepository(db)
    comment = await comment_repo.get_by_id(comment_id)

    # 404 si no existe o si pertenece a otro post
    if not comment or comment.post_id != post_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )

    # ownership: si no es tuyo y no eres admin, 403
    if comment.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own comments",
        )

    # guarda el texto nuevo y lo devuelve
    updated = await comment_repo.update(comment, content=body.content)
    return _build_comment_response(updated)


# DELETE: dueño del comentario o admin
@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    post_id: int,
    comment_id: int,
    current_user: User = Depends(get_current_active_user),  # cualquier usuario autenticado entra
    db: AsyncSession = Depends(get_db),
):
    # busca el comentario por id
    comment_repo = CommentRepository(db)
    comment = await comment_repo.get_by_id(comment_id)

    # la misma regla: 404 si no existe o es de otro post
    if not comment or comment.post_id != post_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )

    # la misma regla de ownership
    if comment.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own comments",
        )

    # lo borra; FastAPI responde 204
    await comment_repo.delete(comment)

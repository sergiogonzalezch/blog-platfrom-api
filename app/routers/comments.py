# datetime para el timestamp de la notificación; BackgroundTasks para encolar trabajo
from datetime import UTC, datetime

# piezas de FastAPI y la sesión async
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

# sesión, dependency de usuario activo y paginación
from app.core.database import get_db
from app.dependencies.auth import get_current_active_user
from app.dependencies.common import check_ownership, get_or_404
from app.dependencies.pagination import PaginationParams

# modelo, repositories y schemas
from app.models.user import User
from app.repositories.comment_repository import CommentRepository
from app.repositories.post_repository import PostRepository
from app.schemas.comment import CommentCreate, CommentResponse, CommentUpdate
from app.schemas.post import PostStatus

# las tres piezas del servicio de notificaciones
from app.services.notification_service import (
    log_activity,
    notification_manager,
    send_email_notification,
)

# recurso anidado: el post_id de la URL llega a cada endpoint
router = APIRouter(prefix="/posts/{post_id}/comments", tags=["comments"])


# convierte un Comment en el dict que espera CommentResponse
def _build_comment_response(comment) -> dict:
    return {
        # los campos de la tabla tal cual
        "id": comment.id,
        "content": comment.content,
        "post_id": comment.post_id,
        "user_id": comment.user_id,  # el id del autor, tal como está en la tabla
        "author_name": comment.author.username
        if comment.author
        else None,  # el autor ya viene cargado por el repository
        "created_at": comment.created_at,  # fechas de creación y edición
        "updated_at": comment.updated_at,
    }


# el comentario si existe y pertenece al post de la URL; si no, 404
async def _get_comment_of_post(repo: CommentRepository, post_id: int, comment_id: int):
    comment = await repo.get_by_id(comment_id)
    # uno de otro post cuenta como inexistente: /posts/1/comments/7 no toca el
    # comentario del post 2
    if comment is not None and comment.post_id != post_id:
        comment = None
    return get_or_404(comment, "Comment not found")


# GET /posts/{post_id}/comments: público
@router.get("", response_model=list[CommentResponse])
async def list_comments(
    post_id: int,
    pagination: PaginationParams = Depends(),  # ?skip y ?limit
    db: AsyncSession = Depends(get_db),  # la sesión del request
):
    """List the comments of a post, paginated. Returns 404 if the post does not
    exist."""
    # primero confirma que el post existe; sin post, 404
    get_or_404(await PostRepository(db).get_by_id(post_id), "Post not found")

    # trae la página de comentarios
    comment_repo = CommentRepository(db)
    comments = await comment_repo.get_by_post_id(
        post_id=post_id,
        skip=pagination.skip,
        limit=pagination.limit,
    )
    # cada Comment se convierte a dict
    return [_build_comment_response(c) for c in comments]


# POST /posts/{post_id}/comments: cualquier usuario autenticado; notifica y encola
# tareas
@router.post("", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: int,
    body: CommentCreate,
    # FastAPI inyecta la cola de tareas de este request
    background_tasks: BackgroundTasks,
    current_user: User = Depends(
        get_current_active_user
    ),  # cualquier usuario autenticado y activo
    db: AsyncSession = Depends(get_db),
):
    """
    Add a comment to a published post. Requires authentication.

    Subscribers of `/ws/posts/{post_id}` get a `new_comment` message right away;
    the email to the post author and the activity log run after the response.
    """
    # el post tiene que existir (el repository ya trae su autor)
    post_repo = PostRepository(db)
    post = await post_repo.get_by_id(post_id)
    # sin post, o en borrador: 404 (un borrador no es público y no recibe comentarios)
    if not post or post.status != PostStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # guarda el comentario con el autor del token
    comment_repo = CommentRepository(db)
    comment = await comment_repo.create(
        content=body.content,
        post_id=post_id,
        user_id=current_user.id,
    )

    # WebSocket: arma el mensaje para los suscriptores del post
    notification_data = {
        "type": "new_comment",
        "post_id": post_id,
        # el comentario nuevo, listo para pintarse en el cliente
        "comment": {
            "id": comment.id,
            "content": comment.content,
            "author": current_user.username,  # el username sale del usuario autenticado
            # isoformat: la fecha como texto, porque JSON no tiene tipo fecha
            "created_at": comment.created_at.isoformat(),
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }

    # await: se envía antes de responder; es rápido, solo escribe en conexiones abiertas
    await notification_manager.notify_post(post_id, notification_data)

    # background: email al autor del post, después de responder
    if post.author and post.author.email:
        # se pasa la función sin llamarla, con sus argumentos
        background_tasks.add_task(
            send_email_notification,
            recipient_email=post.author.email,
            post_title=post.title,
            commenter_username=current_user.username,
            comment_preview=body.content,
        )

    # background: registra la actividad, también después de responder
    background_tasks.add_task(
        log_activity,
        user_id=current_user.id,
        action="create",
        resource_type="comment",
        resource_id=comment.id,
        details=f"on post {post_id}",
    )

    # la misma respuesta de la cápsula 05, con author_name
    return _build_comment_response(comment)


# PUT: dueño del comentario o admin
@router.put("/{comment_id}", response_model=CommentResponse)
async def update_comment(
    post_id: int,
    comment_id: int,
    body: CommentUpdate,
    current_user: User = Depends(
        get_current_active_user
    ),  # cualquier usuario autenticado entra; el dueño se revisa adentro
    db: AsyncSession = Depends(get_db),
):
    """Edit a comment. Only its author or an admin can edit it."""
    # 404 si no existe o es de otro post; 403 si no es tuyo y no eres admin
    comment_repo = CommentRepository(db)
    comment = await _get_comment_of_post(comment_repo, post_id, comment_id)
    check_ownership(comment.user_id, current_user, "comment")

    # guarda el texto nuevo y lo devuelve
    updated = await comment_repo.update(comment, content=body.content)
    return _build_comment_response(updated)


# DELETE: dueño del comentario o admin
@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    post_id: int,
    comment_id: int,
    current_user: User = Depends(
        get_current_active_user
    ),  # cualquier usuario autenticado entra
    db: AsyncSession = Depends(get_db),
):
    """Delete a comment. Only its author or an admin can delete it."""
    # las mismas reglas que en PUT
    comment_repo = CommentRepository(db)
    comment = await _get_comment_of_post(comment_repo, post_id, comment_id)
    check_ownership(comment.user_id, current_user, "comment")

    # lo borra; FastAPI responde 204
    await comment_repo.delete(comment)

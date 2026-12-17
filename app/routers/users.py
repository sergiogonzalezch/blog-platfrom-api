# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

# sesión, las dependencies de auth y de paginación
from app.core.database import get_db
from app.dependencies.auth import get_current_active_user, require_role
from app.dependencies.pagination import PaginationParams
# modelo, repository y schemas de usuario
from app.models.user import User
from app.repositories.user_repository import UserRepository
# posts: el repository, el formato de listado y sus schemas
from app.repositories.post_repository import PostRepository
from app.routers.posts import _build_post_list_item
from app.schemas.post import PostListResponse, PostStatus
from app.schemas.user import UserResponse, UserUpdate

# todas las rutas de este archivo empiezan con /users
router = APIRouter(prefix="/users", tags=["Users"])


# GET /users/me: el perfil del dueño del token
@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_active_user)):
    # la dependency ya cargó al usuario; solo se devuelve
    return current_user


# PUT /users/me: el usuario edita su propio perfil
@router.put("/me", response_model=UserResponse)
async def update_me(
    body: UserUpdate,  # username y email, los dos opcionales
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    # solo los campos que el cliente mandó
    update_data = body.model_dump(exclude_unset=True)
    # body vacío: no hay nada que cambiar
    if not update_data:
        return current_user

    # el repository de usuarios con la sesión del request
    repo = UserRepository(db)

    # email nuevo que ya usa otra cuenta: 409
    if "email" in update_data:
        existing = await repo.get_by_email(update_data["email"])
        if existing and existing.id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already taken",
            )

    # lo mismo para el username
    if "username" in update_data:
        existing = await repo.get_by_username(update_data["username"])
        if existing and existing.id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already taken",
            )

    # aplica los cambios y devuelve el perfil actualizado
    updated = await repo.update(current_user, **update_data)
    return updated


# GET /users/me/posts: mis posts, borradores incluidos
@router.get("/me/posts", response_model=list[PostListResponse])
async def list_my_posts(
    status_filter: PostStatus | None = Query(None, alias="status"),  # ?status=draft o published; sin él, todos
    pagination: PaginationParams = Depends(),  # ?skip y ?limit
    current_user: User = Depends(get_current_active_user),  # solo los posts del dueño del token
    db: AsyncSession = Depends(get_db),
):
    # los posts del usuario autenticado, con el status que pida (o todos)
    repo = PostRepository(db)
    posts = await repo.get_all(
        skip=pagination.skip,
        limit=pagination.limit,
        status=status_filter,
        author_id=current_user.id,  # nunca los de otro autor
    )
    # el mismo formato ligero del listado público
    return [_build_post_list_item(p) for p in posts]


# GET /users: solo admin
@router.get("", response_model=list[UserResponse])
async def list_users(
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(require_role("admin")),  # require_role("admin") responde 403 a cualquier otro rol
    db: AsyncSession = Depends(get_db),
):
    # lista paginada de usuarios
    repo = UserRepository(db)
    users = await repo.get_all(skip=pagination.skip, limit=pagination.limit)
    return users  # UserResponse sin el hash de cada uno

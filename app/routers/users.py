# json para leer el perfil cacheado
import json

# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, Query, status

# Redis para el tipo de la dependency
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

# helpers de cache y la dependency de Redis
from app.core.cache import cache_delete, cache_get, cache_set

# sesión, las dependencies de auth y de paginación
from app.core.database import get_db
from app.core.redis import get_redis
from app.dependencies.auth import get_current_active_user, require_role
from app.dependencies.pagination import PaginationParams

# modelo, repository y schemas de usuario
from app.models.user import User

# posts: el repository, el formato de listado y sus schemas
from app.repositories.post_repository import PostRepository
from app.repositories.user_repository import UserRepository
from app.routers.posts import _build_post_list_item
from app.schemas.post import PostListResponse, PostStatus
from app.schemas.user import UserResponse, UserUpdate

# todas las rutas de este archivo empiezan con /users y todas exigen un usuario activo:
# la dependency del router corre antes de cada endpoint (sin token válido, 401), y los
# que necesitan el objeto User lo declaran igual; FastAPI no la ejecuta dos veces por
# request
router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Depends(get_current_active_user)],
)

# el perfil cambia poco: 10 minutos de vida
USER_PROFILE_CACHE_TTL = 600  # 10 minutos


# GET /users/me: el perfil del dueño del token, con cache por usuario
@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: User = Depends(
        get_current_active_user
    ),  # el token se valida siempre, con o sin cache
    redis: Redis = Depends(get_redis),
):
    """Get the profile of the authenticated user (cached for 10 minutes)."""
    # una key por usuario
    cache_key = f"user:{current_user.id}:profile"

    # cache hit: el perfil sale de Redis
    cached = await cache_get(redis, cache_key)
    if cached:
        return json.loads(cached)

    # cache miss: serializa el usuario y lo guarda con su TTL
    user_response = UserResponse.model_validate(current_user)
    await cache_set(
        redis, cache_key, user_response.model_dump_json(), USER_PROFILE_CACHE_TTL
    )

    # la primera respuesta sale del objeto cargado de la DB
    return user_response


# PUT /users/me: el usuario edita su propio perfil
@router.put("/me", response_model=UserResponse)
async def update_me(
    body: UserUpdate,  # username y email, los dos opcionales
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),  # para invalidar el perfil cacheado
):
    """
    Update the username and/or email of the authenticated user.

    Returns 409 if the new email or username belongs to another account.
    """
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

    # aplica los cambios
    updated = await repo.update(current_user, **update_data)

    # nuevo: el perfil cacheado ya no es válido
    await cache_delete(redis, f"user:{current_user.id}:profile")

    # responde con el perfil actualizado
    return updated


# GET /users/me/posts: mis posts, borradores incluidos
@router.get("/me/posts", response_model=list[PostListResponse])
async def list_my_posts(
    status_filter: PostStatus | None = Query(
        None, alias="status"
    ),  # ?status=draft o published; sin él, todos
    pagination: PaginationParams = Depends(),  # ?skip y ?limit
    current_user: User = Depends(
        get_current_active_user
    ),  # solo los posts del dueño del token
    db: AsyncSession = Depends(get_db),
):
    """
    List the posts of the authenticated user, drafts included.

    - **status**: `draft` or `published` (optional; without it, both)
    """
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
    current_user: User = Depends(
        require_role("admin")
    ),  # require_role("admin") responde 403 a cualquier otro rol
    db: AsyncSession = Depends(get_db),
):
    """List all users, paginated. Admin only."""
    # lista paginada de usuarios
    repo = UserRepository(db)
    users = await repo.get_all(skip=pagination.skip, limit=pagination.limit)
    return users  # UserResponse sin el hash de cada uno

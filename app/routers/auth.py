# router y Depends; el formulario OAuth2 de usuario y password
from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

# la sesión async
from sqlalchemy.ext.asyncio import AsyncSession

# sesión, dependency de usuario activo y el modelo
from app.core.database import get_db
from app.dependencies.auth import get_current_active_user
from app.models.user import User

# schemas de tokens y de usuario; el service con la lógica
from app.schemas.auth import RefreshRequest, TokenResponse
from app.schemas.user import UserCreate, UserResponse
from app.services.auth_service import AuthService

# todas las rutas de este archivo empiezan con /auth
router = APIRouter(prefix="/auth", tags=["auth"])


# POST /auth/register: 201 con el usuario (sin el hash)
# TODO: Add email verification on register
@router.post(
    "/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
async def register(
    user_data: UserCreate,  # el body se valida con UserCreate
    db: AsyncSession = Depends(get_db),
):
    """
    Register a new user with the `user` role.

    Returns 409 if the email or username is already taken. Limited to 3 registrations
    per hour per client.
    """
    # el service hace las validaciones y el hash
    service = AuthService(db)
    user = await service.register(user_data)
    return user  # UserResponse filtra lo que se muestra


# POST /auth/token: el login estándar de OAuth2 (lo usa el botón Authorize de Swagger)
@router.post("/token", response_model=TokenResponse)
async def login(
    # llega como formulario (username y password), no como JSON
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """
    Log in and get an access token and a refresh token.

    OAuth2 form (not JSON): **username** takes the email, plus **password**.
    Limited to 5 attempts every 5 minutes per client.
    """
    # OAuth2 llama username al campo; aquí lleva el email
    service = AuthService(db)
    tokens = await service.login(
        email=form_data.username,
        # el password en texto plano, solo para verificarlo
        password=form_data.password,
    )
    # access_token, refresh_token y token_type
    return tokens


# POST /auth/refresh: cambia un refresh token por un par nuevo
@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    body: RefreshRequest,  # {"refresh_token": "..."}
    db: AsyncSession = Depends(get_db),
):
    """
    Exchange a refresh token for a new token pair.

    The refresh token sent is revoked (rotation): each one works only once.
    """
    # el service revoca el viejo y emite el nuevo
    service = AuthService(db)
    tokens = await service.refresh(body.refresh_token)
    return tokens


# POST /auth/logout: requiere estar logueado
@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    body: RefreshRequest,  # el refresh token a revocar
    current_user: User = Depends(
        get_current_active_user
    ),  # sin access token válido, 401
    db: AsyncSession = Depends(get_db),
):
    """
    Log out by revoking the given refresh token. Requires an access token.

    The access token keeps working until it expires (30 minutes by default).
    """
    # revoca el refresh y confirma
    service = AuthService(db)
    await service.logout(body.refresh_token)
    return {"message": "Logged out successfully"}

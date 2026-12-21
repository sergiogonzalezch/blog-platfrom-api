# piezas de FastAPI; OAuth2PasswordBearer lee el header Authorization: Bearer
# jwt para atrapar sus errores; AsyncSession para la sesión
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

# la sesión, el decodificador de tokens y el modelo User
from app.core.database import get_db
from app.core.security import decode_token
from app.models.user import User

# tokenUrl le dice a Swagger dónde está el login; sin token responde 401 solo
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")
oauth2_scheme_optional = OAuth2PasswordBearer(
    tokenUrl="/auth/token", auto_error=False
)  # auto_error=False: sin token devuelve None en vez de 401


# la dependency base: del token al User
async def get_current_user(
    token: str = Depends(oauth2_scheme),  # el string del token, sin el "Bearer "
    db: AsyncSession = Depends(get_db),
) -> User:
    # el mismo 401 para cualquier falla: no le da pistas al atacante
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # decodifica y lee el id (sub) y el tipo
    try:
        payload = decode_token(token)
        user_id_str: str | None = payload.get("sub")
        token_type: str | None = payload.get("type")

        # sin sub, el token no sirve
        if user_id_str is None:
            raise credentials_exception
        # un refresh token no abre endpoints
        if token_type != "access":
            raise credentials_exception

        # sub viaja como texto; aquí vuelve a int
        user_id = int(user_id_str)
    # firma mala, token expirado o sub que no es número: 401
    except (jwt.InvalidTokenError, ValueError):
        # from None: el 401 no arrastra el detalle interno del JWT
        raise credentials_exception from None

    # busca al usuario; si lo borraron, el token ya no vale
    user = await db.get(User, user_id)
    if user is None:
        raise credentials_exception

    # el endpoint recibe el objeto User
    return user


# se encadena sobre get_current_user
async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    # cuenta desactivada: 403 aunque el token sea válido
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )
    # el usuario activo
    return current_user


# dependency factory: recibe los roles y devuelve una dependency
def require_role(*allowed_roles: str):
    # la dependency real, que FastAPI ejecuta en cada request
    async def role_checker(
        current_user: User = Depends(get_current_active_user),
    ) -> User:
        # el enum de rol es str: se compara directo con "admin" o "editor"
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                # .value muestra "user" en vez de "UserRole.USER"
                detail=(
                    f"Role '{current_user.role.value}' does not have permission. "
                    f"Required: {', '.join(allowed_roles)}"
                ),
            )
        # pasa el chequeo: el endpoint recibe al usuario
        return current_user

    # devuelve la función, no la ejecuta
    return role_checker


# para endpoints que funcionan con o sin login
async def get_optional_user(
    token: str | None = Depends(oauth2_scheme_optional),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    # sin token: anónimo, no es error
    if token is None:
        return None

    # la misma lectura del token que get_current_user
    try:
        payload = decode_token(token)
        user_id_str = payload.get("sub")
        token_type = payload.get("type")

        # token sin sub o de tipo refresh: anónimo
        if user_id_str is None or token_type != "access":
            return None

        # sub de texto a int
        user_id = int(user_id_str)
    # token inválido: anónimo en vez de 401
    except (jwt.InvalidTokenError, ValueError):
        return None

    # el User, o None si ya no existe
    user = await db.get(User, user_id)
    return user

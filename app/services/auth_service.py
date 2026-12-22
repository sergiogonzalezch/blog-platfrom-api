# datetime, timedelta y timezone para la expiración del refresh token
from datetime import UTC, datetime, timedelta

# errores HTTP; select para buscar tokens; la sesión async
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# settings para los días de vida del refresh token
from app.core.config import settings

# las funciones de bajo nivel de security.py
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

# modelos, el repository de usuarios y el schema de registro
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate


# la lógica de auth; los routers solo la llaman
class AuthService:
    # guarda la sesión y crea el repository de usuarios
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repo = UserRepository(db)

    # fecha de expiración para la tabla refresh_tokens
    def _refresh_expires_at(self) -> datetime:
        # ahora en UTC más los días de vida del refresh token
        expires = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
        # sin zona horaria: la columna es TIMESTAMP WITHOUT TIME ZONE y asyncpg rechaza
        # un datetime con zona
        return expires.replace(tzinfo=None)

    # registro: valida duplicados, hashea y crea
    async def register(self, user_data: UserCreate) -> User:
        # email repetido: 409
        existing_email = await self.user_repo.get_by_email(user_data.email)
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )

        # username repetido: 409
        existing_username = await self.user_repo.get_by_username(user_data.username)
        if existing_username:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already taken",
            )

        # nunca se guarda el password en texto plano
        hashed = hash_password(user_data.password)
        # crea el usuario con rol user (el default)
        user = await self.user_repo.create(
            email=user_data.email,
            username=user_data.username,
            hashed_password=hashed,
        )
        # el router lo devuelve con UserResponse (sin el hash)
        return user

    # login: credenciales -> par de tokens
    async def login(self, email: str, password: str) -> dict:
        # el login es por email
        user = await self.user_repo.get_by_email(email)

        # email que no existe o password incorrecto: el mismo 401, sin decir cuál falló
        if not user or not verify_password(password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # la cuenta tiene que estar activa
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated",
            )

        # sub (el id como texto) y el rol viajan dentro de los dos tokens
        token_data = {"sub": str(user.id), "role": user.role}
        access_token = create_access_token(token_data)
        # el refresh lleva su propio jti
        refresh_token = create_refresh_token(token_data)

        # guarda el refresh en la base para poder revocarlo
        db_refresh = RefreshToken(
            token=refresh_token,
            user_id=user.id,
            expires_at=self._refresh_expires_at(),  # la misma vida que el exp del JWT
        )
        # agrega y guarda
        self.db.add(db_refresh)
        await self.db.commit()

        # la respuesta que espera TokenResponse
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    # refresh con rotación: el token usado se revoca y se emite uno nuevo
    async def refresh(self, refresh_token_str: str) -> dict:
        # firma y expiración; cualquier falla es 401
        try:
            payload = decode_token(refresh_token_str)
        except Exception:
            # from None: el 401 no arrastra el detalle interno del JWT
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            ) from None

        # un access token no sirve para renovar
        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token is not a refresh token",
            )

        # busca el token en la base y que no esté revocado
        result = await self.db.execute(
            select(RefreshToken).where(
                # el string completo del JWT
                RefreshToken.token == refresh_token_str,
                # .is_(False) genera WHERE revoked IS false; "not columna" lo
                # evaluaría Python y la consulta quedaría WHERE false
                RefreshToken.revoked.is_(False),
            )
        )
        # el registro o None
        db_token = result.scalar_one_or_none()

        # no existe o ya se usó: 401
        if not db_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token not found or revoked",
            )

        # rotación: el refresh vale REFRESH_TOKEN_EXPIRE_DAYS (7) para no pedir login
        # cada 30 minutos, pero se revoca al usarlo: un refresh robado sirve a lo sumo
        # una vez, y quien lo use primero deja inválida la copia del otro
        db_token.revoked = True
        await self.db.commit()

        # carga al dueño del token
        # sub puede faltar en un token mal formado: 401 en vez de un 500 en int()
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )
        user = await self.user_repo.get_by_id(int(user_id))

        # usuario borrado o desactivado: no hay tokens nuevos
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or deactivated",
            )

        # emite un par nuevo con los datos actuales del usuario
        token_data = {"sub": str(user.id), "role": user.role}
        new_access = create_access_token(token_data)
        new_refresh = create_refresh_token(token_data)

        # guarda el refresh nuevo, igual que en login
        new_db_refresh = RefreshToken(
            token=new_refresh,
            user_id=user.id,
            expires_at=self._refresh_expires_at(),  # vida completa desde ahora
        )
        # agrega y guarda
        self.db.add(new_db_refresh)
        await self.db.commit()

        # el par nuevo
        return {
            "access_token": new_access,
            "refresh_token": new_refresh,
            "token_type": "bearer",
        }

    # logout: revoca el refresh token si existe y sigue vivo
    async def logout(self, refresh_token_str: str) -> None:
        # busca el token no revocado
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token == refresh_token_str,  # el string completo del JWT
                RefreshToken.revoked.is_(False),
            )
        )
        # el registro o None
        db_token = result.scalar_one_or_none()

        # si existe, lo revoca; si no, no hace nada (logout idempotente)
        if db_token:
            db_token.revoked = True
            await self.db.commit()

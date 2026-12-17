# datetime y timedelta para la expiración; uuid4 para el id único del refresh token
from datetime import datetime, timedelta, timezone
from uuid import uuid4

# PyJWT firma y lee los tokens; pwdlib hashea passwords con bcrypt
import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

# la clave, el algoritmo y las expiraciones salen de settings
from app.core.config import settings

# el hasher de la app: solo bcrypt
pwd_context = PasswordHash((BcryptHasher(),))


# password en texto plano -> hash con salt incluido
def hash_password(password: str) -> str:
    return pwd_context.hash(password)


# compara el password recibido contra el hash guardado
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


# access token: vida corta, se manda en cada request
def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    # copia el dict para no modificar el del que llama
    to_encode = data.copy()
    # expira en lo que diga expires_delta o, si no, en ACCESS_TOKEN_EXPIRE_MINUTES
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    # exp lo valida PyJWT solo; type distingue access de refresh
    to_encode.update({"exp": expire, "type": "access"})
    # firma con SECRET_KEY: sin la clave, nadie puede fabricar uno válido
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


# refresh token: vida larga, solo sirve para pedir tokens nuevos
def create_refresh_token(data: dict, expires_delta: timedelta | None = None) -> str:
    # copia el dict para no modificar el del que llama
    to_encode = data.copy()
    # expira en REFRESH_TOKEN_EXPIRE_DAYS
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(days=settings.refresh_token_expire_days)
    )
    # jti: id aleatorio, así dos refresh del mismo segundo nunca son el mismo string
    to_encode.update({"exp": expire, "type": "refresh", "jti": uuid4().hex})
    # firma con la misma clave
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


# verifica firma y expiración; si algo falla, lanza jwt.InvalidTokenError
def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])

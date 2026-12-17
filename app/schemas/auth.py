# BaseModel para los schemas; Field para validar
from pydantic import BaseModel, Field


# lo que devuelve el login (y el refresh)
class TokenResponse(BaseModel):
    # el token para cada request y el token para renovarlo
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # el tipo que espera el header Authorization: Bearer


# el body de /auth/refresh y /auth/logout
class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)  # no acepta un string vacío

# datetime y StrEnum de la librería estándar; las piezas de Pydantic
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


# los roles como texto: así viajan en el JSON ("admin")
class UserRole(StrEnum):
    ADMIN = "admin"
    EDITOR = "editor"
    USER = "user"


# registro: lo que manda el cliente en la cápsula 05
class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=255)  # validación mínima de largo
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(
        min_length=8, max_length=128
    )  # el password en texto plano solo vive en el request; se hashea antes de guardar


# edición de perfil: todo opcional
class UserUpdate(BaseModel):
    username: str | None = Field(
        None, min_length=3, max_length=100
    )  # None significa "no lo cambies"
    email: str | None = Field(None, min_length=5, max_length=255)


# lo que la API muestra de un usuario: nunca el hash del password
class UserResponse(BaseModel):
    # lee los atributos del objeto User de SQLAlchemy
    model_config = ConfigDict(from_attributes=True)

    # identidad del usuario
    id: int
    email: str
    username: str
    role: UserRole  # el rol se valida contra el enum
    is_active: bool  # si la cuenta está activa
    created_at: datetime

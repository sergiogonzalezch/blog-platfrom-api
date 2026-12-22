# datetime para las fechas; las piezas de Pydantic
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# crear: solo el texto; el post viene en la URL
class CommentCreate(BaseModel):
    content: str = Field(
        min_length=1,
        max_length=2000,  # ni vacío ni más de 2000 caracteres
        description="The text of the comment",
        examples=["Great post, thanks for sharing!"],
    )


# editar: las mismas reglas
class CommentUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


# lo que la API devuelve de un comentario
class CommentResponse(BaseModel):
    # lee los atributos del objeto SQLAlchemy
    model_config = ConfigDict(from_attributes=True)

    # los campos que vienen directo de la tabla comments
    id: int
    content: str
    post_id: int
    user_id: int
    author_name: str | None = (
        None  # no está en la tabla: lo arma el router desde la relación author
    )
    # fechas de creación y última edición
    created_at: datetime
    updated_at: datetime

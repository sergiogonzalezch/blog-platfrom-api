# datetime y Enum de la librería estándar; las piezas de Pydantic
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


# los dos estados del post, como texto en el JSON
class PostStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


# crear un post: lo que manda el cliente
class PostCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)  # título entre 3 y 200 caracteres
    content: str = Field(min_length=10)  # contenido de al menos 10 caracteres
    status: PostStatus = PostStatus.DRAFT  # si no lo manda, nace como borrador
    category_id: int | None = None  # categoría opcional
    tag_ids: list[int] = Field(default_factory=list)  # lista vacía por default; default_factory crea una lista nueva en cada request
    author_id: int = Field(gt=0)  # temporal: en la cápsula 05 sale del JWT


# editar: todo opcional; solo cambia lo que el cliente manda
class PostUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=200)  # mismas reglas que al crear, pero opcionales
    content: str | None = Field(None, min_length=10)
    status: PostStatus | None = None
    category_id: int | None = None
    tag_ids: list[int] | None = None  # None: no tocar los tags; [] los quitaría todos


# el detalle completo de un post
class PostResponse(BaseModel):
    # lee los atributos del objeto SQLAlchemy
    model_config = ConfigDict(from_attributes=True)

    # campos que vienen directo de la tabla posts
    id: int
    title: str
    content: str
    status: PostStatus
    author_id: int
    author_name: str | None = None  # lo arma el router desde post.author
    category_id: int | None
    category_name: str | None = None  # lo arma el router desde post.category
    tags: list[str] = Field(default_factory=list)  # solo los nombres de los tags
    comment_count: int = 0  # cuántos comentarios tiene
    # fechas de creación y última edición
    created_at: datetime
    updated_at: datetime


# la versión ligera para listados: sin content
class PostListResponse(BaseModel):
    # lee los atributos del objeto SQLAlchemy
    model_config = ConfigDict(from_attributes=True)

    # lo mínimo para pintar una tarjeta de post
    id: int
    title: str
    status: PostStatus
    author_id: int
    author_name: str | None = None  # los mismos campos armados por el router
    category_name: str | None = None
    tags: list[str] = Field(default_factory=list)
    comment_count: int = 0
    # solo la fecha de creación
    created_at: datetime

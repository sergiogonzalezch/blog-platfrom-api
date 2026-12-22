# datetime y StrEnum de la librería estándar; las piezas de Pydantic
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


# los dos estados del post, como texto en el JSON
class PostStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"


# crear un post: el author_id ya no viene en el body
class PostCreate(BaseModel):
    # la misma línea valida (422 si no cumple) y documenta en Swagger
    title: str = Field(
        min_length=3,
        max_length=200,  # el mismo límite que la columna String(200)
        description="The title of the blog post",
        examples=["Introduction to FastAPI"],  # lo que Swagger precarga en Try it out
    )
    content: str = Field(
        min_length=10,  # contenido de al menos 10 caracteres
        max_length=50_000,  # ~10,000 palabras: nadie manda 10 MB por accidente
        description="The full content of the blog post in plain text or markdown",
        examples=["FastAPI is a modern Python web framework..."],
    )
    status: PostStatus = Field(
        default=PostStatus.DRAFT,  # si no lo manda, nace como borrador
        description="Post status: draft (only the author and admins see it) or "
        "published (visible to all)",
        examples=["published"],
    )
    category_id: int | None = Field(
        None,
        gt=0,  # un id cero o negativo nunca existe: 422 sin ir a la base
        description="ID of the category this post belongs to",
        examples=[1],
    )
    tag_ids: list[int] = Field(
        default_factory=list,  # una lista nueva por instancia, nunca compartida
        description="List of tag IDs to associate with the post",
        examples=[[1, 3]],
    )


# editar: todo opcional; solo cambia lo que el cliente manda
class PostUpdate(BaseModel):
    title: str | None = Field(
        None, min_length=3, max_length=200
    )  # mismas reglas que al crear, pero opcionales
    content: str | None = Field(None, min_length=10, max_length=50_000)
    status: PostStatus | None = None
    category_id: int | None = Field(None, gt=0)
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

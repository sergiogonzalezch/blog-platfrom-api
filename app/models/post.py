"""
Modelo Post con status y relaciones completas.
"""

# enum para el status; datetime para published_at
import enum
from datetime import datetime

# tipos de columna, ForeignKey y func
from sqlalchemy import String, Text, ForeignKey, func
# las herramientas para declarar columnas y relaciones
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Base, el mixin de timestamps y la tabla intermedia de tags
from app.core.database import Base, TimestampMixin
from app.models.tag import post_tags


# los dos estados posibles de un post
class PostStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


# Post recibe created_at y updated_at del mixin
class Post(TimestampMixin, Base):
    __tablename__ = "posts"

    # id autoincremental como primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    # título de hasta 200 caracteres
    title: Mapped[str] = mapped_column(String(200))
    # slug único con índice: se usa en las URLs
    slug: Mapped[str] = mapped_column(
        String(200), unique=True, index=True,
    )
    # Text: sin límite de largo para el cuerpo del post
    content: Mapped[str] = mapped_column(Text)
    # resumen opcional para los listados
    excerpt: Mapped[str | None] = mapped_column(
        String(500), nullable=True,
    )
    # todo post nace como borrador
    status: Mapped[PostStatus] = mapped_column(
        default=PostStatus.DRAFT,
    )
    # se llena solo al publicar
    published_at: Mapped[datetime | None] = mapped_column(nullable=True)

    # Llaves foráneas
    # el autor es obligatorio; si se borra el usuario, se borran sus posts
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    # la categoría es opcional; si se borra, el post queda sin categoría
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relaciones
    # el objeto User del autor (el otro lado es User.posts)
    author: Mapped["User"] = relationship(
        back_populates="posts",
        lazy="selectin",
    )
    # la categoría, o None
    category: Mapped["Category | None"] = relationship(
        back_populates="posts",
        lazy="selectin",
    )
    # many-to-many con Tag a través de post_tags
    tags: Mapped[list["Tag"]] = relationship(
        secondary=post_tags,
        back_populates="posts",
        lazy="selectin",
    )
    # delete-orphan: al borrar el post, SQLAlchemy borra sus comentarios
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="post",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    # cómo se ve el objeto al imprimirlo
    def __repr__(self) -> str:
        return f"Post(id={self.id}, title={self.title!r}, status={self.status.value})"
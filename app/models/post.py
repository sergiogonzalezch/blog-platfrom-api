"""
Modelo Post con status y relaciones completas.
"""

# enum para el status; datetime para published_at
import enum
from datetime import datetime
from typing import TYPE_CHECKING

# tipos de columna, ForeignKey e Index para los índices de __table_args__
from sqlalchemy import ForeignKey, Index, String, Text

# las herramientas para declarar columnas y relaciones
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Base, el mixin de timestamps y la tabla intermedia de tags
from app.core.database import Base, TimestampMixin
from app.models.tag import post_tags

# solo para los type checkers: SQLAlchemy resuelve los nombres al correr
# y un import real entre modelos sería circular
if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.comment import Comment
    from app.models.tag import Tag
    from app.models.user import User


# los dos estados posibles de un post
class PostStatus(enum.StrEnum):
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
        String(200),
        unique=True,
        index=True,
    )
    # Text: sin límite de largo para el cuerpo del post
    content: Mapped[str] = mapped_column(Text)
    # resumen opcional para los listados
    excerpt: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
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

    # Relaciones: carga lazy por default; los repositories las piden con selectinload
    # (en async, tocar una relación sin cargar lanza MissingGreenlet)
    # el objeto User del autor (el otro lado es User.posts)
    author: Mapped["User"] = relationship(
        back_populates="posts",
    )
    # la categoría, o None
    category: Mapped["Category | None"] = relationship(
        back_populates="posts",
    )
    # many-to-many con Tag a través de post_tags
    tags: Mapped[list["Tag"]] = relationship(
        secondary=post_tags,
        back_populates="posts",
    )
    # delete-orphan: al borrar el post, SQLAlchemy borra sus comentarios
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
    )

    # índices en las columnas que aparecen en WHERE, ORDER BY y JOIN
    __table_args__ = (
        # las FK: PostgreSQL no les crea índice solo, y los JOIN y los filtros las usan
        Index("ix_posts_author_id", "author_id"),
        Index("ix_posts_category_id", "category_id"),
        # "publicados, más recientes primero"; también sirve para filtrar solo por
        # status
        Index("ix_posts_status_created_at", "status", "created_at"),
    )

    # cómo se ve el objeto al imprimirlo
    def __repr__(self) -> str:
        return f"Post(id={self.id}, title={self.title!r}, status={self.status.value})"

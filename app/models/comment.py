"""
Modelo Comment.
"""

# Text para el contenido, ForeignKey para las dos relaciones e Index para sus índices
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Text

# las herramientas para declarar columnas y relaciones
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Base registra la tabla; el mixin agrega los timestamps
from app.core.database import Base, TimestampMixin

# solo para los type checkers: SQLAlchemy resuelve los nombres al correr
# y un import real entre modelos sería circular
if TYPE_CHECKING:
    from app.models.post import Post
    from app.models.user import User


# un comentario es una fila de la tabla comments
class Comment(TimestampMixin, Base):
    __tablename__ = "comments"

    # id autoincremental y el texto del comentario
    id: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[str] = mapped_column(Text)

    # Llaves foráneas
    # el post al que pertenece; si se borra el post, se borra el comentario
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"),
    )
    # quién lo escribió; si se borra el usuario, se borra el comentario
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
    )

    # Relaciones: lazy por default; el repository carga el autor con selectinload
    # el objeto Post (el otro lado es Post.comments)
    post: Mapped["Post"] = relationship(
        back_populates="comments",
    )
    # el objeto User del autor, usando la FK user_id (el otro lado es User.comments)
    author: Mapped["User"] = relationship(
        back_populates="comments",
    )

    # las dos FK: listar comentarios de un post y de un usuario (y el borrado en
    # cascada)
    __table_args__ = (
        Index("ix_comments_post_id", "post_id"),
        Index("ix_comments_user_id", "user_id"),
    )

    # cómo se ve el objeto al imprimirlo
    def __repr__(self) -> str:
        return f"Comment(id={self.id}, post_id={self.post_id}, user_id={self.user_id})"

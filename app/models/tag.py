"""
Modelo Tag y tabla de asociación post_tags.
"""

# datetime para created_at
from datetime import datetime
from typing import TYPE_CHECKING

# Column y Table para la tabla intermedia; el resto para las columnas
from sqlalchemy import Column, ForeignKey, String, Table, func

# las herramientas para declarar columnas y relaciones
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Base guarda el metadata donde se registra la tabla
from app.core.database import Base

# solo para los type checkers: SQLAlchemy resuelve los nombres al correr
# y un import real entre modelos sería circular
if TYPE_CHECKING:
    from app.models.post import Post

# tabla intermedia sin clase: solo une un post con un tag
post_tags = Table(
    "post_tags",
    # se registra en el mismo metadata que los modelos, así Alembic la ve
    Base.metadata,
    # las dos FKs juntas son la primary key: el mismo par no se repite
    Column("post_id", ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


# el modelo de los tags
class Tag(Base):
    __tablename__ = "tags"

    # id autoincremental como primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    # nombre visible, sin repetidos
    name: Mapped[str] = mapped_column(
        String(50),
        unique=True,
    )
    # versión para URL, única y con índice
    slug: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        index=True,
    )
    # fecha de creación, la pone PostgreSQL
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Relaciones
    # many-to-many: secondary dice que la relación pasa por post_tags
    posts: Mapped[list["Post"]] = relationship(
        secondary=post_tags,
        back_populates="tags",
    )

    # cómo se ve el objeto al imprimirlo
    def __repr__(self) -> str:
        return f"Tag(id={self.id}, name={self.name!r})"

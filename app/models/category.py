"""
Modelo Category para organizar posts.
"""

# datetime para created_at; String, Text y func para las columnas
from datetime import datetime

from sqlalchemy import String, Text, func
# las herramientas para declarar columnas y relaciones
from sqlalchemy.orm import Mapped, mapped_column, relationship

# solo Base: esta tabla no usa el mixin de timestamps
from app.core.database import Base


# un modelo = una tabla; __tablename__ es su nombre en PostgreSQL
class Category(Base):
    __tablename__ = "categories"

    # id autoincremental como primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    # nombre visible, sin repetidos
    name: Mapped[str] = mapped_column(
        String(100), unique=True,
    )
    # versión para URL ("web-development"), única y con índice
    slug: Mapped[str] = mapped_column(
        String(100), unique=True, index=True,
    )
    # opcional: str
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # solo fecha de creación, la pone PostgreSQL
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Relaciones
    # los posts de esta categoría (el otro lado es Post.category)
    posts: Mapped[list["Post"]] = relationship(
        back_populates="category",
        lazy="selectin",
    )

    # cómo se ve el objeto al imprimirlo
    def __repr__(self) -> str:
        return f"Category(id={self.id}, name={self.name!r})"
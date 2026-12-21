"""
Modelo User con roles para RBAC.
"""

# enum: la librería estándar para definir los roles como valores fijos
import enum
from typing import TYPE_CHECKING

# tipos de columna y las herramientas para declarar columnas y relaciones
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Base registra la tabla; TimestampMixin agrega created_at y updated_at
from app.core.database import Base, TimestampMixin

# solo para los type checkers: SQLAlchemy resuelve los nombres al correr
# y un import real entre modelos sería circular
if TYPE_CHECKING:
    from app.models.comment import Comment
    from app.models.post import Post
    from app.models.refresh_token import RefreshToken


# los tres roles del RBAC; heredar de str permite compararlos con texto ("admin")
class UserRole(enum.StrEnum):
    ADMIN = "admin"
    EDITOR = "editor"
    USER = "user"


# el mixin va primero para que sus columnas se sumen a las del modelo
class User(TimestampMixin, Base):
    # el nombre de la tabla en PostgreSQL
    __tablename__ = "users"

    # id autoincremental como primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    # email único con índice: el login busca por aquí
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
    )
    # username único con índice
    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        index=True,
    )
    # solo el hash, nunca el password en texto plano
    hashed_password: Mapped[str] = mapped_column(String(255))
    # cada usuario nuevo nace con el rol USER
    role: Mapped[UserRole] = mapped_column(
        default=UserRole.USER,
    )
    # desactivar a un usuario sin borrarlo
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    # Relaciones
    # los posts que escribió este usuario (el otro lado es Post.author)
    posts: Mapped[list["Post"]] = relationship(
        back_populates="author",
    )
    # sus comentarios (el otro lado es Comment.author)
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="author",
    )
    # sus refresh tokens (el otro lado es RefreshToken.user)
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user",
    )

    # cómo se ve el objeto al imprimirlo en logs o en la terminal
    def __repr__(self) -> str:
        return f"User(id={self.id}, username={self.username!r}, role={self.role.value})"

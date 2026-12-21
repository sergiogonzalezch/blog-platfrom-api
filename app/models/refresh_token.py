"""
Modelo RefreshToken para manejo de sesiones.
"""

# datetime para las fechas de expiración y creación
from datetime import datetime
from typing import TYPE_CHECKING

# tipos de columna, ForeignKey y func
from sqlalchemy import Boolean, ForeignKey, String, func

# las herramientas para declarar columnas y relaciones
from sqlalchemy.orm import Mapped, mapped_column, relationship

# solo Base: tiene su propio created_at
from app.core.database import Base

# solo para los type checkers: SQLAlchemy resuelve los nombres al correr
# y un import real entre modelos sería circular
if TYPE_CHECKING:
    from app.models.user import User


# un refresh token emitido es una fila; así se puede revocar
class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    # id autoincremental como primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    # el JWT completo, único y con índice: se busca por aquí al renovar
    token: Mapped[str] = mapped_column(
        String(500),
        unique=True,
        index=True,
    )
    # el dueño del token; si se borra el usuario, se borran sus tokens
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    # sin mapped_column: SQLAlchemy deduce una columna obligatoria de tipo fecha
    expires_at: Mapped[datetime]
    # True después del logout o de la rotación
    revoked: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )
    # fecha de creación, la pone PostgreSQL
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Relaciones
    # el objeto User dueño (el otro lado es User.refresh_tokens)
    user: Mapped["User"] = relationship(
        back_populates="refresh_tokens",
    )

    # cómo se ve el objeto al imprimirlo
    def __repr__(self) -> str:
        return (
            f"RefreshToken(id={self.id}, user_id={self.user_id}, "
            f"revoked={self.revoked})"
        )

# select para las queries; AsyncSession para la sesión
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# el modelo User y la base con el CRUD genérico
from app.models.user import User
from app.repositories.base import BaseRepository


# todo el acceso a la tabla users pasa por aquí
class UserRepository(BaseRepository[User]):
    # get_by_id, get_all (los más nuevos primero), save y delete vienen heredados
    def __init__(self, db: AsyncSession):
        super().__init__(User, db, order_by=User.created_at.desc())

    # busca por email: lo usan el login y el registro
    async def get_by_email(self, email: str) -> User | None:
        result = await self.db.execute(select(User).where(User.email == email))
        # el objeto o None
        return result.scalar_one_or_none()

    # busca por username: lo usa el registro para el 409
    async def get_by_username(self, username: str) -> User | None:
        result = await self.db.execute(select(User).where(User.username == username))
        # el objeto o None
        return result.scalar_one_or_none()

    # crea un usuario con el password ya hasheado
    async def create(
        self,
        email: str,
        username: str,
        hashed_password: str,
        role: str = "user",  # todo registro nuevo es user
    ) -> User:
        return await self.save(
            User(
                email=email,
                username=username,
                hashed_password=hashed_password,
                role=role,
            ),
            conflict_detail="Email or username already registered",
        )

    # actualiza solo los campos que llegaron con valor
    async def update(self, user: User, **kwargs) -> User:
        # setattr cambia el atributo por su nombre (username, email...)
        for key, value in kwargs.items():
            if value is not None:
                setattr(user, key, value)
        # guarda y recarga; un email o username que otro tomó a la vez: 409
        await self.commit_or_conflict("Email or username already taken")
        await self.db.refresh(user)
        return user

# select para las queries; AsyncSession para la sesión
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# el modelo User
from app.models.user import User


# todo el acceso a la tabla users pasa por aquí
class UserRepository:
    # recibe la sesión del request
    def __init__(self, db: AsyncSession):
        self.db = db

    # busca por primary key
    async def get_by_id(self, user_id: int) -> User | None:
        return await self.db.get(User, user_id)

    # busca por email: lo usan el login y el registro
    async def get_by_email(self, email: str) -> User | None:
        result = await self.db.execute(
            select(User).where(User.email == email)
        )
        # el objeto o None
        return result.scalar_one_or_none()

    # busca por username: lo usa el registro para el 409
    async def get_by_username(self, username: str) -> User | None:
        result = await self.db.execute(
            select(User).where(User.username == username)
        )
        # el objeto o None
        return result.scalar_one_or_none()

    # lista paginada, los más nuevos primero
    async def get_all(self, skip: int = 0, limit: int = 50) -> list[User]:
        result = await self.db.execute(
            select(User).order_by(User.created_at.desc()).offset(skip).limit(limit)
        )
        # los objetos User
        return list(result.scalars().all())

    # crea un usuario con el password ya hasheado
    async def create(
        self,
        email: str,
        username: str,
        hashed_password: str,
        role: str = "user",  # todo registro nuevo es user
    ) -> User:
        # arma el objeto
        user = User(
            email=email,
            username=username,
            hashed_password=hashed_password,
            role=role,
        )
        # agrega, guarda y recarga para traer id y created_at
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    # actualiza solo los campos que llegaron con valor
    async def update(self, user: User, **kwargs) -> User:
        # setattr cambia el atributo por su nombre (username, email...)
        for key, value in kwargs.items():
            if value is not None:
                setattr(user, key, value)
        # guarda y recarga
        await self.db.commit()
        await self.db.refresh(user)
        return user

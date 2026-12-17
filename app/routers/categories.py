# piezas de FastAPI: router, Depends, errores HTTP y códigos de status
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

# la sesión por request, el repository y los schemas
from app.core.database import get_db
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreate, CategoryResponse

# todas las rutas de este archivo empiezan con /categories
router = APIRouter(prefix="/categories", tags=["Categories"])


# GET /categories: lista pública
@router.get("", response_model=list[CategoryResponse])
async def list_categories(db: AsyncSession = Depends(get_db)):
    # el repository recibe la sesión del request
    repo = CategoryRepository(db)
    categories = await repo.get_all()
    # FastAPI convierte cada Category con CategoryResponse
    return categories


# POST /categories: 201 si se crea
@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryCreate,  # el body se valida con CategoryCreate
    db: AsyncSession = Depends(get_db),
):
    repo = CategoryRepository(db)

    # nombre repetido: 409 en vez de un error de integridad de la base
    existing = await repo.get_by_name(body.name)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Category '{body.name}' already exists",
        )

    # crea la categoría (el slug lo calcula el repository)
    category = await repo.create(name=body.name, description=body.description)
    return category

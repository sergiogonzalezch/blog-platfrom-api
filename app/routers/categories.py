# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

# sesión, la factory de roles y el modelo
from app.core.database import get_db
from app.dependencies.auth import require_role
from app.models.user import User

# repository y schemas de categorías
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreate, CategoryResponse

# todas las rutas de este archivo empiezan con /categories
router = APIRouter(prefix="/categories", tags=["categories"])


# GET /categories: sigue público
@router.get("", response_model=list[CategoryResponse])
async def list_categories(db: AsyncSession = Depends(get_db)):
    """List all categories."""
    # el repository recibe la sesión del request
    repo = CategoryRepository(db)
    categories = await repo.get_all()
    # FastAPI convierte cada Category con CategoryResponse
    return categories


# POST /categories: solo admin
@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryCreate,
    current_user: User = Depends(require_role("admin")),  # editor y user reciben 403
    db: AsyncSession = Depends(get_db),
):
    """Create a category. Admin only; 409 if the name exists."""
    # el repository recibe la sesión del request
    repo = CategoryRepository(db)

    # nombre repetido: 409
    existing = await repo.get_by_name(body.name)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Category '{body.name}' already exists",
        )

    # crea la categoría (el slug lo calcula el repository)
    category = await repo.create(name=body.name, description=body.description)
    return category

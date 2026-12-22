# piezas de FastAPI y la sesión async
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

# sesión, la factory de roles y el modelo
from app.core.database import get_db
from app.dependencies.auth import require_role
from app.models.user import User

# repository y schemas de tags
from app.repositories.tag_repository import TagRepository
from app.schemas.tag import TagCreate, TagResponse

# todas las rutas de este archivo empiezan con /tags
router = APIRouter(prefix="/tags", tags=["tags"])


# GET /tags: sigue público
@router.get("", response_model=list[TagResponse])
async def list_tags(db: AsyncSession = Depends(get_db)):
    """List all tags."""
    # el repository recibe la sesión del request
    repo = TagRepository(db)
    tags = await repo.get_all()
    # FastAPI convierte cada Tag con TagResponse
    return tags


# POST /tags: admin o editor
@router.post("", response_model=TagResponse, status_code=status.HTTP_201_CREATED)
async def create_tag(
    body: TagCreate,
    current_user: User = Depends(require_role("admin", "editor")),  # user recibe 403
    db: AsyncSession = Depends(get_db),
):
    """Create a tag. Requires the admin or editor role; 409 if the name exists."""
    # el repository recibe la sesión del request
    repo = TagRepository(db)

    # nombre repetido: 409
    existing = await repo.get_by_name(body.name)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Tag '{body.name}' already exists",
        )

    # crea el tag (el slug lo calcula el repository)
    tag = await repo.create(name=body.name)
    return tag

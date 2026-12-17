# piezas de FastAPI: router, Depends, errores HTTP y códigos de status
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

# la sesión por request, el repository y los schemas
from app.core.database import get_db
from app.repositories.tag_repository import TagRepository
from app.schemas.tag import TagCreate, TagResponse

# todas las rutas de este archivo empiezan con /tags
router = APIRouter(prefix="/tags", tags=["Tags"])


# GET /tags: lista pública
@router.get("", response_model=list[TagResponse])
async def list_tags(db: AsyncSession = Depends(get_db)):
    # el repository recibe la sesión del request
    repo = TagRepository(db)
    tags = await repo.get_all()
    # FastAPI convierte cada Tag con TagResponse
    return tags


# POST /tags: 201 si se crea
@router.post("", response_model=TagResponse, status_code=status.HTTP_201_CREATED)
async def create_tag(
    body: TagCreate,  # el body se valida con TagCreate
    db: AsyncSession = Depends(get_db),
):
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

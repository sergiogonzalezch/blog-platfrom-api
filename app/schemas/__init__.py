# los dos schemas nuevos de auth
from app.schemas.auth import RefreshRequest, TokenResponse

# los schemas de la cápsula 04
from app.schemas.category import CategoryCreate, CategoryResponse
from app.schemas.comment import CommentCreate, CommentResponse, CommentUpdate
from app.schemas.post import (
    PostCreate,
    PostListResponse,
    PostResponse,
    PostStatus,  # el enum también: lo usa el filtro de status
    PostUpdate,
)

# tags y usuarios
from app.schemas.tag import TagCreate, TagResponse
from app.schemas.user import UserCreate, UserResponse, UserRole, UserUpdate

# __all__: declara que estos imports se re-exportan a propósito (F401)
__all__ = [
    "RefreshRequest",
    "TokenResponse",
    "CategoryCreate",
    "CategoryResponse",
    "CommentCreate",
    "CommentResponse",
    "CommentUpdate",
    "PostCreate",
    "PostListResponse",
    "PostResponse",
    "PostStatus",
    "PostUpdate",
    "TagCreate",
    "TagResponse",
    "UserCreate",
    "UserResponse",
    "UserRole",
    "UserUpdate",
]

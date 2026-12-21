"""
Importa todos los modelos para registro en Base.metadata.
"""

# importar cada módulo registra su tabla en Base.metadata
from app.models.category import Category
from app.models.comment import Comment

# post importa tag (por post_tags); comment y refresh_token al final
from app.models.post import Post, PostStatus
from app.models.refresh_token import RefreshToken
from app.models.tag import Tag, post_tags
from app.models.user import User, UserRole  # la tabla users y el enum de roles

# __all__: lo que entrega "from app.models import *" (lo usa el env.py de Alembic)
__all__ = [
    "User",
    "UserRole",  # los enums también se exportan: los usan schemas y routers
    "Category",
    "Tag",
    "post_tags",  # la tabla intermedia también se exporta
    "Post",
    "PostStatus",  # el enum de status del post
    "Comment",
    "RefreshToken",
]

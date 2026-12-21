# reúne los repositories para importarlos desde app.repositories
from app.repositories.category_repository import CategoryRepository
from app.repositories.comment_repository import CommentRepository
from app.repositories.post_repository import PostRepository
from app.repositories.tag_repository import TagRepository  # el de tags
from app.repositories.user_repository import UserRepository  # el nuevo: usuarios

# __all__: declara que estos imports se re-exportan a propósito (F401)
__all__ = [
    "CategoryRepository",
    "CommentRepository",
    "PostRepository",
    "TagRepository",
    "UserRepository",
]

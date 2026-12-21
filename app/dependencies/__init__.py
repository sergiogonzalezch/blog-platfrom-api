# reúne las dependencies para importarlas desde app.dependencies
from app.dependencies.filters import PostFilterParams
from app.dependencies.pagination import PaginationParams

# __all__: declara que estos imports se re-exportan a propósito (F401)
__all__ = ["PaginationParams", "PostFilterParams"]

# Query declara los parámetros de query string con validación
from fastapi import Query


# los filtros de GET /posts, todos opcionales (el status no: el listado público siempre
# es de publicados)
class PostFilterParams:
    def __init__(
        self,
        category_id: int | None = Query(None, description="Filtrar por categoría"),
        tag: str | None = Query(
            None, description="Filtrar por tag name"
        ),  # nombre exacto del tag
        author_id: int | None = Query(None, description="Filtrar por autor"),
        search: str | None = Query(
            None, description="Buscar en título y contenido"
        ),  # texto libre
        order_by: str = Query(
            "newest", description="Orden: newest o oldest"
        ),  # newest u oldest
    ):
        # los guarda como atributos para el endpoint
        self.category_id = category_id
        self.tag = tag
        self.author_id = author_id  # filtro por autor
        self.search = search
        self.order_by = order_by

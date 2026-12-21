# Query declara parámetros de query string con validación
from fastapi import Query


# una clase como dependency: FastAPI llama a __init__ con los query params
class PaginationParams:
    def __init__(
        self,
        skip: int = Query(
            0, ge=0, description="Registros a saltar"
        ),  # ?skip=0: nunca negativo
        limit: int = Query(
            20, ge=1, le=100, description="Máximo de resultados"
        ),  # ?limit=20: entre 1 y 100 para que nadie pida la tabla completa
    ):
        # los guarda para que el endpoint los lea como pagination.skip y
        # pagination.limit
        self.skip = skip
        self.limit = limit

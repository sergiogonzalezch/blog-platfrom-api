# datetime para created_at; BaseModel, ConfigDict y Field de Pydantic
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# lo que el cliente manda: solo el nombre
class TagCreate(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=30,  # entre 2 y 30 caracteres
        description="Unique tag name, used by the ?tag= filter of GET /posts",
        examples=["fastapi"],
    )


# lo que la API devuelve, leído directo del modelo
class TagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # id, nombre y fecha de creación
    id: int
    name: str
    created_at: datetime

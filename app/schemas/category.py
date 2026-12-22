# datetime para created_at; BaseModel, ConfigDict y Field de Pydantic
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# lo que el cliente manda al crear una categoría
class CategoryCreate(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=50,  # obligatorio, entre 2 y 50 caracteres
        description="Unique category name (the slug is generated from it)",
        examples=["Technology"],
    )
    description: str | None = Field(
        None,
        max_length=200,  # opcional; si viene, máximo 200 caracteres
        description="Short description of the category",
        examples=["Programming, tools and software"],
    )


# lo que la API devuelve
class CategoryResponse(BaseModel):
    # from_attributes: Pydantic lee los atributos del objeto SQLAlchemy
    model_config = ConfigDict(from_attributes=True)

    # los campos que se exponen; el slug se queda adentro
    id: int
    name: str
    description: str | None
    created_at: datetime

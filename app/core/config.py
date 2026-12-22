"""
Settings de la aplicación.
Carga variables de entorno desde .env con validación de tipos.
"""

# BaseSettings lee variables de entorno; SettingsConfigDict configura de dónde
from pydantic_settings import BaseSettings, SettingsConfigDict


# cada atributo de la clase es una variable de entorno con su tipo
class Settings(BaseSettings):
    # lee el archivo .env en UTF-8 y acepta DATABASE_URL o database_url
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Base de datos
    # obligatoria: sin default, si falta en .env la app no arranca
    database_url: str

    # Redis
    # opcional: si no está en .env usa el Redis local
    redis_url: str = "redis://localhost:6379/0"

    # Autenticación
    # obligatoria: la clave que firma los JWT
    secret_key: str
    # algoritmo de firma y vida de cada tipo de token
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # CORS
    # orígenes que pueden llamar a la API desde un navegador; en el .env va como lista
    # JSON: ALLOWED_ORIGINS=["http://localhost:3000"]
    allowed_origins: list[str] = ["http://localhost:3000"]

    # Rate limiting
    # requests por minuto por IP en los endpoints sin un límite propio
    rate_limit_default: int = 60

    # App
    # nombre que aparece en Swagger; debug activa el log de SQL
    app_name: str = "Blog Platform API"
    debug: bool = False


# una sola instancia global: se valida una vez al importar el módulo
settings = Settings()

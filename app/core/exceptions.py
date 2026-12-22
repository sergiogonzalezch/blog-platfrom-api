"""
Errores con una sola forma JSON: {"detail": ..., "status_code": ...}.

El 422 agrega "errors" (uno por campo) y el 500 nunca expone el detalle interno.
"""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# la de Starlette, no la de FastAPI: la de FastAPI hereda de ella, y así también
# salen con esta forma los 404/405 de rutas que no existen
from starlette.exceptions import HTTPException as StarletteHTTPException


# error de negocio de los repositories: un UNIQUE que chocó en el commit
class ConflictError(Exception):
    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(detail)


# el esqueleto común de todas las respuestas de error
def _error_body(detail: str, status_code: int) -> dict:
    return {"detail": detail, "status_code": status_code}


# exc llega tipado como Exception porque así lo pide add_exception_handler; cada
# handler confirma el tipo real antes de leer sus atributos


# errores HTTP (401, 403, 404, 409...): el código y el mensaje los decide el endpoint
async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_body(exc.detail, exc.status_code),
        # sin esto, el 401 pierde el header WWW-Authenticate
        headers=exc.headers,
    )


# errores de Pydantic: todos los campos que fallaron, en una sola respuesta
async def validation_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [
        {
            # ("body", "title") -> "body → title"; str() porque puede venir un índice
            "field": " → ".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            # código estable (string_too_short) para que un frontend lo traduzca
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={**_error_body("Validation error", 422), "errors": errors},
    )


# UNIQUE violado en el commit (dos registros simultáneos con el mismo email, p. ej.)
async def conflict_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ConflictError)
    return JSONResponse(status_code=409, content=_error_body(exc.detail, 409))


# la red de seguridad: nunca str(exc), que puede traer SQL, tablas y valores. El
# traceback no se pierde: Starlette vuelve a lanzar la excepción después de esta
# respuesta y uvicorn la registra en el log
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content=_error_body("Internal server error", 500),
    )

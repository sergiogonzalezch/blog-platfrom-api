# app/dependencies/common.py
# helpers que reemplazan los bloques de 404 y 403 repetidos en los routers
from fastapi import HTTPException, status


# el objeto si existe; 404 si el repository devolvió None
def get_or_404(obj, detail: str = "Resource not found"):
    """Retorna el objeto o lanza 404."""
    # None (no "falso"): una lista vacía no debe convertirse en 404
    if obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=detail,
        )
    # se devuelve tal cual para buscar, validar y asignar en una sola línea
    return obj


# corta el request con 403 si quien pide no es el dueño ni admin
def check_ownership(
    resource_owner_id: int, current_user, resource_name: str = "resource"
) -> None:
    """Verifica que el usuario actual es dueño del recurso o es admin."""
    # la misma regla para cualquier recurso con dueño: posts, comentarios...
    if resource_owner_id != current_user.id and current_user.role != "admin":
        # el mensaje nombra el recurso para que el error sea claro
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Not authorized to modify this {resource_name}",
        )

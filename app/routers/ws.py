# app/routers/ws.py
# logging para registrar desconexiones
import logging

# PyJWT para validar el token
import jwt

# piezas de FastAPI para WebSockets; status trae los códigos de cierre
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

# la clave para verificar la firma y el manager compartido
from app.core.config import settings
from app.services.notification_service import notification_manager

# un logger con el nombre del módulo
logger = logging.getLogger(__name__)

# sin prefix: la ruta completa va en el decorador
router = APIRouter(tags=["websocket"])


# devuelve el payload si el token es válido, None si no
def verify_ws_token(token: str) -> dict | None:
    """Valida JWT desde query parameter.

    En WebSockets no puedes usar el header Authorization estándar,
    así que el token se pasa como ?token=... en la URL.
    """
    # verifica firma y expiración
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,  # la misma clave que firmó el token
            algorithms=[settings.algorithm],
        )
        # sin sub no sabemos quién es; y solo un access token abre el socket (un
        # refresh, no)
        user_id = payload.get("sub")
        if user_id is None or payload.get("type") != "access":
            return None
        # token válido: devuelve sus datos
        return payload
    # firma mala o token expirado
    except jwt.InvalidTokenError:
        return None


# ruta WebSocket: ws://host/ws/posts/1?token=...
@router.websocket("/ws/posts/{post_id}")
async def websocket_post_notifications(
    websocket: WebSocket,  # la conexión de este cliente
    post_id: int,  # el post al que se suscribe, de la URL
):
    # el token llega como query param, no como header
    token = websocket.query_params.get("token")

    # sin token: acepta solo para poder cerrar con un motivo que el cliente lea
    if not token:
        await websocket.accept()
        await websocket.close(
            # 1008: violación de política (no autorizado)
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Token required: connect with ?token=your_jwt",
        )
        # no se suscribe a nada
        return

    # token inválido o expirado: el mismo cierre con otro motivo
    payload = verify_ws_token(token)
    if payload is None:
        await websocket.accept()
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Invalid or expired token",
        )
        # no se suscribe a nada
        return

    # el id del usuario, para el log
    user_id = payload.get("sub")

    # acepta y suscribe la conexión al post
    await notification_manager.connect(post_id, websocket)

    # escucha mensajes del cliente hasta que se desconecte
    try:
        while True:
            data = (
                await websocket.receive_text()
            )  # espera el siguiente mensaje de texto

            # ping: responde cuántos hay suscritos a este post
            if data == "ping":
                await websocket.send_json(
                    {
                        "type": "pong",
                        "subscribers": notification_manager.get_subscriber_count(
                            post_id
                        ),
                    }
                )
            # stats: el resumen de todas las conexiones
            elif data == "stats":
                await websocket.send_json(
                    {
                        "type": "stats",
                        # ** mezcla las claves del dict dentro del mensaje
                        **notification_manager.get_all_stats(),
                    }
                )

    # el cliente cerró: lo quita de la lista y lo registra
    except WebSocketDisconnect:
        notification_manager.disconnect(post_id, websocket)
        logger.info(f"User {user_id} disconnected from post {post_id}")


# GET /ws/stats: una ruta HTTP normal dentro del router de WebSocket
@router.get("/ws/stats")
async def websocket_stats():
    """Count the open WebSocket connections, in total and per post."""
    # el mismo resumen que el comando stats
    return notification_manager.get_all_stats()

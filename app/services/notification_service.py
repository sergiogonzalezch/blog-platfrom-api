# app/services/notification_service.py
# asyncio para el sleep; logging; datetime para el timestamp
import asyncio
import logging
from datetime import UTC, datetime

# WebSocket: el tipo de cada conexión
from fastapi import WebSocket

# un logger con el nombre del módulo
logger = logging.getLogger(__name__)


# conexiones agrupadas por post_id
class NotificationManager:
    """Gestiona conexiones WebSocket por post_id.

    Estructura: {post_id: [websocket1, websocket2, ...]}
    Cuando un post recibe un nuevo comentario, solo se notifica
    a los WebSockets suscritos a ese post.
    """

    # arranca sin conexiones
    def __init__(self):
        self.active_connections: dict[
            int, list[WebSocket]
        ] = {}  # post_id -> lista de WebSockets suscritos a ese post

    # acepta la conexión y la suscribe a un post
    async def connect(self, post_id: int, websocket: WebSocket):
        # completa el handshake: sin accept no se puede enviar nada
        await websocket.accept()

        # primer suscriptor de este post: crea su lista
        if post_id not in self.active_connections:
            self.active_connections[post_id] = []

        # agrega la conexión a la lista del post
        self.active_connections[post_id].append(websocket)

        # deja constancia en el log de cuántos hay en este post
        logger.info(
            f"WebSocket connected to post {post_id}. "
            f"Active on this post: {len(self.active_connections[post_id])}"
        )

        # mensaje de bienvenida: el cliente sabe que ya está suscrito
        await websocket.send_json(
            {
                "type": "connection_established",
                "post_id": post_id,
                # lo que muestra el cliente HTML
                "message": f"Suscrito a notificaciones del post {post_id}",
                "timestamp": datetime.now(UTC).isoformat(),  # la hora en UTC como texto
            }
        )

    # quita una conexión de su post
    def disconnect(self, post_id: int, websocket: WebSocket):
        # solo si el post tiene suscriptores
        if post_id in self.active_connections:
            self.active_connections[post_id].remove(websocket)

            # lista vacía: borra la key para no acumular posts sin nadie
            if not self.active_connections[post_id]:
                del self.active_connections[post_id]

            # log de la desconexión
            logger.info(f"WebSocket disconnected from post {post_id}")

    # envía un mensaje a todos los suscriptores de un post
    async def notify_post(self, post_id: int, message: dict):
        # nadie suscrito: no hay nada que hacer
        if post_id not in self.active_connections:
            return

        # aquí se juntan las conexiones que fallen al enviar
        disconnected: list[WebSocket] = []

        # intenta enviar a cada una
        for websocket in self.active_connections[post_id]:
            try:
                await websocket.send_json(message)
            except Exception:  # conexión muerta (pestaña cerrada sin aviso)
                disconnected.append(websocket)

        # limpia las muertas después de recorrer la lista, no durante
        for ws in disconnected:
            self.disconnect(post_id, ws)

        # log de cuántos quedaron notificados
        if self.active_connections.get(post_id):
            logger.info(
                f"Notified {len(self.active_connections[post_id])} "
                f"subscribers of post {post_id}"
            )

    # cuántos están suscritos a un post (0 si nadie)
    def get_subscriber_count(self, post_id: int) -> int:
        return len(self.active_connections.get(post_id, []))

    # resumen de todas las conexiones, para debugging
    def get_all_stats(self) -> dict:
        return {
            # suma las conexiones de todos los posts
            "total_connections": sum(
                len(conns) for conns in self.active_connections.values()
            ),
            "posts_with_subscribers": len(
                self.active_connections
            ),  # cuántos posts tienen al menos un suscriptor
            # el detalle por post
            "per_post": {
                post_id: len(conns)
                for post_id, conns in self.active_connections.items()
            },
        }


# una sola instancia para toda la app: el router de ws y el de comments comparten la
# misma
notification_manager = NotificationManager()


# el email al autor del post (simulado)
async def send_email_notification(
    recipient_email: str,  # a quién se envía
    post_title: str,
    commenter_username: str,  # quién comentó
    comment_preview: str,
):
    """Simula el envío de un email de notificación.

    En producción, esto conectaría a SendGrid, SES, o SMTP.
    El sleep simula la latencia de un servicio externo.
    """
    # simula la latencia de un proveedor de email
    await asyncio.sleep(2)

    # en vez de enviar, deja el email en el log
    logger.info(
        f"Email sent to {recipient_email}: "
        f"'{commenter_username}' commented on '{post_title}': "
        f"'{comment_preview[:50]}...'"  # solo los primeros 50 caracteres del comentario
    )


# registro de actividad (simulado)
async def log_activity(
    user_id: int,  # quién hizo la acción
    action: str,  # qué hizo: create, update, delete
    resource_type: str,  # sobre qué tipo de recurso y su id
    resource_id: int,
    details: str = "",
):
    """Registra actividad del usuario para auditoría.

    En producción, esto escribiría a una tabla de audit_logs
    o a un servicio de analytics.
    """
    # simula una escritura rápida
    await asyncio.sleep(0.1)

    # deja la actividad en el log
    logger.info(
        f"Activity: user={user_id} action={action} "
        f"resource={resource_type}:{resource_id} {details}"
    )

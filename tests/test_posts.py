# el cliente de httpx (solo para anotar el tipo del fixture)
from httpx import AsyncClient

# update para cambiar el rol; el modelo User y su enum de roles
from sqlalchemy import update

from app.models.user import User, UserRole

# La misma fábrica de sesiones de test que usa conftest.py
from tests.conftest import TestSessionLocal

# ---------------------------------------------------------------- helper


async def get_auth_headers(client: AsyncClient) -> dict[str, str]:
    # 1. Registrar un usuario de prueba
    await client.post(
        "/auth/register",
        json={
            "email": "authuser@example.com",
            "username": "authuser",
            "password": "SecurePass123!",
        },
    )
    # 2. Promoverlo a editor en la base: el registro siempre crea un "user",
    #    y crear posts exige editor o admin
    async with TestSessionLocal() as session:
        await session.execute(
            update(User).where(User.username == "authuser").values(role=UserRole.EDITOR)
        )
        await session.commit()
    # 3. Login con form data (data=), como pide OAuth2PasswordRequestForm
    response = await client.post(
        "/auth/token",
        data={
            "username": "authuser@example.com",
            "password": "SecurePass123!",
        },
    )
    # 4. El header Authorization listo para usar
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------- health


# pytest inyecta el fixture "client" por su nombre
async def test_health_check(client: AsyncClient):
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


# ---------------------------------------------------------------- auth


async def test_register_user(client: AsyncClient):
    response = await client.post(
        "/auth/register",
        json={
            "email": "testuser@example.com",
            "username": "testuser",
            "password": "SecurePass123!",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "testuser@example.com"
    assert data["username"] == "testuser"
    # seguridad: el password nunca vuelve, ni en texto ni hasheado
    assert "password" not in data
    assert "hashed_password" not in data


async def test_register_duplicate_email(client: AsyncClient):
    user_data = {
        "email": "duplicate@example.com",
        "username": "user1",
        "password": "SecurePass123!",
    }
    await client.post("/auth/register", json=user_data)

    # mismo email, otro username: 409 Conflict
    user_data["username"] = "user2"
    response = await client.post("/auth/register", json=user_data)
    assert response.status_code == 409


async def test_login(client: AsyncClient):
    await client.post(
        "/auth/register",
        json={
            "email": "loginuser@example.com",
            "username": "loginuser",
            "password": "SecurePass123!",
        },
    )

    # form data, no JSON; el campo se llama username aunque lleve el email
    response = await client.post(
        "/auth/token",
        data={
            "username": "loginuser@example.com",
            "password": "SecurePass123!",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


# Sin header Authorization: el endpoint protegido debe responder 401
async def test_access_protected_without_token(client: AsyncClient):
    response = await client.get("/users/me")
    assert response.status_code == 401


# ---------------------------------------------------------------- posts


async def test_create_post(client: AsyncClient):
    headers = await get_auth_headers(client)

    # sin barra final: la ruta es "/posts" (con "/posts/" FastAPI responde 307)
    response = await client.post(
        "/posts",
        json={
            "title": "Mi primer post de test",
            "content": "Este es el contenido del post de prueba.",
            "status": "published",
        },
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Mi primer post de test"
    assert data["status"] == "published"
    # campos que pone el servidor
    assert "id" in data
    assert "created_at" in data


async def test_create_post_without_auth(client: AsyncClient):
    response = await client.post(
        "/posts",
        json={
            "title": "Post sin auth",
            "content": "Esto no debería funcionar.",
        },
    )
    assert response.status_code == 401


async def test_list_posts(client: AsyncClient):
    headers = await get_auth_headers(client)

    for n in (1, 2):
        await client.post(
            "/posts",
            json={
                "title": f"Post {n}",
                "content": f"Contenido del post {n}.",
                "status": "published",
            },
            headers=headers,
        )

    # listar es público: sin headers
    response = await client.get("/posts")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 2


async def test_get_post(client: AsyncClient):
    headers = await get_auth_headers(client)

    create_response = await client.post(
        "/posts",
        json={
            "title": "Post para obtener",
            "content": "Contenido del post.",
            "status": "published",
        },
        headers=headers,
    )
    # el id que asignó la base, no uno supuesto
    post_id = create_response.json()["id"]

    response = await client.get(f"/posts/{post_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == post_id
    assert data["title"] == "Post para obtener"


async def test_update_post(client: AsyncClient):
    headers = await get_auth_headers(client)

    create_response = await client.post(
        "/posts",
        json={
            "title": "Post original",
            "content": "Contenido original.",
            "status": "draft",
        },
        headers=headers,
    )
    post_id = create_response.json()["id"]

    # actualización parcial: solo título y status
    response = await client.put(
        f"/posts/{post_id}",
        json={
            "title": "Post actualizado",
            "status": "published",
        },
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Post actualizado"
    assert data["status"] == "published"


async def test_delete_post(client: AsyncClient):
    headers = await get_auth_headers(client)

    create_response = await client.post(
        "/posts",
        json={
            "title": "Post para eliminar",
            "content": "Este post será eliminado.",
            "status": "draft",
        },
        headers=headers,
    )
    post_id = create_response.json()["id"]

    response = await client.delete(f"/posts/{post_id}", headers=headers)
    assert response.status_code == 204

    # el efecto real: ya no existe
    get_response = await client.get(f"/posts/{post_id}")
    assert get_response.status_code == 404


# Un id que no existe debe dar 404, nunca 500
async def test_get_nonexistent_post(client: AsyncClient):
    response = await client.get("/posts/99999")
    assert response.status_code == 404

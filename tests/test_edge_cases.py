# el cliente de httpx (solo para anotar el tipo del fixture)
from httpx import AsyncClient

# el helper que registra un editor y devuelve su header Authorization
from tests.test_posts import get_auth_headers

# ---------------------------------------------------------------- validación


async def test_empty_strings_return_422_with_every_field(client: AsyncClient):
    headers = await get_auth_headers(client)
    response = await client.post(
        "/posts",
        json={"title": "ab", "content": "", "category_id": -1},
        headers=headers,
    )
    assert response.status_code == 422
    data = response.json()
    # la forma común de los errores, más un error por campo
    assert data["detail"] == "Validation error"
    assert data["status_code"] == 422
    fields = {e["field"]: e["type"] for e in data["errors"]}
    assert fields == {
        "body → title": "string_too_short",
        "body → content": "string_too_short",
        "body → category_id": "greater_than",
    }


async def test_huge_content_returns_422(client: AsyncClient):
    headers = await get_auth_headers(client)
    response = await client.post(
        "/posts",
        json={"title": "Huge post", "content": "x" * 50_001},
        headers=headers,
    )
    assert response.status_code == 422
    assert response.json()["errors"][0]["type"] == "string_too_long"


async def test_username_longer_than_column_returns_422(client: AsyncClient):
    # la columna es String(50): antes el schema aceptaba 100 y la base daba un 500
    response = await client.post(
        "/auth/register",
        json={
            "email": "long@example.com",
            "username": "u" * 51,
            "password": "SecurePass123!",
        },
    )
    assert response.status_code == 422


# ---------------------------------------------------------------- referencias


async def test_missing_category_returns_400(client: AsyncClient):
    headers = await get_auth_headers(client)
    response = await client.post(
        "/posts",
        json={
            "title": "FK test",
            "content": "A post with a missing category",
            "category_id": 999,
        },
        headers=headers,
    )
    assert response.status_code == 400
    assert response.json() == {
        "detail": "Category with id 999 not found",
        "status_code": 400,
    }


async def test_max_length_title_creates_post(client: AsyncClient):
    # 200 caracteres de título: el slug se recorta para caber en String(200)
    headers = await get_auth_headers(client)
    response = await client.post(
        "/posts",
        json={"title": "t" * 200, "content": "Content long enough"},
        headers=headers,
    )
    assert response.status_code == 201


# ---------------------------------------------------------------- duplicados


async def test_duplicate_slug_returns_409(client: AsyncClient):
    # nombres distintos, mismo slug: la revisión por nombre no lo ve y el UNIQUE
    # del slug choca en el commit
    headers = await get_auth_headers(client)
    first = await client.post("/tags", json={"name": "Fast API"}, headers=headers)
    assert first.status_code == 201
    response = await client.post("/tags", json={"name": "fast-api"}, headers=headers)
    assert response.status_code == 409
    assert response.json() == {
        "detail": "Tag 'fast-api' already exists",
        "status_code": 409,
    }


# ---------------------------------------------------------------- forma común


async def test_unknown_route_uses_same_error_shape(client: AsyncClient):
    # el 404 lo genera Starlette, no un endpoint: igual sale con la forma común
    response = await client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found", "status_code": 404}


async def test_401_keeps_www_authenticate_header(client: AsyncClient):
    response = await client.get("/users/me")
    assert response.status_code == 401
    assert response.json()["status_code"] == 401
    assert response.headers["www-authenticate"] == "Bearer"

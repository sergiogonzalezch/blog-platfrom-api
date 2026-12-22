# Blog Platform API

REST API for a blogging platform built with FastAPI, PostgreSQL, and Redis.
Supports user authentication (JWT), role-based access control, real-time
notifications via WebSocket, background tasks, and caching.

Built as part of the Backend Python Developer Bootcamp (Phase 2 Project).

## Tech Stack

- **Runtime:** Python 3.12+
- **Framework:** FastAPI 0.168+
- **Database:** PostgreSQL 16 + SQLAlchemy 2.0 (async, asyncpg)
- **Migrations:** Alembic 1.20
- **Cache:** Redis 7 (redis-py 8, hiredis)
- **Auth:** JWT (PyJWT 2.15) + bcrypt (pwdlib)
- **Validation:** Pydantic v2 + pydantic-settings
- **Testing:** pytest 9 + pytest-asyncio + httpx
- **Code quality:** Ruff, mypy, pre-commit
- **Package manager:** uv

## Features

- **Authentication:** Register, login, JWT access + refresh tokens with rotation,
  logout with token revocation
- **Authorization:** Role-based access control (admin, editor, user) with
  ownership checks
- **Posts:** Full CRUD with drafts, categories, tags, pagination, filtering,
  search, and ordering
- **Comments:** Comments on posts with author tracking
- **Categories & Tags:** Taxonomy system for organizing content
- **Caching:** Redis cache-aside for post detail, post lists, and user profiles,
  with automatic invalidation on every write
- **Rate limiting:** Per-client limits in Redis (stricter on login, register and
  refresh)
- **Consistent errors:** Every error returns the same JSON shape; validation
  errors list every failing field
- **Real-time:** WebSocket endpoint that notifies new comments on a post
- **Background Tasks:** Simulated email to the post author and activity logging
- **Health check:** `/health` reports PostgreSQL and Redis (200 or 503)
- **Documentation:** Auto-generated OpenAPI/Swagger docs with examples

## Architecture

```
Client Request
      │
      ▼
┌──────────────┐
│   FastAPI    │──── Middleware (Timing, Rate limit, CORS)
│   Routers    │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   Services   │──── Business logic (auth, posts, notifications)
└──────┬───────┘
       │
       ▼
┌──────────────┐     ┌────────────┐
│ Repositories │────▶│ PostgreSQL │
└──────────────┘     └────────────┘

┌──────────────┐     ┌────────────┐
│    Cache     │────▶│   Redis    │   (cache-aside, used by routers and services)
└──────────────┘     └────────────┘
```

## Prerequisites

- Python 3.12 or higher
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL 16 or higher (running)
- Redis 7 or higher (running)
- Git

## Installation & Setup

### 1. Clone the repository

```bash
# Download the code and enter the project folder
git clone https://github.com/sergiogonzalezch/blog-platfrom-api.git
cd blog-platfrom-api
```

### 2. Install dependencies

```bash
# Creates .venv and installs runtime dependencies + the dev group (pytest, ruff, mypy)
uv sync
```

Every command below runs inside that environment through `uv run`, so there is
nothing to activate.

### 3. Configure environment variables

```bash
# Copy the template and fill in your own values
cp .env.example .env           # Linux/Mac
# Copy-Item .env.example .env  # Windows PowerShell
```

Edit `.env` with your database credentials and a real `SECRET_KEY`
(`openssl rand -hex 32`).

### 4. Create databases

```bash
# Main database and a separate one for the tests
createdb blog_platform
createdb blog_platform_test  # For tests
```

### 5. Run migrations

```bash
# Create every table up to the latest migration
uv run alembic upgrade head
```

### 6. Seed initial data (optional)

```bash
# Load sample users, categories and tags
uv run python -m scripts.seed
```

The seed creates three test accounts, one per role:
`admin@blogplatform.com / admin123`, `editor@blogplatform.com / editor123`,
and `user@blogplatform.com / user123`. They are for local development only.

### 7. Start the server

```bash
# Development server with auto-reload
uv run uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.
Interactive docs at `http://localhost:8000/docs` (ReDoc at `/redoc`).
WebSocket test page at `http://localhost:8000/static/ws_test.html`.

## API Endpoints

### Authentication

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/register` | No | Register a new user (role `user`) |
| POST | `/auth/token` | No | Login (OAuth2 form, email as username) and get JWT tokens |
| POST | `/auth/refresh` | No (refresh token in body) | Rotate the refresh token and get a new pair |
| POST | `/auth/logout` | Yes | Revoke a refresh token |

### Users

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/users/me` | Yes | Get current user profile |
| PUT | `/users/me` | Yes | Update current user profile |
| GET | `/users/me/posts` | Yes | List my posts, drafts included |
| GET | `/users` | Admin | List all users |

### Posts

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/posts` | No | List published posts (paginated, filterable) |
| GET | `/posts/{post_id}` | No (drafts: author/admin) | Get post detail |
| POST | `/posts` | Admin/Editor | Create a new post |
| PUT | `/posts/{post_id}` | Owner/Admin | Update a post |
| DELETE | `/posts/{post_id}` | Owner/Admin | Delete a post and its comments |

### Comments

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/posts/{post_id}/comments` | No | List comments for a post |
| POST | `/posts/{post_id}/comments` | Yes | Add a comment to a published post |
| PUT | `/posts/{post_id}/comments/{comment_id}` | Owner/Admin | Update a comment |
| DELETE | `/posts/{post_id}/comments/{comment_id}` | Owner/Admin | Delete a comment |

### Tags

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/tags` | No | List all tags |
| POST | `/tags` | Admin/Editor | Create a tag |

### Categories

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/categories` | No | List all categories |
| POST | `/categories` | Admin | Create a category |

### System

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health` | No | Health check of PostgreSQL and Redis |
| WS | `/ws/posts/{post_id}?token=<access_token>` | Token | Real-time notifications for a post |
| GET | `/ws/stats` | No | Open WebSocket connections |

For detailed request/response schemas, visit `/docs` when the server is running.

## Error Responses

Every error has the same shape, so a client can read all of them with one code path:

```json
{"detail": "Post not found", "status_code": 404}
```

Validation errors (422) add one entry per failing field:

```json
{
  "detail": "Validation error",
  "status_code": 422,
  "errors": [
    {"field": "body → title", "message": "String should have at least 3 characters", "type": "string_too_short"}
  ]
}
```

| Status | When |
|--------|------|
| 400 | The body points to a category or tag that does not exist |
| 401 | Missing, invalid or expired token |
| 403 | Your role or ownership does not allow the action |
| 404 | The resource in the URL does not exist (drafts of others included) |
| 409 | Email, username, category or tag already exists |
| 422 | The body or query parameters fail validation |
| 429 | Rate limit exceeded (see `Retry-After`) |
| 500 | Unexpected error; the response never includes internal details |

## Rate Limits

Fixed windows per client IP, stored in Redis. If Redis is down, requests are allowed.

| Endpoint | Limit |
|----------|-------|
| `POST /auth/register` | 3 per hour |
| `POST /auth/token` | 5 every 5 minutes |
| `POST /auth/refresh` | 10 per minute |
| Everything else | `RATE_LIMIT_DEFAULT` per minute (60) |

`/health`, `/docs`, `/redoc`, `/openapi.json` and `/static` are not limited.

## Environment Variables

Copy `.env.example` to `.env` and configure:

| Variable | Description | Example |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string (required) | `postgresql+asyncpg://user:pass@localhost:5432/blog_platform` |
| `SECRET_KEY` | JWT signing key, a random string (required) | `change-this-to-a-random-string-in-production` |
| `ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token lifetime | `7` |
| `REDIS_URL` | Redis connection string | `redis://localhost:6379/0` |
| `ALLOWED_ORIGINS` | Allowed CORS origins, as a JSON list | `["http://localhost:3000"]` |
| `RATE_LIMIT_DEFAULT` | Requests per minute per IP for general endpoints | `60` |
| `APP_NAME` | Title shown in Swagger | `Blog Platform API` |
| `DEBUG` | Log every SQL query | `true` |

## Project Structure

```
blog-platform-api/
├── app/
│   ├── main.py                 # FastAPI app, OpenAPI metadata, middleware, lifespan
│   ├── core/                   # config, database, redis, cache, security, slugs, exceptions
│   ├── models/                 # user, post, comment, tag, category, refresh_token
│   ├── schemas/                # Pydantic request/response models
│   ├── repositories/           # base + *_repository.py: database queries
│   ├── dependencies/           # auth, pagination, filters, common (404/403 helpers)
│   ├── services/               # auth_service, post_service, notification_service
│   ├── middleware/             # rate_limiter, timing
│   ├── routers/                # auth, users, posts, comments, tags, categories, ws, health
│   └── static/                 # ws_test.html (WebSocket test page)
├── alembic/
│   ├── env.py
│   └── versions/               # initial schema + post indexes
├── scripts/
│   └── seed.py                 # sample users, categories and tags
├── tests/
│   ├── conftest.py             # test database, Redis db 1, AsyncClient
│   ├── test_posts.py
│   └── test_edge_cases.py      # validation, missing references, error shape
├── .env.example
├── .gitignore
├── .pre-commit-config.yaml     # ruff-check, ruff-format, mypy
├── alembic.ini
├── pyproject.toml              # dependencies + ruff, mypy and pytest config
├── uv.lock
├── LICENSE
└── README.md
```

## Running Tests

The tests need PostgreSQL (database `blog_platform_test`) and Redis running.
They use Redis database 1, which is flushed before each test.

```bash
# Run all tests
uv run pytest tests/ -v

# Run specific test file
uv run pytest tests/test_posts.py -v

# Run with output (for debugging)
uv run pytest tests/ -v -s

# Stop on first failure
uv run pytest tests/ -v -x
```

Code quality checks:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy app
```

## Future Improvements

- Cursor-based pagination for better performance with large datasets
- Total count in list responses so clients can build pagers
- Email verification on register
- Real email delivery (today the notification is simulated and logged)

## License

MIT. See [LICENSE](LICENSE).

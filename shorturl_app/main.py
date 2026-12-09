import os
import secrets
import sqlite3
import string
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse, HTMLResponse
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    TypeAdapter,
    ValidationError,
    field_validator,
)

# В контейнере DATA_DIR=/app/data (см. Dockerfile) — эта папка подключается как
# именованный том. При локальном запуске по умолчанию берётся папка data рядом
# с main.py.
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parent / "data"))
DB_PATH = DATA_DIR / "shorturl.db"

ALPHABET = string.ascii_letters + string.digits
SHORT_ID_LENGTH = 6
MAX_ATTEMPTS = 10

_http_url = TypeAdapter(HttpUrl)


@contextmanager
def get_connection():
    """Соединение с SQLite на время одного запроса: успех -> commit, ошибка -> rollback."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Создаёт папку для данных и таблицу links, если их ещё нет."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS links (
                short_id   TEXT PRIMARY KEY,
                full_url   TEXT    NOT NULL
            )
            """
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield



class ShortenRequest(BaseModel):
    """Тело запроса POST /shorten: {"url": "https://..."}."""

    model_config = ConfigDict(str_strip_whitespace=True)

    url: str = Field(..., max_length=2048, examples=["https://example.com/some/very/long/path?x=1"])

    @field_validator("url")
    @classmethod
    def url_must_be_http(cls, value: str) -> str:
        try:
            _http_url.validate_python(value)
        except ValidationError:
            raise ValueError("must be a valid http:// or https:// URL") from None
        return value


class ShortenResponse(BaseModel):
    short_id: str
    short_url: str
    full_url: str


class LinkStats(BaseModel):
    short_id: str
    full_url: str



def generate_short_id() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(SHORT_ID_LENGTH))


def insert_link(conn: sqlite3.Connection, full_url: str) -> str:
    """Подбирает свободный short_id и сохраняет пару short_id -> full_url."""
    for _ in range(MAX_ATTEMPTS):
        short_id = generate_short_id()
        try:
            conn.execute(
                "INSERT INTO links (short_id, full_url) VALUES (?, ?)",
                (short_id, full_url),
            )
            return short_id
        except sqlite3.IntegrityError:
            continue
    raise HTTPException(status_code=500, detail="Could not generate a unique short id")


NOT_FOUND = {404: {"description": "Короткая ссылка не найдена"}}


app = FastAPI(
    title="Short URL Service",
    description="Микросервис сокращения ссылок: создание, редирект и статистика. Данные хранятся в SQLite.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,  # отключаем встроенный /docs: ниже определён свой
)

# Раздаём папку static/ (там лежит custom-swagger.js)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html():
    # 1. Получаем стандартный HTML от FastAPI (без custom_js_url)
    response = get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=app.title + " – Swagger UI",
        swagger_js_url="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js",
        swagger_css_url="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css",
    )

    # 2. Принудительно вставляем наш JS-файл перед закрывающим тегом </body>
    html_content = response.body.decode("utf-8")
    html_content = html_content.replace(
        "</body>",
        '<script src="/static/custom-swagger.js"></script></body>'
    )
    return HTMLResponse(content=html_content)

@app.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать короткую ссылку",
)
def shorten(payload: ShortenRequest, request: Request):
    with get_connection() as conn:
        short_id = insert_link(conn, payload.url)
    return ShortenResponse(
        short_id=short_id,
        short_url=str(request.url_for("redirect_to_full_url", short_id=short_id)),
        full_url=payload.url,
    )

@app.get(
    "/stats/{short_id}",
    response_model=LinkStats,
    responses=NOT_FOUND,
    summary="Информация о короткой ссылке",
)
def stats(short_id: str):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT short_id, full_url FROM links WHERE short_id = ?",
            (short_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Short link not found")
    return LinkStats(**dict(row))

# Этот маршрут объявлен последним: он ловит любой одиночный сегмент пути.
# /stats/{short_id} состоит из двух сегментов, поэтому с ним не конфликтует,
# а служебные /docs, /redoc и /openapi.json FastAPI регистрирует раньше.
@app.get(
    "/{short_id}",
    response_class=RedirectResponse,
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    responses={307: {"description": "Редирект на полный URL"}, **NOT_FOUND},
    summary="Перейти по короткой ссылке (редирект)",
)
def redirect_to_full_url(short_id: str):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT full_url FROM links WHERE short_id = ?", (short_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Short link not found")
    return RedirectResponse(row["full_url"], status_code=status.HTTP_307_TEMPORARY_REDIRECT)
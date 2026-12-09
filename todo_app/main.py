import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Annotated, List, Optional

from fastapi import FastAPI, HTTPException, Response, status
from fastapi import Path as PathParam
from pydantic import BaseModel, ConfigDict, Field, field_validator

# В контейнере DATA_DIR=/app/data (см. Dockerfile) — эта папка подключается как
# именованный том. При локальном запуске по умолчанию берётся папка data рядом
# с main.py.
DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parent / "data"))
DB_PATH = DATA_DIR / "todo.db"

SQLITE_MAX_INT = 2**63 - 1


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
    """Создаёт папку для данных и таблицу items, если их ещё нет."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT    NOT NULL,
                description TEXT,
                completed   INTEGER NOT NULL DEFAULT 0
            )
            """
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


class ItemCreate(BaseModel):
    """Тело запроса POST /items."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(..., min_length=1, max_length=200, examples=["Купить молоко"])
    description: Optional[str] = Field(None, max_length=2000, examples=["2 литра, 3,2%"])
    completed: bool = False


class ItemUpdate(BaseModel):
    """Тело запроса PUT /items/{item_id}. Все поля необязательны:
    обновляются только те, что переданы в запросе."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    completed: Optional[bool] = None

    @field_validator("title", "completed")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("поле не может быть null")
        return value


class Item(BaseModel):
    """Задача в ответах сервиса."""
    id: int
    title: str
    description: Optional[str] = None
    completed: bool


def to_item(row: sqlite3.Row) -> Item:
    return Item(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        completed=bool(row["completed"]),
    )


def fetch_item_or_404(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return row


ItemId = Annotated[int, PathParam(ge=1, le=SQLITE_MAX_INT, description="ID задачи")]
NOT_FOUND = {404: {"description": "Задача не найдена"}}

app = FastAPI(
    title="ToDo Service",
    description="Микросервис списка задач: CRUD-операции.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post(
    "/items",
    response_model=Item,
    status_code=status.HTTP_201_CREATED,
    summary="Создать задачу",
)
def create_item(payload: ItemCreate):
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO items (title, description, completed) VALUES (?, ?, ?)",
            (payload.title, payload.description, int(payload.completed)),
        )
        row = conn.execute("SELECT * FROM items WHERE id = ?", (cur.lastrowid,)).fetchone()
        return to_item(row)


@app.get("/items", response_model=List[Item], summary="Получить список всех задач")
def list_items():
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM items ORDER BY id").fetchall()
        return [to_item(row) for row in rows]


@app.get(
    "/items/{item_id}",
    response_model=Item,
    responses=NOT_FOUND,
    summary="Получить задачу по ID",
)
def get_item(item_id: ItemId):
    with get_connection() as conn:
        return to_item(fetch_item_or_404(conn, item_id))


@app.put(
    "/items/{item_id}",
    response_model=Item,
    responses=NOT_FOUND,
    summary="Обновить задачу по ID",
)
def update_item(item_id: ItemId, payload: ItemUpdate):
    with get_connection() as conn:
        current = fetch_item_or_404(conn, item_id)
        changes = payload.model_dump(exclude_unset=True)
        title = changes.get("title", current["title"])
        description = changes.get("description", current["description"])
        completed = changes.get("completed", bool(current["completed"]))
        conn.execute(
            "UPDATE items SET title = ?, description = ?, completed = ? WHERE id = ?",
            (title, description, int(completed), item_id),
        )
        return Item(id=item_id, title=title, description=description, completed=completed)


@app.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=NOT_FOUND,
    summary="Удалить задачу по ID",
)
def delete_item(item_id: ItemId):
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)

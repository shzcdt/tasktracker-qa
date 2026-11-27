"""TaskTracker API — reference service under test.

Domain: users, tasks, comments. Auth: JWT bearer.
DB: SQLite by default, PostgreSQL via TASKS_DB_URL (see docker-compose.yml).
"""
import datetime as dt
import enum
import hashlib
import os

import jwt
import sqlalchemy as sa
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status as status_codes
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import DateTime, Enum, ForeignKey, String, UniqueConstraint, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

# --------------------------------------------------------------------------- db

DB_URL = os.getenv(
    "TASKS_DB_URL",
    "sqlite+pysqlite:///./tasktracker.db",
)

engine = sa.create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class TaskStatus(str, enum.Enum):
    NEW = "NEW"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    ARCHIVED = "ARCHIVED"


class TaskPriority(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    tasks: Mapped[list["Task"]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(2000), default="")
    status: Mapped[TaskStatus] = mapped_column(Enum(TaskStatus), default=TaskStatus.NEW)
    priority: Mapped[TaskPriority] = mapped_column(Enum(TaskPriority), default=TaskPriority.MEDIUM)
    due_date: Mapped[dt.date | None] = mapped_column(sa.Date, nullable=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    owner: Mapped[User] = relationship(back_populates="tasks")
    comments: Mapped[list["Comment"]] = relationship(back_populates="task", cascade="all, delete-orphan")


class Comment(Base):
    __tablename__ = "comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(String(500))
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    task: Mapped[Task] = relationship(back_populates="comments")


# ------------------------------------------------------------------------ auth

JWT_SECRET = os.getenv("JWT_SECRET", "qa-demo-secret-change-me")
JWT_TTL_SECONDS = int(os.getenv("JWT_TTL_SECONDS", "3600"))

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def make_token(user_id: int) -> str:
    now = dt.datetime.now(tz=dt.timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "iat": int(now.timestamp()), "exp": int(now.timestamp()) + JWT_TTL_SECONDS},
        JWT_SECRET,
        algorithm="HS256",
    )


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    if creds is None:
        raise HTTPException(status_codes.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_codes.HTTP_401_UNAUTHORIZED, "Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_codes.HTTP_401_UNAUTHORIZED, "Invalid token")
    with SessionLocal() as s:
        user = s.get(User, int(payload["sub"]))
    if user is None:
        raise HTTPException(status_codes.HTTP_401_UNAUTHORIZED, "Unknown user")
    return user


# ---------------------------------------------------------------------- schemas


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=64)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: dt.date | None = None

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("title must not be blank or whitespace-only")
        return v


class TaskUpdateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    status: TaskStatus = TaskStatus.NEW
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: dt.date | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_date: dt.date | None
    owner_id: int
    created_at: dt.datetime
    updated_at: dt.datetime


class CommentIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)

    @field_validator("text")
    @classmethod
    def text_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("comment must not be blank or whitespace-only")
        return v


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    text: str
    task_id: int


class Page(BaseModel):
    items: list[TaskOut]
    total: int
    limit: int
    offset: int


# ------------------------------------------------------------------- lifecycle

app = FastAPI(title="TaskTracker API", version="1.0.0", openapi_url="/openapi.json")


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(engine)


@app.exception_handler(sa.exc.SQLAlchemyError)
def db_error_handler(request: Request, exc: sa.exc.SQLAlchemyError) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "Internal database error"})


# ----------------------------------------------------------------------- routes


@app.get("/health", tags=["system"])
def health() -> dict:
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=201, response_model=UserOut, tags=["auth"])
def register(body: RegisterIn) -> User:
    with SessionLocal() as s:
        exists = s.scalar(select(User).where(User.email == body.email.lower()))
        if exists:
            raise HTTPException(status_codes.HTTP_409_CONFLICT, "Email already registered")
        user = User(email=body.email.lower(), password_hash=hash_password(body.password))
        s.add(user)
        s.commit()
        return user


@app.post("/api/auth/login", response_model=TokenOut, tags=["auth"])
def login(body: RegisterIn) -> TokenOut:
    with SessionLocal() as s:
        user = s.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or user.password_hash != hash_password(body.password):
        raise HTTPException(status_codes.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    return TokenOut(access_token=make_token(user.id))


@app.get("/api/auth/me", response_model=UserOut, tags=["auth"])
def me(user: User = Depends(current_user)) -> User:
    return user


def get_owned_task(task_id: int, user: User) -> Task:
    with SessionLocal() as s:
        task = s.get(Task, task_id)
        if task is None:
            raise HTTPException(status_codes.HTTP_404_NOT_FOUND, "Task not found")
        if task.owner_id != user.id:
            raise HTTPException(status_codes.HTTP_403_FORBIDDEN, "Not your task")
        return task


SORTABLE = {"created_at": Task.created_at, "due_date": Task.due_date, "priority": Task.priority}


@app.get("/api/tasks", response_model=Page, tags=["tasks"])
def list_tasks(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = None,
    sort: str = "created_at",
    user: User = Depends(current_user),
) -> Page:
    if sort not in SORTABLE:
        raise HTTPException(status_codes.HTTP_400_BAD_REQUEST, f"sort must be one of {sorted(SORTABLE)}")
    with SessionLocal() as s:
        q = select(Task).where(Task.owner_id == user.id)
        if status is not None:
            q = q.where(Task.status == status)
        if priority is not None:
            q = q.where(Task.priority == priority)
        total = s.scalar(select(func.count()).select_from(q.subquery()))
        rows = s.scalars(
            q.order_by(SORTABLE[sort].desc()).limit(limit).offset(offset)
        ).all()
        return Page(items=rows, total=total or 0, limit=limit, offset=offset)


@app.get("/api/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
def get_task(task_id: int, user: User = Depends(current_user)) -> Task:
    return get_owned_task(task_id, user)


@app.post("/api/tasks", status_code=201, response_model=TaskOut, tags=["tasks"])
def create_task(body: TaskIn, user: User = Depends(current_user)) -> Task:
    with SessionLocal() as s:
        task = Task(**body.model_dump(), owner_id=user.id)
        s.add(task)
        s.commit()
        return task


@app.put("/api/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
def update_task(task_id: int, body: TaskUpdateIn, user: User = Depends(current_user)) -> Task:
    task = get_owned_task(task_id, user)
    with SessionLocal() as s:
        task = s.get(Task, task_id)
        for field, value in body.model_dump().items():
            setattr(task, field, value)
        s.commit()
        s.refresh(task)  # fetch server-generated updated_at before the session closes
        return task


@app.delete("/api/tasks/{task_id}", status_code=204, tags=["tasks"])
def delete_task(task_id: int, user: User = Depends(current_user)) -> None:
    task = get_owned_task(task_id, user)
    with SessionLocal() as s:
        s.delete(s.get(Task, task.id))
        s.commit()


@app.post("/api/tasks/{task_id}/comments", status_code=201, response_model=CommentOut, tags=["comments"])
def add_comment(task_id: int, body: CommentIn, user: User = Depends(current_user)) -> Comment:
    get_owned_task(task_id, user)
    with SessionLocal() as s:
        comment = Comment(text=body.text, task_id=task_id)
        s.add(comment)
        s.commit()
        return comment


@app.get("/api/tasks/{task_id}/comments", response_model=list[CommentOut], tags=["comments"])
def list_comments(task_id: int, user: User = Depends(current_user)) -> list[Comment]:
    get_owned_task(task_id, user)
    with SessionLocal() as s:
        return list(s.scalars(select(Comment).where(Comment.task_id == task_id).order_by(Comment.id)).all())


@app.delete("/api/comments/{comment_id}", status_code=204, tags=["comments"])
def delete_comment(comment_id: int, user: User = Depends(current_user)) -> None:
    with SessionLocal() as s:
        comment = s.get(Comment, comment_id)
        if comment is None:
            raise HTTPException(status_codes.HTTP_404_NOT_FOUND, "Comment not found")
        task = s.get(Task, comment.task_id)
        if task is None or task.owner_id != user.id:
            raise HTTPException(status_codes.HTTP_403_FORBIDDEN, "Not your task")
        s.delete(comment)
        s.commit()

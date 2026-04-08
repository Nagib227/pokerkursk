from fastapi import FastAPI, HTTPException, Depends, status, Header, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, ForeignKey, Text, Date, func, or_
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship
from datetime import datetime, timedelta, date
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, validator
import os
import re
import secrets
import json
import html as html_escape
import bcrypt
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# База данных. Путь из POCKERKURSK_DB или pokerkursk.db в каталоге backend.
# Важно: каталог с файлом БД и сам файл должны быть доступны на ЗАПИСЬ пользователю процесса
# (SQLite создаёт -journal/-wal в том же каталоге). Иначе: "attempt to write a readonly database".
_db_path = (os.getenv("POCKERKURSK_DB") or "").strip() or "pokerkursk.db"
if not os.path.isabs(_db_path):
    _db_path = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), _db_path))
SQLALCHEMY_DATABASE_URL = "sqlite:///" + _db_path.replace("\\", "/")
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Модели БД
class Tournament(Base):
    __tablename__ = "tournaments"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text)
    date = Column(DateTime, nullable=False)
    address = Column(String)
    max_players = Column(Integer, default=50)
    is_full = Column(Boolean, default=False)
    price = Column(Integer, default=1200)
    rebuy_price = Column(Integer, default=0)  # Цена докупа
    rules = Column(Text)
    points_per_place = Column(Text)  # JSON: {"1": 100, "2": 90, "3": 80, ...}
    status = Column(String, default="active")  # active | completed
    tournament_url_token = Column(String, unique=True, index=True)  # Токен для URL
    blind_levels = Column(Text)  # JSON: [{"small_blind": 25, "big_blind": 50, "ante": 0, "duration": 27}, ...]
    break_duration = Column(Integer, default=15)  # Длительность перерыва в минутах
    break_every_levels = Column(Integer, default=3)  # Перерыв каждые N уровней
    tournament_state = Column(String, default="not_started")  # not_started | running | paused | completed
    current_level = Column(Integer, default=0)
    level_start_time = Column(DateTime)  # Время начала текущего уровня
    remaining_time_seconds = Column(Integer)  # Оставшееся время в секундах (для синхронизации между вкладками)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    registrations = relationship("Registration", back_populates="tournament")
    results = relationship("TournamentResult", back_populates="tournament", order_by="TournamentResult.place")

class TournamentResult(Base):
    __tablename__ = "tournament_results"
    id = Column(Integer, primary_key=True, index=True)
    tournament_id = Column(Integer, ForeignKey("tournaments.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    place = Column(Integer, nullable=False)  # 1, 2, 3, ...
    
    tournament = relationship("Tournament", back_populates="results")
    player = relationship("Player", back_populates="tournament_results")

class TournamentRating(Base):
    """Баллы за турнир: id, tournament_id, player_id, points, дата из турнира. Нулевые не создаются."""
    __tablename__ = "tournament_rating"
    id = Column(Integer, primary_key=True, index=True)
    tournament_id = Column(Integer, ForeignKey("tournaments.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    points = Column(Integer, nullable=False)
    rating_date = Column(Date, nullable=False)  # дата турнира (только дата)
    
    tournament = relationship("Tournament")
    player = relationship("Player")

class RatingSnapshot(Base):
    """Готовый рейтинг: 6 месяцев, годовой, победители. period_type: month|annual|winners; period_key: 2025-01|2025|all"""
    __tablename__ = "rating_snapshot"
    id = Column(Integer, primary_key=True, index=True)
    period_type = Column(String, nullable=False)
    period_key = Column(String, nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    points = Column(Integer, nullable=False)
    rank = Column(Integer, nullable=False)
    
    player = relationship("Player")

class Player(Base):
    __tablename__ = "players"
    
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(Integer, unique=True, index=True)
    nickname = Column(String, nullable=False)
    rating = Column(Integer, default=0)
    knockouts = Column(Integer, default=0)
    no_show_count = Column(Integer, default=0)  # кол-во игр: записался и не сходил (редактируется в админке)
    is_admin = Column(Boolean, default=False)
    banned = Column(Boolean, default=False)
    avatar_url = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    registrations = relationship("Registration", back_populates="player")
    tournament_results = relationship("TournamentResult", back_populates="player")

class Registration(Base):
    __tablename__ = "registrations"
    
    id = Column(Integer, primary_key=True, index=True)
    tournament_id = Column(Integer, ForeignKey("tournaments.id"))
    player_id = Column(Integer, ForeignKey("players.id"))
    registered_at = Column(DateTime, default=datetime.utcnow)
    cancelled = Column(Boolean, default=False)
    attended = Column(Boolean, default=None)  # None — не отмечено, True — пришёл, False — не пришёл (+1 no_show)
    
    tournament = relationship("Tournament", back_populates="registrations")
    player = relationship("Player", back_populates="registrations")


class TournamentQueue(Base):
    """Очередь на турнир: при отказе первого в очереди переводят в участники."""
    __tablename__ = "tournament_queue"
    
    id = Column(Integer, primary_key=True, index=True)
    tournament_id = Column(Integer, ForeignKey("tournaments.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    tournament = relationship("Tournament")
    player = relationship("Player")


class TournamentRebuy(Base):
    """Докупы игроков в турнире."""
    __tablename__ = "tournament_rebuys"
    
    id = Column(Integer, primary_key=True, index=True)
    tournament_id = Column(Integer, ForeignKey("tournaments.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    tournament = relationship("Tournament")
    player = relationship("Player")


class TournamentElimination(Base):
    """Вылеты игроков из турнира. place - место вылета (1 = первый вылетел, 2 = второй и т.д.)."""
    __tablename__ = "tournament_eliminations"
    
    id = Column(Integer, primary_key=True, index=True)
    tournament_id = Column(Integer, ForeignKey("tournaments.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    place = Column(Integer, nullable=False)  # Порядок вылета (1, 2, 3, ...)
    eliminated_at = Column(DateTime, default=datetime.utcnow)
    
    tournament = relationship("Tournament")
    player = relationship("Player")


class NicknameChangeRequest(Base):
    """Заявка на смену ника: pending → approve (ник меняется) / reject (остаётся старый)."""
    __tablename__ = "nickname_change_requests"
    
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    old_nickname = Column(String, nullable=False)
    new_nickname = Column(String, nullable=False)
    status = Column(String, default="pending")  # pending | approved | rejected
    created_at = Column(DateTime, default=datetime.utcnow)
    reviewed_at = Column(DateTime)
    
    player = relationship("Player")


# Создать таблицы
Base.metadata.create_all(bind=engine)


def migrate_tournament_new_fields():
    """Добавить новые поля в tournaments: rebuy_price, tournament_url_token, blind_levels, break_duration, break_every_levels, tournament_state, current_level, level_start_time, remaining_time_seconds."""
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            info = conn.execute(text("SELECT name FROM pragma_table_info('tournaments')"))
            existing = {r[0] for r in info}
        for col, def_sql in [
            ("rebuy_price", "INTEGER DEFAULT 0"),
            ("tournament_url_token", "VARCHAR"),
            ("blind_levels", "TEXT"),
            ("break_duration", "INTEGER DEFAULT 15"),
            ("break_every_levels", "INTEGER DEFAULT 3"),
            ("tournament_state", "VARCHAR DEFAULT 'not_started'"),
            ("current_level", "INTEGER DEFAULT 0"),
            ("level_start_time", "DATETIME"),
            ("remaining_time_seconds", "INTEGER"),
        ]:
            if col in existing:
                continue
            try:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE tournaments ADD COLUMN {col} {def_sql}"))
            except Exception as e:
                print(f"[migrate] add tournaments.{col}: {e}")
    except Exception as e:
        print(f"[migrate] tournament_new_fields: {e}")


migrate_tournament_new_fields()


def migrate_tournament_rebuys():
    """Создать таблицу докупов."""
    from sqlalchemy import text
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS tournament_rebuys (
                    id INTEGER NOT NULL PRIMARY KEY,
                    tournament_id INTEGER NOT NULL,
                    player_id INTEGER NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))
    except Exception as e:
        print(f"[migrate] tournament_rebuys: {e}")


migrate_tournament_rebuys()


def migrate_tournament_eliminations():
    """Создать таблицу вылетов."""
    from sqlalchemy import text
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS tournament_eliminations (
                    id INTEGER NOT NULL PRIMARY KEY,
                    tournament_id INTEGER NOT NULL,
                    player_id INTEGER NOT NULL,
                    place INTEGER NOT NULL,
                    eliminated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))
    except Exception as e:
        print(f"[migrate] tournament_eliminations: {e}")


migrate_tournament_eliminations()


def _run_migrations():
    """Миграции: добавить points_per_place, status; удалить location, features из tournaments."""
    from sqlalchemy import text
    with engine.connect() as conn:
        info = conn.execute(text("SELECT name FROM pragma_table_info('tournaments')"))
        existing = {r[0] for r in info}
    with engine.begin() as conn:
        if "points_per_place" not in existing:
            conn.execute(text("ALTER TABLE tournaments ADD COLUMN points_per_place TEXT"))
        if "status" not in existing:
            conn.execute(text("ALTER TABLE tournaments ADD COLUMN status VARCHAR DEFAULT 'active'"))
        for col in ("location", "features"):
            if col in existing:
                try:
                    conn.execute(text(f"ALTER TABLE tournaments DROP COLUMN {col}"))
                except Exception as e:
                    print(f"[migrate] DROP COLUMN {col} failed (SQLite < 3.35?): {e}")


_run_migrations()


def migrate_add_player_columns():
    """Добавить колонки no_show_count и banned в players, если их нет"""
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            info = conn.execute(text("SELECT name FROM pragma_table_info('players')"))
            existing = {r[0] for r in info}
        for col, def_sql in [
            ("no_show_count", "INTEGER DEFAULT 0"),
            ("banned", "INTEGER DEFAULT 0"),
        ]:
            if col in existing:
                continue
            try:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE players ADD COLUMN {col} {def_sql}"))
            except Exception:
                pass
    except Exception:
        pass
migrate_add_player_columns()


def migrate_add_registration_attended():
    """Добавить колонку attended в registrations, если её нет."""
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            info = conn.execute(text("SELECT name FROM pragma_table_info('registrations')"))
            existing = {r[0] for r in info}
        if "attended" in existing:
            return
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE registrations ADD COLUMN attended INTEGER"))
    except Exception as e:
        print(f"[migrate] add registration.attended: {e}")


migrate_add_registration_attended()


def migrate_remove_registered_count():
    """Удалить колонку registered_count из tournaments."""
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            info = conn.execute(text("SELECT name FROM pragma_table_info('tournaments')"))
            existing = {r[0] for r in info}
        if "registered_count" not in existing:
            return
        # SQLite не поддерживает DROP COLUMN напрямую в старых версиях
        # Используем пересоздание таблицы
        with engine.begin() as conn:
            try:
                # Пробуем удалить колонку (работает в SQLite 3.35.0+)
                conn.execute(text("ALTER TABLE tournaments DROP COLUMN registered_count"))
            except Exception as e:
                print(f"[migrate] DROP COLUMN registered_count failed (SQLite < 3.35?): {e}")
                # Если не получилось, колонка останется, но не будет использоваться
    except Exception as e:
        print(f"[migrate] remove registered_count: {e}")


migrate_remove_registered_count()


def migrate_tournament_queue():
    """Создать таблицу очереди на турнир, если нет."""
    from sqlalchemy import text
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS tournament_queue (
                    id INTEGER NOT NULL PRIMARY KEY,
                    tournament_id INTEGER NOT NULL,
                    player_id INTEGER NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))
    except Exception as e:
        print(f"[migrate] tournament_queue: {e}")


migrate_tournament_queue()


def migrate_nickname_change_requests():
    """Создать таблицу заявок на смену ника."""
    from sqlalchemy import text
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS nickname_change_requests (
                    id INTEGER NOT NULL PRIMARY KEY,
                    player_id INTEGER NOT NULL,
                    old_nickname VARCHAR NOT NULL,
                    new_nickname VARCHAR NOT NULL,
                    status VARCHAR DEFAULT 'pending',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at DATETIME
                )
            """))
    except Exception as e:
        print(f"[migrate] nickname_change_requests: {e}")


migrate_nickname_change_requests()

# Загрузка хешированного пароля админа
ADMIN_PASSWORD_HASH_FILE = "admin_password_hash.txt"
ADMIN_PASSWORD_FILE = "admin_password.txt"  # Старый файл для обратной совместимости

def get_admin_password_hash():
    """Загрузить хеш пароля админа"""
    # Сначала проверяем новый файл с хешем
    if os.path.exists(ADMIN_PASSWORD_HASH_FILE):
        with open(ADMIN_PASSWORD_HASH_FILE, 'r') as f:
            return f.read().strip()
    
    # Если хеша нет, проверяем старый файл (для миграции)
    if os.path.exists(ADMIN_PASSWORD_FILE):
        with open(ADMIN_PASSWORD_FILE, 'r') as f:
            plain_password = f.read().strip()
        # Хешируем старый пароль и сохраняем
        hashed = bcrypt.hashpw(plain_password.encode('utf-8'), bcrypt.gensalt())
        with open(ADMIN_PASSWORD_HASH_FILE, 'w') as f:
            f.write(hashed.decode('utf-8'))
        print("⚠️  Старый пароль автоматически захеширован. Удалите admin_password.txt")
        return hashed.decode('utf-8')
    
    # Если файлов нет, создаем хеш для пароля по умолчанию
    default_password = "admin123"
    hashed = bcrypt.hashpw(default_password.encode('utf-8'), bcrypt.gensalt())
    with open(ADMIN_PASSWORD_HASH_FILE, 'w') as f:
        f.write(hashed.decode('utf-8'))
    print("⚠️  Создан хеш для пароля по умолчанию. Смените пароль!")
    return hashed.decode('utf-8')

def verify_admin_password(password: str) -> bool:
    """Проверка пароля админа"""
    password_hash = get_admin_password_hash()
    try:
        return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
    except Exception as e:
        print(f"Ошибка проверки пароля: {e}")
        return False

# Функции безопасности
def escape_html(text):
    """Экранирование HTML для защиты от XSS"""
    if text is None:
        return ""
    return html_escape.escape(str(text))

def sanitize_input(text, max_length=1000):
    """Очистка и валидация входных данных"""
    if not text:
        return ""
    text = str(text).strip()
    if len(text) > max_length:
        text = text[:max_length]
    return escape_html(text)

def validate_tournament_name(name):
    """Валидация названия турнира"""
    if not name or len(name.strip()) == 0:
        raise ValueError("Название турнира не может быть пустым")
    if len(name) > 200:
        raise ValueError("Название турнира слишком длинное")
    return sanitize_input(name, 200)

# Токены для админов (в продакшене использовать Redis или БД)
admin_tokens = {}
TOKEN_EXPIRY_HOURS = 24  # Токены действительны 24 часа

def is_token_valid(token):
    """Проверка валидности токена"""
    if token not in admin_tokens:
        return False
    token_time = admin_tokens[token]
    if datetime.utcnow() - token_time > timedelta(hours=TOKEN_EXPIRY_HOURS):
        del admin_tokens[token]
        return False
    return True

def _parse_points_per_place(v) -> Optional[str]:
    """Принять dict, str JSON или "1:100, 2:90" -> JSON строка {"1":100,"2":90}"""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, dict):
        return json.dumps({str(k): int(val) for k, val in v.items() if val is not None and int(val) != 0}) if v else None
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            d = json.loads(s)
            return json.dumps({str(k): int(val) for k, val in (d if isinstance(d, dict) else {}).items() if int(val) != 0}) if d else None
        except json.JSONDecodeError:
            out = {}
            for part in s.replace("，", ",").split(","):
                part = part.strip()
                if ":" in part:
                    k, val = part.split(":", 1)
                    try:
                        pts = int(val.strip())
                        if pts != 0:
                            out[str(k.strip())] = pts
                    except ValueError:
                        pass
            return json.dumps(out) if out else None
    return None


# Pydantic модели
class TournamentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=5000)
    date: datetime
    address: Optional[str] = Field(None, max_length=500)
    max_players: int = Field(50, ge=1, le=1000)
    price: int = Field(1200, ge=0)
    rebuy_price: Optional[int] = Field(0, ge=0)
    rules: Optional[str] = Field(None, max_length=10000)
    points_per_place: Optional[str] = Field(None, max_length=2000)  # JSON или "1:100, 2:90"
    
    @validator('name')
    def validate_name(cls, v):
        return validate_tournament_name(v)
    
    @validator('date', pre=True)
    def parse_date(cls, v):
        if isinstance(v, datetime):
            return v.replace(tzinfo=None) if v.tzinfo else v
        if isinstance(v, str):
            s = v.strip().replace(" ", "T", 1)
            if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$", s):
                s += ":00"
            try:
                return datetime.fromisoformat(s).replace(tzinfo=None)
            except ValueError:
                pass
        raise ValueError("Некорректный формат даты (ожидается YYYY-MM-DD HH:MM или YYYY-MM-DDTHH:MM:SS)")
    
    @validator('description', 'address', 'rules')
    def sanitize_text_fields(cls, v):
        if v:
            return sanitize_input(v, max_length=10000)
        return v
    
    @validator('points_per_place')
    def validate_points(cls, v):
        return _parse_points_per_place(v)


class TournamentResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    date: datetime
    address: Optional[str]
    max_players: int
    registered: int
    is_full: bool
    price: int
    rules: Optional[str]
    points_per_place: Optional[str]
    status: str
    is_registered: bool = False
    queue_position: Optional[int] = None  # 1-based, только если в очереди
    
    class Config:
        from_attributes = True

class PlayerResponse(BaseModel):
    id: int
    telegram_id: Optional[int]
    nickname: str
    rating: int
    knockouts: int
    is_admin: bool
    avatar_url: Optional[str]
    
    class Config:
        from_attributes = True

class AdminLoginRequest(BaseModel):
    password: str


class PlayerUpdate(BaseModel):
    nickname: Optional[str] = Field(None, max_length=200)
    rating: Optional[int] = Field(None, ge=0)
    knockouts: Optional[int] = Field(None, ge=0)
    no_show_count: Optional[int] = Field(None, ge=0)
    banned: Optional[bool] = None


class RegistrationCreate(BaseModel):
    tournament_id: int = Field(..., gt=0)
    player_id: int = Field(..., gt=0)


class RegistrationAttendedUpdate(BaseModel):
    attended: Optional[bool] = None  # True — пришёл, False — не пришёл (+1 no_show), None — не отмечено


class ResultItem(BaseModel):
    place: int = Field(..., ge=1)
    player_id: int = Field(..., gt=0)


class ResultsPayload(BaseModel):
    results: List[ResultItem]


def _month_bounds(y: int, m: int):
    if m == 12:
        return date(y, 12, 1), date(y, 12, 31)
    return date(y, m, 1), date(y, m + 1, 1) - timedelta(days=1)


def recalc_rating_snapshots(db: Session) -> None:
    """Пересчитать снимки рейтинга: 6 месяцев (включая текущий), годовой, победители. Исключать banned."""
    today = date.today()
    month_names = ("", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")
    to_update = []  # (period_type, period_key, label, start_date, end_date)

    for i in range(6):
        y, m = today.year, today.month - i
        while m <= 0:
            m += 12
            y -= 1
        start_d, end_d = _month_bounds(y, m)
        to_update.append(("month", f"{y}-{m:02d}", f"{month_names[m]} | {y}", start_d, end_d))

    y = today.year
    to_update.append(("annual", str(y), str(y), date(y, 1, 1), date(y, 12, 31)))
    to_update.append(("winners", "all", "Победители", date(2000, 1, 1), date(2100, 12, 31)))

    for period_type, period_key, label, start_d, end_d in to_update:
        db.query(RatingSnapshot).filter(
            RatingSnapshot.period_type == period_type,
            RatingSnapshot.period_key == period_key
        ).delete(synchronize_session=False)

        subq = db.query(
            TournamentRating.player_id,
            func.sum(TournamentRating.points).label("pts")
        ).join(Player, Player.id == TournamentRating.player_id).filter(
            or_(Player.banned == False, Player.banned.is_(None)),
            TournamentRating.rating_date >= start_d,
            TournamentRating.rating_date <= end_d
        ).group_by(TournamentRating.player_id).subquery()

        rows = db.query(subq.c.player_id, subq.c.pts).order_by(subq.c.pts.desc()).all()
        for rk, (pid, pts) in enumerate(rows, 1):
            db.add(RatingSnapshot(period_type=period_type, period_key=period_key, player_id=pid, points=int(pts), rank=rk))
    db.flush()


# FastAPI приложение
app = FastAPI(title="PockerKursk API")

# Rate Limiting
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS - ограничить только нужные домены
ALLOWED_ORIGINS = [
    "https://pokerkursk.ru",
    "https://www.pokerkursk.ru",
    "http://localhost:8080",    # Для локальной разработки
    "http://127.0.0.1:8080",
]

# Для локальной разработки разрешаем все origins (только для разработки!)
# В продакшене используйте только ALLOWED_ORIGINS
DEVELOPMENT = os.getenv("DEVELOPMENT", "false").lower() == "true"

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS if not DEVELOPMENT else ["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
    expose_headers=["*"],
)

# Зависимость для получения сессии БД
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# API endpoints
@app.get("/api/tournaments/upcoming", response_model=TournamentResponse)
@limiter.limit("30/minute")
def get_upcoming_tournament(request: Request, db: Session = Depends(get_db)):
    # Используем datetime.now() для сравнения с naive datetime в БД
    # Если даты в БД хранятся в локальном времени сервера
    now = datetime.now()
    now_utc = datetime.utcnow()
    
    # Логирование для отладки
    all_tournaments = db.query(Tournament).all()
    print(f"[DEBUG] Current local time: {now}")
    print(f"[DEBUG] Current UTC time: {now_utc}")
    print(f"[DEBUG] Total tournaments in DB: {len(all_tournaments)}")
    for t in all_tournaments:
        comparison_local = t.date >= now
        comparison_utc = t.date >= now_utc
        print(f"[DEBUG] Tournament {t.id}: {t.name}, date: {t.date}, date >= now(local): {comparison_local}, date >= now(utc): {comparison_utc}")
    
    # Пробуем найти турнир с локальным временем
    tournament = db.query(Tournament).filter(
        Tournament.date >= now
    ).order_by(Tournament.date.asc()).first()
    
    # Если не нашли с локальным временем, пробуем с UTC (на случай если даты в UTC)
    if not tournament:
        tournament = db.query(Tournament).filter(
            Tournament.date >= now_utc
        ).order_by(Tournament.date.asc()).first()
    
    if not tournament:
        # Проверяем, есть ли вообще турниры в базе
        total_count = db.query(Tournament).count()
        if total_count == 0:
            print("[DEBUG] No tournaments in database at all")
        else:
            print(f"[DEBUG] Found {total_count} tournaments, but none with date >= {now} (local) or >= {now_utc} (UTC)")
        raise HTTPException(status_code=404, detail="No upcoming tournaments")
    
    registered_count = _count_registered_players(tournament.id, db)
    max_players = tournament.max_players or 0
    is_full = registered_count >= max_players if max_players > 0 else False
    
    return TournamentResponse(
        id=tournament.id,
        name=tournament.name,
        description=tournament.description,
        date=tournament.date,
        address=tournament.address,
        max_players=max_players,
        registered=registered_count,
        is_full=is_full,
        price=tournament.price,
        rules=tournament.rules,
        points_per_place=getattr(tournament, "points_per_place", None) or None,
        status=getattr(tournament, "status", None) or "active",
    )

@app.get("/api/tournaments/active", response_model=List[TournamentResponse])
@limiter.limit("60/minute")
def get_active_tournaments(request: Request, db: Session = Depends(get_db)):
    """Все активные турниры (status=active), по дате по возрастанию."""
    q = db.query(Tournament).filter(
        (Tournament.status == "active") | (Tournament.status.is_(None))
    ).order_by(Tournament.date.asc())
    tourneys = q.all()
    return [
        TournamentResponse(
            id=t.id,
            name=t.name,
            description=t.description,
            date=t.date,
            address=t.address,
            max_players=t.max_players,
            registered=_count_registered_players(t.id, db),
            is_full=_count_registered_players(t.id, db) >= (t.max_players or 0),
            price=t.price,
            rules=t.rules,
            points_per_place=getattr(t, "points_per_place", None) or None,
            status=getattr(t, "status", None) or "active",
        )
        for t in tourneys
    ]


def _count_registered_players(tournament_id: int, db: Session) -> int:
    """Подсчитать количество зарегистрированных игроков (не отмененных)."""
    return db.query(Registration).filter(
        Registration.tournament_id == tournament_id,
        Registration.cancelled == False
    ).count()

def _tournament_to_response(t: Tournament, is_registered: bool = False, queue_position: Optional[int] = None, db: Optional[Session] = None) -> dict:
    registered_count = 0
    if db:
        registered_count = _count_registered_players(t.id, db)
    else:
        # Fallback для случаев, когда db не передана
        registered_count = len([r for r in t.registrations if not r.cancelled]) if t.registrations else 0
    
    max_players = t.max_players or 0
    is_full = registered_count >= max_players if max_players > 0 else False
    
    return {
        "id": t.id,
        "name": t.name,
        "description": t.description,
        "date": t.date,
        "address": t.address,
        "max_players": max_players,
        "registered": registered_count,
        "is_full": is_full,
        "price": t.price or 0,
        "rules": t.rules,
        "points_per_place": getattr(t, "points_per_place", None) or None,
        "status": getattr(t, "status", None) or "active",
        "is_registered": is_registered,
        "queue_position": queue_position,
    }


@app.get("/api/tournaments/{tournament_id}", response_model=TournamentResponse)
@limiter.limit("30/minute")
def get_tournament(
    request: Request,
    tournament_id: int,
    user_id: Optional[int] = Query(None, description="Telegram user_id для is_registered и queue_position"),
    db: Session = Depends(get_db),
):
    tournament = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    is_reg = False
    qpos = None
    if user_id:
        player = db.query(Player).filter(Player.telegram_id == user_id).first()
        if player:
            reg = db.query(Registration).filter(
                Registration.tournament_id == tournament_id,
                Registration.player_id == player.id,
                Registration.cancelled == False,
            ).first()
            is_reg = reg is not None
            if not is_reg:
                qrows = db.query(TournamentQueue).filter(
                    TournamentQueue.tournament_id == tournament_id,
                ).order_by(TournamentQueue.created_at.asc()).all()
                for i, r in enumerate(qrows, 1):
                    if r.player_id == player.id:
                        qpos = i
                        break
    
    return TournamentResponse(**_tournament_to_response(tournament, is_registered=is_reg, queue_position=qpos, db=db))


class RegisterRequest(BaseModel):
    user_id: int = Field(..., gt=0)


class AgreementAcceptRequest(BaseModel):
    user_id: int = Field(..., gt=0, description="Telegram user id")
    nickname: str = Field("", max_length=200)


class UserStatusRequest(BaseModel):
    user_id: int = Field(..., gt=0)


class NicknameRequest(BaseModel):
    user_id: int = Field(..., gt=0)
    new_nickname: str = Field(..., min_length=1, max_length=100)


@app.get("/api/profile")
@limiter.limit("30/minute")
def get_profile(
    request: Request,
    user_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
):
    """Профиль: nickname, avatar_url, pending_nickname (если заявка на модерации)."""
    player = db.query(Player).filter(Player.telegram_id == user_id).first()
    if not player:
        return {"nickname": "", "avatar_url": None, "pending_nickname": None}
    pending = db.query(NicknameChangeRequest).filter(
        NicknameChangeRequest.player_id == player.id,
        NicknameChangeRequest.status == "pending",
    ).order_by(NicknameChangeRequest.created_at.desc()).first()
    return {
        "nickname": player.nickname or "",
        "avatar_url": getattr(player, "avatar_url", None),
        "pending_nickname": pending.new_nickname if pending else None,
    }


@app.post("/api/profile/nickname-request")
@limiter.limit("10/minute")
def create_nickname_request(request: Request, body: NicknameRequest, db: Session = Depends(get_db)):
    """Отправить заявку на смену ника на модерацию."""
    player = db.query(Player).filter(Player.telegram_id == body.user_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if getattr(player, "banned", False):
        raise HTTPException(status_code=403, detail="banned")
    new_nick = (body.new_nickname or "").strip()[:100]
    if not new_nick:
        raise HTTPException(status_code=400, detail="Никнейм не может быть пустым")
    if new_nick == (player.nickname or "").strip():
        return {"success": False, "message": "Новый никнейм совпадает с текущим"}
    existing = db.query(NicknameChangeRequest).filter(
        NicknameChangeRequest.player_id == player.id,
        NicknameChangeRequest.status == "pending",
    ).first()
    if existing:
        return {"success": False, "message": "У вас уже есть заявка на модерации"}
    req = NicknameChangeRequest(
        player_id=player.id,
        old_nickname=player.nickname or "",
        new_nickname=new_nick,
        status="pending",
    )
    db.add(req)
    db.commit()
    return {"success": True, "message": "Заявка отправлена на модерацию"}


@app.get("/api/profile/my-tournaments")
@limiter.limit("30/minute")
def get_my_tournaments(
    request: Request,
    user_id: int = Query(..., gt=0),
    tab: str = Query("active", regex="^(active|past)$"),
    db: Session = Depends(get_db),
):
    """Турниры пользователя: active — со статусом active, past — со статусом completed (завершённые)."""
    player = db.query(Player).filter(Player.telegram_id == user_id).first()
    if not player:
        return []
    q = (
        db.query(Tournament)
        .join(Registration, Registration.tournament_id == Tournament.id)
        .filter(
            Registration.player_id == player.id, Registration.cancelled == False
        )
    )
    if tab == "active":
        # Активные — статус active (или null)
        q = q.filter(or_(Tournament.status == "active", Tournament.status.is_(None)))
        q = q.order_by(Tournament.date.asc())
    else:
        # Прошедшие — статус completed (завершённые)
        q = q.filter(Tournament.status == "completed")
        q = q.order_by(Tournament.date.desc())
    tourneys = q.distinct().all()
    return [
        {
            "id": t.id,
            "name": t.name,
            "date": t.date.isoformat() if t.date else None,
            "address": t.address,
            "status": getattr(t, "status", None) or "active",
            "is_full": bool(t.is_full),
            "registered": _count_registered_players(t.id, db),
            "max_players": t.max_players or 0,
        }
        for t in tourneys
    ]


@app.post("/api/agreement/accept")
@limiter.limit("10/minute")
def agreement_accept(request: Request, body: AgreementAcceptRequest, db: Session = Depends(get_db)):
    """Создать/обновить игрока при принятии соглашения. TG ID Ник формируется из telegram_id и nickname."""
    user_id = body.user_id
    nickname = (body.nickname or "").strip() or f"User_{user_id}"
    nickname = sanitize_input(nickname, 200)
    player = db.query(Player).filter(Player.telegram_id == user_id).first()
    if player:
        if getattr(player, "banned", False):
            raise HTTPException(status_code=403, detail="banned")
        player.nickname = nickname
        db.commit()
        return {"success": True}
    player = Player(telegram_id=user_id, nickname=nickname)
    db.add(player)
    db.commit()
    return {"success": True}


@app.post("/api/user/status")
@limiter.limit("30/minute")
def user_status(request: Request, body: UserStatusRequest, db: Session = Depends(get_db)):
    """Проверить, забанен ли пользователь. user_id — Telegram ID."""
    player = db.query(Player).filter(Player.telegram_id == body.user_id).first()
    banned = bool(player and getattr(player, "banned", False))
    return {"banned": banned}


@app.post("/api/tournaments/{tournament_id}/register")
@limiter.limit("10/minute")  # 10 регистраций в минуту
def register_for_tournament(request: Request, tournament_id: int, register_request: RegisterRequest, db: Session = Depends(get_db)):
    import traceback
    try:
        res = _register_impl(tournament_id, register_request.user_id, db)
        if res is not None:
            return res
        return {"success": True, "message": "Регистрация успешна"}
    except HTTPException:
        raise
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Ошибка регистрации")


def _register_impl(tournament_id: int, user_id: int, db: Session):
    tournament = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    # Проверяем, начат ли турнир
    tournament_state = getattr(tournament, "tournament_state", None) or "not_started"
    if tournament_state in ("running", "paused", "completed"):
        return {"success": False, "message": "Турнир начат"}
    
    if tournament.is_full:
        return {"success": False, "message": "Турнир заполнен"}
    
    # Создать или найти игрока
    player = db.query(Player).filter(Player.telegram_id == user_id).first()
    if not player:
        player = Player(telegram_id=user_id, nickname=f"Player_{user_id}")
        db.add(player)
        db.commit()
        db.refresh(player)
    if getattr(player, "banned", False):
        return {"success": False, "message": "Доступ запрещён"}
    existing = db.query(Registration).filter(
        Registration.tournament_id == tournament_id,
        Registration.player_id == player.id,
        Registration.cancelled == False
    ).first()
    if existing:
        return {"success": False, "message": "Вы уже зарегистрированы"}

    # Создать регистрацию
    registration = Registration(
        tournament_id=tournament_id,
        player_id=player.id
    )
    db.add(registration)
    db.flush()  # Чтобы регистрация была видна при подсчете
    
    # Подсчитать количество зарегистрированных и проверить, заполнен ли турнир
    registered_count = _count_registered_players(tournament_id, db)
    if registered_count >= (tournament.max_players or 0):
        tournament.is_full = True
    else:
        tournament.is_full = False
    
    db.commit()


@app.post("/api/tournaments/{tournament_id}/unregister")
@limiter.limit("15/minute")
def unregister_from_tournament(
    request: Request,
    tournament_id: int,
    body: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Отказаться от места. Если есть очередь — первый в очереди получает место."""
    user_id = body.user_id
    tournament = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    player = db.query(Player).filter(Player.telegram_id == user_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    reg = db.query(Registration).filter(
        Registration.tournament_id == tournament_id,
        Registration.player_id == player.id,
        Registration.cancelled == False,
    ).first()
    if not reg:
        return {"success": False, "message": "Вы не зарегистрированы на этот турнир"}
    reg.cancelled = True
    db.flush()
    
    # Продвижение первого из очереди
    first_q = db.query(TournamentQueue).filter(
        TournamentQueue.tournament_id == tournament_id,
    ).order_by(TournamentQueue.created_at.asc()).first()
    if first_q:
        db.add(Registration(tournament_id=tournament_id, player_id=first_q.player_id))
        db.delete(first_q)
        db.flush()
    
    # Подсчитать количество зарегистрированных и обновить is_full
    registered_count = _count_registered_players(tournament_id, db)
    if registered_count >= (tournament.max_players or 0):
        tournament.is_full = True
    else:
        tournament.is_full = False
    
    db.commit()
    return {"success": True, "message": "Регистрация отменена"}


@app.post("/api/tournaments/{tournament_id}/queue")
@limiter.limit("15/minute")
def join_queue(
    request: Request,
    tournament_id: int,
    body: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Встать в очередь (только если турнир заполнен)."""
    user_id = body.user_id
    tournament = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    # Проверяем, начат ли турнир
    tournament_state = getattr(tournament, "tournament_state", None) or "not_started"
    if tournament_state in ("running", "paused", "completed"):
        return {"success": False, "message": "Турнир начат"}
    
    if not tournament.is_full:
        return {"success": False, "message": "Турнир ещё не заполнен, можно зарегистрироваться"}
    player = db.query(Player).filter(Player.telegram_id == user_id).first()
    if not player:
        player = Player(telegram_id=user_id, nickname=f"Player_{user_id}")
        db.add(player)
        db.commit()
        db.refresh(player)
    if getattr(player, "banned", False):
        return {"success": False, "message": "Доступ запрещён"}
    if db.query(Registration).filter(
        Registration.tournament_id == tournament_id,
        Registration.player_id == player.id,
        Registration.cancelled == False,
    ).first():
        return {"success": False, "message": "Вы уже зарегистрированы"}
    if db.query(TournamentQueue).filter(
        TournamentQueue.tournament_id == tournament_id,
        TournamentQueue.player_id == player.id,
    ).first():
        return {"success": False, "message": "Вы уже в очереди"}
    q = TournamentQueue(tournament_id=tournament_id, player_id=player.id)
    db.add(q)
    db.commit()
    db.refresh(q)
    rows = db.query(TournamentQueue).filter(
        TournamentQueue.tournament_id == tournament_id,
    ).order_by(TournamentQueue.created_at.asc()).all()
    pos = next((i for i, r in enumerate(rows, 1) if r.id == q.id), 1)
    return {"success": True, "message": "Вы в очереди", "queue_position": pos}


@app.post("/api/tournaments/{tournament_id}/queue/leave")
@limiter.limit("15/minute")
def leave_queue(
    request: Request,
    tournament_id: int,
    body: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Покинуть очередь."""
    user_id = body.user_id
    tournament = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    player = db.query(Player).filter(Player.telegram_id == user_id).first()
    if not player:
        return {"success": False, "message": "Игрок не найден"}
    q = db.query(TournamentQueue).filter(
        TournamentQueue.tournament_id == tournament_id,
        TournamentQueue.player_id == player.id,
    ).first()
    if not q:
        return {"success": False, "message": "Вы не в очереди"}
    db.delete(q)
    db.commit()
    return {"success": True, "message": "Вы покинули очередь"}


@app.get("/api/leaderboard", response_model=List[PlayerResponse])
@limiter.limit("30/minute")
def get_leaderboard(request: Request, db: Session = Depends(get_db)):
    q = db.query(Player).filter(Player.banned == False).order_by(Player.rating.desc()).limit(100)
    players = q.all()
    return players


_MONTH_NAMES = ("", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")


def _rating_period_to_key(period: str) -> tuple:
    """period: month_1..month_6, annual, winners -> (period_type, period_key, period_label)"""
    today = date.today()
    if period == "winners":
        return ("winners", "all", "Победители")
    if period == "annual":
        return ("annual", str(today.year), str(today.year))
    if period and period.startswith("month_") and len(period) == 7 and period[6] in "123456":
        i = int(period[6])
        y, m = today.year, today.month - (i - 1)
        while m <= 0:
            m += 12
            y -= 1
        pk = f"{y}-{m:02d}"
        return ("month", pk, f"{_MONTH_NAMES[m]} | {y}")
    return ("month", f"{today.year}-{today.month:02d}", f"{_MONTH_NAMES[today.month]} | {today.year}")


@app.get("/api/rating")
@limiter.limit("60/minute")
def get_rating(request: Request, period: str = "month_1", db: Session = Depends(get_db)):
    """period: month_1 (текущий)..month_6, annual, winners. Возвращает готовый снимок."""
    ptype, pkey, label = _rating_period_to_key(period)
    rows = db.query(RatingSnapshot, Player).join(Player, Player.id == RatingSnapshot.player_id).filter(
        RatingSnapshot.period_type == ptype,
        RatingSnapshot.period_key == pkey
    ).filter(or_(Player.banned == False, Player.banned.is_(None))).order_by(RatingSnapshot.rank.asc()).all()
    entries = [{"rank": r.rank, "player_id": r.player_id, "nickname": p.nickname or "", "points": r.points} for r, p in rows]
    return {"period_label": label, "period": period, "entries": entries}


# Временный диагностический эндпоинт (удалить после отладки)
@app.get("/api/debug/tournaments")
@limiter.limit("10/minute")
def debug_tournaments(request: Request, db: Session = Depends(get_db)):
    """Диагностический эндпоинт для проверки турниров в базе"""
    now = datetime.now()
    now_utc = datetime.utcnow()
    all_tournaments = db.query(Tournament).order_by(Tournament.date.asc()).all()
    
    return {
        "current_time_local": now.isoformat(),
        "current_time_utc": now_utc.isoformat(),
        "total_tournaments": len(all_tournaments),
        "tournaments": [{
            "id": t.id,
            "name": t.name,
            "date": t.date.isoformat(),
            "date_local_comparison": (t.date >= now),
            "date_utc_comparison": (t.date >= now_utc),
            "is_upcoming": (t.date >= now) or (t.date >= now_utc)
        } for t in all_tournaments]
    }

# Админ API
@app.options("/admin/login")
async def admin_login_options():
    """Обработка OPTIONS запросов для CORS preflight"""
    return {"status": "ok"}

@app.post("/admin/login")
@limiter.limit("5/minute")  # Максимум 5 попыток в минуту
def admin_login(request: Request, login_request: AdminLoginRequest, db: Session = Depends(get_db)):
    if verify_admin_password(login_request.password):
        token = secrets.token_urlsafe(32)
        admin_tokens[token] = datetime.utcnow()
        return {"success": True, "token": token}
    return {"success": False, "message": "Неверный пароль"}

def verify_admin_token(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Не авторизован")
    token = authorization.split(" ")[1]
    if not is_token_valid(token):
        raise HTTPException(status_code=401, detail="Неверный или истекший токен")
    return token

@app.get("/admin/tournaments")
@limiter.limit("60/minute")
def get_all_tournaments(request: Request, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    tournaments = db.query(Tournament).order_by(Tournament.date.desc()).all()
    return [{
        "id": t.id,
        "name": t.name,
        "date": t.date.isoformat(),
        "registered": _count_registered_players(t.id, db),
        "max_players": t.max_players,
        "status": getattr(t, "status", None) or "active",
        "points_per_place": getattr(t, "points_per_place", None),
    } for t in tournaments]


@app.get("/admin/tournaments/{tournament_id}")
@limiter.limit("60/minute")
def get_admin_tournament(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Просмотр турнира: полная информация для админки."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    return {
        "id": t.id,
        "name": t.name,
        "description": t.description,
        "date": t.date.isoformat() if t.date else None,
        "address": t.address,
        "max_players": t.max_players,
        "registered": _count_registered_players(t.id, db),
        "is_full": _count_registered_players(t.id, db) >= (t.max_players or 0),
        "price": t.price,
        "rebuy_price": getattr(t, "rebuy_price", None) or 0,
        "rules": t.rules,
        "points_per_place": getattr(t, "points_per_place", None),
        "status": getattr(t, "status", None) or "active",
    }


@app.get("/admin/tournaments/{tournament_id}/participants")
@limiter.limit("60/minute")
def get_tournament_participants(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    regs = db.query(Registration, Player).join(Player, Player.id == Registration.player_id).filter(
        Registration.tournament_id == tournament_id,
        Registration.cancelled == False,
    ).all()
    return [{"player_id": p.id, "nickname": p.nickname or "", "telegram_id": p.telegram_id} for r, p in regs]


@app.get("/admin/tournaments/{tournament_id}/results")
@limiter.limit("60/minute")
def get_tournament_results(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    res = db.query(TournamentResult, Player).join(Player, Player.id == TournamentResult.player_id).filter(
        TournamentResult.tournament_id == tournament_id
    ).order_by(TournamentResult.place.asc()).all()
    return [{"place": r.place, "player_id": r.player_id, "nickname": p.nickname or ""} for r, p in res]


@app.post("/admin/tournaments/{tournament_id}/results")
@limiter.limit("60/minute")
def save_tournament_results(request: Request, tournament_id: int, body: ResultsPayload, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    db.query(TournamentResult).filter(TournamentResult.tournament_id == tournament_id).delete(synchronize_session=False)
    for it in body.results:
        db.add(TournamentResult(tournament_id=tournament_id, player_id=it.player_id, place=it.place))
    db.commit()
    return {"success": True}


@app.post("/admin/tournaments/{tournament_id}/complete")
@limiter.limit("60/minute")
def complete_tournament(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    pp = {}
    if getattr(t, "points_per_place", None):
        try:
            pp = json.loads(t.points_per_place)
            if not isinstance(pp, dict):
                pp = {}
        except Exception:
            pp = {}
    rating_date = t.date.date() if hasattr(t.date, "date") else t.date
    db.query(TournamentRating).filter(TournamentRating.tournament_id == tournament_id).delete(synchronize_session=False)
    for res in db.query(TournamentResult).filter(TournamentResult.tournament_id == tournament_id).all():
        pts = pp.get(str(res.place), pp.get(res.place, 0))
        try:
            pts = int(pts)
        except (TypeError, ValueError):
            pts = 0
        if pts > 0:
            db.add(TournamentRating(tournament_id=tournament_id, player_id=res.player_id, points=pts, rating_date=rating_date))
    t.status = "completed"
    db.flush()  # чтобы новые TournamentRating были видны в recalc
    recalc_rating_snapshots(db)
    db.commit()
    return {"success": True}


@app.post("/admin/tournaments")
@limiter.limit("20/minute")
def create_tournament(request: Request, tournament: TournamentCreate, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    tournament_dict = tournament.dict()
    # Убедиться, что rebuy_price сохранен
    if "rebuy_price" not in tournament_dict or tournament_dict["rebuy_price"] is None:
        tournament_dict["rebuy_price"] = 0
    db_tournament = Tournament(**tournament_dict)
    db.add(db_tournament)
    db.commit()
    db.refresh(db_tournament)
    return {"success": True, "id": db_tournament.id}

@app.delete("/admin/tournaments/{tournament_id}")
@limiter.limit("20/minute")
def delete_tournament(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    tournament = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    db.delete(tournament)
    db.commit()
    return {"success": True}


# --- Admin: модерация ников ---
@app.get("/admin/moderation/nicknames")
@limiter.limit("60/minute")
def get_moderation_nicknames(request: Request, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Список заявок на смену ника (только pending)."""
    rows = (
        db.query(NicknameChangeRequest, Player)
        .join(Player, Player.id == NicknameChangeRequest.player_id)
        .filter(NicknameChangeRequest.status == "pending")
        .order_by(NicknameChangeRequest.created_at.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "player_id": r.player_id,
            "telegram_id": p.telegram_id,
            "old_nickname": r.old_nickname,
            "new_nickname": r.new_nickname,
            "created_at": r.created_at.isoformat() if r.created_at else "",
        }
        for r, p in rows
    ]


@app.post("/admin/moderation/nicknames/{req_id}/approve")
@limiter.limit("60/minute")
def approve_nickname(request: Request, req_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    req = db.query(NicknameChangeRequest).filter(NicknameChangeRequest.id == req_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    if req.status != "pending":
        return {"success": False, "message": "Заявка уже обработана"}
    player = db.query(Player).filter(Player.id == req.player_id).first()
    if player:
        player.nickname = req.new_nickname
    req.status = "approved"
    req.reviewed_at = datetime.utcnow()
    db.commit()
    return {"success": True, "message": "Одобрено"}


@app.post("/admin/moderation/nicknames/{req_id}/reject")
@limiter.limit("60/minute")
def reject_nickname(request: Request, req_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    req = db.query(NicknameChangeRequest).filter(NicknameChangeRequest.id == req_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    if req.status != "pending":
        return {"success": False, "message": "Заявка уже обработана"}
    req.status = "rejected"
    req.reviewed_at = datetime.utcnow()
    db.commit()
    return {"success": True, "message": "Отклонено"}


# --- Admin: игроки ---
@app.get("/admin/players")
@limiter.limit("60/minute")
def get_admin_players(request: Request, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    players = db.query(Player).order_by(Player.id.asc()).all()
    return [{
        "id": p.id,
        "telegram_id": p.telegram_id,
        "nickname": p.nickname or "",
        "rating": getattr(p, "rating", 0) or 0,
        "knockouts": getattr(p, "knockouts", 0) or 0,
        "no_show_count": getattr(p, "no_show_count", 0) or 0,
        "banned": bool(getattr(p, "banned", False)),
    } for p in players]


@app.patch("/admin/players/{player_id}")
@limiter.limit("60/minute")
def update_player(request: Request, player_id: int, body: PlayerUpdate, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    player = db.query(Player).filter(Player.id == player_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    d = body.dict(exclude_unset=True)
    if "nickname" in d and d["nickname"] is not None:
        player.nickname = sanitize_input(str(d["nickname"]), 200) or player.nickname
    if "rating" in d and d["rating"] is not None:
        player.rating = int(d["rating"])
    if "knockouts" in d and d["knockouts"] is not None:
        player.knockouts = int(d["knockouts"])
    if "no_show_count" in d and d["no_show_count"] is not None:
        player.no_show_count = int(d["no_show_count"])
    if "banned" in d and d["banned"] is not None:
        player.banned = bool(d["banned"])
    db.commit()
    return {"success": True}


# --- Admin: регистрации ---
@app.get("/admin/registrations")
@limiter.limit("60/minute")
def get_admin_registrations(
    request: Request,
    tournament_id: Optional[int] = None,
    player_id: Optional[int] = None,
    token: str = Depends(verify_admin_token),
    db: Session = Depends(get_db),
):
    q = db.query(Registration).join(Tournament).join(Player).filter(Registration.cancelled == False)
    if tournament_id is not None:
        q = q.filter(Registration.tournament_id == tournament_id)
    if player_id is not None:
        q = q.filter(Registration.player_id == player_id)
    regs = q.order_by(Registration.registered_at.desc()).all()
    return [{
        "id": r.id,
        "tournament_id": r.tournament_id,
        "tournament_name": r.tournament.name if r.tournament else "",
        "player_id": r.player_id,
        "player_telegram_id": r.player.telegram_id if r.player else None,
        "player_nickname": r.player.nickname if r.player else "",
        "registered_at": r.registered_at.isoformat() if r.registered_at else "",
        "cancelled": bool(r.cancelled),
        "attended": getattr(r, "attended", None),
    } for r in regs]


@app.patch("/admin/registrations/{reg_id}")
@limiter.limit("60/minute")
def update_registration_attended(
    request: Request,
    reg_id: int,
    body: RegistrationAttendedUpdate,
    token: str = Depends(verify_admin_token),
    db: Session = Depends(get_db),
):
    """Отметить пришёл/не пришёл. «Нет» — +1 к no_show_count, смена «Нет» на «Да»/«—» — -1."""
    reg = db.query(Registration).filter(Registration.id == reg_id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    old = getattr(reg, "attended", None)
    reg.attended = body.attended
    p = db.query(Player).filter(Player.id == reg.player_id).first()
    if p:
        n = getattr(p, "no_show_count", 0) or 0
        if body.attended is False and old is not False:
            p.no_show_count = n + 1
        elif (body.attended is True or body.attended is None) and old is False:
            p.no_show_count = max(0, n - 1)
    db.commit()
    return {"success": True}


@app.post("/admin/registrations")
@limiter.limit("60/minute")
def create_registration(request: Request, body: RegistrationCreate, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    t = db.query(Tournament).filter(Tournament.id == body.tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    p = db.query(Player).filter(Player.id == body.player_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Player not found")
    ex = db.query(Registration).filter(
        Registration.tournament_id == body.tournament_id,
        Registration.player_id == body.player_id,
        Registration.cancelled == False,
    ).first()
    if ex:
        raise HTTPException(status_code=400, detail="Регистрация уже существует")
    if t.is_full:
        raise HTTPException(status_code=400, detail="Турнир заполнен")
    reg = Registration(tournament_id=body.tournament_id, player_id=body.player_id)
    db.add(reg)
    db.flush()
    
    # Подсчитать количество зарегистрированных и обновить is_full
    registered_count = _count_registered_players(body.tournament_id, db)
    if registered_count >= t.max_players:
        t.is_full = True
    else:
        t.is_full = False
    
    db.commit()
    return {"success": True, "id": reg.id}


@app.delete("/admin/registrations/{reg_id}")
@limiter.limit("60/minute")
def delete_registration(request: Request, reg_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    reg = db.query(Registration).filter(Registration.id == reg_id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    t = reg.tournament
    db.delete(reg)
    db.flush()
    
    # Подсчитать количество зарегистрированных и обновить is_full
    if t:
        registered_count = _count_registered_players(t.id, db)
        if registered_count >= t.max_players:
            t.is_full = True
        else:
            t.is_full = False
    
    db.commit()
    return {"success": True}


# --- Admin: Управление турниром ---
@app.get("/admin/tournaments/{tournament_id}/queue")
@limiter.limit("60/minute")
def get_tournament_queue(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Получить очередь на турнир."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    queue = db.query(TournamentQueue, Player).join(Player, Player.id == TournamentQueue.player_id).filter(
        TournamentQueue.tournament_id == tournament_id
    ).order_by(TournamentQueue.created_at.asc()).all()
    return [{"player_id": p.id, "nickname": p.nickname or "", "telegram_id": p.telegram_id} for q, p in queue]


@app.get("/admin/tournaments/{tournament_id}/state")
@limiter.limit("60/minute")
def get_tournament_state(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Получить состояние турнира."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    return {
        "status": getattr(t, "tournament_state", None) or "not_started",
        "current_level": getattr(t, "current_level", None) or 0,
        "level_start_time": t.level_start_time.isoformat() if getattr(t, "level_start_time", None) else None
    }


def _parse_blind_levels(blind_levels_str):
    """Парсит blind_levels, поддерживая старый (массив) и новый (объект с levels и breaks) форматы."""
    levels = []
    breaks = []
    if blind_levels_str:
        try:
            blind_data = json.loads(blind_levels_str)
            # Поддержка нового формата: {"levels": [...], "breaks": [...]}
            if isinstance(blind_data, dict):
                levels = blind_data.get("levels", [])
                breaks = blind_data.get("breaks", [])
            else:
                # Старый формат: просто массив уровней
                levels = blind_data if isinstance(blind_data, list) else []
        except:
            levels = []
    return levels, breaks


@app.get("/admin/tournaments/{tournament_id}/blind-levels")
@limiter.limit("60/minute")
def get_tournament_blind_levels(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Получить уровни блайндов."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    levels, breaks = _parse_blind_levels(getattr(t, "blind_levels", None))
    
    # Если breaks пустой, конвертируем старый формат
    if not breaks and getattr(t, "break_every_levels", None):
        breaks = [{
            "after_level": getattr(t, "break_every_levels", None) or 3,
            "duration": getattr(t, "break_duration", None) or 15
        }]
    
    return {
        "levels": levels,
        "breaks": breaks,
        "break_duration": getattr(t, "break_duration", None) or 15,  # Для обратной совместимости
        "break_every_levels": getattr(t, "break_every_levels", None) or 3  # Для обратной совместимости
    }


@app.post("/admin/tournaments/{tournament_id}/blind-levels")
@limiter.limit("60/minute")
def save_tournament_blind_levels(request: Request, tournament_id: int, body: dict, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Сохранить уровни блайндов."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    levels = body.get("levels", [])
    breaks = body.get("breaks", [])
    
    # Сохраняем в новом формате: {"levels": [...], "breaks": [...]}
    blind_data = {
        "levels": levels,
        "breaks": breaks
    }
    t.blind_levels = json.dumps(blind_data)
    
    # Для обратной совместимости сохраняем также в старых полях (берем первый перерыв если есть)
    if breaks and len(breaks) > 0:
        first_break = breaks[0]
        t.break_duration = first_break.get("duration", 15)
        t.break_every_levels = first_break.get("after_level", 3)
    else:
        # Если перерывов нет, используем значения из body или дефолтные
        t.break_duration = body.get("break_duration", 15)
        t.break_every_levels = body.get("break_every_levels", 3)
    
    db.commit()
    return {"success": True}


@app.post("/admin/tournaments/{tournament_id}/url")
@limiter.limit("60/minute")
def generate_tournament_url(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Сгенерировать URL для турнира."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    if not getattr(t, "tournament_url_token", None):
        t.tournament_url_token = secrets.token_urlsafe(32)
        db.commit()
    # Используем хост из заголовка или из URL
    host = request.headers.get("Host", request.url.netloc)
    scheme = request.headers.get("X-Forwarded-Proto", request.url.scheme)
    if scheme == "http" and "443" in host:
        scheme = "https"
    base_url = f"{scheme}://{host}"
    url = f"{base_url}/tournament/{t.tournament_url_token}"
    return {"url": url}


@app.get("/admin/tournaments/{tournament_id}/url")
@limiter.limit("60/minute")
def get_tournament_url(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Получить URL турнира."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    if not getattr(t, "tournament_url_token", None):
        return {"url": ""}
    # Используем хост из заголовка или из URL
    host = request.headers.get("Host", request.url.netloc)
    scheme = request.headers.get("X-Forwarded-Proto", request.url.scheme)
    if scheme == "http" and "443" in host:
        scheme = "https"
    base_url = f"{scheme}://{host}"
    url = f"{base_url}/tournament/{t.tournament_url_token}"
    return {"url": url}


@app.post("/admin/tournaments/{tournament_id}/rebuy")
@limiter.limit("60/minute")
def mark_rebuy(request: Request, tournament_id: int, body: dict, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Отметить докуп игрока."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    player_id = body.get("player_id")
    if not player_id:
        raise HTTPException(status_code=400, detail="player_id required")
    rebuy = TournamentRebuy(tournament_id=tournament_id, player_id=player_id)
    db.add(rebuy)
    db.commit()
    return {"success": True}


@app.get("/admin/tournaments/{tournament_id}/rebuy-count/{player_id}")
@limiter.limit("60/minute")
def get_rebuy_count(request: Request, tournament_id: int, player_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Получить количество докупов игрока."""
    count = db.query(TournamentRebuy).filter(
        TournamentRebuy.tournament_id == tournament_id,
        TournamentRebuy.player_id == player_id
    ).count()
    return {"count": count}


@app.get("/admin/tournaments/{tournament_id}/eliminations")
@limiter.limit("60/minute")
def get_tournament_eliminations(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Получить список вылетов игроков."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    eliminations = db.query(TournamentElimination).filter(
        TournamentElimination.tournament_id == tournament_id
    ).order_by(TournamentElimination.place.asc()).all()
    return [{"player_id": e.player_id, "place": e.place} for e in eliminations]


@app.post("/admin/tournaments/{tournament_id}/eliminate")
@limiter.limit("60/minute")
def mark_eliminated(request: Request, tournament_id: int, body: dict, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Отметить вылет игрока."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    player_id = body.get("player_id")
    if not player_id:
        raise HTTPException(status_code=400, detail="player_id required")
    # Найти следующий номер места
    max_place = db.query(func.max(TournamentElimination.place)).filter(
        TournamentElimination.tournament_id == tournament_id
    ).scalar() or 0
    elimination = TournamentElimination(
        tournament_id=tournament_id,
        player_id=player_id,
        place=max_place + 1
    )
    db.add(elimination)
    db.commit()
    return {"success": True, "place": max_place + 1}


@app.post("/admin/tournaments/{tournament_id}/start")
@limiter.limit("60/minute")
def start_tournament(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Начать турнир."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    # Получить уровни блайндов
    levels, _ = _parse_blind_levels(getattr(t, "blind_levels", None))
    
    # Определить длительность первого уровня
    if len(levels) > 0:
        level_duration = levels[0].get("duration", 27) * 60
    else:
        level_duration = 27 * 60  # 27 минут по умолчанию
    
    # Если турнир был на паузе, используем сохраненное время
    # Иначе устанавливаем полное время уровня (27:00)
    if t.tournament_state == "paused" and getattr(t, "remaining_time_seconds", None) is not None:
        # Используем сохраненное время
        remaining = t.remaining_time_seconds
        # Устанавливаем level_start_time так, чтобы при вычислении получилось сохраненное время
        elapsed = level_duration - remaining
        t.level_start_time = datetime.utcnow() - timedelta(seconds=elapsed)
        print(f"[Start] Using saved remaining_time: {remaining} seconds")
    else:
        # Новый запуск - устанавливаем полное время
        t.remaining_time_seconds = level_duration
        t.level_start_time = datetime.utcnow()
        print(f"[Start] New tournament, setting time to: {level_duration} seconds")
    
    t.tournament_state = "running"
    t.current_level = 1
    # Закрыть регистрацию (установить is_full = True, чтобы регистрация была недоступна)
    t.is_full = True
    db.commit()
    return {"success": True}


@app.post("/admin/tournaments/{tournament_id}/pause")
@limiter.limit("60/minute")
def pause_tournament(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Поставить турнир на паузу."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    # Сохранить оставшееся время при паузе
    if t.tournament_state == "running" and getattr(t, "level_start_time", None):
        # Вычислить оставшееся время и сохранить его в БД
        level_start = t.level_start_time
        elapsed = (datetime.utcnow() - level_start).total_seconds()
        
        # Получить длительность текущего уровня
        levels, _ = _parse_blind_levels(getattr(t, "blind_levels", None))
        
        level_duration = None
        current_level = getattr(t, "current_level", None) or 0
        if current_level > 0 and len(levels) > 0:
            level_idx = min(current_level - 1, len(levels) - 1)
            level_duration = levels[level_idx].get("duration", 27) * 60
        elif current_level > 0:
            level_duration = 27 * 60
        
        if level_duration is not None:
            remaining = max(0, level_duration - elapsed)
            t.remaining_time_seconds = int(remaining)
            print(f"[Pause] Saved remaining_time: {remaining} seconds")
    elif t.tournament_state == "not_started":
        # Если турнир еще не запущен, устанавливаем время 27:00
        levels, _ = _parse_blind_levels(getattr(t, "blind_levels", None))
        
        if len(levels) > 0:
            level_duration = levels[0].get("duration", 27) * 60
        else:
            level_duration = 27 * 60
        
        t.remaining_time_seconds = level_duration
        t.current_level = 1
        print(f"[Pause] Tournament not started, setting time to: {level_duration} seconds")
    
    t.tournament_state = "paused"
    db.commit()
    return {"success": True}


@app.post("/admin/tournaments/{tournament_id}/resume")
@limiter.limit("60/minute")
def resume_tournament(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Продолжить турнир."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    # При возобновлении используем сохраненное оставшееся время
    # Обновляем level_start_time так, чтобы при вычислении получилось сохраненное remaining_time_seconds
    if getattr(t, "remaining_time_seconds", None) is not None:
        # Получить длительность текущего уровня
        levels, _ = _parse_blind_levels(getattr(t, "blind_levels", None))
        
        level_duration = None
        current_level = getattr(t, "current_level", None) or 0
        if current_level > 0 and len(levels) > 0:
            level_idx = min(current_level - 1, len(levels) - 1)
            level_duration = levels[level_idx].get("duration", 27) * 60
        elif current_level > 0:
            level_duration = 27 * 60
        
        if level_duration is not None:
            # Устанавливаем level_start_time так, чтобы elapsed = level_duration - remaining_time_seconds
            remaining = t.remaining_time_seconds
            elapsed = level_duration - remaining
            # Сдвигаем время начала назад на elapsed секунд
            t.level_start_time = datetime.utcnow() - timedelta(seconds=elapsed)
            print(f"[Resume] Restored remaining_time: {remaining} seconds, adjusted level_start_time")
    
    t.tournament_state = "running"
    db.commit()
    return {"success": True}


@app.post("/admin/tournaments/{tournament_id}/complete-management")
@limiter.limit("60/minute")
def complete_tournament_management(request: Request, tournament_id: int, token: str = Depends(verify_admin_token), db: Session = Depends(get_db)):
    """Завершить турнир с инверсией мест."""
    t = db.query(Tournament).filter(Tournament.id == tournament_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    # Получить всех участников
    participants = db.query(Registration, Player).join(Player, Player.id == Registration.player_id).filter(
        Registration.tournament_id == tournament_id,
        Registration.cancelled == False
    ).all()
    
    # Получить вылеты
    eliminations = db.query(TournamentElimination).filter(
        TournamentElimination.tournament_id == tournament_id
    ).order_by(TournamentElimination.place.asc()).all()
    
    # Создать мапу: player_id -> порядок вылета (1 = первый вылетел)
    elimination_map = {e.player_id: e.place for e in eliminations}
    
    # Получить общее количество участников
    total_players = len(participants)
    
    # Удалить старые результаты и баллы
    db.query(TournamentResult).filter(TournamentResult.tournament_id == tournament_id).delete(synchronize_session=False)
    db.query(TournamentRating).filter(TournamentRating.tournament_id == tournament_id).delete(synchronize_session=False)
    
    # Создать результаты с инверсией мест
    # Первый вылетел = последнее место, последний вылетел = первое место
    results_to_add = []
    for r, p in participants:
        elimination_place = elimination_map.get(p.id, total_players + 1)  # Если не вылетел, считаем последним
        final_place = total_players - elimination_place + 1  # Инверсия
        results_to_add.append(TournamentResult(tournament_id=tournament_id, player_id=p.id, place=final_place))
        
        # Если игрок не вылетел (не был отмечен кнопкой "вылетел"), увеличиваем no_show_count
        if p.id not in elimination_map:
            current_no_show = getattr(p, "no_show_count", 0) or 0
            p.no_show_count = current_no_show + 1
    
    # Добавить все результаты
    for res in results_to_add:
        db.add(res)
    
    # Сохранить результаты, чтобы они были видны при запросе
    db.flush()
    
    # Начислить баллы
    pp = {}
    if getattr(t, "points_per_place", None):
        try:
            pp = json.loads(t.points_per_place)
            if not isinstance(pp, dict):
                pp = {}
        except Exception:
            pp = {}
    
    # Получить дату турнира (только дата, без времени)
    if isinstance(t.date, datetime):
        rating_date = t.date.date()
    elif isinstance(t.date, date):
        rating_date = t.date
    else:
        # Если это строка, попробуем распарсить
        try:
            rating_date = datetime.fromisoformat(str(t.date)).date()
        except:
            rating_date = date.today()
    
    # Начислить баллы за места
    for res in db.query(TournamentResult).filter(TournamentResult.tournament_id == tournament_id).all():
        pts = pp.get(str(res.place), pp.get(res.place, 0))
        try:
            pts = int(pts)
        except (TypeError, ValueError):
            pts = 0
        if pts > 0:
            rating = TournamentRating(
                tournament_id=tournament_id,
                player_id=res.player_id,
                points=pts,
                rating_date=rating_date
            )
            db.add(rating)
    
    t.status = "completed"
    t.tournament_state = "completed"
    t.tournament_url_token = None  # URL больше не действителен
    db.flush()  # Сохранить изменения перед recalc
    recalc_rating_snapshots(db)
    db.commit()
    return {"success": True}


# --- Публичный API для отображения турнира по URL ---
@app.get("/api/tournament/{token}")
@limiter.limit("300/minute")  # Увеличен лимит для публичного отображения (много вкладок)
def get_tournament_by_token(request: Request, token: str, db: Session = Depends(get_db)):
    """Получить турнир по токену для публичного отображения."""
    t = db.query(Tournament).filter(Tournament.tournament_url_token == token).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    
    # Получить уровни блайндов
    levels, _ = _parse_blind_levels(getattr(t, "blind_levels", None))
    
    # Вычислить текущее состояние
    state = getattr(t, "tournament_state", None) or "not_started"
    current_level = getattr(t, "current_level", None) or 0
    level_start_time = getattr(t, "level_start_time", None)
    
    # Если турнир запущен, но level_start_time не установлен, устанавливаем его
    if state == "running" and current_level > 0 and not level_start_time:
        t.level_start_time = datetime.utcnow()
        db.commit()
        db.refresh(t)
        level_start_time = t.level_start_time
    
    # Вычислить оставшееся время
    remaining_time = None
    is_break = False
    
    if state in ("running", "paused"):
        # Определить длительность уровня
        level_duration = None
        if current_level > 0 and len(levels) > 0:
            level_idx = min(current_level - 1, len(levels) - 1)
            level_duration = levels[level_idx].get("duration", 27) * 60  # в секундах
        elif current_level > 0:
            # Есть уровень, но нет уровней блайндов - используем значение по умолчанию
            level_duration = 27 * 60  # 27 минут
        
        print(f"[API] Tournament state: {state}, current_level: {current_level}, level_duration: {level_duration}, level_start_time: {level_start_time}, levels_count: {len(levels)}")
        
        if level_duration is not None:
            # Проверить, не перерыв ли сейчас
            if current_level > 0 and getattr(t, "break_every_levels", None):
                if current_level % t.break_every_levels == 0:
                    is_break = True
                    break_duration = (getattr(t, "break_duration", None) or 15) * 60
                    if state == "running" and level_start_time:
                        elapsed = (datetime.utcnow() - level_start_time).total_seconds()
                        remaining_time = max(0, break_duration - elapsed)
                    elif state == "paused" and getattr(t, "remaining_time_seconds", None) is not None:
                        # На паузе - используем сохраненное значение
                        remaining_time = t.remaining_time_seconds
                    elif state == "paused":
                        # На паузе, но нет сохраненного времени - используем полную длительность перерыва
                        remaining_time = break_duration
                    else:
                        # Нет времени начала - возвращаем полную длительность перерыва
                        remaining_time = break_duration
                else:
                    # Обычный уровень (не перерыв)
                    if state == "running" and level_start_time:
                        elapsed = (datetime.utcnow() - level_start_time).total_seconds()
                        remaining_time = max(0, level_duration - elapsed)
                    elif state == "paused" and getattr(t, "remaining_time_seconds", None) is not None:
                        # На паузе - используем сохраненное значение
                        remaining_time = t.remaining_time_seconds
                    elif state == "paused":
                        # На паузе, но нет сохраненного времени - используем полную длительность уровня
                        remaining_time = level_duration
                    elif state == "running":
                        # Турнир запущен, но нет level_start_time - устанавливаем и возвращаем полное время
                        t.level_start_time = datetime.utcnow()
                        remaining_time = level_duration
                    else:
                        # На паузе - возвращаем полную длительность уровня
                        remaining_time = level_duration
            else:
                # Нет перерывов или не настроены
                if state == "running" and level_start_time:
                    elapsed = (datetime.utcnow() - level_start_time).total_seconds()
                    remaining_time = max(0, level_duration - elapsed)
                elif state == "paused" and getattr(t, "remaining_time_seconds", None) is not None:
                    # На паузе - используем сохраненное значение
                    remaining_time = t.remaining_time_seconds
                elif state == "paused":
                    # На паузе, но нет сохраненного времени - используем полную длительность уровня
                    remaining_time = level_duration
                elif state == "running":
                    # Турнир запущен, но нет level_start_time - устанавливаем и возвращаем полное время
                    t.level_start_time = datetime.utcnow()
                    remaining_time = level_duration
                else:
                    # На паузе - возвращаем полную длительность уровня
                    remaining_time = level_duration
            
            # Сохранить вычисленное время в БД для синхронизации между вкладками (только если турнир запущен)
            if remaining_time is not None and state == "running":
                t.remaining_time_seconds = int(remaining_time)
                db.commit()
                print(f"[API] Saved remaining_time_seconds: {remaining_time}")
            elif state == "paused" and getattr(t, "remaining_time_seconds", None) is not None:
                # На паузе - используем сохраненное значение, не обновляем его
                remaining_time = t.remaining_time_seconds
                print(f"[API] Paused, using saved remaining_time_seconds: {remaining_time}")
        else:
            print(f"[API] WARNING: level_duration is None! current_level={current_level}, levels_count={len(levels)}")
    
    print(f"[API] Final remaining_time: {remaining_time}, is_break: {is_break}")
    
    current_blind = None
    next_blind = None
    if len(levels) > 0:
        if current_level > 0 and current_level <= len(levels):
            current_blind = levels[current_level - 1]
        if current_level < len(levels):
            next_blind = levels[current_level]
    
    # Получить выплаты
    points_per_place = getattr(t, "points_per_place", None)
    # Убедиться, что это строка или None
    if points_per_place and not isinstance(points_per_place, str):
        try:
            points_per_place = json.dumps(points_per_place)
        except:
            points_per_place = None
    
    # Проверить, нужно ли перейти на следующий уровень
    if state == "running" and remaining_time is not None and remaining_time <= 0 and current_level > 0:
        # Автоматически переходим на следующий уровень
        if is_break:
            # Перерыв закончился, переходим на следующий уровень
            t.current_level = current_level + 1
            t.level_start_time = datetime.utcnow()
        elif current_level <= len(levels):
            # Уровень закончился, проверяем нужен ли перерыв
            if getattr(t, "break_every_levels", None) and (current_level + 1) % t.break_every_levels == 0:
                # Следующий уровень - перерыв
                t.current_level = current_level + 1
                t.level_start_time = datetime.utcnow()
            else:
                # Обычный переход на следующий уровень
                t.current_level = current_level + 1
                t.level_start_time = datetime.utcnow()
        # Обновляем remaining_time_seconds для нового уровня
        if current_level > 0 and len(levels) > 0:
            level_idx = min(current_level - 1, len(levels) - 1)
            if getattr(t, "break_every_levels", None) and current_level % t.break_every_levels == 0:
                # Перерыв
                break_duration = (getattr(t, "break_duration", None) or 15) * 60
                t.remaining_time_seconds = break_duration
            else:
                # Обычный уровень
                level_duration = levels[level_idx].get("duration", 27) * 60
                t.remaining_time_seconds = level_duration
        
        db.commit()
        # Перезагружаем данные после обновления
        db.refresh(t)
        current_level = getattr(t, "current_level", None) or 0
        level_start_time = getattr(t, "level_start_time", None)
        # Пересчитываем время
        if level_start_time and current_level > 0 and len(levels) > 0:
            level_idx = min(current_level - 1, len(levels) - 1)
            if getattr(t, "break_every_levels", None) and current_level % t.break_every_levels == 0:
                is_break = True
                break_duration = (getattr(t, "break_duration", None) or 15) * 60
                elapsed = (datetime.utcnow() - level_start_time).total_seconds()
                remaining_time = max(0, break_duration - elapsed)
            else:
                level_duration = levels[level_idx].get("duration", 27) * 60
                elapsed = (datetime.utcnow() - level_start_time).total_seconds()
                remaining_time = max(0, level_duration - elapsed)
            # Сохраняем обновленное время
            t.remaining_time_seconds = int(remaining_time)
            db.commit()
            if current_level <= len(levels):
                current_blind = levels[current_level - 1]
            if current_level < len(levels):
                next_blind = levels[current_level]
    
    return {
        "id": t.id,
        "name": t.name,
        "state": state,
        "current_level": current_level,
        "level_start_time": level_start_time.isoformat() if level_start_time else None,
        "remaining_time": int(remaining_time) if remaining_time else None,  # Оставляем для обратной совместимости
        "is_break": is_break,
        "current_blind": current_blind,
        "next_blind": next_blind,
        "levels": levels,
        "break_duration": getattr(t, "break_duration", None) or 15,
        "break_every_levels": getattr(t, "break_every_levels", None) or 3,
        "points_per_place": points_per_place
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

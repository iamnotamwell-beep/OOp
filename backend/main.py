from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
FRONTEND_DIR = BASE_DIR / "frontend"
if getattr(sys, "frozen", False):
    _app_data_root = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "EFUN"
    APP_DATA_DIR = _app_data_root / "data"
    UPLOAD_DIR = _app_data_root / "uploads"
else:
    APP_DATA_DIR = Path(os.getenv("EFUN_DATA_DIR", str(BASE_DIR / "data")))
    UPLOAD_DIR = Path(os.getenv("EFUN_UPLOAD_DIR", str(FRONTEND_DIR / "uploads")))
DEFAULT_DB = Path(os.getenv("EFUN_DB_PATH", str(APP_DATA_DIR / "efun.sqlite3")))
DEMO_EMAIL = "demo@efun.app"
DEMO_PASSWORD = "Efun2026!"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".pdf", ".txt", ".zip", ".mp3", ".ogg", ".wav", ".mp4", ".webm"}

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

def iso(dt: Optional[datetime] = None) -> str:
    return (dt or utc_now()).isoformat()

def password_digest(password: str, salt: Optional[bytes] = None) -> tuple[str, str]:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 180_000)
    return salt.hex(), digest.hex()

def verify_password(password: str, salt_hex: str, digest_hex: str) -> bool:
    _, candidate = password_digest(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(candidate, digest_hex)

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_salt TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    bio TEXT NOT NULL DEFAULT '',
    avatar TEXT NOT NULL DEFAULT '/assets/avatar-demo.jpg',
    settings_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL DEFAULT 'Art',
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    image TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS post_likes (
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (post_id, user_id)
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forums (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL DEFAULT 'Information',
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forum_likes (
    forum_id INTEGER NOT NULL REFERENCES forums(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (forum_id, user_id)
);
CREATE TABLE IF NOT EXISTS forum_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    forum_id INTEGER NOT NULL REFERENCES forums(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES forum_comments(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    cover TEXT NOT NULL DEFAULT '',
    admin TEXT NOT NULL,
    participants INTEGER NOT NULL DEFAULT 1,
    online_count INTEGER NOT NULL DEFAULT 0,
    online INTEGER NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT 'Community',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    chat_type TEXT NOT NULL DEFAULT 'group',
    direct_user_low INTEGER REFERENCES users(id) ON DELETE CASCADE,
    direct_user_high INTEGER REFERENCES users(id) ON DELETE CASCADE,
    invite_policy TEXT NOT NULL DEFAULT 'creator' CHECK(invite_policy IN ('creator','admins','members'))
);
CREATE TABLE IF NOT EXISTS chat_members (
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL,
    is_online INTEGER NOT NULL DEFAULT 0,
    role TEXT NOT NULL DEFAULT 'member' CHECK(role IN ('creator','admin','member')) ,
    PRIMARY KEY (chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    body TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    is_system INTEGER NOT NULL DEFAULT 0,
    attachment_url TEXT NOT NULL DEFAULT '',
    attachment_name TEXT NOT NULL DEFAULT '',
    attachment_type TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    read_at TEXT
);
CREATE TABLE IF NOT EXISTS friendships (
    requester_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    addressee_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (requester_id, addressee_id),
    CHECK (requester_id <> addressee_id)
);
CREATE TABLE IF NOT EXISTS seed_markers (
    marker TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_blocks (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    blocked_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, blocked_user_id),
    CHECK (user_id <> blocked_user_id)
);
CREATE TABLE IF NOT EXISTS news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    image TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'News',
    created_at TEXT NOT NULL
);
"""

class AuthInput(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=8, max_length=128)

class RegisterInput(AuthInput):
    username: str = Field(min_length=2, max_length=32)
    bio: str = Field(default="", max_length=240)

class ProfileUpdate(BaseModel):
    username: Optional[str] = Field(default=None, min_length=2, max_length=32)
    email: Optional[str] = Field(default=None, min_length=5, max_length=160)
    bio: Optional[str] = Field(default=None, max_length=240)

class PostInput(BaseModel):
    title: str = Field(min_length=3, max_length=100)
    body: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="Art", min_length=1, max_length=32)
    image: str = Field(default="", max_length=240)

class ForumInput(BaseModel):
    body: str = Field(min_length=5, max_length=2000)
    category: str = Field(default="Information", min_length=1, max_length=32)

class ForumCommentInput(BaseModel):
    body: str = Field(min_length=1, max_length=1000)
    parent_id: Optional[int] = None

class ChatInput(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    description: str = Field(default="", max_length=400)
    category: str = Field(default="Community", min_length=1, max_length=32)
    cover: str = Field(default="/assets/community-cover.jpg", max_length=240)
    invite_policy: str = Field(default="creator", pattern="^(creator|admins|members)$")

class ChatInvitePolicyInput(BaseModel):
    invite_policy: str = Field(pattern="^(creator|admins|members)$")

class ChatInviteInput(BaseModel):
    user_id: int = Field(gt=0)

class ChatMemberRoleInput(BaseModel):
    role: str = Field(pattern="^(admin|member)$")

class MessageInput(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

class DirectChatInput(BaseModel):
    target_user_id: int = Field(gt=0)

class CommentInput(BaseModel):
    body: str = Field(min_length=1, max_length=1000)

class SettingsInput(BaseModel):
    theme: str = Field(default="dark", pattern="^(dark|light|system)$")
    notifications: bool = True
    online_status: bool = True
    allow_messages: bool = True
    profile_visibility: str = Field(default="public", pattern="^(public|members|private)$")

def create_app(db_path: str | Path | None = None, upload_dir: str | Path | None = None) -> FastAPI:
    database = Path(db_path or DEFAULT_DB)
    uploads_dir = Path(upload_dir or UPLOAD_DIR)
    database.parent.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect() -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(database, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        conn.execute("PRAGMA synchronous = NORMAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        initialise()
        yield

    app = FastAPI(
        title="E FUN API",
        version="2.4.0",
        description="API for the E FUN fandom social application, including ownership controls and role-based group invitations.",
        lifespan=lifespan,
    )
    app.state.db_path = database
    app.state.upload_dir = uploads_dir

    def ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def create_seed_user(conn: sqlite3.Connection, username: str, email: str, avatar: str, bio: str = "Community member") -> int:
        row = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if row:
            return int(row["id"])
        salt, digest = password_digest(secrets.token_urlsafe(24))
        return int(conn.execute(
            "INSERT INTO users(username,email,password_salt,password_hash,bio,avatar,created_at) VALUES(?,?,?,?,?,?,?)",
            (username, email, salt, digest, bio, avatar, iso()),
        ).lastrowid)

    def initialise() -> None:
        with connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            ensure_column(conn, "users", "settings_json", "TEXT NOT NULL DEFAULT '{}'")
            ensure_column(conn, "chats", "category", "TEXT NOT NULL DEFAULT 'Community'")
            ensure_column(conn, "chats", "created_by", "INTEGER REFERENCES users(id) ON DELETE SET NULL")
            ensure_column(conn, "chats", "chat_type", "TEXT NOT NULL DEFAULT 'group'")
            ensure_column(conn, "chats", "direct_user_low", "INTEGER REFERENCES users(id) ON DELETE CASCADE")
            ensure_column(conn, "chats", "direct_user_high", "INTEGER REFERENCES users(id) ON DELETE CASCADE")
            ensure_column(conn, "chats", "invite_policy", "TEXT NOT NULL DEFAULT 'creator'")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_chats_direct_pair ON chats(direct_user_low,direct_user_high) WHERE chat_type='direct'")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chats_type ON chats(chat_type)")
            ensure_column(conn, "chat_members", "is_online", "INTEGER NOT NULL DEFAULT 0")
            ensure_column(conn, "chat_members", "role", "TEXT NOT NULL DEFAULT 'member'")
            ensure_column(conn, "messages", "is_system", "INTEGER NOT NULL DEFAULT 0")
            ensure_column(conn, "messages", "attachment_url", "TEXT NOT NULL DEFAULT ''")
            ensure_column(conn, "messages", "attachment_name", "TEXT NOT NULL DEFAULT ''")
            ensure_column(conn, "messages", "attachment_type", "TEXT NOT NULL DEFAULT ''")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_created ON posts(created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_user_created ON posts(user_id, created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_comments_post_created ON comments(post_id, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_forums_created ON forums(created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_forums_user_created ON forums(user_id, created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_forum_comments_forum_created ON forum_comments(forum_id, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_members_user ON chat_members(user_id, chat_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id, id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, read_at, created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_friendships_addressee_status ON friendships(addressee_id, status)")

            demo_row = conn.execute("SELECT id FROM users WHERE email=?", (DEMO_EMAIL,)).fetchone()
            if demo_row:
                demo_id = int(demo_row["id"])
            else:
                demo_salt, demo_digest = password_digest(DEMO_PASSWORD)
                demo_id = int(conn.execute(
                    "INSERT INTO users(username,email,password_salt,password_hash,bio,avatar,created_at) VALUES(?,?,?,?,?,?,?)",
                    ("GrechKaFanVOCA#1", DEMO_EMAIL, demo_salt, demo_digest, "Fan • artist • community member", "/assets/avatar-demo.jpg", iso()),
                ).lastrowid)
            demo = conn.execute("SELECT id FROM users WHERE id=?", (demo_id,)).fetchone()
            if demo and conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 0:
                sample_users = [
                    ("Pavel", "pavel@seed.efun.local", "/assets/avatar-demo.jpg", "Anime and manga fan"),
                    ("ZIN", "zin@seed.efun.local", "/assets/avatar-demo.jpg", "Manga reader"),
                    ("Eley", "eley@seed.efun.local", "/assets/chat-eva.jpg", "Evangelion fan"),
                    ("GrechA", "grecha@seed.efun.local", "/assets/avatar-demo.jpg", "Digital artist"),
                    ("Joker", "joker@seed.efun.local", "/assets/chat-rp-cover.jpg", "Role-play enthusiast"),
                    ("ChibiGrecha", "chibi@seed.efun.local", "/assets/community-cover.jpg", "Community host"),
                    ("Lucky", "lucky@seed.efun.local", "/assets/post-demon.jpg", "Fandom collector"),
                    ("Mizuki Akiyama", "mizuki@seed.efun.local", "/assets/post-manga.jpg", "Illustrator"),
                    ("Q", "q@seed.efun.local", "/assets/post-flower.jpg", "Music fan"),
                ]
                user_ids = {name: create_seed_user(conn, name, email, avatar, bio) for name, email, avatar, bio in sample_users}
                user_ids["GrechKaFanVOCA#1"] = demo_id

                posts = [
                    (demo_id, "Art", "Fan art based on a vocaloid song", "A little colour study from my latest illustration. What do you think?", "/assets/post-flower.jpg", 1),
                    (user_ids["Pavel"], "Art", "Did you know that a demon can't hurt you until it takes your soul?", "A scene study I wanted to share with the community.", "/assets/post-demon.jpg", 2),
                    (user_ids["ZIN"], "Survey", "Which chapter of the manga is your favorite?", "I am rereading the series and want to hear your picks.", "/assets/post-manga.jpg", 3),
                    (user_ids["Mizuki Akiyama"], "Illustration", "A little sketch from tonight", "Trying a different palette for this character. Feedback is welcome!", "/assets/post-flower.jpg", 0),
                    (user_ids["Lucky"], "Discussion", "What are you watching this week?", "Looking for a new series to watch after work.", "/assets/post-manga.jpg", 0),
                ]
                post_ids: list[int] = []
                for author_id, category, title, body, image, days in posts:
                    post_ids.append(int(conn.execute(
                        "INSERT INTO posts(user_id,category,title,body,image,created_at) VALUES(?,?,?,?,?,?)",
                        (author_id, category, title, body, image, iso(utc_now() - timedelta(days=days))),
                    ).lastrowid))
                for post_index, liker_names in enumerate([
                    ["Pavel", "ZIN", "Eley", "GrechA", "Mizuki Akiyama", "Q"],
                    ["GrechKaFanVOCA#1", "Joker", "Lucky"],
                    ["GrechKaFanVOCA#1", "Pavel", "Mizuki Akiyama", "Q"],
                    ["GrechKaFanVOCA#1", "Eley"],
                    ["ZIN", "Joker"],
                ]):
                    for name in liker_names:
                        conn.execute("INSERT OR IGNORE INTO post_likes(post_id,user_id) VALUES(?,?)", (post_ids[post_index], user_ids[name]))
                seed_comments = [
                    (post_ids[0], user_ids["Pavel"], "The colours look amazing!"),
                    (post_ids[0], user_ids["Mizuki Akiyama"], "I really like the light and shadows here."),
                    (post_ids[1], user_ids["Lucky"], "That scene was unforgettable."),
                    (post_ids[2], demo_id, "The later chapters are my favourite."),
                    (post_ids[2], user_ids["ZIN"], "Same! The newest arc is great."),
                ]
                for pid, uid, body in seed_comments:
                    conn.execute("INSERT INTO comments(post_id,user_id,body,created_at) VALUES(?,?,?,?)", (pid, uid, body, iso(utc_now() - timedelta(hours=2))))

                forum_data = [
                    (user_ids["Eley"], "GenshinImpact", "Somebody help ... I came back after a long break. Which team should I build first?"),
                    (user_ids["GrechKaFanVOCA#1"], "Vocaloid", "Is it just me, or have the new songs from the vocaloid producers slipped a lot? Have you seen what kind of music videos they're releasing now?"),
                    (user_ids["GrechA"], "Art", "God, I love FLOWER. Flower fans total collection! I'm glad more producers have started using her voice bank."),
                    (user_ids["Joker"], "Furry", "Who was at the recent Cloud furry event? How did you like it?"),
                    (user_ids["Pavel"], "MinecraftChallenge", "I went through Minecraft with my eyes closed using only my instincts. Never doing that again."),
                    (user_ids["ZIN"], "Information", "Any recommendations for a slice-of-life anime with a strong story?"),
                ]
                forum_ids: list[int] = []
                for author_id, category, body in forum_data:
                    forum_ids.append(int(conn.execute(
                        "INSERT INTO forums(user_id,category,body,created_at) VALUES(?,?,?,?)",
                        (author_id, category, body, iso(utc_now() - timedelta(minutes=18))),
                    ).lastrowid))
                for forum_index, names in enumerate([
                    ["GrechKaFanVOCA#1", "Joker", "Q"], ["Pavel", "ZIN", "Mizuki Akiyama"],
                    ["GrechKaFanVOCA#1", "Eley"], ["Lucky", "Pavel"], ["GrechKaFanVOCA#1", "ZIN"], ["Mizuki Akiyama"],
                ]):
                    for name in names:
                        conn.execute("INSERT OR IGNORE INTO forum_likes(forum_id,user_id) VALUES(?,?)", (forum_ids[forum_index], user_ids[name]))
                root_comment_id = conn.execute(
                    "INSERT INTO forum_comments(forum_id,user_id,body,created_at) VALUES(?,?,?,?)",
                    (forum_ids[1], demo_id, "Hey, don't touch the flower clips!", iso(utc_now() - timedelta(hours=1))),
                ).lastrowid
                conn.execute(
                    "INSERT INTO forum_comments(forum_id,user_id,parent_id,body,created_at) VALUES(?,?,?,?,?)",
                    (forum_ids[1], user_ids["Pavel"], root_comment_id, "I was just asking for recommendations 😅", iso()),
                )
                for name, body in [("ZIN", "I can agree. But give the new producers a chance."), ("Lucky", "I miss the old clips too :(("), ("Mizuki Akiyama", "There are still some great creators around!")]:
                    conn.execute("INSERT INTO forum_comments(forum_id,user_id,body,created_at) VALUES(?,?,?,?)", (forum_ids[1], user_ids[name], body, iso()))
                for name, body in [("Q", "Try the latest live set!"), ("Eley", "I have a few playlists saved, can share them.")]:
                    conn.execute("INSERT INTO forum_comments(forum_id,user_id,body,created_at) VALUES(?,?,?,?)", (forum_ids[0], user_ids[name], body, iso()))

                chats = [
                    ("Evangelion Fan Chat (flood)", "Talk about episodes, theories and fan art. Friendly chat for fans of the series.", "/assets/chat-eva-cover.jpg", "Eley", 38, 13, 1, "Anime"),
                    ("ArtistCoo", "An open space for artists, illustrators and creators to share works in progress.", "/assets/chat-art-cover.jpg", "GrechA", 8, 3, 0, "Art"),
                    ("Evangelion RP", "Role-play and character stories. Please read the pinned rules before starting.", "/assets/chat-rp-cover.jpg", "Joker", 78, 9, 1, "Role-play"),
                    ("Glory to Chibi Grecha", "A friendly fan community. Memes, art, news and casual conversation.", "/assets/community-cover.jpg", "ChibiGrecha", 999, 44, 1, "Community"),
                    ("Vocaloid Workshop", "Discuss music, voicebanks, covers and new releases.", "/assets/post-flower.jpg", "GrechKaFanVOCA#1", 16, 5, 1, "Music"),
                ]
                chat_ids: list[int] = []
                for title, description, cover, admin, participants, online_count, online, category in chats:
                    chat_ids.append(int(conn.execute(
                        "INSERT INTO chats(title,description,cover,admin,participants,online_count,online,category,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
                        (title, description, cover, admin, participants, online_count, online, category, user_ids.get(admin, demo_id)),
                    ).lastrowid))
                chat_memberships = [
                    ["GrechKaFanVOCA#1", "Eley", "Pavel", "ZIN", "Mizuki Akiyama", "Q"],
                    ["GrechKaFanVOCA#1", "GrechA", "Mizuki Akiyama"],
                    ["Joker", "Eley", "Pavel", "Lucky"],
                    ["ChibiGrecha", "GrechKaFanVOCA#1", "GrechA", "Q", "ZIN"],
                    ["GrechKaFanVOCA#1", "GrechA", "Q", "Mizuki Akiyama"],
                ]
                for chat_id, names in zip(chat_ids, chat_memberships):
                    for index, name in enumerate(names):
                        conn.execute("INSERT OR IGNORE INTO chat_members(chat_id,user_id,joined_at,is_online) VALUES(?,?,?,?)", (chat_id, user_ids[name], iso(), 1 if index % 2 == 0 else 0))
                sample_messages = [
                    (chat_ids[0], user_ids["Eley"], "Welcome! We are talking about the newest episode today."),
                    (chat_ids[0], user_ids["Pavel"], "The last scene had so many details."),
                    (chat_ids[0], demo_id, "I am rewatching the series this week."),
                    (chat_ids[1], user_ids["GrechA"], "Share your latest sketches here 🎨"),
                    (chat_ids[1], user_ids["Mizuki Akiyama"], "I will upload a WIP later."),
                    (chat_ids[2], user_ids["Joker"], "RP session starts tonight. Check the rules first."),
                    (chat_ids[4], demo_id, "What is everyone listening to today?"),
                ]
                for chat_id, uid, body in sample_messages:
                    conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at) VALUES(?,?,?,?)", (chat_id, uid, body, iso(utc_now() - timedelta(minutes=12))))

                now = utc_now()
                news_items = [
                    ("New community art challenge", "Share a fan illustration inspired by your favourite soundtrack.", "/assets/post-flower.jpg", "Community", 0),
                    ("Weekly anime discussion", "This week's topic: the scenes that made you fall in love with a series.", "/assets/chat-eva-cover.jpg", "Discussion", 1),
                    ("Creator spotlight", "Meet community artists and discover their latest works.", "/assets/post-demon.jpg", "Creators", 2),
                    ("Vocaloid listening party", "Join the music chat and share tracks for the playlist.", "/assets/post-manga.jpg", "Event", 3),
                ]
                for title, excerpt, image, category, days in news_items:
                    conn.execute("INSERT INTO news(title,excerpt,image,category,created_at) VALUES(?,?,?,?,?)", (title, excerpt, image, category, iso(now - timedelta(days=days))))
                conn.execute(
                    "INSERT INTO notifications(user_id,title,body,created_at) VALUES(?,?,?,?)",
                    (demo_id, "Welcome to E FUN!", "Your fandom community is ready. Explore the feed, join a chat or start a discussion.", iso()),
                )
            seed_defaults = [
                ("Pavel", "pavel@seed.efun.local", "/assets/avatar-demo.jpg", "Anime and manga fan"),
                ("ZIN", "zin@seed.efun.local", "/assets/avatar-demo.jpg", "Manga reader"),
                ("Eley", "eley@seed.efun.local", "/assets/chat-eva.jpg", "Evangelion fan"),
                ("GrechA", "grecha@seed.efun.local", "/assets/avatar-demo.jpg", "Digital artist"),
                ("Joker", "joker@seed.efun.local", "/assets/chat-rp-cover.jpg", "Role-play enthusiast"),
                ("ChibiGrecha", "chibi@seed.efun.local", "/assets/community-cover.jpg", "Community host"),
                ("Lucky", "lucky@seed.efun.local", "/assets/post-demon.jpg", "Fandom collector"),
                ("Mizuki Akiyama", "mizuki@seed.efun.local", "/assets/post-manga.jpg", "Illustrator"),
                ("Q", "q@seed.efun.local", "/assets/post-flower.jpg", "Music fan"),
            ]
            seed_ids = {name: create_seed_user(conn, name, email, avatar, bio) for name, email, avatar, bio in seed_defaults}
            seed_ids["GrechKaFanVOCA#1"] = demo_id
            for chat in conn.execute("SELECT id,admin,title FROM chats").fetchall():
                member_count = conn.execute("SELECT COUNT(*) FROM chat_members WHERE chat_id=?", (chat["id"],)).fetchone()[0]
                if member_count == 0:
                    admin_id = conn.execute("SELECT id FROM users WHERE username=?", (chat["admin"],)).fetchone()
                    creator_id = int(admin_id["id"]) if admin_id else demo_id
                    conn.execute("INSERT OR IGNORE INTO chat_members(chat_id,user_id,joined_at,is_online) VALUES(?,?,?,1)", (chat["id"], creator_id, iso()))
                    for username in ["Pavel", "ZIN", "Eley"]:
                        if seed_ids[username] != creator_id:
                            conn.execute("INSERT OR IGNORE INTO chat_members(chat_id,user_id,joined_at,is_online) VALUES(?,?,?,?)", (chat["id"], seed_ids[username], iso(), 1 if username == "Eley" else 0))
                if conn.execute("SELECT COUNT(*) FROM messages WHERE chat_id=?", (chat["id"],)).fetchone()[0] == 0:
                    member = conn.execute("SELECT user_id FROM chat_members WHERE chat_id=? ORDER BY is_online DESC LIMIT 1", (chat["id"],)).fetchone()
                    conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at) VALUES(?,?,?,?)", (chat["id"], member["user_id"] if member else demo_id, f"Welcome to {chat['title']}!", iso()))
            if conn.execute("SELECT COUNT(*) FROM forum_comments").fetchone()[0] == 0:
                forum = conn.execute("SELECT id FROM forums ORDER BY id LIMIT 1").fetchone()
                if forum:
                    root_id = conn.execute("INSERT INTO forum_comments(forum_id,user_id,body,created_at) VALUES(?,?,?,?)", (forum["id"], seed_ids["ZIN"], "I have a few ideas about this topic!", iso())).lastrowid
                    conn.execute("INSERT INTO forum_comments(forum_id,user_id,parent_id,body,created_at) VALUES(?,?,?,?,?)", (forum["id"], seed_ids["Pavel"], root_id, "Could you share more details?", iso()))
            if conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0] == 0:
                post = conn.execute("SELECT id FROM posts ORDER BY id LIMIT 1").fetchone()
                if post:
                    conn.execute("INSERT INTO comments(post_id,user_id,body,created_at) VALUES(?,?,?,?)", (post["id"], seed_ids["Mizuki Akiyama"], "The colours are lovely!", iso()))
            if conn.execute("SELECT COUNT(*) FROM news").fetchone()[0] == 0:
                for title, excerpt, image, category in [
                    ("New community art challenge", "Share a fan illustration inspired by your favourite soundtrack.", "/assets/post-flower.jpg", "Community"),
                    ("Weekly anime discussion", "This week's topic: the scenes that made you fall in love with a series.", "/assets/chat-eva-cover.jpg", "Discussion"),
                    ("Creator spotlight", "Meet community artists and discover their latest works.", "/assets/post-demon.jpg", "Creators"),
                ]:
                    conn.execute("INSERT INTO news(title,excerpt,image,category,created_at) VALUES(?,?,?,?,?)", (title, excerpt, image, category, iso()))
            if not conn.execute("SELECT 1 FROM seed_markers WHERE marker='social-demo-expansion-1'").fetchone():
                extra_posts = [
                    ("Eley", "Anime", "A quiet frame from the last episode", "The background art in this scene deserves more attention.", "/assets/chat-eva-cover.jpg"),
                    ("GrechA", "Art", "Palette experiment: neon over violet", "Trying to combine a softer palette with sharp highlights.", "/assets/post-demon.jpg"),
                    ("Joker", "Role-play", "Looking for a small RP group", "Prefer a relaxed story with character development and no pressure.", "/assets/chat-rp-cover.jpg"),
                    ("Q", "Music", "What song is stuck in your head?", "Mine has been the same vocal synth track for three days.", "/assets/post-flower.jpg"),
                    ("ZIN", "Manga", "A detail I noticed on my reread", "The author planted this hint much earlier than I remembered.", "/assets/post-manga.jpg"),
                    ("Lucky", "Gaming", "Weekend co-op recommendations", "Looking for something fun to play with a few friends.", "/assets/community-cover.jpg"),
                    ("Mizuki Akiyama", "Illustration", "Work in progress — feedback welcome", "Still deciding whether the lighting should be warmer.", "/assets/post-flower.jpg"),
                    ("Pavel", "Discussion", "What makes a good antagonist?", "I like villains whose choices make sense even when they are wrong.", "/assets/post-demon.jpg"),
                    ("ChibiGrecha", "Community", "Welcome new members!", "Introduce yourself and tell us what fandom brought you here.", "/assets/community-cover.jpg"),
                ]
                for index, (author, category, title, body, image) in enumerate(extra_posts):
                    uid = seed_ids.get(author, demo_id)
                    pid = conn.execute("INSERT INTO posts(user_id,category,title,body,image,created_at) VALUES(?,?,?,?,?,?)", (uid, category, title, body, image, iso(utc_now()-timedelta(hours=index*3+1)))).lastrowid
                    for liker in ["GrechKaFanVOCA#1", "Pavel", "ZIN", "Eley", "Mizuki Akiyama"][:(index % 4)+1]:
                        conn.execute("INSERT OR IGNORE INTO post_likes(post_id,user_id) VALUES(?,?)", (pid, seed_ids.get(liker, demo_id)))
                    for commenter, body_text in [("Q", "Love this topic!"), ("Lucky", "Thanks for sharing this with us.")][:1 + index % 2]:
                        conn.execute("INSERT INTO comments(post_id,user_id,body,created_at) VALUES(?,?,?,?)", (pid, seed_ids[commenter], body_text, iso(utc_now()-timedelta(minutes=index*7+2))))

                extra_forums = [
                    ("Anime", "Which series has the best world-building in your opinion?"),
                    ("Vocaloid", "Share a producer whose music you discovered recently."),
                    ("Art", "Do you prefer sketching traditionally or digitally?"),
                    ("Games", "What game are you currently playing after classes?"),
                    ("Role-play", "How do you usually prepare a character backstory?"),
                    ("Furry", "Show us your favourite character design detail."),
                    ("Manga", "Recommend a completed manga under 100 chapters."),
                    ("Community", "What feature would make E FUN more useful?"),
                    ("DnD", "What was the most memorable improvised NPC in your campaign?"),
                ]
                extra_forum_ids = []
                for index, (category, body) in enumerate(extra_forums):
                    uid = seed_ids[["Pavel", "ZIN", "Eley", "GrechA", "Joker", "Lucky", "Mizuki Akiyama", "Q", "ChibiGrecha"][index]]
                    fid = conn.execute("INSERT INTO forums(user_id,category,body,created_at) VALUES(?,?,?,?)", (uid, category, body, iso(utc_now()-timedelta(minutes=index*11+4)))).lastrowid
                    extra_forum_ids.append(fid)
                    for liker in ["GrechKaFanVOCA#1", "Pavel", "ZIN"][:(index % 3)+1]:
                        conn.execute("INSERT OR IGNORE INTO forum_likes(forum_id,user_id) VALUES(?,?)", (fid, seed_ids[liker]))
                    parent = conn.execute("INSERT INTO forum_comments(forum_id,user_id,body,created_at) VALUES(?,?,?,?)", (fid, seed_ids["Eley"], "I have a thought about this!", iso())).lastrowid
                    conn.execute("INSERT INTO forum_comments(forum_id,user_id,parent_id,body,created_at) VALUES(?,?,?,?,?)", (fid, seed_ids["Mizuki Akiyama"], parent, "That is a good point. I agree.", iso()))

                extra_chats = [
                    ("Manga Shelf", "Weekly reading picks, panels and recommendations.", "/assets/post-manga.jpg", "ZIN", "Manga"),
                    ("Digital Art Lounge", "Share sketches, brushes and drawing progress.", "/assets/chat-art-cover.jpg", "GrechA", "Art"),
                    ("Late Night Music", "A relaxed place to exchange tracks and playlists.", "/assets/post-flower.jpg", "Q", "Music"),
                    ("D&D Tavern", "Campaign talk, character ideas and one-shot groups.", "/assets/community-cover.jpg", "Joker", "DnD"),
                    ("Anime Watch Club", "Pick a series, watch together and discuss episodes.", "/assets/chat-eva-cover.jpg", "Pavel", "Anime"),
                ]
                for index, (title, description, cover, admin, category) in enumerate(extra_chats):
                    cid = conn.execute("INSERT INTO chats(title,description,cover,admin,participants,online_count,online,category,created_by) VALUES(?,?,?, ?,1,0,1,?,?)", (title, description, cover, admin, category, seed_ids[admin])).lastrowid
                    participants = [admin, "GrechKaFanVOCA#1", "Eley", "Q", "Mizuki Akiyama"][:3+(index%3)]
                    for member_index, member_name in enumerate(participants):
                        conn.execute("INSERT OR IGNORE INTO chat_members(chat_id,user_id,joined_at,is_online) VALUES(?,?,?,?)", (cid, seed_ids[member_name], iso(), 1 if member_index % 2 == 0 else 0))
                    for msg_index, (sender, body_text) in enumerate([(admin, "Welcome to the room!"), ("Eley", "Glad to be here."), ("GrechKaFanVOCA#1", "Let's get the conversation started.")]):
                        conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at) VALUES(?,?,?,?)", (cid, seed_ids[sender], body_text, iso(utc_now()-timedelta(minutes=(3-msg_index)*8))))
                for friend_name in ["Pavel", "Mizuki Akiyama"]:
                    conn.execute("INSERT OR IGNORE INTO friendships(requester_id,addressee_id,status,created_at,updated_at) VALUES(?,?, 'accepted', ?, ?)", (demo_id, seed_ids[friend_name], iso(), iso()))
                conn.execute("INSERT OR IGNORE INTO friendships(requester_id,addressee_id,status,created_at,updated_at) VALUES(?,?, 'pending', ?, ?)", (seed_ids["Q"], demo_id, iso(), iso()))
                conn.execute("INSERT OR IGNORE INTO notifications(user_id,title,body,created_at) VALUES(?,?,?,?)", (demo_id, "New community activity", "Q sent you a friend request. Open your friends list to respond.", iso()))
                conn.execute("INSERT INTO seed_markers(marker,created_at) VALUES('social-demo-expansion-1',?)", (iso(),))
            if not conn.execute("SELECT 1 FROM seed_markers WHERE marker='direct-message-demo-1'").fetchone():
                demo_user_id = int(conn.execute("SELECT id FROM users WHERE email=?", (DEMO_EMAIL,)).fetchone()["id"])
                pavel_row = conn.execute("SELECT id,username,avatar FROM users WHERE username='Pavel'").fetchone()
                mizuki_row = conn.execute("SELECT id,username,avatar FROM users WHERE username='Mizuki Akiyama'").fetchone()
                for target in [pavel_row, mizuki_row]:
                    if not target:
                        continue
                    low, high = sorted((demo_user_id, int(target["id"])))
                    existing = conn.execute("SELECT id FROM chats WHERE chat_type='direct' AND direct_user_low=? AND direct_user_high=?", (low, high)).fetchone()
                    if existing:
                        direct_id = int(existing["id"])
                    else:
                        direct_id = int(conn.execute(
                            "INSERT INTO chats(title,description,cover,admin,participants,online_count,online,category,created_by,chat_type,direct_user_low,direct_user_high) VALUES(?,?,?,?,2,1,1,'Private message',?,'direct',?,?)",
                            (target["username"], "Private conversation", target["avatar"], target["username"], demo_user_id, low, high),
                        ).lastrowid)
                    for member_id in (demo_user_id, int(target["id"])):
                        conn.execute("INSERT OR IGNORE INTO chat_members(chat_id,user_id,joined_at,is_online) VALUES(?,?,?,?)", (direct_id, member_id, iso(), 1 if member_id == demo_user_id else 0))
                    if not conn.execute("SELECT 1 FROM messages WHERE chat_id=?", (direct_id,)).fetchone():
                        greeting = "Hey! Glad we can message here." if target["username"] == "Pavel" else "Hi! I wanted to share a new illustration with you."
                        conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at) VALUES(?,?,?,?)", (direct_id, int(target["id"]), greeting, iso()))
                conn.execute("INSERT INTO seed_markers(marker,created_at) VALUES('direct-message-demo-1',?)", (iso(),))
            conn.execute("UPDATE chats SET participants=(SELECT COUNT(*) FROM chat_members m WHERE m.chat_id=chats.id) WHERE EXISTS(SELECT 1 FROM chat_members m WHERE m.chat_id=chats.id)")
            conn.execute("UPDATE chats SET online_count=(SELECT COUNT(*) FROM chat_members m WHERE m.chat_id=chats.id AND m.is_online=1) WHERE EXISTS(SELECT 1 FROM chat_members m WHERE m.chat_id=chats.id)")
            conn.execute("UPDATE chat_members SET role='creator' WHERE chat_id IN (SELECT id FROM chats WHERE created_by=chat_members.user_id)")

    def get_user_from_token(authorization: Optional[str]) -> sqlite3.Row:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="Authentication required")
        token = authorization.split(" ", 1)[1].strip()
        with connect() as conn:
            row = conn.execute(
                "SELECT users.* FROM sessions JOIN users ON users.id=sessions.user_id WHERE sessions.token_hash=? AND sessions.expires_at>?",
                (token_hash(token), iso()),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="Session expired or invalid")
        return row

    def current_user(authorization: Optional[str] = Header(default=None)) -> sqlite3.Row:
        return get_user_from_token(authorization)

    def user_payload(row: sqlite3.Row) -> dict:
        return {"id": row["id"], "username": row["username"], "email": row["email"],
                "bio": row["bio"], "avatar": row["avatar"], "created_at": row["created_at"]}

    def issue_session(user_id: int) -> str:
        token = secrets.token_urlsafe(36)
        with connect() as conn:
            conn.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)", (token_hash(token), user_id, iso(utc_now() + timedelta(days=7))))
        return token

    def ensure_chat_exists(conn: sqlite3.Connection, chat_id: int) -> sqlite3.Row:
        chat = conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
        if not chat:
            raise HTTPException(404, "Chat not found")
        return chat

    def chat_payload(conn: sqlite3.Connection, chat: sqlite3.Row, user_id: int) -> dict:
        row = dict(chat)
        membership = conn.execute("SELECT role FROM chat_members WHERE chat_id=? AND user_id=?", (chat["id"], user_id)).fetchone()
        row["joined"] = bool(membership)
        row["member_role"] = membership["role"] if membership else None
        row["is_owner"] = bool(chat["created_by"] is not None and int(chat["created_by"]) == int(user_id))
        row["participants"] = int(conn.execute("SELECT COUNT(*) FROM chat_members WHERE chat_id=?", (chat["id"],)).fetchone()[0])
        row["online_count"] = conn.execute("SELECT COUNT(*) FROM chat_members WHERE chat_id=? AND is_online=1", (chat["id"],)).fetchone()[0]
        row["is_direct"] = row.get("chat_type", "group") == "direct"
        row["invite_policy"] = row.get("invite_policy", "creator")
        row["can_invite"] = bool(not row["is_direct"] and membership and (row["invite_policy"] == "members" or (row["invite_policy"] == "admins" and membership["role"] in ("creator", "admin")) or (row["invite_policy"] == "creator" and row["is_owner"])))
        row["can_manage_invites"] = bool(not row["is_direct"] and row["is_owner"])
        if row["is_direct"]:
            other = conn.execute("SELECT u.id,u.username,u.avatar FROM chat_members m JOIN users u ON u.id=m.user_id WHERE m.chat_id=? AND m.user_id<>? LIMIT 1", (chat["id"], user_id)).fetchone()
            row["other_member"] = dict(other) if other else None
            if other:
                row["title"] = other["username"]
                row["cover"] = other["avatar"]
        last = conn.execute("SELECT body,created_at FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT 1", (chat["id"],)).fetchone()
        row["last_message"] = dict(last) if last else None
        return row

    def accepted_friendship(conn: sqlite3.Connection, first_id: int, second_id: int) -> bool:
        return bool(conn.execute(
            "SELECT 1 FROM friendships WHERE status='accepted' AND ((requester_id=? AND addressee_id=?) OR (requester_id=? AND addressee_id=?))",
            (first_id, second_id, second_id, first_id),
        ).fetchone())

    def friendship_status(conn: sqlite3.Connection, viewer_id: int, target_id: int) -> str:
        row = conn.execute("SELECT status FROM friendships WHERE requester_id=? AND addressee_id=?", (viewer_id, target_id)).fetchone()
        if row:
            return "friends" if row["status"] == "accepted" else "outgoing"
        row = conn.execute("SELECT status FROM friendships WHERE requester_id=? AND addressee_id=?", (target_id, viewer_id)).fetchone()
        if row:
            return "friends" if row["status"] == "accepted" else "incoming"
        return "none"

    def ensure_profile_access(conn: sqlite3.Connection, viewer_id: int, target: sqlite3.Row) -> None:
        target_id = int(target["id"])
        blocked = conn.execute(
            "SELECT 1 FROM user_blocks WHERE (user_id=? AND blocked_user_id=?) OR (user_id=? AND blocked_user_id=?)",
            (viewer_id, target_id, target_id, viewer_id),
        ).fetchone()
        if blocked:
            raise HTTPException(404, "Profile not found")
        try:
            settings = json.loads(target["settings_json"] or "{}")
        except (ValueError, TypeError):
            settings = {}
        visibility = settings.get("profile_visibility", "public")
        if target_id != viewer_id and visibility == "private" and not accepted_friendship(conn, viewer_id, target_id):
            raise HTTPException(403, "This profile is private. Add this member as a friend to view it.")

    def add_notification(conn: sqlite3.Connection, user_id: int, title: str, body: str) -> None:
        row = conn.execute("SELECT settings_json FROM users WHERE id=?", (user_id,)).fetchone()
        settings = {}
        if row:
            try:
                settings = json.loads(row["settings_json"] or "{}")
            except (ValueError, TypeError):
                settings = {}
        if settings.get("notifications", True):
            conn.execute("INSERT INTO notifications(user_id,title,body,created_at) VALUES(?,?,?,?)", (user_id, title, body, iso()))

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "service": "efun-api", "version": app.version}

    @app.post("/api/auth/register")
    def register(data: RegisterInput) -> dict:
        username = data.username.strip()
        email = data.email.strip().lower()
        if not username or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise HTTPException(422, "Enter a valid username and email address")
        if data.password != data.password.strip() or len(data.password) < 8:
            raise HTTPException(422, "Password must contain at least 8 characters")
        salt, digest = password_digest(data.password)
        try:
            with connect() as conn:
                uid = conn.execute(
                    "INSERT INTO users(username,email,password_salt,password_hash,bio,avatar,created_at) VALUES(?,?,?,?,?,?,?)",
                    (username, email, salt, digest, data.bio.strip(), "/assets/avatar-placeholder.svg", iso()),
                ).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Username or email is already registered")
        token = issue_session(int(uid))
        with connect() as conn:
            user = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return {"token": token, "user": user_payload(user)}

    @app.post("/api/auth/login")
    def login(data: AuthInput) -> dict:
        with connect() as conn:
            user = conn.execute("SELECT * FROM users WHERE email=?", (data.email.strip().lower(),)).fetchone()
        if not user or not verify_password(data.password, user["password_salt"], user["password_hash"]):
            raise HTTPException(401, "Incorrect email or password")
        return {"token": issue_session(user["id"]), "user": user_payload(user)}

    @app.post("/api/auth/logout")
    def logout(authorization: Optional[str] = Header(default=None)) -> dict:
        if authorization and authorization.lower().startswith("bearer "):
            with connect() as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(authorization.split(" ", 1)[1].strip()),))
        return {"ok": True}

    @app.get("/api/me")
    def me(user: sqlite3.Row = Depends(current_user)) -> dict:
        return user_payload(user)

    @app.patch("/api/me")
    def update_me(data: ProfileUpdate, user: sqlite3.Row = Depends(current_user)) -> dict:
        username = data.username.strip() if data.username is not None else user["username"]
        email = data.email.strip().lower() if data.email is not None else user["email"]
        bio = data.bio.strip() if data.bio is not None else user["bio"]
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise HTTPException(422, "Enter a valid email address")
        try:
            with connect() as conn:
                conn.execute("UPDATE users SET username=?,email=?,bio=? WHERE id=?", (username, email, bio, user["id"]))
                updated = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "This username or email is already used")
        return user_payload(updated)

    @app.post("/api/me/avatar")
    async def upload_avatar(file: UploadFile = File(...), user: sqlite3.Row = Depends(current_user)) -> dict:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
            raise HTTPException(415, "Avatar must be a JPG, PNG, GIF or WEBP image")
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Avatar is larger than 10 MB")
        if not content:
            raise HTTPException(400, "Empty file")
        filename = f"avatar-{user['id']}-{secrets.token_hex(8)}{ext}"
        (uploads_dir / filename).write_bytes(content)
        avatar_url = f"/uploads/{filename}"
        with connect() as conn:
            conn.execute("UPDATE users SET avatar=? WHERE id=?", (avatar_url, user["id"]))
            updated = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        return user_payload(updated)

    @app.post("/api/me/password")
    def change_password(data: dict, user: sqlite3.Row = Depends(current_user)) -> dict:
        current = str(data.get("current_password", ""))
        new = str(data.get("new_password", ""))
        if not verify_password(current, user["password_salt"], user["password_hash"]):
            raise HTTPException(400, "Current password is incorrect")
        if len(new) < 8:
            raise HTTPException(422, "New password must contain at least 8 characters")
        salt, digest = password_digest(new)
        with connect() as conn:
            conn.execute("UPDATE users SET password_salt=?,password_hash=? WHERE id=?", (salt, digest, user["id"]))
        return {"ok": True}

    @app.get("/api/settings")
    def get_settings(user: sqlite3.Row = Depends(current_user)) -> dict:
        try:
            stored = json.loads(user["settings_json"] or "{}")
        except (ValueError, TypeError):
            stored = {}
        return {"theme": "dark", "notifications": True, "online_status": True, "allow_messages": True, "profile_visibility": "public", **stored}

    @app.patch("/api/settings")
    def update_settings(data: SettingsInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        payload = data.model_dump()
        with connect() as conn:
            conn.execute("UPDATE users SET settings_json=? WHERE id=?", (json.dumps(payload), user["id"]))
            conn.execute("UPDATE chat_members SET is_online=? WHERE user_id=?", (1 if payload["online_status"] else 0, user["id"]))
            conn.execute("UPDATE chats SET online_count=(SELECT COUNT(*) FROM chat_members m WHERE m.chat_id=chats.id AND m.is_online=1)")
        return payload

    @app.get("/api/blocks")
    def list_blocks(user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        with connect() as conn:
            rows = conn.execute("SELECT u.id,u.username,u.avatar,b.created_at FROM user_blocks b JOIN users u ON u.id=b.blocked_user_id WHERE b.user_id=? ORDER BY b.created_at DESC", (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/blocks/{blocked_user_id}")
    def block_user(blocked_user_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        if blocked_user_id == user["id"]:
            raise HTTPException(400, "You cannot block yourself")
        with connect() as conn:
            if not conn.execute("SELECT id FROM users WHERE id=?", (blocked_user_id,)).fetchone():
                raise HTTPException(404, "User not found")
            conn.execute("INSERT OR IGNORE INTO user_blocks(user_id,blocked_user_id,created_at) VALUES(?,?,?)", (user["id"], blocked_user_id, iso()))
        return {"blocked": True}

    @app.delete("/api/blocks/{blocked_user_id}")
    def unblock_user(blocked_user_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            conn.execute("DELETE FROM user_blocks WHERE user_id=? AND blocked_user_id=?", (user["id"], blocked_user_id))
        return {"blocked": False}

    @app.get("/api/members")
    def list_members(q: str = Query(default="", max_length=80), user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        term = f"%{q.strip()}%"
        with connect() as conn:
            rows = conn.execute(
                "SELECT id,username,avatar,bio FROM users WHERE id<>? AND username LIKE ? "
                "AND id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) "
                "AND id NOT IN (SELECT user_id FROM user_blocks WHERE blocked_user_id=?) ORDER BY username LIMIT 100",
                (user["id"], term, user["id"], user["id"]),
            ).fetchall()
        return [dict(row) for row in rows]

    @app.get("/api/users/{target_user_id}")
    def get_public_profile(target_user_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            target = conn.execute("SELECT * FROM users WHERE id=?", (target_user_id,)).fetchone()
            if not target:
                raise HTTPException(404, "Profile not found")
            blocked = conn.execute("SELECT 1 FROM user_blocks WHERE (user_id=? AND blocked_user_id=?) OR (user_id=? AND blocked_user_id=?)", (user["id"], target_user_id, target_user_id, user["id"])).fetchone()
            if blocked:
                raise HTTPException(404, "Profile not found")
            try:
                target_settings = json.loads(target["settings_json"] or "{}")
            except (ValueError, TypeError):
                target_settings = {}
            relationship = friendship_status(conn, user["id"], target_user_id)
            restricted = target_user_id != user["id"] and target_settings.get("profile_visibility", "public") == "private" and relationship != "friends"
            result = user_payload(target)
            result.pop("email", None)
            result["restricted"] = restricted
            result["posts_count"] = 0 if restricted else conn.execute("SELECT COUNT(*) FROM posts WHERE user_id=?", (target_user_id,)).fetchone()[0]
            result["forums_count"] = 0 if restricted else conn.execute("SELECT COUNT(*) FROM forums WHERE user_id=?", (target_user_id,)).fetchone()[0]
            result["friends_count"] = 0 if restricted else conn.execute("SELECT COUNT(*) FROM friendships WHERE status='accepted' AND (requester_id=? OR addressee_id=?)", (target_user_id, target_user_id)).fetchone()[0]
            result["friend_status"] = relationship
            result["is_self"] = target_user_id == user["id"]
        return result

    @app.get("/api/friends")
    def list_friends(user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            friends = conn.execute(
                "SELECT u.id,u.username,u.avatar,u.bio FROM friendships f JOIN users u ON u.id=CASE WHEN f.requester_id=? THEN f.addressee_id ELSE f.requester_id END "
                "WHERE f.status='accepted' AND (f.requester_id=? OR f.addressee_id=?) ORDER BY u.username",
                (user["id"], user["id"], user["id"]),
            ).fetchall()
            incoming = conn.execute("SELECT u.id,u.username,u.avatar,u.bio,f.created_at FROM friendships f JOIN users u ON u.id=f.requester_id WHERE f.addressee_id=? AND f.status='pending' ORDER BY f.created_at DESC", (user["id"],)).fetchall()
            outgoing = conn.execute("SELECT u.id,u.username,u.avatar,u.bio,f.created_at FROM friendships f JOIN users u ON u.id=f.addressee_id WHERE f.requester_id=? AND f.status='pending' ORDER BY f.created_at DESC", (user["id"],)).fetchall()
        return {"friends": [dict(r) for r in friends], "incoming": [dict(r) for r in incoming], "outgoing": [dict(r) for r in outgoing]}

    @app.post("/api/friends/{target_user_id}/request")
    def request_friend(target_user_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        if target_user_id == user["id"]:
            raise HTTPException(400, "You cannot add yourself as a friend")
        with connect() as conn:
            target = conn.execute("SELECT id,username FROM users WHERE id=?", (target_user_id,)).fetchone()
            if not target:
                raise HTTPException(404, "Member not found")
            blocked = conn.execute("SELECT 1 FROM user_blocks WHERE (user_id=? AND blocked_user_id=?) OR (user_id=? AND blocked_user_id=?)", (user["id"], target_user_id, target_user_id, user["id"])).fetchone()
            if blocked:
                raise HTTPException(404, "Member not found")
            status = friendship_status(conn, user["id"], target_user_id)
            if status == "friends":
                return {"status": "friends"}
            if status == "incoming":
                conn.execute("UPDATE friendships SET status='accepted',updated_at=? WHERE requester_id=? AND addressee_id=?", (iso(), target_user_id, user["id"]))
                add_notification(conn, target_user_id, "Friend request accepted", f"{user['username']} accepted your friend request.")
                return {"status": "friends"}
            if status == "outgoing":
                return {"status": "outgoing"}
            conn.execute("INSERT INTO friendships(requester_id,addressee_id,status,created_at,updated_at) VALUES(?,?, 'pending', ?, ?)", (user["id"], target_user_id, iso(), iso()))
            add_notification(conn, target_user_id, "New friend request", f"{user['username']} wants to be your friend.")
        return {"status": "outgoing"}

    @app.post("/api/friends/{requester_user_id}/accept")
    def accept_friend(requester_user_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            cursor = conn.execute("UPDATE friendships SET status='accepted',updated_at=? WHERE requester_id=? AND addressee_id=? AND status='pending'", (iso(), requester_user_id, user["id"]))
            if not cursor.rowcount:
                raise HTTPException(404, "Friend request not found")
            add_notification(conn, requester_user_id, "Friend request accepted", f"{user['username']} accepted your friend request.")
        return {"status": "friends"}

    @app.delete("/api/friends/{target_user_id}")
    def remove_friend(target_user_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            conn.execute("DELETE FROM friendships WHERE (requester_id=? AND addressee_id=?) OR (requester_id=? AND addressee_id=?)", (user["id"], target_user_id, target_user_id, user["id"]))
        return {"status": "none"}

    @app.post("/api/media/upload", status_code=201)
    async def upload_media(file: UploadFile = File(...), user: sqlite3.Row = Depends(current_user)) -> dict:
        original_name = Path(file.filename or "image").name
        ext = Path(original_name).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
            raise HTTPException(415, "Please select a JPG, PNG, GIF or WEBP image")
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if not content:
            raise HTTPException(400, "Empty image file")
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Images must be 10 MB or smaller")
        mime = file.content_type or mimetypes.guess_type(original_name)[0] or "application/octet-stream"
        if not mime.startswith("image/"):
            raise HTTPException(415, "The uploaded file is not an image")
        filename = f"media-{user['id']}-{secrets.token_hex(10)}{ext}"
        (uploads_dir / filename).write_bytes(content)
        return {"url": f"/uploads/{filename}", "name": original_name, "content_type": mime}

    @app.get("/api/news")
    def list_news(user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        with connect() as conn:
            rows = conn.execute("SELECT * FROM news ORDER BY created_at DESC LIMIT 12").fetchall()
        return [dict(row) for row in rows]

    @app.get("/api/posts")
    def list_posts(limit: int = Query(default=30, ge=1, le=100), user_id: Optional[int] = None, user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        sql = """SELECT p.*,u.username,u.avatar,
                       (SELECT COUNT(*) FROM post_likes l WHERE l.post_id=p.id) AS likes,
                       (SELECT COUNT(*) FROM comments c WHERE c.post_id=p.id) AS comments,
                       EXISTS(SELECT 1 FROM post_likes l WHERE l.post_id=p.id AND l.user_id=?) AS liked
                FROM posts p JOIN users u ON u.id=p.user_id"""
        args: list = [user["id"], user["id"]]
        sql += " WHERE p.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?)"
        if user_id is not None:
            sql += " AND p.user_id=?"
            args.append(user_id)
        sql += " ORDER BY p.created_at DESC LIMIT ?"
        args.append(limit)
        with connect() as conn:
            if user_id is not None:
                target = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
                if not target:
                    raise HTTPException(404, "Profile not found")
                ensure_profile_access(conn, user["id"], target)
            rows = conn.execute(sql, args).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/posts", status_code=201)
    def create_post(data: PostInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            pid = conn.execute("INSERT INTO posts(user_id,category,title,body,image,created_at) VALUES(?,?,?,?,?,?)", (user["id"], data.category.strip(), data.title.strip(), data.body.strip(), data.image.strip(), iso())).lastrowid
        return {"id": pid, "message": "Post created"}

    @app.delete("/api/posts/{post_id}")
    def delete_post(post_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            post = conn.execute("SELECT user_id FROM posts WHERE id=?", (post_id,)).fetchone()
            if not post:
                raise HTTPException(404, "Post not found")
            if int(post["user_id"]) != int(user["id"]):
                raise HTTPException(403, "You can delete only your own posts")
            conn.execute("DELETE FROM posts WHERE id=?", (post_id,))
        return {"deleted": True, "id": post_id}

    @app.post("/api/posts/{post_id}/like")
    def toggle_post_like(post_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            if not conn.execute("SELECT id FROM posts WHERE id=?", (post_id,)).fetchone():
                raise HTTPException(404, "Post not found")
            exists = conn.execute("SELECT 1 FROM post_likes WHERE post_id=? AND user_id=?", (post_id, user["id"])).fetchone()
            if exists:
                conn.execute("DELETE FROM post_likes WHERE post_id=? AND user_id=?", (post_id, user["id"]))
                liked = False
            else:
                conn.execute("INSERT INTO post_likes(post_id,user_id) VALUES(?,?)", (post_id, user["id"]))
                liked = True
            count = conn.execute("SELECT COUNT(*) FROM post_likes WHERE post_id=?", (post_id,)).fetchone()[0]
        return {"liked": liked, "likes": count}

    @app.get("/api/posts/{post_id}/comments")
    def list_comments(post_id: int, user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        with connect() as conn:
            if not conn.execute("SELECT id FROM posts WHERE id=?", (post_id,)).fetchone():
                raise HTTPException(404, "Post not found")
            rows = conn.execute("SELECT c.*,u.username,u.avatar FROM comments c JOIN users u ON u.id=c.user_id WHERE c.post_id=? AND c.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) ORDER BY c.created_at", (post_id, user["id"])).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/posts/{post_id}/comments", status_code=201)
    def add_comment(post_id: int, data: CommentInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            post = conn.execute("SELECT user_id,title FROM posts WHERE id=?", (post_id,)).fetchone()
            if not post:
                raise HTTPException(404, "Post not found")
            cid = conn.execute("INSERT INTO comments(post_id,user_id,body,created_at) VALUES(?,?,?,?)", (post_id, user["id"], data.body.strip(), iso())).lastrowid
            if post["user_id"] != user["id"]:
                add_notification(conn, post["user_id"], "New comment on your post", f"{user['username']} commented on “{post['title']}”.")
        return {"id": cid, "message": "Comment added"}

    @app.delete("/api/posts/{post_id}/comments/{comment_id}")
    def delete_post_comment(post_id: int, comment_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            comment = conn.execute("SELECT user_id FROM comments WHERE id=? AND post_id=?", (comment_id, post_id)).fetchone()
            if not comment:
                raise HTTPException(404, "Comment not found")
            if int(comment["user_id"]) != int(user["id"]):
                raise HTTPException(403, "You can delete only your own comments")
            conn.execute("DELETE FROM comments WHERE id=?", (comment_id,))
        return {"deleted": True, "id": comment_id}

    @app.get("/api/forums")
    def list_forums(category: Optional[str] = None, user_id: Optional[int] = None, user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        sql = """SELECT f.*,u.username,u.avatar,
                 (SELECT COUNT(*) FROM forum_likes l WHERE l.forum_id=f.id) AS likes,
                 (SELECT COUNT(*) FROM forum_comments c WHERE c.forum_id=f.id) AS comments,
                 EXISTS(SELECT 1 FROM forum_likes l WHERE l.forum_id=f.id AND l.user_id=?) AS liked
                 FROM forums f JOIN users u ON u.id=f.user_id"""
        args: list = [user["id"], user["id"]]
        clauses: list[str] = ["f.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?)"]
        if category and category.lower() != "all":
            clauses.append("f.category=?")
            args.append(category)
        if user_id is not None:
            clauses.append("f.user_id=?")
            args.append(user_id)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY f.created_at DESC LIMIT 100"
        with connect() as conn:
            if user_id is not None:
                target = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
                if not target:
                    raise HTTPException(404, "Profile not found")
                ensure_profile_access(conn, user["id"], target)
            rows = conn.execute(sql, args).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/forums", status_code=201)
    def create_forum(data: ForumInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            fid = conn.execute("INSERT INTO forums(user_id,category,body,created_at) VALUES(?,?,?,?)", (user["id"], data.category.strip(), data.body.strip(), iso())).lastrowid
        return {"id": fid, "message": "Discussion created"}

    @app.delete("/api/forums/{forum_id}")
    def delete_forum(forum_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            forum = conn.execute("SELECT user_id FROM forums WHERE id=?", (forum_id,)).fetchone()
            if not forum:
                raise HTTPException(404, "Discussion not found")
            if int(forum["user_id"]) != int(user["id"]):
                raise HTTPException(403, "You can delete only your own discussions")
            conn.execute("DELETE FROM forums WHERE id=?", (forum_id,))
        return {"deleted": True, "id": forum_id}

    @app.get("/api/forums/{forum_id}")
    def get_forum(forum_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            row = conn.execute("""SELECT f.*,u.username,u.avatar,
                (SELECT COUNT(*) FROM forum_likes l WHERE l.forum_id=f.id) AS likes,
                (SELECT COUNT(*) FROM forum_comments c WHERE c.forum_id=f.id) AS comments,
                EXISTS(SELECT 1 FROM forum_likes l WHERE l.forum_id=f.id AND l.user_id=?) AS liked
                FROM forums f JOIN users u ON u.id=f.user_id WHERE f.id=?""", (user["id"], forum_id)).fetchone()
        if not row:
            raise HTTPException(404, "Discussion not found")
        return dict(row)

    @app.post("/api/forums/{forum_id}/like")
    def toggle_forum_like(forum_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            if not conn.execute("SELECT id FROM forums WHERE id=?", (forum_id,)).fetchone():
                raise HTTPException(404, "Discussion not found")
            exists = conn.execute("SELECT 1 FROM forum_likes WHERE forum_id=? AND user_id=?", (forum_id, user["id"])).fetchone()
            if exists:
                conn.execute("DELETE FROM forum_likes WHERE forum_id=? AND user_id=?", (forum_id, user["id"]))
                liked = False
            else:
                conn.execute("INSERT INTO forum_likes(forum_id,user_id) VALUES(?,?)", (forum_id, user["id"]))
                liked = True
            count = conn.execute("SELECT COUNT(*) FROM forum_likes WHERE forum_id=?", (forum_id,)).fetchone()[0]
        return {"liked": liked, "likes": count}

    @app.get("/api/forums/{forum_id}/comments")
    def list_forum_comments(forum_id: int, user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        with connect() as conn:
            if not conn.execute("SELECT id FROM forums WHERE id=?", (forum_id,)).fetchone():
                raise HTTPException(404, "Discussion not found")
            rows = conn.execute("SELECT c.*,u.username,u.avatar FROM forum_comments c JOIN users u ON u.id=c.user_id WHERE c.forum_id=? AND c.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) ORDER BY c.created_at", (forum_id, user["id"])).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/forums/{forum_id}/comments", status_code=201)
    def add_forum_comment(forum_id: int, data: ForumCommentInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            forum = conn.execute("SELECT user_id,category FROM forums WHERE id=?", (forum_id,)).fetchone()
            if not forum:
                raise HTTPException(404, "Discussion not found")
            if data.parent_id is not None and not conn.execute("SELECT id FROM forum_comments WHERE id=? AND forum_id=?", (data.parent_id, forum_id)).fetchone():
                raise HTTPException(404, "Parent comment not found in this discussion")
            cid = conn.execute("INSERT INTO forum_comments(forum_id,user_id,parent_id,body,created_at) VALUES(?,?,?,?,?)", (forum_id, user["id"], data.parent_id, data.body.strip(), iso())).lastrowid
            if forum["user_id"] != user["id"]:
                add_notification(conn, forum["user_id"], "New reply in your discussion", f"{user['username']} replied in f/{forum['category']}.")
        return {"id": cid, "message": "Reply added"}

    @app.delete("/api/forums/{forum_id}/comments/{comment_id}")
    def delete_forum_comment(forum_id: int, comment_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            comment = conn.execute("SELECT user_id FROM forum_comments WHERE id=? AND forum_id=?", (comment_id, forum_id)).fetchone()
            if not comment:
                raise HTTPException(404, "Comment not found")
            if int(comment["user_id"]) != int(user["id"]):
                raise HTTPException(403, "You can delete only your own comments")
            conn.execute("DELETE FROM forum_comments WHERE id=?", (comment_id,))
        return {"deleted": True, "id": comment_id}

    @app.get("/api/chats")
    def list_chats(user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        with connect() as conn:
            chats = conn.execute("SELECT * FROM chats WHERE chat_type='group' OR id IN (SELECT chat_id FROM chat_members WHERE user_id=?) ORDER BY CASE WHEN chat_type='direct' THEN 0 ELSE 1 END,id DESC", (user["id"],)).fetchall()
            rows = [chat_payload(conn, chat, user["id"]) for chat in chats]
        return rows

    @app.post("/api/chats", status_code=201)
    def create_chat(data: ChatInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        try:
            settings = json.loads(user["settings_json"] or "{}")
        except (ValueError, TypeError):
            settings = {}
        is_online = 1 if settings.get("online_status", True) else 0
        with connect() as conn:
            chat_id = conn.execute("INSERT INTO chats(title,description,cover,admin,participants,online_count,online,category,created_by,invite_policy) VALUES(?,?,?,?,1,?,1,?,?,?)", (data.title.strip(), data.description.strip(), data.cover.strip(), user["username"], is_online, data.category.strip(), user["id"], data.invite_policy)).lastrowid
            conn.execute("INSERT INTO chat_members(chat_id,user_id,joined_at,is_online,role) VALUES(?,?,?,?, 'creator')", (chat_id, user["id"], iso(), is_online))
            conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at,is_system) VALUES(?,?,?,?,1)", (chat_id, user["id"], f"{user['username']} created the chat", iso()))
        return {"id": chat_id, "message": "Chat created"}

    @app.delete("/api/chats/{chat_id}")
    def delete_chat(chat_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] == "direct":
                raise HTTPException(400, "Private conversations cannot be deleted as group chats")
            if chat["created_by"] is None or int(chat["created_by"]) != int(user["id"]):
                raise HTTPException(403, "Only the chat creator can delete this chat")
            conn.execute("DELETE FROM chats WHERE id=?", (chat_id,))
        return {"deleted": True, "id": chat_id}

    @app.delete("/api/chats/{chat_id}/membership")
    def leave_chat(chat_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] == "direct":
                raise HTTPException(400, "Use the private conversation list to keep one-to-one messages")
            membership = conn.execute("SELECT 1 FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone()
            if not membership:
                return {"left": False, "already_left": True}
            conn.execute("DELETE FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"]))
            conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at,is_system) VALUES(?,?,?,?,1)", (chat_id, user["id"], f"{user['username']} left the chat", iso()))
            conn.execute("UPDATE chats SET participants=(SELECT COUNT(*) FROM chat_members WHERE chat_id=?),online_count=(SELECT COUNT(*) FROM chat_members WHERE chat_id=? AND is_online=1) WHERE id=?", (chat_id, chat_id, chat_id))
        return {"left": True, "id": chat_id}

    @app.post("/api/direct-chats", status_code=201)
    def create_direct_chat(data: DirectChatInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        target_id = data.target_user_id
        if target_id == int(user["id"]):
            raise HTTPException(400, "You cannot start a conversation with yourself")
        with connect() as conn:
            target = conn.execute("SELECT * FROM users WHERE id=?", (target_id,)).fetchone()
            if not target:
                raise HTTPException(404, "User not found")
            blocked = conn.execute("SELECT 1 FROM user_blocks WHERE (user_id=? AND blocked_user_id=?) OR (user_id=? AND blocked_user_id=?)", (user["id"], target_id, target_id, user["id"])).fetchone()
            if blocked:
                raise HTTPException(403, "This conversation is unavailable")
            try:
                target_settings = json.loads(target["settings_json"] or "{}")
            except (TypeError, ValueError):
                target_settings = {}
            if not target_settings.get("allow_messages", True) and not accepted_friendship(conn, int(user["id"]), target_id):
                raise HTTPException(403, "This member accepts messages from friends only")
            low, high = sorted((int(user["id"]), target_id))
            chat = conn.execute("SELECT * FROM chats WHERE chat_type='direct' AND direct_user_low=? AND direct_user_high=?", (low, high)).fetchone()
            created = False
            if not chat:
                chat_id = conn.execute(
                    "INSERT INTO chats(title,description,cover,admin,participants,online_count,online,category,created_by,chat_type,direct_user_low,direct_user_high) VALUES(?,?,?,?,2,0,1,'Private message',?,'direct',?,?)",
                    (target["username"], "Private conversation", target["avatar"], user["username"], user["id"], low, high),
                ).lastrowid
                created = True
            else:
                chat_id = int(chat["id"])
            for member_id in (int(user["id"]), target_id):
                conn.execute("INSERT OR IGNORE INTO chat_members(chat_id,user_id,joined_at,is_online,role) VALUES(?,?,?,0,'member')", (chat_id, member_id, iso()))
            if created:
                conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at,is_system) VALUES(?,?,?, ?,1)", (chat_id, user["id"], "Private conversation started", iso()))
                add_notification(conn, target_id, "New private conversation", f"{user['username']} started a conversation with you.")
            else:
                conn.execute("UPDATE chats SET participants=(SELECT COUNT(*) FROM chat_members WHERE chat_id=?),online_count=(SELECT COUNT(*) FROM chat_members WHERE chat_id=? AND is_online=1) WHERE id=?", (chat_id, chat_id, chat_id))
            result = chat_payload(conn, ensure_chat_exists(conn, int(chat_id)), int(user["id"]))
        result["created"] = created
        return result

    @app.get("/api/chats/{chat_id}")
    def get_chat(chat_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] == "direct" and not conn.execute("SELECT 1 FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone():
                raise HTTPException(404, "Conversation not found")
            payload = chat_payload(conn, chat, user["id"])
            members = conn.execute("SELECT u.id,u.username,u.avatar,u.bio,m.joined_at,m.is_online,m.role FROM chat_members m JOIN users u ON u.id=m.user_id WHERE m.chat_id=? AND m.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) ORDER BY CASE m.role WHEN 'creator' THEN 0 WHEN 'admin' THEN 1 ELSE 2 END,m.is_online DESC,u.username", (chat_id, user["id"])).fetchall()
            payload["members"] = [dict(row) for row in members]
        return payload

    @app.patch("/api/chats/{chat_id}/invite-policy")
    def update_chat_invite_policy(chat_id: int, data: ChatInvitePolicyInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] != "group":
                raise HTTPException(400, "Private conversations do not have invitation settings")
            if chat["created_by"] is None or int(chat["created_by"]) != int(user["id"]):
                raise HTTPException(403, "Only the chat creator can change invitation permissions")
            conn.execute("UPDATE chats SET invite_policy=? WHERE id=?", (data.invite_policy, chat_id))
        return {"updated": True, "invite_policy": data.invite_policy}

    @app.get("/api/chats/{chat_id}/inviteable-users")
    def list_inviteable_users(chat_id: int, q: str = Query(default="", max_length=80), user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        term = f"%{q.strip()}%"
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] != "group":
                raise HTTPException(400, "Private conversations cannot invite additional members")
            membership = conn.execute("SELECT role FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone()
            if not membership:
                raise HTTPException(403, "Join this group before inviting participants")
            policy = chat["invite_policy"] or "creator"
            allowed = policy == "members" or (policy == "admins" and membership["role"] in ("creator", "admin")) or (policy == "creator" and int(chat["created_by"] or 0) == int(user["id"]))
            if not allowed:
                raise HTTPException(403, "You do not have permission to invite participants")
            rows = conn.execute(
                "SELECT id,username,avatar,bio FROM users WHERE id<>? AND username LIKE ? "
                "AND id NOT IN (SELECT user_id FROM chat_members WHERE chat_id=?) "
                "AND id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) "
                "AND id NOT IN (SELECT user_id FROM user_blocks WHERE blocked_user_id=?) ORDER BY username LIMIT 100",
                (user["id"], term, chat_id, user["id"], user["id"]),
            ).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/chats/{chat_id}/invites", status_code=201)
    def invite_chat_member(chat_id: int, data: ChatInviteInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] != "group":
                raise HTTPException(400, "Private conversations support only two participants")
            membership = conn.execute("SELECT role FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone()
            if not membership:
                raise HTTPException(403, "Join this group before inviting participants")
            policy = chat["invite_policy"] or "creator"
            allowed = policy == "members" or (policy == "admins" and membership["role"] in ("creator", "admin")) or (policy == "creator" and int(chat["created_by"] or 0) == int(user["id"]))
            if not allowed:
                raise HTTPException(403, "You do not have permission to invite participants")
            target = conn.execute("SELECT id,username FROM users WHERE id=?", (data.user_id,)).fetchone()
            if not target:
                raise HTTPException(404, "User not found")
            blocked = conn.execute("SELECT 1 FROM user_blocks WHERE (user_id=? AND blocked_user_id=?) OR (user_id=? AND blocked_user_id=?)", (user["id"], data.user_id, data.user_id, user["id"])).fetchone()
            if blocked:
                raise HTTPException(403, "This user cannot be invited")
            if conn.execute("SELECT 1 FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, data.user_id)).fetchone():
                raise HTTPException(409, "This user is already a participant")
            target_settings = conn.execute("SELECT settings_json FROM users WHERE id=?", (data.user_id,)).fetchone()
            try:
                is_online = 1 if json.loads(target_settings["settings_json"] or "{}").get("online_status", True) else 0
            except (TypeError, ValueError):
                is_online = 0
            conn.execute("INSERT INTO chat_members(chat_id,user_id,joined_at,is_online,role) VALUES(?,?,?,?, 'member')", (chat_id, data.user_id, iso(), is_online))
            conn.execute("UPDATE chats SET participants=(SELECT COUNT(*) FROM chat_members WHERE chat_id=?),online_count=(SELECT COUNT(*) FROM chat_members WHERE chat_id=? AND is_online=1) WHERE id=?", (chat_id, chat_id, chat_id))
            conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at,is_system) VALUES(?,?,?,?,1)", (chat_id, user["id"], f"{user['username']} invited {target['username']} to the chat", iso()))
            add_notification(conn, data.user_id, "Chat invitation", f"{user['username']} added you to {chat['title']}.")
        return {"invited": True, "user_id": data.user_id, "username": target["username"]}

    @app.patch("/api/chats/{chat_id}/members/{target_user_id}/role")
    def update_chat_member_role(chat_id: int, target_user_id: int, data: ChatMemberRoleInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] != "group":
                raise HTTPException(400, "Private conversations do not have administrator roles")
            if chat["created_by"] is None or int(chat["created_by"]) != int(user["id"]):
                raise HTTPException(403, "Only the chat creator can manage administrators")
            if target_user_id == int(chat["created_by"]):
                raise HTTPException(400, "The creator role cannot be changed")
            member = conn.execute("SELECT user_id FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, target_user_id)).fetchone()
            if not member:
                raise HTTPException(404, "Chat participant not found")
            conn.execute("UPDATE chat_members SET role=? WHERE chat_id=? AND user_id=?", (data.role, chat_id, target_user_id))
        return {"updated": True, "user_id": target_user_id, "role": data.role}

    @app.post("/api/chats/{chat_id}/join")
    def join_chat(chat_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        try:
            settings = json.loads(user["settings_json"] or "{}")
        except (ValueError, TypeError):
            settings = {}
        is_online = 1 if settings.get("online_status", True) else 0
        with connect() as conn:
            chat = ensure_chat_exists(conn, chat_id)
            if chat["chat_type"] == "direct" and not conn.execute("SELECT 1 FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone():
                raise HTTPException(404, "Conversation not found")
            inserted = conn.execute("INSERT OR IGNORE INTO chat_members(chat_id,user_id,joined_at,is_online,role) VALUES(?,?,?,?,'member')", (chat_id, user["id"], iso(), is_online))
            if inserted.rowcount:
                conn.execute("UPDATE chats SET participants=(SELECT COUNT(*) FROM chat_members WHERE chat_id=?),online_count=(SELECT COUNT(*) FROM chat_members WHERE chat_id=? AND is_online=1) WHERE id=?", (chat_id, chat_id, chat_id))
                conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at,is_system) VALUES(?,?,?,?,1)", (chat_id, user["id"], f"{user['username']} joined the chat", iso()))
                add_notification(conn, user["id"], "You joined a chat", f"Welcome to {chat['title']}!")
        return {"joined": True, "already_member": not bool(inserted.rowcount)}

    @app.get("/api/chats/{chat_id}/messages")
    def list_messages(chat_id: int, user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        with connect() as conn:
            ensure_chat_exists(conn, chat_id)
            if not conn.execute("SELECT 1 FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone():
                raise HTTPException(403, "Join this chat before viewing messages")
            rows = conn.execute("SELECT m.*,COALESCE(u.username,'E FUN') AS username,COALESCE(u.avatar,'') AS avatar FROM messages m LEFT JOIN users u ON u.id=m.user_id WHERE m.chat_id=? AND (m.user_id IS NULL OR m.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?)) ORDER BY m.id LIMIT 200", (chat_id, user["id"])).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/chats/{chat_id}/messages", status_code=201)
    def send_message(chat_id: int, data: MessageInput, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            ensure_chat_exists(conn, chat_id)
            member = conn.execute("SELECT 1 FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone()
            if not member:
                raise HTTPException(403, "Join this chat before sending messages")
            mid = conn.execute("INSERT INTO messages(chat_id,user_id,body,created_at) VALUES(?,?,?,?)", (chat_id, user["id"], data.body.strip(), iso())).lastrowid
        return {"id": mid, "message": "Message sent"}

    @app.post("/api/chats/{chat_id}/attachments", status_code=201)
    async def send_attachment(chat_id: int, file: UploadFile = File(...), caption: str = "", user: sqlite3.Row = Depends(current_user)) -> dict:
        original_name = Path(file.filename or "attachment").name
        ext = Path(original_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(415, "This file type is not supported")
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if not content:
            raise HTTPException(400, "Empty file")
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Files must be 10 MB or smaller")
        mime = file.content_type or mimetypes.guess_type(original_name)[0] or "application/octet-stream"
        with connect() as conn:
            ensure_chat_exists(conn, chat_id)
            if not conn.execute("SELECT 1 FROM chat_members WHERE chat_id=? AND user_id=?", (chat_id, user["id"])).fetchone():
                raise HTTPException(403, "Join this chat before sending files")
            filename = f"chat-{chat_id}-{secrets.token_hex(10)}{ext}"
            file_path = uploads_dir / filename
            file_path.write_bytes(content)
            attachment_url = f"/uploads/{filename}"
            try:
                mid = conn.execute(
                    "INSERT INTO messages(chat_id,user_id,body,created_at,attachment_url,attachment_name,attachment_type) VALUES(?,?,?,?,?,?,?)",
                    (chat_id, user["id"], caption.strip(), iso(), attachment_url, original_name[:180], mime),
                ).lastrowid
            except Exception:
                file_path.unlink(missing_ok=True)
                raise
        return {"id": mid, "message": "Attachment sent", "attachment_url": attachment_url}

    @app.get("/api/notifications")
    def list_notifications(user: sqlite3.Row = Depends(current_user)) -> list[dict]:
        with connect() as conn:
            rows = conn.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.get("/api/notifications/unread-count")
    def unread_notifications(user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL", (user["id"],)).fetchone()[0]
        return {"unread": count}

    @app.post("/api/notifications/read-all")
    def read_all_notifications(user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            conn.execute("UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL", (iso(), user["id"]))
        return {"ok": True}

    @app.post("/api/notifications/{notification_id}/read")
    def read_notification(notification_id: int, user: sqlite3.Row = Depends(current_user)) -> dict:
        with connect() as conn:
            conn.execute("UPDATE notifications SET read_at=? WHERE id=? AND user_id=?", (iso(), notification_id, user["id"]))
        return {"ok": True}

    @app.get("/api/search")
    def search(q: str = Query(min_length=1, max_length=80), user: sqlite3.Row = Depends(current_user)) -> dict:
        term = f"%{q.strip()}%"
        with connect() as conn:
            posts = conn.execute("SELECT p.id,p.title,p.body,p.image,u.username FROM posts p JOIN users u ON u.id=p.user_id WHERE (p.title LIKE ? OR p.body LIKE ?) AND p.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) LIMIT 10", (term, term, user["id"])).fetchall()
            forums = conn.execute("SELECT f.id,f.category,f.body,u.username FROM forums f JOIN users u ON u.id=f.user_id WHERE (f.body LIKE ? OR f.category LIKE ?) AND f.user_id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) LIMIT 10", (term, term, user["id"])).fetchall()
            chats = conn.execute("SELECT id,title,description,cover FROM chats WHERE title LIKE ? OR description LIKE ? LIMIT 10", (term, term)).fetchall()
            people = conn.execute("SELECT id,username,avatar,bio FROM users WHERE username LIKE ? AND id<>? AND id NOT IN (SELECT blocked_user_id FROM user_blocks WHERE user_id=?) LIMIT 10", (term, user["id"], user["id"])).fetchall()
        return {"posts": [dict(r) for r in posts], "forums": [dict(r) for r in forums], "chats": [dict(r) for r in chats], "people": [dict(r) for r in people]}

    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")
    app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app

app = create_app()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, constr
from typing import Optional, List
from datetime import datetime
import sqlite3
import os

# --------------------------------------------------------------------------------------
# Paths & config
# --------------------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
HAMID_INDEX = os.path.join(STATIC_DIR, "hamid", "index.html")

DB_PATH = os.environ.get("CONTACT_DB_PATH", os.path.join(BASE_DIR, "contacts.db"))
READ_TOKEN = os.environ.get("CONTACT_READ_TOKEN", "changeme")  # change in production!

# --------------------------------------------------------------------------------------
# FastAPI app
# --------------------------------------------------------------------------------------
app = FastAPI(
    title="Hamid El Marrouni Portfolio Backend",
    version="1.0.0"
)

# CORS so index.html (and JS) can call the API from browser
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # in production, restrict this to your domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve /static for any static assets (css, js, images, or even the html if you want)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# --------------------------------------------------------------------------------------
# Database helpers
# --------------------------------------------------------------------------------------
def get_connection():
    """Return a new SQLite connection."""
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def init_db():
    """Create messages table if it doesn't exist."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile TEXT NOT NULL,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                subject TEXT,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


# Initialize DB when the app starts
init_db()


# --------------------------------------------------------------------------------------
# Pydantic models
# --------------------------------------------------------------------------------------
class ContactIn(BaseModel):
    # "profile" lets you reuse this API for multiple portfolios later ("hamid", "malak", ...)
    profile: constr(strip_whitespace=True, min_length=1, max_length=50)
    name: constr(strip_whitespace=True, min_length=1, max_length=100)
    email: EmailStr
    subject: Optional[constr(strip_whitespace=True, max_length=150)] = None
    message: constr(strip_whitespace=True, min_length=5, max_length=5000)


class ContactOut(BaseModel):
    id: int
    message: str


class ContactRecord(ContactIn):
    id: int
    created_at: str


# --------------------------------------------------------------------------------------
# HTML routes (serve Hamid's portfolio)
# --------------------------------------------------------------------------------------
@app.get("/")
def serve_hamid_root():
    """Serve Hamid's portfolio at the root URL."""
    if not os.path.exists(HAMID_INDEX):
        raise HTTPException(status_code=404, detail="Hamid index.html not found")
    return FileResponse(HAMID_INDEX)


@app.get("/hamid")
def serve_hamid():
    """Optional: /hamid route also serves the same portfolio."""
    if not os.path.exists(HAMID_INDEX):
        raise HTTPException(status_code=404, detail="Hamid index.html not found")
    return FileResponse(HAMID_INDEX)


# --------------------------------------------------------------------------------------
# API routes
# --------------------------------------------------------------------------------------
@app.get("/health")
def health_check():
    """Simple health check."""
    return {"status": "ok", "backend": "python-fastapi", "db": DB_PATH}


@app.post("/api/contact", response_model=ContactOut)
def create_contact(payload: ContactIn):
    """Save a contact message sent from the portfolio site."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO messages (profile, name, email, subject, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                payload.profile,
                payload.name,
                payload.email,
                payload.subject or "",
                payload.message,
                datetime.utcnow().isoformat(timespec="seconds") + "Z",
            ),
        )
        conn.commit()
        new_id = cur.lastrowid
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail="Database error") from exc
    finally:
        conn.close()

    return ContactOut(id=new_id, message="Message received, thank you! ✅")


@app.get("/api/messages", response_model=List[ContactRecord])
def list_messages(
    limit: int = 50,
    profile: Optional[str] = None,
    token: str = "",
):
    """
    Read stored messages (for you only).
    Example:
      /api/messages?token=YOUR_TOKEN
      /api/messages?profile=hamid&token=YOUR_TOKEN
    """
    if token != READ_TOKEN:
        raise HTTPException(status_code=403, detail="Forbidden")

    conn = get_connection()
    try:
        cur = conn.cursor()
        if profile:
            cur.execute(
                """
                SELECT id, profile, name, email, subject, message, created_at
                FROM messages
                WHERE profile = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (profile, limit),
            )
        else:
            cur.execute(
                """
                SELECT id, profile, name, email, subject, message, created_at
                FROM messages
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
        rows = cur.fetchall()
    finally:
        conn.close()

    results: List[ContactRecord] = []
    for row in rows:
        results.append(
            ContactRecord(
                id=row[0],
                profile=row[1],
                name=row[2],
                email=row[3],
                subject=row[4],
                message=row[5],
                created_at=row[6],
            )
        )
    return results

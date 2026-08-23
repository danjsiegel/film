import sqlite3
import os
from datetime import datetime
from typing import Optional, List, Dict, Any

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "batches.db")

ROLL_EQUIVALENTS = {
    "110 (20 exp)": 1.0,
    "126": 1.0,
    "135 (24 exp)": 1.0,
    "135 (36 exp)": 1.0,
    "120": 1.0,
    "220": 1.0,
    "4x5 sheets": 0.25,
    "8x10 sheets": 1.0,
}

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def create_tables():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            volume_ml INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active BOOLEAN DEFAULT 1
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rolls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id INTEGER NOT NULL,
            film_format TEXT NOT NULL,
            roll_equivalents REAL NOT NULL,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (batch_id) REFERENCES batches(id)
        )
    """)
    conn.commit()
    conn.close()

def create_batch(name: str, volume_ml: int) -> int:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO batches (name, volume_ml) VALUES (?, ?)", (name, volume_ml))
    conn.commit()
    batch_id = cur.lastrowid
    conn.close()
    return batch_id

def deactivate_batch(batch_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE batches SET is_active = 0 WHERE id = ?", (batch_id,))
    conn.commit()
    conn.close()

def log_roll(batch_id: int, film_format: str) -> int:
    equiv = ROLL_EQUIVALENTS.get(film_format, 1.0)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO rolls (batch_id, film_format, roll_equivalents) VALUES (?, ?, ?)",
                (batch_id, film_format, equiv))
    conn.commit()
    roll_id = cur.lastrowid
    conn.close()
    return roll_id

def get_batch_status(batch_id: int) -> Dict[str, Any]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT name, volume_ml FROM batches WHERE id = ?", (batch_id,))
    batch = cur.fetchone()
    cur.execute("SELECT SUM(roll_equivalents) as total, COUNT(*) as count FROM rolls WHERE batch_id = ?",
                (batch_id,))
    rolls = cur.fetchone()
    conn.close()
    if not batch:
        return {}
    return {
        "id": batch_id,
        "name": batch["name"],
        "volume_ml": batch["volume_ml"],
        "roll_equivalents": rolls["total"] or 0.0,
        "roll_count": rolls["count"] or 0,
    }

def get_active_batches() -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name, volume_ml FROM batches WHERE is_active = 1 ORDER BY created_at DESC")
    batches = cur.fetchall()
    result = []
    for b in batches:
        status = get_batch_status(b["id"])
        result.append({
            "id": b["id"],
            "name": b["name"],
            "volume_ml": b["volume_ml"],
            "roll_equivalents": status.get("roll_equivalents", 0.0),
            "roll_count": status.get("roll_count", 0),
        })
    conn.close()
    return result

def get_batch_roll_history(batch_id: int) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, film_format, roll_equivalents, processed_at
        FROM rolls WHERE batch_id = ? ORDER BY processed_at DESC
    """, (batch_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_all_batches() -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name, volume_ml, is_active FROM batches ORDER BY created_at DESC")
    batches = cur.fetchall()
    result = []
    for b in batches:
        status = get_batch_status(b["id"])
        result.append({
            "id": b["id"],
            "name": b["name"],
            "volume_ml": b["volume_ml"],
            "is_active": b["is_active"],
            "roll_equivalents": status.get("roll_equivalents", 0.0),
            "roll_count": status.get("roll_count", 0),
        })
    conn.close()
    return result

"""Idempotent migration: add WhatsApp agent columns to existing leads table.

Usage:
    python docs/migrations/2026-07-19-whatsapp-agent.py path/to/contact_leads.db

Safe to run multiple times: skips columns that already exist.
The `conversations` and `messages` tables are created automatically by the
app on next boot via Base.metadata.create_all(), so this script only alters
the pre-existing `leads` table.
"""
import sys
import sqlite3


NEW_COLUMNS = [
    ("source", "TEXT DEFAULT 'website'"),
    ("whatsapp_phone", "TEXT"),
    ("qualification_status", "TEXT DEFAULT 'pending'"),
    ("company_size", "TEXT"),
    ("requires_human", "BOOLEAN DEFAULT 0"),
    ("first_contact_at", "TIMESTAMP"),
]


def existing_columns(conn: sqlite3.Connection) -> set[str]:
    cur = conn.execute("PRAGMA table_info(leads)")
    return {row[1] for row in cur.fetchall()}


def migrate(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        existing = existing_columns(conn)
        added = []
        for name, decl in NEW_COLUMNS:
            if name in existing:
                continue
            conn.execute(f"ALTER TABLE leads ADD COLUMN {name} {decl}")
            added.append(name)
        conn.commit()
        if added:
            print(f"Added columns: {', '.join(added)}")
        else:
            print("Nothing to do — all columns already present.")
    finally:
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python 2026-07-19-whatsapp-agent.py <path/to/contact_leads.db>")
        sys.exit(1)
    migrate(sys.argv[1])

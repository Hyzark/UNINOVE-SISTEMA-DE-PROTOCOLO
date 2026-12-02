import sqlite3

_SCHEMA_READY = False


def schema_ready():
    return _SCHEMA_READY


def set_schema_ready(value):
    global _SCHEMA_READY
    _SCHEMA_READY = bool(value)

def create_connection():
    conn = sqlite3.connect("banco.db")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

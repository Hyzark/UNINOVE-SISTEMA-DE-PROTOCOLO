import sqlite3

def create_connection():
    conn = sqlite3.connect("banco.db")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

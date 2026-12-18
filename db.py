import sqlite3

ARCHIVO = "soinu.db"


def conectar():
    con = sqlite3.connect(ARCHIVO)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def crear_tablas():
    with conectar() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre      TEXT NOT NULL,
                apellidos   TEXT NOT NULL,
                correo      TEXT NOT NULL UNIQUE,
                documento   TEXT NOT NULL UNIQUE,
                fecha_alta  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
        """)

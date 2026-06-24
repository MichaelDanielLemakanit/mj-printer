"""Thin pg8000 wrapper — connection per request via Flask `g`."""
import os
import pg8000 as psycopg2
from flask import g, current_app


def get_db():
    if "db" not in g:
        # Explicit password passing fixes the 'NoneType' decode error on Windows
        g.db = psycopg2.connect(
            user="postgres",
            host="127.0.0.1",
            port=5432,
            database="printshop",
            password="2201" # Put your Postgres password here if you set one, otherwise keep ""
        )
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, params=None, *, one=False, commit=False):
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params or ())
        if commit:
            conn.commit()
        
        if cur.description is None:
            cur.close()
            return None
            
        columns = [desc[0] for desc in cur.description]
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]
        cur.close()
        
        return (rows[0] if rows else None) if one else rows
    except Exception as e:
        if commit:
            conn.rollback()
        cur.close()
        raise e


def execute(sql, params=None):
    """INSERT/UPDATE/DELETE returning the inserted id if RETURNING is used."""
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params or ())
        result = None
        
        if cur.description is not None:
            row = cur.fetchone()
            if row:
                columns = [desc[0] for desc in cur.description]
                result = dict(zip(columns, row))
                
        conn.commit()
        cur.close()
        return result
    except Exception as e:
        conn.rollback()
        cur.close()
        raise e
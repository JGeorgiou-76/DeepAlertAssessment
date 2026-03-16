import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DATABASE_URL = os.getenv("DATABASE_URL")


def get_connection():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL)
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )


def get_cameras():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name, rtsp_url FROM cameras;")
        rows = cur.fetchall()
        return [{"id": row[0], "name": row[1], "rtsp_url": row[2]} for row in rows]
    finally:
        cur.close()
        conn.close()

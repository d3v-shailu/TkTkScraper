import sqlite3
import os

db_path = os.path.join(os.getcwd(), 'tiktokuploader.db')
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    print('Tables created:', tables)
    conn.close()
else:
    print('Database file not found')
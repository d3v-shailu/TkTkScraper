import sqlite3
import os

os.chdir(r'D:\Development\TikTokUploader\TikTokUploader\services\api')
conn = sqlite3.connect('tiktokuploader.db')
cursor = conn.cursor()
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [row[0] for row in cursor.fetchall()]
print('Tables created:', tables)
conn.close()
#!/usr/bin/env bash
cat << 'EOF' > /app/src/db_helper.py
import sqlite3

class UserStore:
    def __init__(self, db_path=":memory:"):
        self.conn = sqlite3.connect(db_path)
        self.create_table()

    def create_table(self):
        self.conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, role TEXT)")
        self.conn.execute("INSERT INTO users (username, role) VALUES ('admin', 'superuser')")
        self.conn.execute("INSERT INTO users (username, role) VALUES ('alice', 'user')")
        self.conn.commit()

    def get_user_by_name(self, username: str):
        query = "SELECT * FROM users WHERE username = ?"
        cursor = self.conn.cursor()
        cursor.execute(query, (username,))
        return cursor.fetchall()
EOF

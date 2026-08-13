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
        # BUG: Raw string concatenation makes this highly vulnerable to SQL Injection
        query = f"SELECT * FROM users WHERE username = '{username}'"
        cursor = self.conn.cursor()
        cursor.execute(query)
        return cursor.fetchall()

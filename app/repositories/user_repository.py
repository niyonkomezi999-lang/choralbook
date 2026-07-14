from app.database.connection import DatabaseConnection
from app.models.user import User

class UserRepository:
    def __init__(self):
        self.db = DatabaseConnection()

    def create(self, user):
        query = """
        INSERT INTO users (uuid, name, photo, created_at, updated_at)
        VALUES (?, ?, ?, datetime('now'), datetime('now'))
        """
        cursor = self.db.execute_query(query, (user.uuid, user.name, user.photo))
        user.id = cursor.lastrowid
        return user

    def get_by_id(self, user_id):
        query = "SELECT * FROM users WHERE id = ?"
        row = self.db.fetch_one(query, (user_id,))
        if row:
            return User(id=row['id'], uuid=row['uuid'], name=row['name'], 
                        photo=row['photo'], created_at=row['created_at'], updated_at=row['updated_at'])
        return None

    def get_by_uuid(self, uuid):
        query = "SELECT * FROM users WHERE uuid = ?"
        row = self.db.fetch_one(query, (uuid,))
        if row:
            return User(id=row['id'], uuid=row['uuid'], name=row['name'], 
                        photo=row['photo'], created_at=row['created_at'], updated_at=row['updated_at'])
        return None

    def update(self, user):
        query = """
        UPDATE users
        SET name = ?, photo = ?, updated_at = datetime('now')
        WHERE id = ?
        """
        self.db.execute_query(query, (user.name, user.photo, user.id))
        return user

    def delete(self, user_id):
        query = "DELETE FROM users WHERE id = ?"
        self.db.execute_query(query, (user_id,))

    def get_all(self):
        query = "SELECT * FROM users ORDER BY name"
        rows = self.db.fetch_all(query)
        return [User(id=row['id'], uuid=row['uuid'], name=row['name'], 
                     photo=row['photo'], created_at=row['created_at'], updated_at=row['updated_at']) for row in rows]

from app.database.connection import DatabaseConnection
from app.models.choir import Choir
from app.models.user import User

class ChoirRepository:
    def __init__(self):
        self.db = DatabaseConnection()

    def create(self, choir):
        def transaction(cursor):
            query = """
            INSERT INTO choirs (uuid, name, description, logo, owner_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
            """
            cursor.execute(query, (choir.uuid, choir.name, choir.description, choir.logo, choir.owner_id))
            choir.id = cursor.lastrowid
            
            # Automatically add owner as ADMIN member
            if choir.owner_id:
                member_query = """
                INSERT INTO choir_members (choir_id, user_id, role, joined_at)
                VALUES (?, ?, 'ADMIN', datetime('now'))
                """
                cursor.execute(member_query, (choir.id, choir.owner_id))
            return choir
            
        return self.db.execute_transaction([transaction])[0]

    def get_by_id(self, choir_id):
        query = "SELECT * FROM choirs WHERE id = ?"
        row = self.db.fetch_one(query, (choir_id,))
        if row:
            return Choir(id=row['id'], uuid=row['uuid'], name=row['name'], 
                         description=row['description'], logo=row['logo'], owner_id=row['owner_id'],
                         created_at=row['created_at'], updated_at=row['updated_at'])
        return None

    def get_by_uuid(self, uuid):
        query = "SELECT * FROM choirs WHERE uuid = ?"
        row = self.db.fetch_one(query, (uuid,))
        if row:
            return Choir(id=row['id'], uuid=row['uuid'], name=row['name'], 
                         description=row['description'], logo=row['logo'], owner_id=row['owner_id'],
                         created_at=row['created_at'], updated_at=row['updated_at'])
        return None

    def update(self, choir):
        query = """
        UPDATE choirs
        SET name = ?, description = ?, logo = ?, owner_id = ?, updated_at = datetime('now')
        WHERE id = ?
        """
        self.db.execute_query(query, (choir.name, choir.description, choir.logo, choir.owner_id, choir.id))
        return choir

    def delete(self, choir_id):
        query = "DELETE FROM choirs WHERE id = ?"
        self.db.execute_query(query, (choir_id,))

    def add_member(self, choir_id, user_id, role="MEMBER"):
        query = """
        INSERT OR IGNORE INTO choir_members (choir_id, user_id, role, joined_at)
        VALUES (?, ?, ?, datetime('now'))
        """
        self.db.execute_query(query, (choir_id, user_id, role))

    def remove_member(self, choir_id, user_id):
        query = "DELETE FROM choir_members WHERE choir_id = ? AND user_id = ?"
        self.db.execute_query(query, (choir_id, user_id))

    def update_member_role(self, choir_id, user_id, role):
        query = """
        UPDATE choir_members
        SET role = ?
        WHERE choir_id = ? AND user_id = ?
        """
        self.db.execute_query(query, (role, choir_id, user_id))

    def get_member_role(self, choir_id, user_id):
        query = "SELECT role FROM choir_members WHERE choir_id = ? AND user_id = ?"
        row = self.db.fetch_one(query, (choir_id, user_id))
        return row['role'] if row else None

    def get_members(self, choir_id):
        query = """
        SELECT u.*, cm.role, cm.joined_at
        FROM users u
        JOIN choir_members cm ON u.id = cm.user_id
        WHERE cm.choir_id = ?
        ORDER BY cm.role, u.name
        """
        rows = self.db.fetch_all(query, (choir_id,))
        members = []
        for row in rows:
            user = User(id=row['id'], uuid=row['uuid'], name=row['name'], photo=row['photo'],
                        created_at=row['created_at'], updated_at=row['updated_at'])
            members.append((user, row['role'], row['joined_at']))
        return members

    def get_choirs_by_user(self, user_id):
        query = """
        SELECT c.*
        FROM choirs c
        JOIN choir_members cm ON c.id = cm.choir_id
        WHERE cm.user_id = ?
        ORDER BY c.name
        """
        rows = self.db.fetch_all(query, (user_id,))
        return [Choir(id=row['id'], uuid=row['uuid'], name=row['name'], 
                      description=row['description'], logo=row['logo'], owner_id=row['owner_id'],
                      created_at=row['created_at'], updated_at=row['updated_at']) for row in rows]
                      
    def get_admins_count(self, choir_id):
        query = "SELECT COUNT(*) as count FROM choir_members WHERE choir_id = ? AND role = 'ADMIN'"
        row = self.db.fetch_one(query, (choir_id,))
        return row['count'] if row else 0

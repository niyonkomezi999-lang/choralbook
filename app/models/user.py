class User:
    def __init__(self, uuid, name, photo=None, id=None, created_at=None, updated_at=None):
        self.id = id
        self.uuid = uuid
        self.name = name
        self.photo = photo
        self.created_at = created_at
        self.updated_at = updated_at

    def to_dict(self):
        return {
            "id": self.id,
            "uuid": self.uuid,
            "name": self.name,
            "photo": self.photo,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }

class Choir:
    def __init__(self, uuid, name, description=None, logo=None, owner_id=None, id=None, created_at=None, updated_at=None):
        self.id = id
        self.uuid = uuid
        self.name = name
        self.description = description
        self.logo = logo
        self.owner_id = owner_id
        self.created_at = created_at
        self.updated_at = updated_at

    def to_dict(self):
        return {
            "id": self.id,
            "uuid": self.uuid,
            "name": self.name,
            "description": self.description,
            "logo": self.logo,
            "owner_id": self.owner_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }

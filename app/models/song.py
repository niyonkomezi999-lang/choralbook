class Song:
    def __init__(self, uuid, choir_id, number, title, category_id=None, created_by=None, updated_by=None, 
                 version=1, is_deleted=0, id=None, created_at=None, updated_at=None, blocks=None):
        self.id = id
        self.uuid = uuid
        self.choir_id = choir_id
        self.number = number
        self.title = title
        self.category_id = category_id
        self.created_by = created_by
        self.updated_by = updated_by
        self.version = version
        self.is_deleted = is_deleted
        self.created_at = created_at
        self.updated_at = updated_at
        self.blocks = blocks if blocks is not None else []

    def to_dict(self):
        return {
            "id": self.id,
            "uuid": self.uuid,
            "choir_id": self.choir_id,
            "number": self.number,
            "title": self.title,
            "category_id": self.category_id,
            "created_by": self.created_by,
            "updated_by": self.updated_by,
            "version": self.version,
            "is_deleted": self.is_deleted,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "blocks": [b.to_dict() for b in self.blocks]
        }

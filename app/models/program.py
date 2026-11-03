class Program:
    def __init__(self, uuid, choir_id, title, event_date, expiration_date=None, status="PRIVATE", 
                 description=None, created_by=None, id=None, created_at=None, songs=None,
                 version=1, updated_at=None, updated_by=None):
        self.id = id
        self.uuid = uuid
        self.choir_id = choir_id
        self.title = title
        self.description = description
        self.event_date = event_date
        self.expiration_date = expiration_date
        self.status = status  # PRIVATE, SHARED, OFFICIAL, ARCHIVED
        self.created_by = created_by
        self.created_at = created_at
        self.updated_at = updated_at
        self.version = version
        self.updated_by = updated_by
        self.songs = songs if songs is not None else []  # list of tuples (Song, position, function)

    def to_dict(self):
        return {
            "id": self.id,
            "uuid": self.uuid,
            "choir_id": self.choir_id,
            "title": self.title,
            "description": self.description,
            "event_date": self.event_date,
            "expiration_date": self.expiration_date,
            "status": self.status,
            "created_by": self.created_by,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "version": self.version,
            "updated_by": self.updated_by,
            "songs": [{"song": s.to_dict(), "position": pos, "function": func} for s, pos, func in self.songs]
        }

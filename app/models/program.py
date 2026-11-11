class Program:
    def __init__(self, uuid, choir_id, title, event_date, expiration_date=None, status="PRIVATE", 
                 description=None, created_by=None, id=None, created_at=None, songs=None,
                 version=1, updated_at=None, updated_by=None, owner_id=None,
                 owner_uuid=None, ownership_generation=1, last_synced_at=None,
                 function_uuids=None, owner_public_key=None,
                 signature_public_key=None, owner_signature=None,
                 is_deleted=False):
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
        self.owner_id = owner_id
        self.owner_uuid = owner_uuid
        self.ownership_generation = ownership_generation
        self.last_synced_at = last_synced_at
        self.function_uuids = function_uuids or {}
        self.owner_public_key = owner_public_key
        self.signature_public_key = signature_public_key
        self.owner_signature = owner_signature
        self.is_deleted = bool(is_deleted)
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
            "owner_id": self.owner_id,
            "owner_uuid": self.owner_uuid,
            "owner_public_key": self.owner_public_key,
            "signature_public_key": self.signature_public_key,
            "owner_signature": self.owner_signature,
            "is_deleted": self.is_deleted,
            "ownership_generation": self.ownership_generation,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_synced_at": self.last_synced_at,
            "version": self.version,
            "updated_by": self.updated_by,
            "songs": [{
                "song": s.to_dict(),
                "position": pos,
                "function": func,
                "function_uuid": self.function_uuids.get(pos)
            } for s, pos, func in self.songs]
        }

class SongBlock:
    def __init__(self, uuid, song_id, order_number, type, content, version=1, updated_by=None, id=None, updated_at=None):
        self.id = id
        self.uuid = uuid
        self.song_id = song_id
        self.order_number = order_number
        self.type = type  # INTRO, VERSE, CHORUS, BRIDGE
        self.content = content
        self.version = version
        self.updated_by = updated_by
        self.updated_at = updated_at

    def to_dict(self):
        return {
            "id": self.id,
            "uuid": self.uuid,
            "song_id": self.song_id,
            "order_number": self.order_number,
            "type": self.type,
            "content": self.content,
            "version": self.version,
            "updated_by": self.updated_by,
            "updated_at": self.updated_at
        }

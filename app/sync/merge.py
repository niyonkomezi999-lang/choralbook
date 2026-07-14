import json
import uuid
from app.models.song import Song
from app.models.song_block import SongBlock

class MergeResult:
    def __init__(self, song=None, conflicts=None):
        self.song = song
        self.conflicts = conflicts if conflicts is not None else []
        self.has_conflict = len(self.conflicts) > 0

def merge_songs(song_a, song_b):
    """
    song_a is local Song, song_b is remote/peer Song.
    Returns a MergeResult.
    """
    conflicts = []
    
    # 1. Compare song deletion status
    # If one side has deleted the song and has a newer version, propagate the deletion
    if song_a.is_deleted != song_b.is_deleted:
        if song_a.version > song_b.version:
            # Local is newer, keep its deletion status
            pass
        elif song_b.version > song_a.version:
            # Remote is newer, take its deletion status
            song_a.is_deleted = song_b.is_deleted
            song_a.version = song_b.version
        else:
            # Version is equal but status differs -> treat as conflict or keep active?
            # To be safe, if one deleted and other didn't, let's keep active but log conflict
            # Let's keep it active (is_deleted = 0) and flag a conflict
            song_a.is_deleted = 0
            conflicts.append({
                "object_uuid": song_a.uuid,
                "type": "SONG_DELETION",
                "version_a": json.dumps({"is_deleted": song_a.is_deleted, "version": song_a.version}),
                "version_b": json.dumps({"is_deleted": song_b.is_deleted, "version": song_b.version}),
                "status": "PENDING"
            })

    # 2. Compare song-level metadata (title, category)
    # The higher song version wins the metadata battle. When versions are
    # equal but metadata diverges, we keep local content but record a real
    # conflict (RM093 / RM100 / Doc 11 §10.4) so it is not silently lost.
    merged_title = song_a.title
    merged_category_id = song_a.category_id
    
    if song_b.version > song_a.version:
        merged_title = song_b.title
        merged_category_id = song_b.category_id
    elif song_b.version == song_a.version:
        meta_a = {"title": song_a.title, "category_id": song_a.category_id}
        meta_b = {"title": song_b.title, "category_id": song_b.category_id}
        if meta_a != meta_b:
            conflicts.append({
                "object_uuid": song_a.uuid,
                "type": "SONG",
                "version_a": json.dumps(meta_a),
                "version_b": json.dumps(meta_b),
                "status": "PENDING"
            })

    # 3. Block-by-block merging
    blocks_a_map = {b.uuid: b for b in song_a.blocks}
    blocks_b_map = {b.uuid: b for b in song_b.blocks}
    
    all_uuids = set(blocks_a_map.keys()).union(blocks_b_map.keys())
    merged_blocks = []
    
    # To maintain correct order, we can track their relative positions
    # We will sort by order_number at the end
    for b_uuid in all_uuids:
        block_a = blocks_a_map.get(b_uuid)
        block_b = blocks_b_map.get(b_uuid)
        
        if block_a and block_b:
            # Exists on both sides
            if block_a.version > block_b.version:
                merged_blocks.append(block_a)
            elif block_b.version > block_a.version:
                merged_blocks.append(block_b)
            else:
                # Same version
                if block_a.content == block_b.content and block_a.type == block_b.type:
                    # Same content, keep either
                    merged_blocks.append(block_a)
                else:
                    # Conflict detected! Same version, different content
                    conflicts.append({
                        "object_uuid": b_uuid,
                        "type": "SONG_BLOCK",
                        "version_a": json.dumps(block_a.to_dict()),
                        "version_b": json.dumps(block_b.to_dict()),
                        "status": "PENDING"
                    })
                    # Keep local version as temporary placeholder
                    merged_blocks.append(block_a)
                    
        elif block_a:
            # Exists in A only
            if song_b.version > song_a.version:
                # B has a newer song version, meaning B deleted this block
                pass
            else:
                # A added it, keep it
                merged_blocks.append(block_a)
                
        elif block_b:
            # Exists in B only
            if song_a.version > song_b.version:
                # A has a newer song version, meaning A deleted this block
                pass
            else:
                # B added it, keep it
                merged_blocks.append(block_b)

    # Sort merged blocks by their order_number
    # (re-assign order numbers to avoid gaps)
    merged_blocks.sort(key=lambda x: x.order_number)
    for idx, b in enumerate(merged_blocks):
        b.order_number = idx + 1

    # Update song details
    song_a.title = merged_title
    song_a.category_id = merged_category_id
    song_a.version = max(song_a.version, song_b.version)
    song_a.blocks = merged_blocks
    
    # If there were changes merged from B (and no conflicts), 
    # we might want to ensure song version is updated. 
    # But since we just take the max version, that's clean.
    
    return MergeResult(song=song_a, conflicts=conflicts)

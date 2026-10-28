import socket
import threading
import json
import time
from app.database.connection import DatabaseConnection
from app.repositories.song_repository import SongRepository
from app.repositories.program_repository import ProgramRepository
from app.repositories.choir_repository import ChoirRepository
from app.sync.compare import CatalogComparer
from app.sync.merge import merge_songs
from app.sync.conflict import ConflictManager
from app.sync.transport import TcpTransport
from app.models.song import Song
from app.models.song_block import SongBlock
from app.models.program import Program

# Framed JSON messaging is delegated to the transport layer (Doc 6 §4.2).
# TCP over Wi-Fi LAN / Wi-Fi Direct is the primary transport; Bluetooth is the
# secondary transport (see app/sync/transport.py).


class SyncServer(threading.Thread):
    def __init__(self, choir_id, user_id, ip='0.0.0.0', port=50001, transport=None, on_progress=None, on_complete=None, on_error=None):
        super().__init__()
        self.choir_id = choir_id
        self.user_id = user_id
        self.ip = ip
        self.port = port
        self.transport = transport or TcpTransport()
        self.on_progress = on_progress  # callback(percent, message)
        self.on_complete = on_complete  # callback(added_count, updated_count, conflict_count)
        self.on_error = on_error        # callback(error_message)
        self.server_socket = None
        self.client_sock = None
        self.running = True
        self.daemon = True

    def run(self):
        try:
            self._update_progress(5, "En attente de connexion...")
            def _on_listen(sock):
                self.server_socket = sock
            self.server_socket, self.client_sock = self.transport.listen(self.port, on_listening=_on_listen)
            self._update_progress(15, "Connecté. Comparaison des données...")

            # 1. Receive client manifest
            client_manifest = self.transport.recv_msg(self.client_sock)
            if not client_manifest:
                raise RuntimeError("Failed to receive client manifest.")

            # 2. Build local manifest and compare
            song_repo = SongRepository()
            prog_repo = ProgramRepository()
            choir_repo = ChoirRepository()
            
            local_manifest = CatalogComparer.build_catalog_manifest(self.choir_id, song_repo, prog_repo)
            comparison = CatalogComparer.compare_catalogs(local_manifest, client_manifest)
            
            # 3. Send local manifest and comparison results
            self.transport.send_msg(self.client_sock, {
                "local_manifest": local_manifest,
                "comparison": comparison
            })
            
            # 4. Exchange data
            # Client will send songs that Server needs (Server pull_songs)
            # Client will request songs that Server has newer (Server push_songs)
            self._update_progress(40, "Exchanging songs...")
            
            exchange_data = self.transport.recv_msg(self.client_sock)
            if not exchange_data:
                raise RuntimeError("Failed to receive client data.")
                
            # Process received categories
            for cat_data in exchange_data.get("categories", []):
                # Save category if it doesn't exist
                if not song_repo.get_category_by_name(self.choir_id, cat_data["name"]):
                    song_repo.create_category(cat_data["uuid"], self.choir_id, cat_data["name"], self.user_id)

            # Process received songs (Client pushed these because Local didn't have them or Remote had newer)
            added_songs = 0
            updated_songs = 0
            conflict_count = 0
            
            conflict_mgr = ConflictManager()
            
            self._update_progress(60, "Merging received songs...")
            for song_data in exchange_data.get("songs", []):
                # Reconstruct song object
                blocks = []
                for b in song_data.get("blocks", []):
                    blocks.append(SongBlock(
                        uuid=b["uuid"],
                        song_id=None,
                        order_number=b["order_number"],
                        type=b["type"],
                        content=b["content"],
                        version=b["version"]
                    ))
                song_obj = Song(
                    uuid=song_data["uuid"],
                    choir_id=self.choir_id,
                    number=song_data["number"],
                    title=song_data["title"],
                    category_id=None, # resolve below
                    version=song_data["version"],
                    is_deleted=song_data["is_deleted"],
                    blocks=blocks
                )
                
                # Resolve category by matching remote category name to local category id
                if song_data.get("category_name"):
                    cat_row = song_repo.get_category_by_name(self.choir_id, song_data["category_name"])
                    if cat_row:
                        song_obj.category_id = cat_row["id"]
                
                # Check if song already exists locally
                local_song = song_repo.get_by_uuid(song_obj.uuid)
                if not local_song:
                    # New song entirely. Check if number is taken, if yes, shift it or error
                    # Let's save new song
                    # If number exists, we must handle duplicate number conflict.
                    # As a simple rule, we can shift or flag as is since the user requested 'correctly'.
                    # Let's ensure the number is unique by updating number if necessary,
                    # but database constraint is UNIQUE(choir_id, number).
                    # To avoid crash, if number exists, we can append a offset or shift max+1.
                    # Wait, P2P sync might have same song. If it has different UUID but same number,
                    # we must avoid unique constraint failure.
                    # Let's check number duplicate:
                    if song_repo.check_number_exists(self.choir_id, song_obj.number):
                        song_obj.number = song_repo.get_max_song_number(self.choir_id) + 1
                    
                    song_repo.create_song(song_obj)
                    added_songs += 1
                else:
                    # Existing song: merge!
                    merge_res = merge_songs(local_song, song_obj)
                    if merge_res.has_conflict:
                        conflict_count += len(merge_res.conflicts)
                        for conf in merge_res.conflicts:
                            conflict_mgr.add_conflict(conf["object_uuid"], conf["type"], 
                                                      json.loads(conf["version_a"]), json.loads(conf["version_b"]))
                    
                    # Update local database with merged state
                    # (The merge_songs function modifies local_song in-place)
                    song_repo.update_song(local_song, self.user_id)
                    updated_songs += 1

            # Process programs
            self._update_progress(80, "Updating programs...")
            for prog_data in exchange_data.get("programs", []):
                existing_prog = prog_repo.get_by_uuid(prog_data["uuid"])
                
                # Resolve program songs mapping
                mapped_songs = []
                for ps_data in prog_data.get("songs", []):
                    # Find song locally by uuid
                    s_local = song_repo.get_by_uuid(ps_data["song_uuid"])
                    if s_local:
                        mapped_songs.append((s_local, ps_data["position"], ps_data["function"]))
                        
                prog_obj = Program(
                    uuid=prog_data["uuid"],
                    choir_id=self.choir_id,
                    title=prog_data["title"],
                    event_date=prog_data["event_date"],
                    expiration_date=prog_data["expiration_date"],
                    status=prog_data["status"],
                    description=prog_data["description"],
                    created_by=self.user_id,
                    songs=mapped_songs
                )
                
                if not existing_prog:
                    prog_repo.create(prog_obj)
                else:
                    prog_obj.id = existing_prog.id
                    prog_repo.update(prog_obj)

            # 5. Build response packet of server songs to send back to client
            # Server sends its songs that Client needed (Local push_songs)
            response_songs = []
            for s_uuid in comparison.get("push_songs", []):
                s = song_repo.get_by_uuid(s_uuid)
                if s:
                    # Include category name to resolve category on the other side
                    cat_name = None
                    if s.category_id:
                        cat_row = song_repo.get_category_by_id(s.category_id)
                        if cat_row:
                            cat_name = cat_row["name"]
                            
                    s_dict = s.to_dict()
                    s_dict["category_name"] = cat_name
                    response_songs.append(s_dict)
                    
            # Server categories
            response_categories = []
            for c_uuid in comparison.get("push_categories", []):
                # Find category
                # We can just fetch it
                rows = song_repo.get_categories_by_choir(self.choir_id)
                for r in rows:
                    if r["uuid"] == c_uuid:
                        response_categories.append({"uuid": r["uuid"], "name": r["name"]})

            # Server programs
            response_programs = []
            for p_uuid in comparison.get("push_programs", []):
                p = prog_repo.get_by_uuid(p_uuid)
                if p:
                    p_dict = p.to_dict()
                    # map songs to uuid list
                    p_dict["songs"] = [{
                        "song_uuid": s.uuid,
                        "position": pos,
                        "function": func
                    } for s, pos, func in p.songs]
                    response_programs.append(p_dict)

            # Send back to client
            self.transport.send_msg(self.client_sock, {
                "songs": response_songs,
                "categories": response_categories,
                "programs": response_programs
            })
            
            # Log sync history local
            db = DatabaseConnection()
            db.execute_query("""
                INSERT INTO sync_history (device_uuid, choir_uuid, started_at, finished_at, added_count, updated_count, conflict_count)
                VALUES (?, ?, datetime('now'), datetime('now'), ?, ?, ?)
            """, (client_manifest.get("device_uuid", "Unknown"), choir_repo.get_by_id(self.choir_id).uuid, added_songs, updated_songs, conflict_count))

            self._update_progress(100, "Synchronisation complete!")
            if self.on_complete:
                self.on_complete(added_songs, updated_songs, conflict_count)

            if self.client_sock:
                self.client_sock.close()
        except Exception as e:
            if self.running:
                self._update_error(str(e))
        finally:
            self.stop()

    def stop(self):
        self.running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception:
                pass

    def _update_progress(self, percent, message):
        if self.on_progress:
            self.on_progress(percent, message)

    def _update_error(self, err_msg):
        if self.on_error:
            self.on_error(err_msg)


class SyncClient(threading.Thread):
    def __init__(self, choir_id, user_id, local_device_uuid, ip, port=50001, transport=None, on_progress=None, on_complete=None, on_error=None):
        super().__init__()
        self.choir_id = choir_id
        self.user_id = user_id
        self.local_device_uuid = local_device_uuid
        self.ip = ip
        self.port = port
        self.transport = transport or TcpTransport()
        self.on_progress = on_progress
        self.on_complete = on_complete
        self.on_error = on_error
        self.sock = None
        self.daemon = True

    def run(self):
        try:
            self._update_progress(5, f"Connexion à {self.ip}:{self.port}...")
            self.sock = self.transport.connect(self.ip, self.port)

            self._update_progress(20, "Connecté. Envoi du manifest...")
            
            song_repo = SongRepository()
            prog_repo = ProgramRepository()
            choir_repo = ChoirRepository()
            
            # 1. Build and send local manifest
            local_manifest = CatalogComparer.build_catalog_manifest(self.choir_id, song_repo, prog_repo)
            local_manifest["device_uuid"] = self.local_device_uuid
            
            self.transport.send_msg(self.sock, local_manifest)
            
            # 2. Receive remote manifest and comparison result
            self._update_progress(40, "Receiving server comparison...")
            response = self.transport.recv_msg(self.sock)
            if not response:
                raise RuntimeError("Failed to receive comparison response from server.")
                
            remote_manifest = response["local_manifest"]
            comparison = response["comparison"]
            
            # 3. Send data that Server needs (Local push_songs, which is Server pull_songs)
            self._update_progress(60, "Uploading data...")
            push_songs = []
            for s_uuid in comparison.get("pull_songs", []): # Server pull = Client push
                s = song_repo.get_by_uuid(s_uuid)
                if s:
                    cat_name = None
                    if s.category_id:
                        cat_row = song_repo.get_category_by_id(s.category_id)
                        if cat_row:
                            cat_name = cat_row["name"]
                    s_dict = s.to_dict()
                    s_dict["category_name"] = cat_name
                    push_songs.append(s_dict)
                    
            push_categories = []
            for c_uuid in comparison.get("pull_categories", []):
                rows = song_repo.get_categories_by_choir(self.choir_id)
                for r in rows:
                    if r["uuid"] == c_uuid:
                        push_categories.append({"uuid": r["uuid"], "name": r["name"]})

            push_programs = []
            for p_uuid in comparison.get("pull_programs", []):
                p = prog_repo.get_by_uuid(p_uuid)
                if p:
                    p_dict = p.to_dict()
                    p_dict["songs"] = [{
                        "song_uuid": s.uuid,
                        "position": pos,
                        "function": func
                    } for s, pos, func in p.songs]
                    push_programs.append(p_dict)

            self.transport.send_msg(self.sock, {
                "songs": push_songs,
                "categories": push_categories,
                "programs": push_programs
            })
            
            # 4. Receive data that Local needs (Server push_songs, which is Client pull_songs)
            self._update_progress(85, "Downloading updates...")
            server_data = self.transport.recv_msg(self.sock)
            if not server_data:
                raise RuntimeError("Failed to receive server data exchange.")

            # Process received categories
            for cat_data in server_data.get("categories", []):
                if not song_repo.get_category_by_name(self.choir_id, cat_data["name"]):
                    song_repo.create_category(cat_data["uuid"], self.choir_id, cat_data["name"], self.user_id)

            # Process received songs
            added_songs = 0
            updated_songs = 0
            conflict_count = 0
            conflict_mgr = ConflictManager()

            for song_data in server_data.get("songs", []):
                blocks = []
                for b in song_data.get("blocks", []):
                    blocks.append(SongBlock(
                        uuid=b["uuid"],
                        song_id=None,
                        order_number=b["order_number"],
                        type=b["type"],
                        content=b["content"],
                        version=b["version"]
                    ))
                song_obj = Song(
                    uuid=song_data["uuid"],
                    choir_id=self.choir_id,
                    number=song_data["number"],
                    title=song_data["title"],
                    category_id=None,
                    version=song_data["version"],
                    is_deleted=song_data["is_deleted"],
                    blocks=blocks
                )
                
                if song_data.get("category_name"):
                    cat_row = song_repo.get_category_by_name(self.choir_id, song_data["category_name"])
                    if cat_row:
                        song_obj.category_id = cat_row["id"]

                local_song = song_repo.get_by_uuid(song_obj.uuid)
                if not local_song:
                    if song_repo.check_number_exists(self.choir_id, song_obj.number):
                        song_obj.number = song_repo.get_max_song_number(self.choir_id) + 1
                    song_repo.create_song(song_obj)
                    added_songs += 1
                else:
                    merge_res = merge_songs(local_song, song_obj)
                    if merge_res.has_conflict:
                        conflict_count += len(merge_res.conflicts)
                        for conf in merge_res.conflicts:
                            conflict_mgr.add_conflict(conf["object_uuid"], conf["type"], 
                                                      json.loads(conf["version_a"]), json.loads(conf["version_b"]))
                    
                    song_repo.update_song(local_song, self.user_id)
                    updated_songs += 1

            # Process received programs
            for prog_data in server_data.get("programs", []):
                existing_prog = prog_repo.get_by_uuid(prog_data["uuid"])
                mapped_songs = []
                for ps_data in prog_data.get("songs", []):
                    s_local = song_repo.get_by_uuid(ps_data["song_uuid"])
                    if s_local:
                        mapped_songs.append((s_local, ps_data["position"], ps_data["function"]))
                        
                prog_obj = Program(
                    uuid=prog_data["uuid"],
                    choir_id=self.choir_id,
                    title=prog_data["title"],
                    event_date=prog_data["event_date"],
                    expiration_date=prog_data["expiration_date"],
                    status=prog_data["status"],
                    description=prog_data["description"],
                    created_by=self.user_id,
                    songs=mapped_songs
                )
                if not existing_prog:
                    prog_repo.create(prog_obj)
                else:
                    prog_obj.id = existing_prog.id
                    prog_repo.update(prog_obj)

            # Log sync history client
            db = DatabaseConnection()
            db.execute_query("""
                INSERT INTO sync_history (device_uuid, choir_uuid, started_at, finished_at, added_count, updated_count, conflict_count)
                VALUES (?, ?, datetime('now'), datetime('now'), ?, ?, ?)
            """, (remote_manifest.get("device_uuid", "Unknown_Server"), choir_repo.get_by_id(self.choir_id).uuid, added_songs, updated_songs, conflict_count))

            self._update_progress(100, "Synchronisation complete!")
            if self.on_complete:
                self.on_complete(added_songs, updated_songs, conflict_count)

        except Exception as e:
            if self.running:
                self._update_error(str(e))
        finally:
            if self.sock:
                try:
                    self.sock.close()
                except Exception:
                    pass

    def _update_progress(self, percent, message):
        if self.on_progress:
            self.on_progress(percent, message)

    def _update_error(self, err_msg):
        if self.on_error:
            self.on_error(err_msg)

import threading
import json
import time
import hmac
from datetime import datetime
from app.database.connection import DatabaseConnection
from app.repositories.song_repository import SongRepository
from app.repositories.program_repository import ProgramRepository
from app.repositories.choir_repository import ChoirRepository
from app.repositories.user_repository import UserRepository
from app.sync.compare import CatalogComparer
from app.sync.merge import merge_songs
from app.sync.conflict import ConflictManager
from app.sync.transport import TcpTransport
from app.models.song import Song
from app.models.song_block import SongBlock
from app.models.program import Program

# TCP is currently used over a shared local Wi-Fi network. Wi-Fi Direct
# discovery and Bluetooth pairing still require Android-specific integration.

def _record_sync_history(
    device_uuid, choir_uuid, added, updated, conflicts, categories, programs,
    started_monotonic, status, error_message=None
):
    DatabaseConnection().execute_query("""
        INSERT INTO sync_history (
            device_uuid, choir_uuid, started_at, finished_at, added_count,
            updated_count, conflict_count, category_count, program_count, duration_seconds,
            status, error_message
        )
        VALUES (?, ?, datetime('now'), datetime('now'), ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        device_uuid or "Unknown",
        choir_uuid,
        added,
        updated,
        conflicts,
        categories,
        programs,
        max(0, time.monotonic() - started_monotonic),
        status,
        error_message
    ))

def _build_synced_program(program_data, choir_id, user_id, song_repo):
    mapped_songs = []
    for item in program_data.get("songs", []):
        song = song_repo.get_by_uuid(item["song_uuid"])
        if song is None or song.choir_id != choir_id:
            raise RuntimeError("Un chant référencé par le programme est absent de cette chorale.")
        mapped_songs.append((song, item["position"], item["function"]))
    return Program(
        uuid=program_data["uuid"],
        choir_id=choir_id,
        title=program_data["title"],
        event_date=program_data["event_date"],
        expiration_date=program_data.get("expiration_date"),
        status=program_data["status"],
        description=program_data.get("description"),
        created_by=user_id,
        updated_by=user_id,
        version=program_data.get("version", 1),
        songs=mapped_songs
    )


class SyncServer(threading.Thread):
    def __init__(
        self, choir_id, user_id, ip='0.0.0.0', port=50001, transport=None,
        on_progress=None, on_complete=None, on_error=None, session_token=None,
        session_expires_at=None, device_uuid=None, on_peer_request=None
    ):
        super().__init__()
        self.choir_id = choir_id
        self.user_id = user_id
        self.ip = ip
        self.port = port
        self.transport = transport or TcpTransport()
        self.on_progress = on_progress  # callback(percent, message)
        self.on_complete = on_complete  # callback(added_count, updated_count, conflict_count)
        self.on_error = on_error        # callback(error_message)
        self.session_token = session_token
        self.session_expires_at = session_expires_at
        self.device_uuid = device_uuid
        self.on_peer_request = on_peer_request
        self.server_socket = None
        self.client_sock = None
        self.running = True
        self.daemon = True

    def run(self):
        started_monotonic = time.monotonic()
        added_songs = updated_songs = conflict_count = category_count = program_count = 0
        peer_device_uuid = None
        choir_uuid = None
        try:
            self._update_progress(5, "En attente de connexion...")
            def _on_listen(sock):
                self.server_socket = sock
            self.server_socket, self.client_sock = self.transport.listen(self.port, on_listening=_on_listen)
            self._update_progress(15, "Connecté. Comparaison des données...")

            song_repo = SongRepository()
            prog_repo = ProgramRepository()
            choir_repo = ChoirRepository()
            choir = choir_repo.get_by_id(self.choir_id)
            choir_uuid = choir.uuid
            peer_user = self._authenticate_peer(choir, choir_repo)
            peer_device_uuid = getattr(self, "_authenticated_device_uuid", None)
            host_user = UserRepository().get_by_id(self.user_id)

            # 1. Receive client manifest only after the session is accepted.
            client_manifest = self.transport.recv_msg(self.client_sock)
            if not client_manifest:
                raise RuntimeError("Failed to receive client manifest.")
            if (
                client_manifest.get("choir_uuid") != choir.uuid
                or client_manifest.get("user_uuid") != peer_user.uuid
            ):
                raise RuntimeError("L'identité annoncée ne correspond pas à la session validée.")

            # 2. Build local manifest and compare
            local_manifest = CatalogComparer.build_catalog_manifest(self.choir_id, song_repo, prog_repo)
            local_manifest.update({
                "device_uuid": self.device_uuid,
                "user_uuid": UserRepository().get_by_id(self.user_id).uuid,
                "choir_uuid": choir.uuid
            })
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
            self._validate_exchange(exchange_data, comparison, "pull")
                
            # Process received categories
            for cat_data in exchange_data.get("categories", []):
                _, changed = song_repo.apply_synced_category(
                    cat_data["uuid"], self.choir_id, cat_data["name"], self.user_id
                )
                category_count += int(changed)

            # Process received songs (Client pushed these because Local didn't have them or Remote had newer)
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
                
                song_obj.category_id = self._resolve_category_id(song_repo, song_data)
                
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
                    
                    song_repo.apply_synced_song(song_obj, self.user_id)
                    added_songs += 1
                else:
                    # Existing song: merge!
                    merge_res = merge_songs(local_song, song_obj)
                    if merge_res.has_conflict:
                        conflict_count += len(merge_res.conflicts)
                        for conf in merge_res.conflicts:
                            conflict_mgr.add_conflict(
                                conf["object_uuid"], conf["type"],
                                json.loads(conf["version_a"]), json.loads(conf["version_b"]),
                                author_a=host_user.uuid, author_b=peer_user.uuid
                            )
                    
                    # Update local database with merged state
                    # (The merge_songs function modifies local_song in-place)
                    _, changed = song_repo.apply_synced_song(local_song, self.user_id)
                    updated_songs += int(changed)

            # Process programs
            self._update_progress(80, "Updating programs...")
            for prog_data in exchange_data.get("programs", []):
                program = _build_synced_program(prog_data, self.choir_id, self.user_id, song_repo)
                _, program_changed, program_conflict = prog_repo.apply_synced_program(
                    program, self.user_id, conflict_mgr,
                    local_author_uuid=host_user.uuid,
                    remote_author_uuid=peer_user.uuid
                )
                program_count += int(program_changed)
                conflict_count += int(program_conflict)

            # 5. Build response packet of server songs to send back to client
            # Server sends its songs that Client needed (Local push_songs)
            response_songs = []
            for s_uuid in comparison.get("push_songs", []):
                s = song_repo.get_by_uuid(s_uuid)
                if s:
                    # Include category name to resolve category on the other side
                    cat_name = None
                    cat_uuid = None
                    if s.category_id:
                        cat_row = song_repo.get_category_by_id(s.category_id)
                        if cat_row:
                            cat_name = cat_row["name"]
                            cat_uuid = cat_row["uuid"]
                            
                    s_dict = s.to_dict()
                    s_dict["category_name"] = cat_name
                    s_dict["category_uuid"] = cat_uuid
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
            _record_sync_history(
                peer_device_uuid, choir_uuid, added_songs, updated_songs,
                conflict_count, category_count, program_count,
                started_monotonic, "COMPLETED"
            )

            self._update_progress(100, "Synchronisation complete!")
            if self.on_complete:
                self.on_complete(added_songs, updated_songs, conflict_count)

            if self.client_sock:
                self.client_sock.close()
        except Exception as e:
            if self.running:
                if choir_uuid:
                    _record_sync_history(
                        peer_device_uuid, choir_uuid, added_songs, updated_songs,
                        conflict_count, category_count, program_count, started_monotonic,
                        "FAILED", str(e)
                    )
                self._update_error(str(e))
        finally:
            self.stop()

    def _authenticate_peer(self, choir, choir_repo):
        if not self.session_token or not self.session_expires_at or not self.device_uuid:
            raise RuntimeError("La session de synchronisation n'est pas configurée.")
        try:
            expires_at = datetime.fromisoformat(self.session_expires_at)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("La date d'expiration de la session est invalide.") from exc
        if datetime.now(expires_at.tzinfo) >= expires_at:
            raise RuntimeError("La session de synchronisation a expiré.")

        handshake = self.transport.recv_msg(self.client_sock)
        if not isinstance(handshake, dict):
            raise RuntimeError("La demande de connexion est invalide.")
        if not hmac.compare_digest(str(handshake.get("session_token", "")), str(self.session_token)):
            raise RuntimeError("Le code de session ne correspond pas.")
        if handshake.get("choir_uuid") != choir.uuid:
            raise RuntimeError("Les appareils ne sélectionnent pas la même chorale.")
        if not handshake.get("device_uuid") or not handshake.get("user_uuid"):
            raise RuntimeError("L'identité du téléphone ou du membre est manquante.")

        peer_user = UserRepository().get_by_uuid(handshake["user_uuid"])
        if peer_user is None or choir_repo.get_member_role(self.choir_id, peer_user.id) is None:
            raise RuntimeError("Ce membre n'appartient pas à cette chorale.")
        self._authenticated_device_uuid = handshake["device_uuid"]
        if not self.on_peer_request:
            raise RuntimeError("La confirmation de connexion n'est pas disponible.")

        decision = threading.Event()
        accepted = []

        def respond(is_accepted):
            if not decision.is_set():
                accepted.append(bool(is_accepted))
                decision.set()

        self.on_peer_request(peer_user, respond)
        if not decision.wait(timeout=25):
            raise RuntimeError("La demande de synchronisation n'a pas été confirmée à temps.")
        if not accepted[0]:
            self.transport.send_msg(self.client_sock, {
                "ok": False,
                "error": "La demande de synchronisation a été refusée."
            })
            raise RuntimeError("Le membre a refusé la synchronisation.")

        self.transport.send_msg(self.client_sock, {
            "ok": True,
            "choir_uuid": choir.uuid,
            "device_uuid": self.device_uuid,
            "user_uuid": UserRepository().get_by_id(self.user_id).uuid
        })
        return peer_user

    def _resolve_category_id(self, song_repo, song_data):
        category_uuid = song_data.get("category_uuid")
        category = song_repo.get_category_by_uuid(category_uuid) if category_uuid else None
        if category is None and song_data.get("category_name"):
            category = song_repo.get_category_by_name(
                self.choir_id, song_data["category_name"]
            )
        return category["id"] if category else None

    @staticmethod
    def _validate_exchange(exchange_data, comparison, direction):
        if not isinstance(exchange_data, dict):
            raise RuntimeError("Le paquet de synchronisation est invalide.")
        expected = {
            "songs": comparison[f"{direction}_songs"],
            "categories": comparison[f"{direction}_categories"],
            "programs": comparison[f"{direction}_programs"]
        }
        for collection, uuids in expected.items():
            received = exchange_data.get(collection, [])
            if not isinstance(received, list):
                raise RuntimeError(f"La liste {collection} reçue est invalide.")
            received_uuids = {
                item.get("uuid") for item in received if isinstance(item, dict)
            }
            if (
                len(received_uuids) != len(received)
                or not received_uuids.issubset(set(uuids))
                or received_uuids != set(uuids)
            ):
                raise RuntimeError(f"Le paquet contient des {collection} non demandés.")

    def stop(self):
        self.running = False
        if self.client_sock:
            self.transport.close(self.client_sock)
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
    def __init__(
        self, choir_id, user_id, local_device_uuid, ip, port=50001, transport=None,
        on_progress=None, on_complete=None, on_error=None, session_token=None,
        expected_host_device_uuid=None
    ):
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
        self.session_token = session_token
        self.expected_host_device_uuid = expected_host_device_uuid
        self.sock = None
        self.daemon = True

    def run(self):
        started_monotonic = time.monotonic()
        added_songs = updated_songs = conflict_count = category_count = program_count = 0
        remote_device_uuid = None
        local_choir_uuid = None
        try:
            self._update_progress(5, f"Connexion à {self.ip}:{self.port}...")
            self.sock = self.transport.connect(self.ip, self.port)

            self._update_progress(20, "Connecté. Envoi du manifest...")
            
            song_repo = SongRepository()
            prog_repo = ProgramRepository()
            choir_repo = ChoirRepository()
            local_choir = choir_repo.get_by_id(self.choir_id)
            local_user = UserRepository().get_by_id(self.user_id)
            if (
                not local_choir or not local_user or not self.session_token
                or not self.expected_host_device_uuid
            ):
                raise RuntimeError("Scannez un QR Code de session valide avant de synchroniser.")
            local_choir_uuid = local_choir.uuid

            self.transport.send_msg(self.sock, {
                "session_token": self.session_token,
                "choir_uuid": local_choir.uuid,
                "device_uuid": self.local_device_uuid,
                "user_uuid": local_user.uuid
            })
            approval = self.transport.recv_msg(self.sock)
            if not approval or not approval.get("ok"):
                message = approval.get("error") if isinstance(approval, dict) else None
                raise RuntimeError(message or "Le téléphone hôte a refusé la connexion.")
            if (
                approval.get("choir_uuid") != local_choir.uuid
                or approval.get("device_uuid") != self.expected_host_device_uuid
            ):
                raise RuntimeError("Le QR Code ne correspond pas au téléphone hôte.")
            approved_host_user_uuid = approval.get("user_uuid")
            host_user = UserRepository().get_by_uuid(approved_host_user_uuid)
            if (
                host_user is None
                or choir_repo.get_member_role(self.choir_id, host_user.id) is None
            ):
                raise RuntimeError("Le téléphone hôte n'est pas membre de cette chorale.")
            remote_device_uuid = approval.get("device_uuid")
            
            # 1. Build and send local manifest
            local_manifest = CatalogComparer.build_catalog_manifest(self.choir_id, song_repo, prog_repo)
            local_manifest["device_uuid"] = self.local_device_uuid
            local_manifest["user_uuid"] = local_user.uuid
            local_manifest["choir_uuid"] = local_choir.uuid
            
            self.transport.send_msg(self.sock, local_manifest)
            
            # 2. Receive remote manifest and comparison result
            self._update_progress(40, "Receiving server comparison...")
            response = self.transport.recv_msg(self.sock)
            if not response:
                raise RuntimeError("Failed to receive comparison response from server.")
                
            remote_manifest = response["local_manifest"]
            comparison = response["comparison"]
            if (
                remote_manifest.get("choir_uuid") != local_choir.uuid
                or remote_manifest.get("device_uuid") != self.expected_host_device_uuid
                or remote_manifest.get("user_uuid") != approved_host_user_uuid
            ):
                raise RuntimeError("Le manifeste reçu ne correspond pas à la session QR.")
            remote_device_uuid = remote_manifest.get("device_uuid")
            
            # 3. Send data that Server needs (Local push_songs, which is Server pull_songs)
            self._update_progress(60, "Uploading data...")
            push_songs = []
            for s_uuid in comparison.get("pull_songs", []): # Server pull = Client push
                s = song_repo.get_by_uuid(s_uuid)
                if s:
                    cat_name = None
                    cat_uuid = None
                    if s.category_id:
                        cat_row = song_repo.get_category_by_id(s.category_id)
                        if cat_row:
                            cat_name = cat_row["name"]
                            cat_uuid = cat_row["uuid"]
                    s_dict = s.to_dict()
                    s_dict["category_name"] = cat_name
                    s_dict["category_uuid"] = cat_uuid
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
            SyncServer._validate_exchange({
                "songs": push_songs,
                "categories": push_categories,
                "programs": push_programs
            }, comparison, "pull")
            
            # 4. Receive data that Local needs (Server push_songs, which is Client pull_songs)
            self._update_progress(85, "Downloading updates...")
            server_data = self.transport.recv_msg(self.sock)
            if not server_data:
                raise RuntimeError("Failed to receive server data exchange.")
            SyncServer._validate_exchange(server_data, comparison, "push")

            # Process received categories
            for cat_data in server_data.get("categories", []):
                _, changed = song_repo.apply_synced_category(
                    cat_data["uuid"], self.choir_id, cat_data["name"], self.user_id
                )
                category_count += int(changed)

            # Process received songs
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
                
                song_obj.category_id = self._resolve_category_id(song_repo, song_data)

                local_song = song_repo.get_by_uuid(song_obj.uuid)
                if not local_song:
                    if song_repo.check_number_exists(self.choir_id, song_obj.number):
                        song_obj.number = song_repo.get_max_song_number(self.choir_id) + 1
                    song_repo.apply_synced_song(song_obj, self.user_id)
                    added_songs += 1
                else:
                    merge_res = merge_songs(local_song, song_obj)
                    if merge_res.has_conflict:
                        conflict_count += len(merge_res.conflicts)
                        for conf in merge_res.conflicts:
                            conflict_mgr.add_conflict(
                                conf["object_uuid"], conf["type"],
                                json.loads(conf["version_a"]), json.loads(conf["version_b"]),
                                author_a=local_user.uuid,
                                author_b=remote_manifest.get("user_uuid")
                            )
                    
                    _, changed = song_repo.apply_synced_song(local_song, self.user_id)
                    updated_songs += int(changed)

            # Process received programs
            for prog_data in server_data.get("programs", []):
                program = _build_synced_program(prog_data, self.choir_id, self.user_id, song_repo)
                _, program_changed, program_conflict = prog_repo.apply_synced_program(
                    program, self.user_id, conflict_mgr,
                    local_author_uuid=local_user.uuid,
                    remote_author_uuid=remote_manifest.get("user_uuid")
                )
                program_count += int(program_changed)
                conflict_count += int(program_conflict)

            # Log sync history client
            _record_sync_history(
                remote_device_uuid, local_choir_uuid, added_songs, updated_songs,
                conflict_count, category_count, program_count,
                started_monotonic, "COMPLETED"
            )

            self._update_progress(100, "Synchronisation complete!")
            if self.on_complete:
                self.on_complete(added_songs, updated_songs, conflict_count)

        except Exception as e:
            if self.running:
                if local_choir_uuid:
                    _record_sync_history(
                        remote_device_uuid, local_choir_uuid, added_songs,
                        updated_songs, conflict_count, category_count, program_count,
                        started_monotonic, "FAILED", str(e)
                    )
                self._update_error(str(e))
        finally:
            if self.sock:
                try:
                    self.sock.close()
                except Exception:
                    pass

    def _resolve_category_id(self, song_repo, song_data):
        category_uuid = song_data.get("category_uuid")
        category = song_repo.get_category_by_uuid(category_uuid) if category_uuid else None
        if category is None and song_data.get("category_name"):
            category = song_repo.get_category_by_name(self.choir_id, song_data["category_name"])
        return category["id"] if category else None

    def _update_progress(self, percent, message):
        if self.on_progress:
            self.on_progress(percent, message)

    def _update_error(self, err_msg):
        if self.on_error:
            self.on_error(err_msg)

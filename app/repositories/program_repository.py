import json
import uuid
from app.database.connection import DatabaseConnection
from app.database.connection import DEFAULT_PROGRAM_FUNCTIONS
from app.models.program import Program
from app.models.song import Song
from app.models.song_block import SongBlock
from app.repositories.user_repository import UserRepository
from app.core.exceptions import (
    PermissionDeniedError, SongNotFoundError, SyncConflictError
)
from app.sync.signatures import DeviceKeyStore, ProgramSignatureService, DeviceSigningKey

class ProgramRepository:
    def __init__(self):
        self.db = DatabaseConnection()

    def create(self, program, trusted_sync=False):
        if not ProgramSignatureService.verify_program(program):
            raise PermissionDeniedError("La signature du nouveau programme est invalide.")

        def transaction(cursor):
            owner_id = program.owner_id or program.created_by
            cursor.execute("""
                SELECT 1 FROM choir_members WHERE choir_id = ? AND user_id = ?
            """, (program.choir_id, owner_id))
            if cursor.fetchone() is None:
                raise PermissionDeniedError("Le propriétaire doit être membre de la chorale.")
            if not trusted_sync:
                self._assert_local_signer(cursor, owner_id, program)
            else:
                cursor.execute("""
                    SELECT uuid FROM users WHERE id = ?
                """, (owner_id,))
                owner = cursor.fetchone()
                if owner is None or owner["uuid"] != program.owner_uuid:
                    raise PermissionDeniedError("L'identité du propriétaire reçu est invalide.")
            query_prog = """
            INSERT INTO programs (
                uuid, choir_id, title, description, event_date, expiration_date,
                status, created_by, owner_id, owner_public_key, signature_public_key,
                owner_signature, ownership_generation, updated_by,
                created_at, version, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), ?, datetime('now'))
            """
            cursor.execute(query_prog, (program.uuid, program.choir_id, program.title, program.description,
                                        program.event_date, program.expiration_date, program.status, program.created_by,
                                        owner_id, program.owner_public_key, program.signature_public_key,
                                        program.owner_signature, program.ownership_generation,
                                        program.updated_by or program.created_by, program.version))
            program.id = cursor.lastrowid
            program.owner_id = owner_id
            program.updated_at = None
            self._write_program_songs(cursor, program)
            self._record_history(cursor, program, "CREATED", program.created_by)

            return program

        return self.db.execute_transaction([transaction])[0]

    def get_by_id(self, program_id):
        query = """
            SELECT p.*, owner.uuid AS owner_uuid
            FROM programs p LEFT JOIN users owner ON owner.id = p.owner_id
            WHERE p.id = ?
        """
        row = self.db.fetch_one(query, (program_id,))
        if not row:
            return None
        return self._build_program_object(row)

    def get_by_uuid(self, uuid):
        query = """
            SELECT p.*, owner.uuid AS owner_uuid
            FROM programs p LEFT JOIN users owner ON owner.id = p.owner_id
            WHERE p.uuid = ?
        """
        row = self.db.fetch_one(query, (uuid,))
        if not row:
            return None
        return self._build_program_object(row)

    def get_by_choir(self, choir_id):
        query = """
            SELECT p.*, owner.uuid AS owner_uuid
            FROM programs p LEFT JOIN users owner ON owner.id = p.owner_id
            WHERE p.choir_id = ? ORDER BY p.event_date DESC
        """
        rows = self.db.fetch_all(query, (choir_id,))
        return [self._build_program_object(row) for row in rows]

    def get_upcoming(self, choir_id):
        query = """
        SELECT p.*, owner.uuid AS owner_uuid
        FROM programs p LEFT JOIN users owner ON owner.id = p.owner_id
        WHERE p.choir_id = ? AND p.is_deleted = 0
          AND p.status != 'ARCHIVED' AND p.event_date >= date('now')
        ORDER BY p.event_date ASC
        """
        rows = self.db.fetch_all(query, (choir_id,))
        return [self._build_program_object(row) for row in rows]

    def get_archived(self, choir_id):
        query = """
        SELECT p.*, owner.uuid AS owner_uuid
        FROM programs p LEFT JOIN users owner ON owner.id = p.owner_id
        WHERE p.choir_id = ? AND p.is_deleted = 0
          AND (p.status = 'ARCHIVED' OR p.event_date < date('now'))
        ORDER BY p.event_date DESC
        """
        rows = self.db.fetch_all(query, (choir_id,))
        return [self._build_program_object(row) for row in rows]

    def update(self, program, modifier_user_id=None):
        if not ProgramSignatureService.verify_program(program):
            raise PermissionDeniedError("La signature du programme modifié est invalide.")

        def transaction(cursor):
            self._assert_local_signer(cursor, modifier_user_id, program)
            query_prog = """
            UPDATE programs
            SET title = ?, description = ?, event_date = ?, expiration_date = ?, status = ?,
                owner_public_key = ?, signature_public_key = ?, owner_signature = ?,
                is_deleted = ?, version = ?, updated_by = ?, updated_at = datetime('now')
            WHERE id = ? AND owner_id = ?
              AND EXISTS (
                  SELECT 1 FROM choir_members
                  WHERE choir_members.choir_id = programs.choir_id
                    AND choir_members.user_id = ?
              )
            """
            cursor.execute(query_prog, (program.title, program.description, program.event_date,
                                        program.expiration_date, program.status,
                                        program.owner_public_key, program.signature_public_key,
                                        program.owner_signature, int(program.is_deleted),
                                        program.version, modifier_user_id,
                                        program.id, modifier_user_id, modifier_user_id))
            if cursor.rowcount != 1:
                raise PermissionDeniedError("Seul le propriétaire membre de la chorale peut modifier ce programme.")
            program.updated_by = modifier_user_id
            self._write_program_songs(cursor, program)
            self._record_history(cursor, program, "UPDATED", modifier_user_id)

            return program

        return self.db.execute_transaction([transaction])[0]

    def apply_synced_program(
        self, program, modifier_user_id, conflict_mgr,
        local_author_uuid=None, remote_author_uuid=None, history=None,
        authenticated_public_key=None
    ):
        existing = self.get_by_uuid(program.uuid)
        if program.status == "PRIVATE":
            raise PermissionDeniedError("Un programme privé ne peut pas être partagé par synchronisation.")
        if not ProgramSignatureService.verify_program(program):
            raise PermissionDeniedError("La signature du programme reçu est invalide.")

        if existing is None:
            owner_is_sender = (
                not program.owner_uuid
                or program.owner_uuid != remote_author_uuid
                or program.owner_public_key != authenticated_public_key
                or program.signature_public_key != authenticated_public_key
            )
            if owner_is_sender:
                self._validate_initial_transfer_history(
                    program, history or [], remote_author_uuid,
                    authenticated_public_key
                )
            elif program.owner_uuid != remote_author_uuid:
                raise PermissionDeniedError("L'identité du propriétaire du programme reçu est invalide.")
            owner = UserRepository().get_by_uuid(program.owner_uuid)
            if owner is None:
                raise PermissionDeniedError("Le propriétaire du programme est introuvable.")
            if program.owner_uuid != remote_author_uuid:
                transfer = next(
                    entry for entry in reversed(history or [])
                    if isinstance(entry, dict)
                    and entry.get("action") in ("TRANSFERRED", "RECOVERED")
                    and entry.get("ownership_generation") == program.ownership_generation
                )
                transition = transfer["data"]["transition_payload"]
                DeviceKeyStore().trust_peer_key(
                    owner.id, transition["new_owner_device_uuid"],
                    program.owner_public_key
                )
            program.owner_id = owner.id
            program.created_by = program.created_by or owner.id
            self._assert_owner_is_member(program.choir_id, owner.id)
            program.version = max(1, program.version)
            created = self.create(program, trusted_sync=True)
            self._import_history(program.uuid, history or [])
            return created, True, False

        local_owner_uuid = existing.owner_uuid
        owner_changed = program.owner_uuid != local_owner_uuid
        if owner_changed:
            if program.ownership_generation <= existing.ownership_generation:
                raise SyncConflictError("Génération de propriété invalide ou obsolète.")
            self._validate_transfer_history(
                existing, program, history or [], remote_author_uuid,
                authenticated_public_key
            )
            if program.signature_public_key != authenticated_public_key:
                raise PermissionDeniedError("La version transférée n'est pas signée par son émetteur.")
        elif program.ownership_generation != existing.ownership_generation:
            raise SyncConflictError("La génération de propriété du programme ne correspond pas.")
        else:
            owner = UserRepository().get_by_uuid(existing.owner_uuid)
            source_user = UserRepository().get_by_uuid(remote_author_uuid)
            if (
                owner is None or source_user is None or owner.id != source_user.id
                or authenticated_public_key != existing.owner_public_key
                or program.owner_public_key != existing.owner_public_key
            ):
                raise PermissionDeniedError("Un membre ne peut pas imposer une version de programme partagée.")

        local_data = self._program_payload(existing)
        remote_data = self._program_payload(program)
        if (
            program.signature_public_key != authenticated_public_key
            and (program.version != existing.version or local_data != remote_data)
        ):
            raise PermissionDeniedError("La version reçue n'est pas signée par son propriétaire actuel.")
        if existing.version > program.version:
            return existing, False, False
        if existing.version == program.version and local_data == remote_data:
            self._import_history(program.uuid, history or [])
            return existing, False, False

        if existing.version == program.version:
            raise SyncConflictError("Deux contenus différents portent la même version officielle.")
        if program.version < existing.version:
            return existing, False, False

        owner = UserRepository().get_by_uuid(program.owner_uuid)
        if owner is None:
            raise PermissionDeniedError("Le propriétaire du programme est introuvable.")
        program.id = existing.id
        program.owner_id = owner.id
        program.created_by = existing.created_by
        program.function_uuids = dict(program.function_uuids)
        self._write_program_state(
            program, owner.id,
            expected_owner_id=existing.owner_id,
            record_history=not owner_changed
        )
        self._import_history(program.uuid, history or [])
        return program, True, False

    def apply_conflict_snapshot(self, program_uuid, snapshot, modifier_user_id):
        raise PermissionDeniedError(
            "Les conflits de programme doivent être résolus par la synchronisation "
            "de la version signée du propriétaire."
        )

    def _write_program_state(
        self, program, modifier_user_id, increment_version=False,
        expected_owner_id=None, record_history=True
    ):
        expected_owner_id = (
            program.owner_id if expected_owner_id is None else expected_owner_id
        )

        def transaction(cursor):
            if increment_version:
                cursor.execute("""
                    UPDATE programs
                    SET title = ?, description = ?, event_date = ?, expiration_date = ?,
                        status = ?, owner_id = ?, owner_public_key = ?,
                        signature_public_key = ?, owner_signature = ?,
                        is_deleted = ?, ownership_generation = ?, updated_by = ?,
                        version = version + 1, updated_at = datetime('now')
                    WHERE id = ? AND owner_id = ?
                """, (
                    program.title, program.description, program.event_date,
                    program.expiration_date, program.status, program.owner_id,
                    program.owner_public_key, program.signature_public_key,
                    program.owner_signature, int(program.is_deleted),
                    program.ownership_generation, modifier_user_id,
                    program.id, expected_owner_id
                ))
                if cursor.rowcount != 1:
                    raise PermissionDeniedError("Le propriétaire du programme a changé.")
                program.version += 1
            else:
                cursor.execute("""
                    UPDATE programs
                    SET title = ?, description = ?, event_date = ?, expiration_date = ?,
                        status = ?, owner_id = ?, owner_public_key = ?,
                        signature_public_key = ?, owner_signature = ?,
                        is_deleted = ?, ownership_generation = ?, updated_by = ?, version = ?,
                        updated_at = datetime('now')
                    WHERE id = ? AND owner_id = ?
                """, (
                    program.title, program.description, program.event_date,
                    program.expiration_date, program.status, program.owner_id,
                    program.owner_public_key, program.signature_public_key,
                    program.owner_signature, int(program.is_deleted),
                    program.ownership_generation,
                    modifier_user_id, program.version,
                    program.id, expected_owner_id
                ))
                if cursor.rowcount != 1:
                    raise PermissionDeniedError("Le propriétaire du programme a changé.")
            program.updated_by = modifier_user_id
            self._write_program_songs(cursor, program)
            if record_history:
                self._record_history(cursor, program, "UPDATED", modifier_user_id)

        self.db.execute_transaction([transaction])

    @staticmethod
    def _program_payload(program):
        return {
            "title": program.title,
            "description": program.description,
            "event_date": program.event_date,
            "expiration_date": program.expiration_date,
            "status": program.status,
            "owner_uuid": program.owner_uuid,
            "owner_public_key": program.owner_public_key,
            "signature_public_key": program.signature_public_key,
            "owner_signature": program.owner_signature,
            "ownership_generation": program.ownership_generation,
            "is_deleted": program.is_deleted,
            "songs": [{
                "song_uuid": song.uuid,
                "position": position,
                "function": function,
                "function_uuid": program.function_uuids.get(position)
            } for song, position, function in program.songs]
        }

    def delete(self, program, actor_user_id):
        if not ProgramSignatureService.verify_program(program):
            raise PermissionDeniedError("La signature de suppression du programme est invalide.")

        def transaction(cursor):
            self._assert_local_signer(cursor, actor_user_id, program)
            cursor.execute("""
                UPDATE programs
                SET is_deleted = 1, version = ?, owner_signature = ?,
                    signature_public_key = ?, updated_by = ?, updated_at = datetime('now')
                WHERE id = ? AND owner_id = ? AND is_deleted = 0
                  AND EXISTS (
                      SELECT 1 FROM choir_members
                      WHERE choir_members.choir_id = programs.choir_id
                        AND choir_members.user_id = ?
                  )
            """, (
                program.version, program.owner_signature,
                program.signature_public_key, actor_user_id, program.id,
                actor_user_id, actor_user_id
            ))
            if cursor.rowcount != 1:
                raise PermissionDeniedError("Seul le propriétaire membre de la chorale peut supprimer ce programme.")
            self._record_history(cursor, program, "DELETED", actor_user_id)

        self.db.execute_transaction([transaction])

    def transfer_ownership(self, program, actor_user_id, transition_record):
        return self._change_owner(
            program, actor_user_id, "TRANSFERRED", transition_record,
            require_admin=False
        )

    def recover_ownership(self, program, actor_user_id, transition_record):
        if not transition_record.get("reason"):
            raise ValueError("Une raison est requise pour récupérer la propriété.")
        return self._change_owner(
            program, actor_user_id, "RECOVERED", transition_record,
            require_admin=True
        )

    def _change_owner(
        self, signed_program, actor_user_id, action, transition_record,
        require_admin
    ):
        if not ProgramSignatureService.verify_program(signed_program):
            raise PermissionDeniedError("La signature du changement de propriété est invalide.")

        def transaction(cursor):
            cursor.execute("""
                SELECT p.uuid, p.choir_id, p.version, p.ownership_generation,
                       p.owner_id, p.owner_public_key, owner.uuid AS owner_uuid
                FROM programs p
                LEFT JOIN users owner ON owner.id = p.owner_id
                WHERE p.id = ?
            """, (signed_program.id,))
            program = cursor.fetchone()
            if program is None:
                raise ValueError(f"Programme introuvable : {signed_program.id}")
            cursor.execute("""
                SELECT role FROM choir_members WHERE choir_id = ? AND user_id = ?
            """, (program["choir_id"], actor_user_id))
            actor_membership = cursor.fetchone()
            if actor_membership is None:
                raise PermissionDeniedError("L'acteur n'est pas membre de cette chorale.")
            if require_admin:
                if actor_membership["role"] != "ADMIN":
                    raise PermissionDeniedError("Seul un administrateur peut récupérer la propriété.")
                cursor.execute("""
                    SELECT 1 FROM choir_members WHERE choir_id = ? AND user_id = ?
                """, (program["choir_id"], program["owner_id"]))
                if (
                    cursor.fetchone()
                    and program["owner_id"] != actor_user_id
                    and not transition_record.get("reason")
                ):
                    raise PermissionDeniedError("Le propriétaire est toujours membre de la chorale.")
            elif program["owner_id"] != actor_user_id:
                raise PermissionDeniedError("Seul le propriétaire actuel peut transférer ce programme.")
            new_owner_id = signed_program.owner_id
            cursor.execute("SELECT uuid FROM users WHERE id = ?", (new_owner_id,))
            new_owner = cursor.fetchone()
            if new_owner is None:
                raise ValueError("Le nouveau propriétaire est introuvable.")
            cursor.execute("""
                SELECT 1 FROM choir_members WHERE choir_id = ? AND user_id = ?
            """, (program["choir_id"], new_owner_id))
            if cursor.fetchone() is None:
                raise PermissionDeniedError("Le nouveau propriétaire doit être membre de la chorale.")
            if new_owner_id == program["owner_id"]:
                raise ValueError("Le nouveau propriétaire est déjà propriétaire.")
            old_generation = program["ownership_generation"]
            if (
                signed_program.uuid != program["uuid"]
                or signed_program.owner_uuid != new_owner["uuid"]
                or signed_program.ownership_generation != old_generation + 1
                or signed_program.version != program["version"] + 1
                or signed_program.owner_public_key != transition_record.get("new_public_key")
            ):
                raise PermissionDeniedError("Les données du transfert ne correspondent pas au programme.")
            self._assert_actor_signer(cursor, actor_user_id, signed_program)
            transition_payload = transition_record.get("transition_payload")
            cursor.execute("SELECT uuid FROM users WHERE id = ?", (actor_user_id,))
            actor = cursor.fetchone()
            if (
                not isinstance(transition_payload, dict)
                or not DeviceSigningKey.verify(
                    transition_record.get("transition_public_key", ""),
                    transition_payload,
                    transition_record.get("transition_signature", "")
                )
                or transition_record.get("transition_public_key")
                    != signed_program.signature_public_key
                or transition_payload.get("program_uuid") != program["uuid"]
                or transition_payload.get("previous_owner_uuid") != program["owner_uuid"]
                or transition_payload.get("previous_public_key") != program["owner_public_key"]
                or transition_payload.get("new_owner_uuid") != new_owner["uuid"]
                or transition_payload.get("actor_uuid") != (actor["uuid"] if actor else None)
                or transition_payload.get("action") != action
                or transition_payload.get("version") != signed_program.version
                or transition_payload.get("ownership_generation")
                    != signed_program.ownership_generation
            ):
                raise PermissionDeniedError("La preuve signée du transfert est invalide.")
            if action == "TRANSFERRED" and program["owner_uuid"] != transition_payload.get("actor_uuid"):
                raise PermissionDeniedError("Le transfert n'est pas signé par le propriétaire actuel.")
            if action == "RECOVERED" and actor_membership["role"] != "ADMIN":
                raise PermissionDeniedError("Seul un administrateur peut récupérer la propriété.")
            cursor.execute("""
                UPDATE programs
                SET owner_id = ?, owner_public_key = ?, signature_public_key = ?,
                    owner_signature = ?, ownership_generation = ?,
                    version = ?, updated_by = ?, updated_at = datetime('now')
                WHERE id = ? AND ownership_generation = ?
                  AND owner_id IS ?
            """, (
                new_owner_id, signed_program.owner_public_key,
                signed_program.signature_public_key, signed_program.owner_signature,
                signed_program.ownership_generation, signed_program.version,
                actor_user_id, signed_program.id,
                old_generation, program["owner_id"]
            ))
            if cursor.rowcount != 1:
                raise PermissionDeniedError("La propriété du programme a changé pendant le transfert.")
            self._record_history(
                cursor, signed_program.id, action, actor_user_id,
                extra={
                    "previous_owner_uuid": program["owner_uuid"],
                    "new_owner_uuid": new_owner["uuid"],
                    **transition_record,
                }
            )
            cursor.execute("""
                INSERT INTO activity_logs (choir_id, user_id, action, object_type, object_uuid)
                VALUES (?, ?, ?, 'PROGRAM', ?)
            """, (program["choir_id"], actor_user_id, action, program["uuid"]))

        self.db.execute_transaction([transaction])
        return self.get_by_id(signed_program.id)

    def get_history(self, program_uuid):
        rows = self.db.fetch_all("""
            SELECT h.version, h.ownership_generation, h.action, h.actor_id,
                   u.uuid AS actor_uuid, h.data, h.created_at
            FROM program_history h
            LEFT JOIN users u ON u.id = h.actor_id
            WHERE h.program_uuid = ? ORDER BY h.id
        """, (program_uuid,))
        history = []
        for row in rows:
            entry = dict(row)
            entry["data"] = json.loads(entry["data"])
            history.append(entry)
        return history

    def mark_synced(self, program_uuid, version):
        self.db.execute_query("""
            UPDATE programs SET last_synced_at = datetime('now')
            WHERE uuid = ? AND version = ?
        """, (program_uuid, version))

    def sign_legacy_program(self, program_id, actor_user_id, device_uuid):
        program = self.get_by_id(program_id)
        if program is None:
            return None
        if program.owner_id != actor_user_id:
            raise PermissionDeniedError("Seul le propriétaire peut initialiser la signature.")
        if program.owner_public_key and program.owner_signature:
            return program
        identity = DeviceKeyStore().get_or_create(actor_user_id, device_uuid)
        program.owner_uuid = identity.user_uuid
        program.owner_public_key = identity.public_key
        ProgramSignatureService.sign_program(program, identity)

        def transaction(cursor):
            cursor.execute("""
                UPDATE programs
                SET owner_public_key = ?, signature_public_key = ?, owner_signature = ?
                WHERE id = ? AND owner_id = ? AND owner_public_key IS NULL
            """, (
                program.owner_public_key, program.signature_public_key,
                program.owner_signature, program.id, actor_user_id
            ))
            if cursor.rowcount == 1:
                self._record_history(cursor, program, "SIGNED", actor_user_id)
            elif cursor.rowcount == 0:
                cursor.execute("""
                    SELECT owner_public_key FROM programs WHERE id = ?
                """, (program_id,))
                current = cursor.fetchone()
                if current is None or current["owner_public_key"] != identity.public_key:
                    raise PermissionDeniedError("Le programme a changé pendant l'initialisation de sa signature.")

        self.db.execute_transaction([transaction])
        return self.get_by_id(program_id)

    def sign_legacy_programs(self, choir_id, actor_user_id, device_uuid):
        for program in self.get_by_choir(choir_id):
            if program.owner_id == actor_user_id and not program.owner_public_key:
                self.sign_legacy_program(program.id, actor_user_id, device_uuid)

    def get_functions(self, choir_id, include_archived=False):
        condition = "" if include_archived else "AND is_archived = 0"
        return self.db.fetch_all(f"""
            SELECT uuid, choir_id, name, created_by, is_archived, created_at
            FROM program_functions
            WHERE choir_id = ? {condition}
            ORDER BY is_archived, name COLLATE NOCASE
        """, (choir_id,))

    def ensure_default_functions(self, choir_id):
        choir = self.db.fetch_one("SELECT uuid FROM choirs WHERE id = ?", (choir_id,))
        if choir is None:
            raise ValueError(f"Chorale introuvable : {choir_id}")
        for name in DEFAULT_PROGRAM_FUNCTIONS:
            self.db.execute_query("""
                INSERT OR IGNORE INTO program_functions (uuid, choir_id, name)
                VALUES (?, ?, ?)
            """, (
                str(uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"choralbook:program-function:{choir['uuid']}:{name.casefold()}"
                )),
                choir_id,
                name
            ))

    def create_function(self, choir_id, name, created_by):
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("Le nom de la fonction ne peut pas être vide.")
        function_uuid = str(uuid.uuid4())
        self.db.execute_query("""
            INSERT INTO program_functions (uuid, choir_id, name, created_by)
            VALUES (?, ?, ?, ?)
        """, (function_uuid, choir_id, normalized_name, created_by))
        return self.db.fetch_one(
            "SELECT * FROM program_functions WHERE uuid = ?", (function_uuid,)
        )

    def apply_synced_function(self, function_data, choir_id):
        function_uuid = function_data.get("uuid")
        name = function_data.get("name")
        if not function_uuid or not isinstance(name, str) or not name.strip():
            raise ValueError("Une fonction reçue pendant la synchronisation est invalide.")
        existing = self.db.fetch_one(
            "SELECT choir_id FROM program_functions WHERE uuid = ?", (function_uuid,)
        )
        if existing and existing["choir_id"] != choir_id:
            raise SyncConflictError("La fonction reçue appartient à une autre chorale.")
        name_match = self.db.fetch_one("""
            SELECT uuid FROM program_functions
            WHERE choir_id = ? AND name = ? COLLATE NOCASE
        """, (choir_id, name.strip()))
        if name_match and name_match["uuid"] != function_uuid:
            raise SyncConflictError(
                f"La chorale possède déjà une autre fonction nommée « {name.strip()} »."
            )
        creator = UserRepository().get_by_uuid(function_data.get("created_by_uuid"))
        if existing:
            self.db.execute_query("""
                UPDATE program_functions SET name = ?, is_archived = ?
                WHERE uuid = ? AND choir_id = ?
            """, (
                name.strip(), int(bool(function_data.get("is_archived", False))),
                function_uuid, choir_id
            ))
        else:
            self.db.execute_query("""
                INSERT INTO program_functions (
                    uuid, choir_id, name, is_archived, created_by
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                function_uuid, choir_id, name.strip(),
                int(bool(function_data.get("is_archived", False))),
                creator.id if creator else None
            ))

    def archive_function(self, function_uuid, choir_id):
        self.db.execute_query("""
            UPDATE program_functions SET is_archived = 1
            WHERE uuid = ? AND choir_id = ?
        """, (function_uuid, choir_id))

    def rename_function(self, function_uuid, choir_id, name):
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("Le nom de la fonction ne peut pas être vide.")
        self.db.execute_query("""
            UPDATE program_functions SET name = ?
            WHERE uuid = ? AND choir_id = ?
        """, (normalized_name, function_uuid, choir_id))

    # --- INTERNAL HELPERS ---
    def _build_program_object(self, row):
        # Fetch songs in this program
        songs_query = """
        SELECT ps.position, ps.function, ps.function_uuid, s.*
        FROM program_songs ps
        JOIN songs s ON ps.song_id = s.id
        WHERE ps.program_id = ?
        ORDER BY ps.position ASC
        """
        song_rows = self.db.fetch_all(songs_query, (row['id'],))

        songs = []
        function_uuids = {}
        for sr in song_rows:
            # Reconstruct Song Block Objects
            blocks_query = "SELECT * FROM song_blocks WHERE song_id = ? ORDER BY order_number"
            block_rows = self.db.fetch_all(blocks_query, (sr['id'],))
            blocks = [SongBlock(id=br['id'], uuid=br['uuid'], song_id=br['song_id'], order_number=br['order_number'],
                                type=br['type'], content=br['content'], version=br['version'],
                                updated_by=br['updated_by'], updated_at=br['updated_at']) for br in block_rows]

            song = Song(id=sr['id'], uuid=sr['uuid'], choir_id=sr['choir_id'], number=sr['number'],
                        title=sr['title'], category_id=sr['category_id'], created_by=sr['created_by'],
                        updated_by=sr['updated_by'], version=sr['version'], is_deleted=sr['is_deleted'],
                        created_at=sr['created_at'], updated_at=sr['updated_at'], blocks=blocks)

            songs.append((song, sr['position'], sr['function']))
            function_uuids[sr['position']] = sr["function_uuid"]

        return Program(id=row['id'], uuid=row['uuid'], choir_id=row['choir_id'], title=row['title'],
                       event_date=row['event_date'], expiration_date=row['expiration_date'], status=row['status'],
                       description=row['description'], created_by=row['created_by'], created_at=row['created_at'],
                       songs=songs, version=row["version"], updated_at=row["updated_at"],
                       updated_by=row["updated_by"], owner_id=row["owner_id"],
                       owner_uuid=row["owner_uuid"],
                       ownership_generation=row["ownership_generation"],
                       last_synced_at=row["last_synced_at"],
                       function_uuids=function_uuids,
                       owner_public_key=row["owner_public_key"],
                       signature_public_key=row["signature_public_key"],
                       owner_signature=row["owner_signature"],
                       is_deleted=row["is_deleted"])

    @staticmethod
    def _write_program_songs(cursor, program):
        for song, position, function in program.songs:
            cursor.execute("SELECT choir_id FROM songs WHERE id = ?", (song.id,))
            song_row = cursor.fetchone()
            if song_row is None:
                raise SongNotFoundError(f"Song with ID {song.id} not found.")
            if song_row["choir_id"] != program.choir_id:
                raise PermissionDeniedError(
                    "Un programme ne peut contenir que des chants de sa chorale."
                )

        cursor.execute("DELETE FROM program_songs WHERE program_id = ?", (program.id,))
        for song, position, function in program.songs:
            function_uuid = program.function_uuids.get(position)
            if function_uuid:
                cursor.execute("""
                    SELECT uuid FROM program_functions
                    WHERE uuid = ? AND choir_id = ?
                """, (function_uuid, program.choir_id))
            else:
                cursor.execute("""
                    SELECT uuid FROM program_functions
                    WHERE choir_id = ? AND name = ? COLLATE NOCASE
                    ORDER BY is_archived LIMIT 1
                """, (program.choir_id, function))
            row = cursor.fetchone()
            if row is None:
                raise ValueError(f"La fonction « {function} » n'appartient pas à cette chorale.")
            program.function_uuids[position] = row["uuid"]
            cursor.execute("""
                INSERT INTO program_songs (
                    program_id, song_id, position, function, function_uuid
                ) VALUES (?, ?, ?, ?, ?)
            """, (program.id, song.id, position, function, row["uuid"]))

    def _record_history(self, cursor, program_or_id, action, actor_id, extra=None):
        if isinstance(program_or_id, Program):
            program = program_or_id
            program_uuid = program.uuid
            version = program.version
            generation = program.ownership_generation
            data = self._program_payload(program)
        else:
            cursor.execute("""
                SELECT p.*, owner.uuid AS owner_uuid
                FROM programs p LEFT JOIN users owner ON owner.id = p.owner_id
                WHERE p.id = ?
            """, (program_or_id,))
            row = cursor.fetchone()
            if row is None:
                raise ValueError(f"Programme introuvable : {program_or_id}")
            program_uuid = row["uuid"]
            version = row["version"]
            generation = row["ownership_generation"]
            data = self._history_snapshot(cursor, row)
        cursor.execute("SELECT uuid FROM users WHERE id = ?", (actor_id,))
        actor = cursor.fetchone()
        data.update(extra or {})
        data["actor_uuid"] = actor["uuid"] if actor else None
        cursor.execute("""
            INSERT INTO program_history (
                program_uuid, version, ownership_generation, action, actor_id, data
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            program_uuid, version, generation, action, actor_id,
            json.dumps(data, ensure_ascii=False, sort_keys=True)
        ))

    @staticmethod
    def _history_snapshot(cursor, program_row):
        cursor.execute("""
            SELECT ps.position, ps.function, ps.function_uuid, s.uuid AS song_uuid
            FROM program_songs ps JOIN songs s ON s.id = ps.song_id
            WHERE ps.program_id = ? ORDER BY ps.position
        """, (program_row["id"],))
        songs = [dict(row) for row in cursor.fetchall()]
        return {
            "title": program_row["title"],
            "description": program_row["description"],
            "event_date": program_row["event_date"],
            "expiration_date": program_row["expiration_date"],
            "status": program_row["status"],
            "owner_uuid": program_row["owner_uuid"],
            "ownership_generation": program_row["ownership_generation"],
            "is_deleted": program_row["is_deleted"],
            "songs": songs,
        }

    def _import_history(self, program_uuid, history):
        for entry in history:
            if not isinstance(entry, dict):
                raise ValueError("L'historique du programme reçu est invalide.")
            try:
                version = int(entry["version"])
                generation = int(entry["ownership_generation"])
                action = entry["action"]
                data = entry["data"]
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Une entrée de l'historique du programme est invalide.") from exc
            if not isinstance(data, dict):
                raise ValueError("Le contenu de l'historique du programme est invalide.")
            duplicate = self.db.fetch_one("""
                SELECT 1 FROM program_history
                WHERE program_uuid = ? AND version = ?
                  AND ownership_generation = ? AND action = ?
            """, (program_uuid, version, generation, action))
            if duplicate:
                continue
            actor = UserRepository().get_by_uuid(entry.get("actor_uuid"))
            self.db.execute_query("""
                INSERT INTO program_history (
                    program_uuid, version, ownership_generation, action, actor_id, data
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                program_uuid, version, generation, action,
                actor.id if actor else None,
                json.dumps(data, ensure_ascii=False, sort_keys=True)
            ))

    def _validate_transfer_history(
        self, existing, incoming, history, source_user_uuid,
        authenticated_public_key
    ):
        valid_record = False
        users = UserRepository()
        choir_repo = ChoirRepository()
        for entry in history:
            if (
                not isinstance(entry, dict)
                or entry.get("action") not in ("TRANSFERRED", "RECOVERED")
                or entry.get("ownership_generation") != incoming.ownership_generation
                or not ProgramSignatureService.verify_transfer(entry)
            ):
                continue
            data = entry["data"]
            payload = data["transition_payload"]
            if (
                payload.get("program_uuid") != incoming.uuid
                or payload.get("previous_owner_uuid") != existing.owner_uuid
                or payload.get("previous_public_key") != existing.owner_public_key
                or payload.get("new_owner_uuid") != incoming.owner_uuid
                or payload.get("new_public_key") != incoming.owner_public_key
                or payload.get("ownership_generation") != incoming.ownership_generation
                or payload.get("version") != incoming.version
            ):
                continue
            actor_uuid = payload.get("actor_uuid")
            signer = users.get_by_uuid(actor_uuid)
            if signer is None or payload.get("actor_uuid") != source_user_uuid:
                continue
            if entry["action"] == "TRANSFERRED":
                valid_record = (
                    actor_uuid == existing.owner_uuid
                    and data.get("transition_public_key") == existing.owner_public_key
                    and authenticated_public_key == existing.owner_public_key
                )
            else:
                valid_record = (
                    choir_repo.get_member_role(existing.choir_id, signer.id) == "ADMIN"
                    and data.get("transition_public_key") == authenticated_public_key
                )
            if valid_record:
                break

        owner = users.get_by_uuid(incoming.owner_uuid)
        if not valid_record or owner is None:
            raise PermissionDeniedError("Le transfert de propriété reçu n'est pas vérifiable.")
        self._assert_owner_is_member(incoming.choir_id, owner.id)
        transfer = next(
            entry for entry in reversed(history)
            if isinstance(entry, dict)
            and entry.get("action") in ("TRANSFERRED", "RECOVERED")
            and entry.get("ownership_generation") == incoming.ownership_generation
            and entry.get("data", {}).get("new_owner_uuid") == incoming.owner_uuid
        )
        transition = transfer["data"]["transition_payload"]
        DeviceKeyStore().trust_peer_key(
            owner.id, transition["new_owner_device_uuid"],
            incoming.owner_public_key
        )

    def _validate_initial_transfer_history(
        self, incoming, history, source_user_uuid, authenticated_public_key
    ):
        for entry in reversed(history):
            if (
                not isinstance(entry, dict)
                or entry.get("action") not in ("TRANSFERRED", "RECOVERED")
                or entry.get("ownership_generation") != incoming.ownership_generation
                or not ProgramSignatureService.verify_transfer(entry)
            ):
                continue
            payload = entry["data"]["transition_payload"]
            if (
                payload.get("program_uuid") != incoming.uuid
                or payload.get("new_owner_uuid") != incoming.owner_uuid
                or payload.get("new_public_key") != incoming.owner_public_key
                or payload.get("new_owner_device_uuid") is None
                or payload.get("ownership_generation") != incoming.ownership_generation
                or payload.get("version") != incoming.version
                or payload.get("actor_uuid") != source_user_uuid
                or entry["data"].get("transition_public_key") != authenticated_public_key
                or incoming.signature_public_key != authenticated_public_key
            ):
                continue
            if entry["action"] == "RECOVERED":
                actor = UserRepository().get_by_uuid(source_user_uuid)
                if actor is None or ChoirRepository().get_member_role(
                    incoming.choir_id, actor.id
                ) != "ADMIN":
                    continue
            return
        raise PermissionDeniedError("Le transfert initial du programme n'est pas vérifiable.")

    def _assert_owner_is_member(self, choir_id, owner_id):
        membership = self.db.fetch_one("""
            SELECT 1 FROM choir_members WHERE choir_id = ? AND user_id = ?
        """, (choir_id, owner_id))
        if membership is None:
            raise PermissionDeniedError("Le propriétaire doit être membre de la chorale.")

    @staticmethod
    def _assert_local_signer(cursor, owner_id, program):
        cursor.execute("""
            SELECT u.uuid
            FROM users u
            JOIN user_device_keys k ON k.user_id = u.id
            WHERE u.id = ? AND k.public_key = ? AND k.private_key IS NOT NULL
        """, (owner_id, program.signature_public_key))
        signer = cursor.fetchone()
        if (
            signer is None
            or signer["uuid"] != program.owner_uuid
            or program.owner_public_key != program.signature_public_key
        ):
            raise PermissionDeniedError("Cet appareil n'est pas autorisé à signer le programme.")

    @staticmethod
    def _assert_actor_signer(cursor, actor_id, program):
        cursor.execute("""
            SELECT 1 FROM user_device_keys
            WHERE user_id = ? AND public_key = ? AND private_key IS NOT NULL
        """, (actor_id, program.signature_public_key))
        if cursor.fetchone() is None:
            raise PermissionDeniedError("La clé de signature de l'acteur n'est pas autorisée.")
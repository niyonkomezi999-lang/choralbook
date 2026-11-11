import hashlib


class CatalogComparer:
    @staticmethod
    def build_catalog_manifest(choir_id, song_repo, program_repo):
        """
        Builds a manifest containing active/deleted songs versions, categories, and programs.
        """
        # Fetch active and logically deleted songs
        songs_list = song_repo.search_songs(choir_id)
        # Also need deleted songs to propagate deletions
        recycle_bin = song_repo.get_recycle_bin(choir_id)
        
        songs_manifest = []
        categories_list = song_repo.get_categories_by_choir(choir_id)
        category_uuids = {category["id"]: category["uuid"] for category in categories_list}

        def song_entry(song, is_deleted):
            block_fingerprints = []
            for block in song.blocks:
                content = f"{block.type}\0{block.content}".encode("utf-8")
                block_fingerprints.append({
                    "uuid": block.uuid,
                    "version": block.version,
                    "order_number": block.order_number,
                    "fingerprint": hashlib.sha256(content).hexdigest()
                })
            return {
                "uuid": song.uuid,
                "version": song.version,
                "title": song.title,
                "category_uuid": category_uuids.get(song.category_id),
                "category_name": next(
                    (category["name"] for category in categories_list
                     if category["id"] == song.category_id),
                    None
                ),
                "is_deleted": int(bool(is_deleted)),
                "blocks": block_fingerprints
            }

        for s in songs_list:
            songs_manifest.append(song_entry(s, False))
        for rb_item in recycle_bin:
            songs_manifest.append(song_entry(rb_item["song"], True))

        categories_manifest = [{
            "uuid": c["uuid"],
            "name": c["name"]
        } for c in categories_list]

        programs_list = program_repo.get_by_choir(choir_id)
        programs_manifest = []
        for program in programs_list:
            program_history = program_repo.get_history(program.uuid)
            transfer = next((
                item for item in reversed(program_history)
                if item["action"] in ("TRANSFERRED", "RECOVERED")
                and item["ownership_generation"] == program.ownership_generation
            ), None)
            programs_manifest.append({
                "uuid": program.uuid,
                "title": program.title,
                "description": program.description,
                "event_date": program.event_date,
                "expiration_date": program.expiration_date,
                "status": program.status,
                "version": program.version,
                "owner_uuid": program.owner_uuid,
                "owner_public_key": program.owner_public_key,
                "ownership_generation": program.ownership_generation,
                "is_deleted": program.is_deleted,
                "transfer_from_uuid": (
                    transfer["data"].get("actor_uuid") if transfer else None
                ),
                "created_at": program.created_at,
                "songs": [{
                    "song_uuid": song.uuid,
                    "position": position,
                    "function": function,
                    "function_uuid": program.function_uuids.get(position)
                } for song, position, function in program.songs]
            })

        users_by_id = {
            row["id"]: row["uuid"]
            for row in program_repo.db.fetch_all("SELECT id, uuid FROM users")
        }
        functions_manifest = [{
            "uuid": row["uuid"],
            "name": row["name"],
            "is_archived": row["is_archived"],
            "created_by_uuid": users_by_id.get(row["created_by"])
        } for row in program_repo.get_functions(choir_id, include_archived=True)]

        return {
            "songs": songs_manifest,
            "categories": categories_manifest,
            "functions": functions_manifest,
            "programs": programs_manifest
        }

    @staticmethod
    def compare_catalogs(local_manifest, remote_manifest):
        """
        Compares local and remote manifests.
        Returns a dict:
        {
            "pull_songs": [song_uuids],  # Remote has newer version or we don't have it
            "push_songs": [song_uuids],  # Local has newer version or remote doesn't have it
            "merge_songs": [song_uuids], # Equal or conflicting versions where block updates are needed
            "pull_categories": [cat_uuids],
            "push_categories": [cat_uuids],
            "pull_programs": [prog_uuids],
            "push_programs": [prog_uuids]
        }
        """
        result = {
            "pull_songs": [],
            "push_songs": [],
            "merge_songs": [],
            "pull_categories": [],
            "push_categories": [],
            "pull_functions": [],
            "push_functions": [],
            "pull_programs": [],
            "push_programs": []
        }

        # --- COMPARE SONGS ---
        local_songs = {s["uuid"]: s for s in local_manifest.get("songs", [])}
        remote_songs = {s["uuid"]: s for s in remote_manifest.get("songs", [])}

        all_song_uuids = set(local_songs.keys()).union(remote_songs.keys())
        for uuid in all_song_uuids:
            local_s = local_songs.get(uuid)
            remote_s = remote_songs.get(uuid)

            if local_s and remote_s:
                if local_s["version"] < remote_s["version"]:
                    result["pull_songs"].append(uuid)
                elif local_s["version"] > remote_s["version"]:
                    result["push_songs"].append(uuid)
                else:
                    # Same song version: any divergence (deletion flag, title,
                    # category or block content) is a real conflict that must be
                    # exchanged and block-merged on both sides so it is detected
                    # and recorded (RM093 / RM100 / Doc 11 §10.4).
                    comparable_fields = (
                        "is_deleted", "title", "category_name", "category_id", "blocks"
                    )
                    if any(
                        field in local_s and field in remote_s
                        and local_s[field] != remote_s[field]
                        for field in comparable_fields
                    ):
                        result["merge_songs"].append(uuid)
            elif local_s:
                # Exists locally only
                result["push_songs"].append(uuid)
            elif remote_s:
                # Exists remotely only
                result["pull_songs"].append(uuid)

        # --- COMPARE CATEGORIES ---
        local_cats = {c["uuid"]: c for c in local_manifest.get("categories", [])}
        remote_cats = {c["uuid"]: c for c in remote_manifest.get("categories", [])}

        for uuid in set(local_cats.keys()).union(remote_cats.keys()):
            if uuid not in local_cats:
                remote_category = remote_cats[uuid]
                if not any(
                    category["name"] == remote_category["name"]
                    for category in local_cats.values()
                ):
                    result["pull_categories"].append(uuid)
            elif uuid not in remote_cats:
                local_category = local_cats[uuid]
                if not any(
                    category["name"] == local_category["name"]
                    for category in remote_cats.values()
                ):
                    result["push_categories"].append(uuid)
            elif local_cats[uuid]["name"] != remote_cats[uuid]["name"]:
                result["pull_categories"].append(uuid)
                result["push_categories"].append(uuid)

        local_functions = {
            item["uuid"]: item for item in local_manifest.get("functions", [])
        }
        remote_functions = {
            item["uuid"]: item for item in remote_manifest.get("functions", [])
        }
        for function_uuid in set(local_functions) | set(remote_functions):
            local_function = local_functions.get(function_uuid)
            remote_function = remote_functions.get(function_uuid)
            if local_function is None:
                result["pull_functions"].append(function_uuid)
            elif remote_function is None:
                result["push_functions"].append(function_uuid)
            elif any(
                local_function.get(field) != remote_function.get(field)
                for field in ("name", "is_archived")
            ):
                if local_function.get("created_by_uuid") == local_manifest.get("user_uuid"):
                    result["push_functions"].append(function_uuid)
                elif remote_function.get("created_by_uuid") == remote_manifest.get("user_uuid"):
                    result["pull_functions"].append(function_uuid)

        # --- COMPARE PROGRAMS ---
        local_progs = {p["uuid"]: p for p in local_manifest.get("programs", [])}
        remote_progs = {p["uuid"]: p for p in remote_manifest.get("programs", [])}

        for uuid in set(local_progs.keys()).union(remote_progs.keys()):
            local_p = local_progs.get(uuid)
            remote_p = remote_progs.get(uuid)

            if (
                local_p and local_p.get("status") == "PRIVATE"
                or remote_p and remote_p.get("status") == "PRIVATE"
            ):
                continue

            if local_p and remote_p:
                local_generation = local_p.get("ownership_generation", 1)
                remote_generation = remote_p.get("ownership_generation", 1)
                local_owner = local_p.get("owner_uuid")
                remote_owner = remote_p.get("owner_uuid")
                local_is_authoritative = local_owner == local_manifest.get("user_uuid")
                remote_is_authoritative = remote_owner == remote_manifest.get("user_uuid")

                if local_generation != remote_generation:
                    remote_transfer_by_peer = (
                        remote_p.get("transfer_from_uuid") == remote_manifest.get("user_uuid")
                    )
                    local_transfer_by_peer = (
                        local_p.get("transfer_from_uuid") == local_manifest.get("user_uuid")
                    )
                    if remote_generation > local_generation and (
                        remote_is_authoritative or remote_transfer_by_peer
                    ):
                        result["pull_programs"].append(uuid)
                    elif local_generation > remote_generation and (
                        local_is_authoritative or local_transfer_by_peer
                    ):
                        result["push_programs"].append(uuid)
                    continue
                if local_owner != remote_owner:
                    continue
                if not local_is_authoritative and not remote_is_authoritative:
                    continue

                local_version = local_p.get("version", 1)
                remote_version = remote_p.get("version", 1)
                if local_version < remote_version:
                    if remote_is_authoritative:
                        result["pull_programs"].append(uuid)
                elif local_version > remote_version:
                    if local_is_authoritative:
                        result["push_programs"].append(uuid)
                elif any(
                    local_p.get(field) != remote_p.get(field)
                    for field in (
                        "title", "description", "event_date", "expiration_date",
                        "status", "songs", "owner_uuid", "ownership_generation",
                        "is_deleted"
                    )
                ):
                    if local_is_authoritative and remote_is_authoritative:
                        result["pull_programs"].append(uuid)
                        result["push_programs"].append(uuid)
                    elif remote_is_authoritative:
                        result["pull_programs"].append(uuid)
                    elif local_is_authoritative:
                        result["push_programs"].append(uuid)
            elif local_p:
                if (
                    local_p.get("status") != "PRIVATE"
                    and (
                        local_p.get("owner_uuid") == local_manifest.get("user_uuid")
                        or local_p.get("transfer_from_uuid")
                        == local_manifest.get("user_uuid")
                    )
                ):
                    result["push_programs"].append(uuid)
            elif remote_p:
                if (
                    remote_p.get("status") != "PRIVATE"
                    and (
                        remote_p.get("owner_uuid") == remote_manifest.get("user_uuid")
                        or remote_p.get("transfer_from_uuid")
                        == remote_manifest.get("user_uuid")
                    )
                ):
                    result["pull_programs"].append(uuid)

        # Songs flagged for a block-by-block merge (same version, divergent
        # content) must be exchanged by BOTH sides so the merge runs everywhere
        # and conflicts are recorded (RM093 / RM100 / Doc 11 §10.4).
        merge = result["merge_songs"]
        result["pull_songs"] = list(set(result["pull_songs"]) | set(merge))
        result["push_songs"] = list(set(result["push_songs"]) | set(merge))

        return result

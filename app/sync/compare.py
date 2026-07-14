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
        for s in songs_list:
            songs_manifest.append({
                "uuid": s.uuid,
                "version": s.version,
                "title": s.title,
                "category_id": s.category_id,
                "is_deleted": 0,
                "updated_at": s.updated_at
            })
        for rb_item in recycle_bin:
            s = rb_item["song"]
            songs_manifest.append({
                "uuid": s.uuid,
                "version": s.version,
                "title": s.title,
                "category_id": s.category_id,
                "is_deleted": 1,
                "updated_at": s.updated_at
            })

        categories_list = song_repo.get_categories_by_choir(choir_id)
        categories_manifest = [{
            "uuid": c["uuid"],
            "name": c["name"]
        } for c in categories_list]

        programs_list = program_repo.get_by_choir(choir_id)
        programs_manifest = [{
            "uuid": p.uuid,
            "title": p.title,
            "event_date": p.event_date,
            "status": p.status,
            "created_at": p.created_at
        } for p in programs_list]

        return {
            "songs": songs_manifest,
            "categories": categories_manifest,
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
                    if (local_s.get("is_deleted") != remote_s.get("is_deleted")
                            or local_s.get("title") != remote_s.get("title")
                            or local_s.get("category_id") != remote_s.get("category_id")
                            or local_s.get("updated_at") != remote_s.get("updated_at")):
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
                result["pull_categories"].append(uuid)
            elif uuid not in remote_cats:
                result["push_categories"].append(uuid)

        # --- COMPARE PROGRAMS ---
        local_progs = {p["uuid"]: p for p in local_manifest.get("programs", [])}
        remote_progs = {p["uuid"]: p for p in remote_manifest.get("programs", [])}

        for uuid in set(local_progs.keys()).union(remote_progs.keys()):
            local_p = local_progs.get(uuid)
            remote_p = remote_progs.get(uuid)

            if local_p and remote_p:
                # Same program exists on both sides. If title or status diverge,
                # keep the more recently created copy (never silently clobber the
                # newer edit). created_at is "YYYY-MM-DD HH:MM:SS" so lexical
                # comparison is correct.
                if local_p["status"] != remote_p["status"] or local_p["title"] != remote_p["title"]:
                    local_created = local_p.get("created_at") or ""
                    remote_created = remote_p.get("created_at") or ""
                    if remote_created > local_created:
                        result["pull_programs"].append(uuid)
                    else:
                        result["push_programs"].append(uuid)
            elif local_p:
                result["push_programs"].append(uuid)
            elif remote_p:
                result["pull_programs"].append(uuid)

        # Songs flagged for a block-by-block merge (same version, divergent
        # content) must be exchanged by BOTH sides so the merge runs everywhere
        # and conflicts are recorded (RM093 / RM100 / Doc 11 §10.4).
        merge = result["merge_songs"]
        result["pull_songs"] = list(set(result["pull_songs"]) | set(merge))
        result["push_songs"] = list(set(result["push_songs"]) | set(merge))

        return result

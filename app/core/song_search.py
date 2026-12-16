import unicodedata


def normalize_search_text(text):
    """Returns accent-folded, lowercased text for fast substring matching."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFD", str(text))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.casefold().strip()


class SongSearchIndex:
    """
    In-memory catalog index for O(1) category lookup and sub-millisecond
    incremental live search without touching SQLite per keystroke.
    """

    def __init__(self, dot_color_fn=None):
        self._dot_color_fn = dot_color_fn
        self._entries = []
        self._by_category = {}
        self._by_song_id = {}
        self._last_category = object()
        self._last_query = ""
        self._last_results = []

    def clear(self):
        self._entries = []
        self._by_category = {}
        self._by_song_id = {}
        self._last_category = object()
        self._last_query = ""
        self._last_results = []

    def set_songs(self, songs, on_click=None, on_favorite_toggle=None):
        """Indexes pre-loaded Song summaries in O(N) time."""
        self.clear()
        entries = []
        by_category = {}
        by_song_id = {}

        for song in songs:
            num_str = (
                f"{song.number:03d}"
                if isinstance(song.number, int)
                else str(song.number or "—")
            )
            raw_num = str(song.number) if song.number is not None else ""
            cat_name = getattr(song, "category_name", "") or "Général"
            dot_color = (
                self._dot_color_fn(cat_name)
                if self._dot_color_fn is not None
                else (100 / 255, 116 / 255, 139 / 255, 1.0)
            )
            is_fav = bool(getattr(song, "is_favorite", False))
            rv_item = {
                "song": song,
                "num_str": num_str,
                "title_text": song.title,
                "cat_text": cat_name,
                "dot_color": dot_color,
                "is_favorite": is_fav,
                "on_click_callback": on_click,
                "on_favorite_toggle": on_favorite_toggle,
            }
            entry = {
                "song": song,
                "category_id": song.category_id,
                "norm_title": normalize_search_text(song.title),
                "raw_num": raw_num,
                "padded_num": num_str.casefold(),
                "rv_item": rv_item,
            }
            entries.append(entry)
            by_category.setdefault(song.category_id, []).append(entry)
            if song.id is not None:
                by_song_id[song.id] = entry

        self._entries = entries
        self._by_category = by_category
        self._by_song_id = by_song_id

    def update_favorite(self, song_id, is_favorite):
        """Updates cached favorite state in O(1) without reloading SQLite."""
        entry = self._by_song_id.get(song_id)
        if not entry:
            return
        flag = bool(is_favorite)
        entry["song"].is_favorite = flag
        entry["rv_item"]["is_favorite"] = flag

    def filter_items(self, query_str="", category_id=None):
        """
        Returns RecycleView data dicts matching `category_id` and `query_str`.
        Uses O(1) category bucketing and incremental prefix narrowing.
        """
        norm_query = normalize_search_text(query_str)

        if not norm_query:
            source = (
                self._entries
                if category_id is None
                else self._by_category.get(category_id, ())
            )
            self._last_category = category_id
            self._last_query = ""
            self._last_results = list(source)
            return [entry["rv_item"] for entry in source]

        if (
            category_id == self._last_category
            and self._last_query
            and norm_query.startswith(self._last_query)
        ):
            pool = self._last_results
        else:
            pool = (
                self._entries
                if category_id is None
                else self._by_category.get(category_id, ())
            )

        tokens = norm_query.split()
        if len(tokens) == 1:
            tok = tokens[0]
            matched = [
                entry for entry in pool
                if (
                    tok in entry["norm_title"]
                    or tok in entry["raw_num"]
                    or tok in entry["padded_num"]
                )
            ]
        else:
            matched = [
                entry for entry in pool
                if all(
                    tok in entry["norm_title"]
                    or tok in entry["raw_num"]
                    or tok in entry["padded_num"]
                    for tok in tokens
                )
            ]

        self._last_category = category_id
        self._last_query = norm_query
        self._last_results = matched
        return [entry["rv_item"] for entry in matched]

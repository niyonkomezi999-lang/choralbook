import os

app_dir = r"C:\Users\DANIEL\Desktop\choralbook\choralbook\app"
files = [
    "screens/program_detail_screen.py",
    "screens/members_screen.py",
    "screens/history_screen.py",
    "screens/song_edit_screen.py",
    "screens/recycle_screen.py",
    "screens/qr_scanner_screen.py",
    "screens/program_edit_screen.py",
    "screens/song_history_screen.py",
]

for f in files:
    filepath = os.path.join(app_dir, f)
    with open(filepath, "r") as fh:
        lines = fh.readlines()

    # Check first 10 lines for import
    first_10 = "".join(lines[:10])
    has_import = "MDActionTopAppBarButton" in first_10
    has_usage = "MDActionTopAppBarButton(" in "".join(lines)

    if has_usage and not has_import:
        print(f"MISSING IMPORT: {f}")
    elif has_import:
        print(f"OK: {f}")
    else:
        print(f"No usage: {f}")
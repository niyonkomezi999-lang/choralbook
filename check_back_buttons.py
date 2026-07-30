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
        content = fh.read()
    has_leading = "MDTopAppBarLeadingButtonContainer" in content
    has_arrow = "arrow-left" in content
    print(f"{f}: leading_container={has_leading}, arrow_left={has_arrow}")
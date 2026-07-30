import os

app_dir = r"C:\Users\DANIEL\Desktop\choralbook\choralbook\app"
files_to_fix = [
    "screens/program_detail_screen.py",
    "screens/members_screen.py",
    "screens/history_screen.py",
    "screens/song_edit_screen.py",
    "screens/recycle_screen.py",
    "screens/qr_scanner_screen.py",
    "screens/program_edit_screen.py",
    "screens/song_history_screen.py",
]

for rel_path in files_to_fix:
    filepath = os.path.join(app_dir, rel_path)
    with open(filepath, "r", encoding="utf-8") as fh:
        content = fh.read()

    if "MDActionTopAppBarButton" not in content:
        new_content = content.replace(
            "from kivymd.uix.appbar import MDTopAppBar, MDTopAppBarLeadingButtonContainer, MDTopAppBarTitle",
            "from kivymd.uix.appbar import MDTopAppBar, MDTopAppBarLeadingButtonContainer, MDActionTopAppBarButton, MDTopAppBarTitle"
        )
        if new_content != content:
            with open(filepath, "w", encoding="utf-8") as fh:
                fh.write(new_content)
            print(f"Fixed: {filepath}")
        else:
            print(f"No change needed or different pattern: {filepath}")
    else:
        print(f"Already has MDActionTopAppBarButton: {filepath}")

print("Done!")
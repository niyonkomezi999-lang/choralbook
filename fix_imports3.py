import os

app_dir = r"C:\Users\DANIEL\Desktop\choralbook\choralbook\app"
files = [
    "screens/program_detail_screen.py",
    "screens/members_screen.py",
    "screens/recycle_screen.py",
    "screens/qr_scanner_screen.py",
    "screens/program_edit_screen.py",
    "screens/song_history_screen.py",
]

for f in files:
    filepath = os.path.join(app_dir, f)
    with open(filepath, "r", encoding="utf-8") as fh:
        content = fh.read()

    # Add MDActionTopAppBarButton to the appbar import
    new_content = content.replace(
        "from kivymd.uix.appbar import MDTopAppBar, MDTopAppBarLeadingButtonContainer, MDTopAppBarTitle",
        "from kivymd.uix.appbar import MDTopAppBar, MDTopAppBarLeadingButtonContainer, MDActionTopAppBarButton, MDTopAppBarTitle"
    )

    if new_content != content:
        with open(filepath, "w", encoding="utf-8") as fh:
            fh.write(new_content)
        print(f"Fixed: {f}")
    else:
        print(f"No change: {f}")

print("Done!")
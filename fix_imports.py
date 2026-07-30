import os

app_dir = r"C:\Users\DANIEL\Desktop\choralbook\choralbook\app"
count = 0

for root, dirs, files in os.walk(app_dir):
    for f in files:
        if f.endswith(".py"):
            filepath = os.path.join(root, f)
            with open(filepath, "r", encoding="utf-8") as fh:
                content = fh.read()

            # Fix wrong import: MDActionTopAppBarButton from kivymd.uix.button
            new_content = content.replace(
                "from kivymd.uix.button import MDButton, MDIconButton, MDButtonText, MDActionTopAppBarButton",
                "from kivymd.uix.button import MDButton, MDIconButton, MDButtonText"
            )

            if new_content != content:
                with open(filepath, "w", encoding="utf-8") as fh:
                    fh.write(new_content)
                print(f"Updated imports: {filepath}")
                count += 1

print(f"Total files updated: {count}")
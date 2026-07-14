import sys
sys.stdout = open("C:\\Users\\DANIEL\\Desktop\\choralbook\\import_test_out.txt", "w", encoding="utf-8")
sys.stderr = sys.stdout

try:
    import kivy
    print("kivy imported successfully")
    print(f"kivy path: {kivy.__file__}")
except Exception as e:
    print(f"Error importing kivy: {e}")
    import traceback
    traceback.print_exc()
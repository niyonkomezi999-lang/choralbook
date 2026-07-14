import os
try:
    from kivy.utils import platform
except ImportError:
    import sys
    if sys.platform == 'win32':
        platform = 'win'
    elif sys.platform == 'darwin':
        platform = 'macosx'
    else:
        platform = 'linux'


class AppConfig:
    DB_NAME = "choralbook.db"
    
    @staticmethod
    def get_data_dir():
        if platform == 'android':
            # Path on Android devices
            from android.storage import app_storage_path
            try:
                path = app_storage_path()
                if path:
                    return path
            except Exception:
                pass
            # Fallback for Android using standard python path
            return os.path.expanduser("~")
        else:
            # Path on PC / Desktop - in app root
            core_dir = os.path.dirname(os.path.abspath(__file__))
            app_dir = os.path.dirname(core_dir)
            project_dir = os.path.dirname(app_dir)
            data_dir = os.path.join(project_dir, "data")
            os.makedirs(data_dir, exist_ok=True)
            return data_dir

    @classmethod
    def get_db_path(cls):
        return os.path.join(cls.get_data_dir(), cls.DB_NAME)

    @classmethod
    def get_backup_dir(cls):
        backup_path = os.path.join(cls.get_data_dir(), "backups")
        os.makedirs(backup_path, exist_ok=True)
        return backup_path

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

    ACTIVE_CHOIR_FILE = "active_choir.txt"

    @classmethod
    def get_active_choir_uuid(cls):
        uuid_file = os.path.join(cls.get_data_dir(), cls.ACTIVE_CHOIR_FILE)
        if os.path.exists(uuid_file):
            with open(uuid_file, "r") as f:
                return f.read().strip() or None
        return None

    @classmethod
    def set_active_choir_uuid(cls, choir_uuid):
        uuid_file = os.path.join(cls.get_data_dir(), cls.ACTIVE_CHOIR_FILE)
        with open(uuid_file, "w") as f:
            f.write(choir_uuid)

    @classmethod
    def get_backup_dir(cls):
        """
        Retourne le chemin du dossier de sauvegardes (Doc 3 §10).
        Conforme à l'architecture décrite dans Doc 10 §4.1.
        Crée le dossier s'il n'existe pas.
        """
        backup_dir = os.path.join(cls.get_data_dir(), "backups")
        os.makedirs(backup_dir, exist_ok=True)
        return backup_dir

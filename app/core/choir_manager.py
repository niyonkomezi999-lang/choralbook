from kivy.event import EventDispatcher
from kivy.properties import ObjectProperty
from app.core.app_config import AppConfig
from app.services.choir_service import ChoirService


class CurrentChoirManager(EventDispatcher):
    """
    Gestionnaire global de la chorale active.

    Fournit :
    - current_choir : la chorale active (None si aucune)
    - current_choir_id : l'identifiant de la chorale active
    - current_choir_uuid : l'UUID de la chorale active

    Notify les écouteurs lorsque la chorale active change,
    permettant aux autres écrans de se rafraîchir automatiquement.
    """

    current_choir = ObjectProperty(None, allownone=True)

    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(CurrentChoirManager, cls).__new__(cls, *args, **kwargs)
        return cls._instance

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.register_event_type("on_choir_changed")
        self._choir_service = ChoirService()
        self._user_id = None
        self._load_active_choir()

    def _load_active_choir(self):
        choir_uuid = AppConfig.get_active_choir_uuid()
        if choir_uuid:
            choir = self._choir_service.get_choir_by_uuid(choir_uuid)
            if choir:
                self.current_choir = choir
                return
            AppConfig.set_active_choir_uuid("")
        self.current_choir = None

    def set_choir(self, choir):
        self.current_choir = choir
        if choir:
            AppConfig.set_active_choir_uuid(choir.uuid)
        else:
            AppConfig.set_active_choir_uuid("")
        self.dispatch("on_choir_changed", choir)

    def set_choir_by_uuid(self, choir_uuid):
        choir = self._choir_service.get_choir_by_uuid(choir_uuid)
        if choir:
            self.set_choir(choir)
            return True
        AppConfig.set_active_choir_uuid("")
        self.set_choir(None)
        return False

    def get_active_choir_id(self):
        if self.current_choir:
            return self.current_choir.id
        return None

    def get_active_choir_uuid(self):
        if self.current_choir:
            return self.current_choir.uuid
        return None

    def list_user_choirs(self, user_id):
        self._user_id = user_id
        return self._choir_service.list_user_choirs(user_id)

    def create_choir(self, name, description=None, owner_id=None):
        choir = self._choir_service.create_choir(
            name=name,
            description=description,
            owner_id=owner_id,
        )
        return choir

    def on_choir_changed(self, choir):
        pass
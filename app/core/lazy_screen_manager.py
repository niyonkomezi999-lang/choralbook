import importlib
from kivy.properties import AliasProperty
from kivymd.uix.screenmanager import MDScreenManager


def make_screen_factory(module_path, class_name):
    """Returns a lazy factory that imports and instantiates a screen on first access."""
    def _factory(name):
        module = importlib.import_module(module_path)
        screen_cls = getattr(module, class_name)
        return screen_cls(name=name)
    return _factory


class LazyMDScreenManager(MDScreenManager):
    """MDScreenManager that defers importing and building screens until first navigation."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._lazy_factories = {}

    def register_lazy(self, name, factory):
        """Registers a screen factory to be invoked lazily on first get_screen/navigation."""
        self._lazy_factories[name] = factory

    def _get_screen_names(self):
        names = [s.name for s in self.screens]
        for name in self._lazy_factories:
            if name not in names:
                names.append(name)
        return names

    screen_names = AliasProperty(_get_screen_names, bind=("screens",))

    def has_screen(self, name):
        return super().has_screen(name) or name in self._lazy_factories

    def get_screen(self, name):
        if not super().has_screen(name) and name in self._lazy_factories:
            factory = self._lazy_factories[name]
            screen = factory(name)
            self._lazy_factories.pop(name, None)
            self.add_widget(screen)
            return screen
        return super().get_screen(name)

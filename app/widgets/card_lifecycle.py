from kivy.animation import Animation
from app.themes.theme_manager import ThemeManager


class ThemeBoundCardMixin:
    """
    Gère proprement l'abonnement à ThemeManager pour les cartes dynamiques :
    - s'abonne uniquement lorsque la carte est attachée à un parent ;
    - se désabonne automatiquement lorsqu'elle est détachée ;
    - expose dispose() pour casser les cycles KivyMD lors de clear_widgets().
    """

    _theme_bound = False

    def _bind_theme(self):
        if self._theme_bound:
            return
        ThemeManager().bind(theme_style=self._handle_theme_event)
        self._theme_bound = True

    def _unbind_theme(self):
        if not self._theme_bound:
            return
        ThemeManager().unbind(theme_style=self._handle_theme_event)
        self._theme_bound = False

    def _handle_theme_event(self, instance, value):
        self._apply_theme(value)

    def _apply_theme(self, theme_style):
        raise NotImplementedError

    def on_parent(self, instance, parent):
        parent_handler = getattr(super(), "on_parent", None)
        if callable(parent_handler):
            parent_handler(instance, parent)
        if parent is not None:
            self._bind_theme()
            self._apply_theme(getattr(ThemeManager(), "theme_style", "Light"))
        else:
            self._unbind_theme()

    def dispose(self):
        """Libère les bindings et les enfants pour permettre la collecte GC."""
        self._unbind_theme()
        Animation.cancel_all(self)
        self.clear_widgets()


def clear_layout_cards(layout):
    """Nettoie proprement les cartes d'un layout avant de le vider."""
    for child in list(layout.children):
        dispose_fn = getattr(child, "dispose", None)
        if callable(dispose_fn):
            dispose_fn()
    layout.clear_widgets()

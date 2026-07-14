from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.metrics import dp

class SongCard(MDCard):
    def __init__(self, song, on_click=None, **kwargs):
        super().__init__(**kwargs)
        self.song = song
        self.on_click_callback = on_click
        
        self.size_hint_y = None
        self.height = dp(80)
        self.padding = dp(12)
        self.radius = [dp(12), dp(12), dp(12), dp(12)]
        self.elevation = 2
        self.ripple_behavior = True
        
        # Main layout
        layout = BoxLayout(orientation="horizontal", spacing=dp(12))
        
        # 1. Number Badge
        badge_layout = AnchorLayout(size_hint_x=None, width=dp(50), anchor_x="center", anchor_y="center")
        num_str = f"{song.number:03d}" if isinstance(song.number, int) else str(song.number)
        number_label = MDLabel(
            text=num_str,
            font_style="H6",
            halign="center",
            theme_text_color="Primary"
        )
        badge_layout.add_widget(number_label)
        layout.add_widget(badge_layout)
        
        # 2. Text Details
        details_layout = BoxLayout(orientation="vertical", spacing=dp(4))
        title_label = MDLabel(
            text=song.title,
            font_style="Subtitle1",
            bold=True,
            halign="left"
        )
        category_label = MDLabel(
            text="General" if not hasattr(song, 'category_name') or not song.category_name else song.category_name,
            font_style="Caption",
            halign="left",
            theme_text_color="Secondary"
        )
        details_layout.add_widget(title_label)
        details_layout.add_widget(category_label)
        layout.add_widget(details_layout)
        
        self.add_widget(layout)

    def on_release(self):
        if self.on_click_callback:
            self.on_click_callback(self.song)

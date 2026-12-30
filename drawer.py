"""Side menu: search, new chat, library, routines and past chats."""
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

import automation
import chats
from ui_parts import CLAY, IVORY, MUTED, SLATE, SURFACE, IconButton, rounded


def words(text, size=15, color=IVORY, **kw):
    label = Label(text=text, font_size=sp(size), color=color, halign="left",
                  valign="middle", shorten=True, shorten_from="right", **kw)
    label.bind(size=lambda w, v: setattr(w, "text_size", v))
    return label


class Row(ButtonBehavior, BoxLayout):
    def __init__(self, text, action, icon=None, **kw):
        super().__init__(size_hint_y=None, height=dp(46), spacing=dp(10),
                         padding=(dp(8), 0), **kw)
        if icon:
            picture = IconButton(icon, 32, pos_hint={"center_y": 0.5})
            picture.bind(on_release=lambda *a: action())
            self.add_widget(picture)
        self.add_widget(words(text))
        self.bind(on_release=lambda *a: action())


class Drawer(ModalView):
    def __init__(self, ui, **kw):
        super().__init__(size_hint=(0.86, 1), pos_hint={"x": 0, "y": 0},
                         background="", background_color=SLATE,
                         overlay_color=(0, 0, 0, 0.6), **kw)
        self.ui = ui
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(6))
        top = BoxLayout(size_hint_y=None, height=dp(44))
        close = IconButton("close")
        close.bind(on_release=lambda *a: self.dismiss())
        top.add_widget(close)
        top.add_widget(words("BB", 24, bold=True))
        box.add_widget(top)
        self.search = TextInput(hint_text="Search", multiline=False,
                                size_hint_y=None, height=dp(44),
                                padding=[dp(12), dp(11)], background_normal="",
                                background_active="", background_color=SURFACE,
                                foreground_color=IVORY, cursor_color=CLAY,
                                hint_text_color=MUTED)
        self.search.bind(text=lambda w, t: self.show_chats())
        box.add_widget(self.search)
        box.add_widget(Row("New chat", self.new, "plus"))
        box.add_widget(Row("Your library", self.show_library, "file"))
        box.add_widget(Row("Routines", self.show_routines, "bolt"))
        self.heading = words("Chats", 13, MUTED, size_hint_y=None, height=dp(34))
        box.add_widget(self.heading)
        self.rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.rows.bind(minimum_height=self.rows.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(self.rows)
        box.add_widget(scroll)
        box.add_widget(words("Prajwal", 15, size_hint_y=None, height=dp(40)))
        self.add_widget(box)
        self.show_chats()

    def new(self):
        self.dismiss()
        self.ui.new_chat()

    def open_chat(self, chat_id):
        self.dismiss()
        self.ui.open_chat(chat_id)

    def _fill(self, heading, rows, empty):
        self.heading.text = heading
        self.rows.clear_widgets()
        for row in rows:
            self.rows.add_widget(row)
        if not rows:
            self.rows.add_widget(words(empty, 13, MUTED, size_hint_y=None, height=dp(40)))

    def show_chats(self):
        word = self.search.text
        found = chats.search(word) if word.strip() else chats.load()
        rows = []
        for chat in found:
            row = Row(chat["title"] or "Chat", lambda i=chat["id"]: self.open_chat(i))
            if chat["id"] == self.ui.chat_id:
                rounded(row, SURFACE)
            dots = IconButton("dots", 36, color=MUTED, pos_hint={"center_y": 0.5})
            dots.bind(on_release=lambda w, c=chat: self.options(c))
            row.add_widget(dots)
            rows.append(row)
        self._fill("Chats", rows, "No chats yet")

    def show_library(self):
        rows = [Row(" ".join(text.replace("```", " ").split()),
                    lambda i=chat_id: self.open_chat(i))
                for chat_id, text in chats.library()]
        self._fill("Your library", rows, "Code and long answers will appear here")

    def show_routines(self):
        def start(name):
            self.dismiss()
            self.ui.run(f"start {name}")

        rows = [Row(name, lambda n=name: start(n)) for name in automation.routines()]
        self._fill("Routines", rows, "Type: create routine NAME: step, step")

    def options(self, chat):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        name = TextInput(text=chat["title"], multiline=False,
                         size_hint_y=None, height=dp(44))
        box.add_widget(name)
        popup = Popup(title="Chat", content=box, size_hint=(0.86, None), height=dp(250))

        def rename():
            chats.rename(chat["id"], name.text)
            popup.dismiss()
            self.show_chats()

        def delete():
            chats.delete(chat["id"])
            popup.dismiss()
            if chat["id"] == self.ui.chat_id:
                self.ui.new_chat()
            self.show_chats()

        box.add_widget(Row("Save name", rename))
        box.add_widget(Row("Delete chat", delete))
        popup.open()

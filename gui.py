import datetime
import math
import re
import threading
import traceback

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.clipboard import Clipboard
from kivy.graphics import Color, Line, Point, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup

import bubble
import chats
import providers
from drawer import Drawer
from ui_parts import (CLAY, IVORY, SLATE, SURFACE, MUTED, FileCard, Globe,
                      IconButton, keyboard_height, save, share)
from bb_notify import register as register_notifier
from screen_recorder_control import is_recording
from settings import get_setting
import ai
import voice
from voice import speak_natural as speak, start_listening, start_always_listening, stop_always_listening

BG = SLATE
INK = IVORY
SOFT = MUTED
GLASS = (1, 1, 1, 0.06)
LINE = (1, 1, 1, 0.10)

Window.clearcolor = BG
Window.softinput_mode = ""  # BB moves itself above the keyboard

EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2300-\u27BF\u2B00-\u2BFF\uFE0F]+")
SECRET = re.compile(r"(?i)^((?:hey\s+)?(?:bb\b[\s,:]*)?set .*?(?:key|token|api) to ).+")


def panel(widget, fill=GLASS, line=LINE, radius=None):
    """Rounded glass background that follows the widget."""
    with widget.canvas.before:
        color = Color(*fill)
        rect = RoundedRectangle()
        Color(*line)
        edge = Line(width=1)

    def draw(*args):
        r = min(radius or dp(99), widget.height / 2)
        rect.pos, rect.size, rect.radius = widget.pos, widget.size, [r]
        edge.rounded_rectangle = (*widget.pos, *widget.size, r)

    widget.bind(pos=draw, size=draw)
    return color


def text_label(text="", size=12, color=SOFT, halign="left", **kw):
    label = Label(text=text, font_size=sp(size), color=color, halign=halign,
                  valign="middle", **kw)
    label.bind(size=lambda w, s: setattr(w, "text_size", s))
    return label


class Pill(Button):
    def __init__(self, **kw):
        super().__init__(background_normal="", background_down="",
                         background_color=(0, 0, 0, 0), color=INK,
                         font_size=sp(13), **kw)
        self.selected = False
        self.fill = panel(self)
        self.bind(state=lambda *a: self._paint())

    def select(self, on):
        self.selected = on
        self._paint()

    def _paint(self):
        on = self.selected or self.state == "down"
        self.fill.rgba = CLAY if on else GLASS


class PasteInput(TextInput):
    """A long paste becomes a file card instead of filling the text box."""
    on_long_paste = None

    def insert_text(self, substring, from_undo=False):
        if (self.on_long_paste and not from_undo
                and (len(substring) > 400 or substring.count("\n") >= 5)):
            self.on_long_paste(substring)
            return
        super().insert_text(substring, from_undo=from_undo)


class BBUI(BoxLayout):
    def __init__(self, callback, **kwargs):
        super().__init__(orientation="vertical", padding=dp(16), spacing=dp(10), **kwargs)
        self.callback = callback
        self._wake_on = False
        self._busy = False
        self._talk = False
        self._silent = 0
        self._listening = False
        self._torch_on = False
        self._idle_event = None
        self._typing = None
        self.attachments = []
        self._last = None
        self._keyboard = 0
        self.chat_id = None

        header = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        menu = IconButton("menu")
        menu.bind(on_release=lambda *a: Drawer(self).open())
        header.add_widget(menu)
        header.add_widget(text_label("BB", 18, INK, bold=True,
                                     size_hint_x=None, width=dp(34)))
        self.status = text_label("Ready", 13, SOFT, "right", shorten=True)
        header.add_widget(self.status)
        new = IconButton("plus")
        new.bind(on_release=lambda *a: self.new_chat())
        header.add_widget(new)
        send_all = IconButton("share")
        send_all.bind(on_release=self._share_chat)
        header.add_widget(send_all)
        self.add_widget(header)

        self.orb = Globe(size_hint_y=0.36)
        self.orb.bind(on_touch_down=self._interrupt)
        self.add_widget(self.orb)

        self.log = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10))
        self.log.bind(minimum_height=self.log.setter("height"))
        self.hello = text_label("What can I do for you?", 22, INK, "center",
                                size_hint_y=None, height=dp(48))
        self.log.add_widget(self.hello)
        self.scroll = ScrollView(do_scroll_x=False, size_hint_y=0.5)
        self.scroll.add_widget(self.log)
        self.add_widget(self.scroll)

        chips = BoxLayout(size_hint=(None, None), height=dp(38), spacing=dp(8))
        chips.bind(minimum_width=chips.setter("width"))
        self.wake_tile = self._chip(chips, "Wake", self.toggle_wake)
        self.record_tile = self._chip(chips, "Record", self.toggle_record)
        self._chip(chips, "Camera", lambda *a: self.run("take a photo"))
        self._chip(chips, "Torch", self.toggle_torch)
        for name, command in (("Time", "time"), ("Date", "date"),
                              ("Weather", "weather"), ("Memory", "what do you remember")):
            self._chip(chips, name, lambda *a, c=command: self.run(c))
        strip = ScrollView(do_scroll_y=False, size_hint_y=None, height=dp(38),
                           bar_width=0)
        strip.add_widget(chips)
        self.strip = strip
        self.add_widget(strip)

        bar = BoxLayout(orientation="vertical", size_hint_y=None,
                        padding=dp(8), spacing=dp(4))
        bar.bind(minimum_height=bar.setter("height"))
        panel(bar, SURFACE, LINE, dp(26))
        self.cards = BoxLayout(size_hint=(None, None), height=dp(60), spacing=dp(8))
        self.cards.bind(minimum_width=self.cards.setter("width"))
        self.preview = ScrollView(do_scroll_y=False, size_hint_y=None, height=0,
                                  bar_width=0)
        self.preview.add_widget(self.cards)
        bar.add_widget(self.preview)
        self.input = PasteInput(hint_text="Ask anything", multiline=True,
                                size_hint_y=None, height=dp(44),
                                font_size=sp(16), padding=[dp(8), dp(11)],
                                background_normal="", background_active="",
                                background_color=(0, 0, 0, 0),
                                foreground_color=INK, cursor_color=CLAY,
                                hint_text_color=SOFT)
        self.input.on_long_paste = self._pasted
        self.input.bind(text=self._paint_send,
                        minimum_height=lambda w, h: setattr(
                            w, "height", max(dp(44), min(h, dp(130)))))
        bar.add_widget(self.input)
        tools = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        plus = IconButton("plus")
        plus.bind(on_release=self.attach)
        tools.add_widget(plus)
        tools.add_widget(Widget())
        self.talk_tile = IconButton("wave")
        self.talk_tile.bind(on_release=self.toggle_talk)
        tools.add_widget(self.talk_tile)
        self.voice_tile = IconButton("mic")
        self.voice_tile.bind(on_release=self.voice_mode)
        tools.add_widget(self.voice_tile)
        self.send_button = IconButton("up", fill=CLAY)
        self.send_button.bind(on_release=self.send)
        tools.add_widget(self.send_button)
        bar.add_widget(tools)
        self.add_widget(bar)
        footer = BoxLayout(size_hint_y=None, height=dp(22))
        footer.add_widget(text_label("BB can make mistakes.", 11, SOFT))
        self.model_chip = text_label("", 13, INK, "right", shorten=True)
        self.model_chip.bind(on_touch_down=self._model_touch)
        footer.add_widget(self.model_chip)
        self.add_widget(footer)
        self._show_model()
        self._paint_send()
        Clock.schedule_interval(self._follow_keyboard, 0.15)

        register_notifier(self._on_async_notify)
        self._away, self._asked_overlay = False, False
        app = App.get_running_app()
        if app:
            app.bind(on_pause=self._left, on_resume=self._back)
        Clock.schedule_once(self._auto_wake, 1.5)

    def _auto_wake(self, dt):
        """Ask for mic and camera once, then listen without any tap."""
        try:
            from android.permissions import Permission, check_permission, request_permissions
        except ImportError:
            return
        wanted = [Permission.RECORD_AUDIO, Permission.CAMERA]
        if all(check_permission(p) for p in wanted):
            self._wake_start()
            return

        def answered(permissions, results):
            if check_permission(Permission.RECORD_AUDIO):
                Clock.schedule_once(lambda dt: self._wake_start(), 0.5)

        request_permissions(wanted, answered)

    def _wake_start(self):
        if not self._wake_on and not self._talk:
            self.toggle_wake()

    def _left(self, *args):
        self._away = True

    def _back(self, *args):
        self._away = False
        if self._wake_on:
            bubble.start()

    def _start_bubble(self):
        if bubble.allowed():
            bubble.start()
        elif not self._asked_overlay:
            self._asked_overlay = True
            from screen_recorder_control import request_overlay_permission
            self._say("BB", "Allow BB to display over other apps, then come back.")
            request_overlay_permission()

    def _background_command(self, command):
        """The screen is paused: answer in the bubble, fill the chat on return."""
        command = command or ""
        try:
            reply = self.callback(command) if command else "Yes, Boss?"
        except Exception as e:
            reply = f"That failed: {e}"
        shown = SECRET.sub(r"\1••••", command)
        bubble.show((f"You: {shown}\n" if command else "") + f"BB: {reply}")
        if get_setting("voice_enabled") and reply != "Let me think..." and "```" not in reply:
            speak(reply)

        def keep(dt):
            if shown:
                self._say("You", shown)
            self._say("BB", reply)

        Clock.schedule_once(keep, 0)

    def _chip(self, parent, text, action):
        chip = Pill(text=text, size_hint_x=None, width=dp(74))
        chip.bind(on_release=action)
        parent.add_widget(chip)
        return chip

    def _say(self, who, text, typed=False, replay=False):
        clean = EMOJI.sub("", str(text)).strip()
        if self.hello.parent:
            self.log.remove_widget(self.hello)
        if self._typing:  # finish the previous reply first
            self._typing()
        mine = who != "BB"
        label = Label(font_size=sp(14), color=INK,
                      size_hint=(None, None), padding=(dp(14), dp(10)),
                      halign="left", valign="top")
        panel(label, SURFACE if mine else GLASS, LINE, dp(18))
        row = AnchorLayout(anchor_x="right" if mine else "left", size_hint_y=None)

        def fit(*args):
            limit = max(dp(120), self.scroll.width * 0.85)
            shown, label.text, label.text_size = label.text, clean, (None, None)
            label.texture_update()
            if label.texture_size[0] > limit:
                label.text_size = (limit, None)
                label.texture_update()
            label.size = label.texture_size
            row.height = label.height
            label.text = shown
            label.text_size = label.size  # keeps typing left-aligned

        label.text = clean
        fit()
        row.bind(width=fit)

        def hold(widget, touch):
            if widget.collide_point(*touch.pos):
                Clock.schedule_once(lambda dt: self._copy(touch, clean), 0.6)

        label.bind(on_touch_down=hold)
        row.add_widget(label)
        self.log.add_widget(row)
        if not replay and (mine or typed) and clean != "Let me think...":
            try:
                self.chat_id = chats.add(self.chat_id, who, clean)
            except OSError as e:
                print("chat not saved:", e)
        if replay and not mine:
            self._actions(clean)
        if not mine:
            self.orb.size_hint_y = 0.24
        if typed:
            if not mine and clean != "Let me think...":
                self._actions(clean)
            self._type(label, clean)
        Clock.schedule_once(self._to_bottom, 0.05)

    def _actions(self, text):
        """Copy, read aloud, try again, share and download."""
        row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(4))
        question = self._last
        items = [("copy", lambda: self._copy_text(text)),
                 ("speak", lambda: speak(text))]
        if question:
            items.append(("retry", lambda: self.run(question)))
        items.append(("share", lambda: self._share(text)))
        if "```" in text or len(text) > 600:
            items.append(("download", lambda: self._download(text)))
        for icon, action in items:
            button = IconButton(icon, 34, color=SOFT)
            button.bind(on_release=lambda w, a=action: a())
            row.add_widget(button)
        row.add_widget(Widget())
        self.log.add_widget(row)

    def _copy_text(self, text):
        Clipboard.copy(text)
        self.status.text = "Copied"

    def _share(self, text):
        try:
            share(text)
        except Exception as e:
            self.status.text = "Couldn't share"
            print("share failed:", e)

    def _download(self, text):
        try:
            self.status.text = f"Saved to Downloads: {save(text)}"
        except Exception as e:
            self.status.text = "Couldn't save"
            print("save failed:", e)

    def _show_model(self):
        current = providers.active()
        self.model_chip.text = current[1] if current else "Choose model"

    def new_chat(self):
        if self._busy:
            self.status.text = "Wait for BB to finish"
            return
        if self._typing:
            self._typing()
        voice.stop_speaking()
        ai.clear_history()
        self.chat_id, self._last = None, None
        self.log.clear_widgets()
        self.log.add_widget(self.hello)
        self._set_attachments([])
        if not self._keyboard:
            self.orb.size_hint_y = 0.36
        self.scroll.scroll_y = 1

    def open_chat(self, chat_id):
        chat = chats.get(chat_id)
        if not chat or self._busy:
            return
        self.new_chat()
        self.chat_id = chat_id
        question = None
        for who, text in chat["messages"]:
            if who != "BB":
                question = text
            elif question:  # so BB remembers what was said
                ai.HISTORY.extend([{"role": "user", "content": question},
                                   {"role": "assistant", "content": text}])
                question = None
            self._say(who, text, replay=True)
        del ai.HISTORY[:-ai.MAX_TURNS]

    def _share_chat(self, *args):
        chat = chats.get(self.chat_id)
        if not chat:
            self.status.text = "Nothing to share yet"
            return
        self._share("\n\n".join(f"{who}: {text}" for who, text in chat["messages"]))

    def _model_touch(self, label, touch):
        if label.collide_point(*touch.pos):
            self.pick_model()
            return True

    def _follow_keyboard(self, dt):
        """Keep the message box just above the keyboard."""
        try:
            height = keyboard_height()
        except Exception:
            height = Window.keyboard_height
        if height == self._keyboard:
            return
        self._keyboard = height
        self.padding = [dp(16), dp(16), dp(16), dp(16) + height]
        if height:  # make room: hide the globe and the shortcut chips
            self.orb.size_hint_y, self.orb.height, self.orb.opacity = None, 0, 0
            self.strip.height = 0
        else:
            self.orb.opacity = 1
            self.orb.size_hint_y = 0.36 if self.hello.parent else 0.24
            self.strip.height = dp(38)
        Clock.schedule_once(self._to_bottom, 0.1)

    def _paint_send(self, *args):
        ready = self.input.text.strip() or self.attachments
        for button, show in ((self.send_button, bool(ready)),
                             (self.talk_tile, not ready or self._talk)):
            button.width = dp(40) if show else 0
            button.opacity = 1 if show else 0
            button.disabled = not show

    def _set_attachments(self, files):
        self.attachments = list(files)
        self.cards.clear_widgets()
        for i, file in enumerate(self.attachments):
            self.cards.add_widget(FileCard(file, lambda i=i: self._remove_file(i)))
        self.preview.height = dp(60) if self.attachments else 0
        self._paint_send()

    def _remove_file(self, index):
        self._set_attachments(f for i, f in enumerate(self.attachments) if i != index)

    def _pasted(self, text):
        data = text.encode("utf-8")
        name = f"Pasted text {len(self.attachments) + 1}"
        self._set_attachments(self.attachments + [("text/plain", data, True, name)])

    def _type(self, label, text):
        shown = [0]

        def done():
            event.cancel()
            label.text = text
            self._typing = None

        def step(dt):
            shown[0] += 3
            label.text = text[:shown[0]]
            if shown[0] >= len(text):
                done()

        label.text = ""
        event = Clock.schedule_interval(step, 1 / 30)
        self._typing = done

    def _to_bottom(self, *args):
        if self.log.height > self.scroll.height:
            self.scroll.scroll_y = 0

    def _set_state(self, state, label):
        if self._idle_event:
            self._idle_event.cancel()
        self.orb.state = state
        self.status.text = label
        self.voice_tile.select(state == "listening" and not self._wake_on)

    def _rest(self, *args):
        self._set_state("idle", "Recording" if is_recording()
                        else "Wake mode on" if self._wake_on else "Ready")
        self.record_tile.select(is_recording())

    def run(self, command, who="You"):
        if not command or self._busy:
            return
        self._busy = True
        self._last = None if SECRET.match(command) else command
        self._say(who, SECRET.sub(r"\1••••", command))
        self._set_state("thinking", "Thinking")
        # short delay so the thinking state is drawn before the work starts
        Clock.schedule_once(lambda dt: self._finish(command), 0.4)

    def _finish(self, command):
        try:
            reply = self.callback(command)
        except Exception:
            reply = "ERROR:\n" + traceback.format_exc()
        self._busy = False
        self._say("BB", reply, typed=True)
        seconds = 0.5
        if get_setting("voice_enabled") and reply != "Let me think..." and "```" not in reply:
            problem = speak(reply)
            if problem:
                self._say("BB", problem)
            else:
                seconds = min(8, max(1.5, len(str(reply)) / 14))
        self._set_state("speaking", "Speaking")
        self._idle_event = Clock.schedule_once(self._rest, seconds)

    def _copy(self, touch, text):
        moved = abs(touch.x - touch.ox) + abs(touch.y - touch.oy)
        if touch.time_end == -1 and moved < dp(20):  # finger still held
            Clipboard.copy(text)
            self.status.text = "Copied"

    def pick_model(self, *args):
        """Popup: tap a company, then tap one of its models."""
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        search = TextInput(hint_text="Search models", multiline=False,
                           size_hint_y=None, height=dp(42))
        rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        rows.bind(minimum_height=rows.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(rows)
        box.add_widget(search)
        box.add_widget(scroll)
        current = providers.active()
        popup = Popup(title="Using: " + (" / ".join(current) if current else "nothing"),
                      content=box, size_hint=(0.94, 0.85))
        found = {"name": None, "models": []}

        def row(text, action):
            pill = Pill(text=text, size_hint_y=None, height=dp(44),
                        shorten=True, halign="center")
            pill.bind(width=lambda w, v: setattr(w, "text_size", (v - dp(16), None)))
            pill.bind(on_release=action)
            rows.add_widget(pill)

        def choose(model):
            providers.select(found["name"], model)
            popup.dismiss()
            self._show_model()
            self._say("BB", f"Now using {found['name']}: {model}")

        def show_models(*a):
            if not found["name"]:
                return
            rows.clear_widgets()
            word = search.text.strip().lower()
            matches = [m for m in found["models"] if word in m.lower()]
            for model in matches[:60]:
                row(model, lambda w, m=model: choose(m))
            if not matches:
                row("No match", lambda w: None)

        def load(name):
            rows.clear_widgets()
            row("Loading...", lambda w: None)

            def work():
                try:
                    models, error = providers.list_models(name), None
                except Exception as e:
                    models, error = [], str(e)

                def show(dt):
                    found.update(name=name, models=models)
                    show_models()
                    if error:
                        rows.clear_widgets()
                        row(f"Failed: {error}", lambda w: popup.dismiss())
                Clock.schedule_once(show, 0)

            threading.Thread(target=work, daemon=True).start()

        search.bind(text=show_models)
        names = [n for n in providers.PROVIDERS if providers.has_key(n)]
        for name in names:
            row(name.title(), lambda w, n=name: load(n))
        if not names:
            row("No keys yet. Type: set groq api to YOUR_KEY", lambda w: popup.dismiss())
        popup.open()

    def attach(self, *args):
        from attach import pick

        def done(files, message):
            def show(dt):
                if files:
                    self._set_attachments(self.attachments + files)
                if message:
                    self._say("BB", message)
            Clock.schedule_once(show, 0)

        pick(done)

    def _send_file(self, question):
        from attach import ask
        files = self.attachments
        self._set_attachments([])
        self._busy = True
        self._last = None
        if self.hello.parent:
            self.log.remove_widget(self.hello)
        for file in files:
            card = AnchorLayout(anchor_x="right", size_hint_y=None, height=dp(60))
            card.add_widget(FileCard(file))
            self.log.add_widget(card)
        self._say("You", question)
        self._set_state("thinking", "Thinking")

        def show(reply):
            self._busy = False
            self._say("BB", reply, typed=True)
            self._rest()
            if get_setting("voice_enabled"):
                speak(reply)

        def work():
            reply = ask(files, question)
            Clock.schedule_once(lambda dt: show(reply), 0)

        threading.Thread(target=work, daemon=True).start()

    def send(self, *args):
        text = self.input.text.strip()
        if self.attachments and not self._busy:
            self.input.text = ""
            self._send_file(text or "Check these files.")
        elif text and not self._busy:
            self.input.text = ""
            self.run(text)

    def toggle_record(self, *args):
        self.run("stop recording" if is_recording() else "start recording")

    def toggle_torch(self, button):
        if self._busy:
            return
        self._torch_on = not self._torch_on
        button.select(self._torch_on)
        self.run("torch on" if self._torch_on else "torch off")

    def voice_mode(self, *args):
        if self._wake_on:  # only one recognizer can use the mic
            stop_always_listening()
            self._resume_wake = True
        self._set_state("listening", "Listening")
        start_listening(self._on_voice_result)

    def _on_voice_result(self, text, error):
        def update(dt):
            self._listening = False
            self._rest()
            if getattr(self, "_resume_wake", False):
                self._resume_wake = False
                Clock.schedule_once(lambda dt: self._wake_on and start_always_listening(
                    self._on_wake_command, self._on_wake_state), 1)
            if self._talk:
                self._silent = 0 if text else self._silent + 1
                if self._silent >= 2 or (text and text.lower().strip() in
                                         ("stop", "stop conversation", "that's all")):
                    self._end_talk()
                    return
            if error and not self._talk:
                self._say("BB", error)
            elif text:
                self.run(text, "You")
        Clock.schedule_once(update, 0)

    def toggle_talk(self, *args):
        """Hands-free: listen, answer, listen again."""
        if self._talk:
            voice.stop_speaking()
            self._end_talk()
            return
        if self._wake_on:
            self.toggle_wake()
        self._talk, self._silent, self._listening = True, 0, False
        self.talk_tile.select(True)
        self._talk_event = Clock.schedule_interval(self._talk_tick, 0.7)

    def _end_talk(self):
        if self._talk:
            self._talk = False
            self._talk_event.cancel()
            self.talk_tile.select(False)
            self._say("BB", "Talk mode off.")
            Clock.schedule_once(lambda dt: self._wake_start(), 1)

    def _talk_tick(self, dt):
        # wait until BB has finished thinking and speaking
        if not (self._busy or self._listening or ai.pending[0]
                or voice.busy[0] or voice.is_speaking()):
            self._listening = True
            self.voice_mode()

    def _interrupt(self, orb, touch):
        if orb.collide_point(*touch.pos):
            voice.stop_speaking()
            self._rest()

    def toggle_wake(self, *args):
        self._wake_on = not self._wake_on
        self.wake_tile.select(self._wake_on)
        if self._wake_on:
            self._say("BB", "Wake mode on. Just say 'BB'.")
            Window.allow_screensaver = False
            self._start_bubble()
            start_always_listening(self._on_wake_command, self._on_wake_state)
        else:
            stop_always_listening()
            self._say("BB", "Wake mode off.")
            bubble.stop()
        self._rest()

    def _on_wake_state(self, state):
        if self._away:
            return

        def update(dt):
            if self._wake_on and not self._busy and state == "listening":
                self._set_state("listening", "Say 'BB'")
        Clock.schedule_once(update, 0)

    def _on_wake_command(self, command):
        if self._away:  # Kivy's clock is stopped, so work right here
            self._background_command(command)
            return

        def act(dt):
            if command:
                self.run(command, "You")
                return
            self._say("BB", "Yes, Boss?")
            if get_setting("voice_enabled"):
                speak("Yes, Boss?")

        Clock.schedule_once(act, 0)

    def _on_async_notify(self, msg):
        away = self._away
        if away:
            bubble.show(f"BB: {msg}")
            if get_setting("voice_enabled") and "```" not in msg:
                speak(msg)

        def update(dt):
            self._say("BB", msg, typed=True)
            self._rest()
            if not away and get_setting("voice_enabled") and "```" not in msg:
                speak(msg)
        Clock.schedule_once(update, 0)

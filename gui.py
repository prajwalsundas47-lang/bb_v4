import datetime
import math
import re
import threading
import traceback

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

import providers
from bb_notify import register as register_notifier
from screen_recorder_control import is_recording
from settings import get_setting
import ai
import voice
from voice import speak_natural as speak, start_listening, start_always_listening, stop_always_listening

BG = (0.035, 0.043, 0.114, 1)
INK = (0.925, 0.933, 1, 1)
SOFT = (0.608, 0.635, 0.8, 1)
GLASS = (1, 1, 1, 0.06)
LINE = (0.627, 0.667, 1, 0.18)
VIOLET = (0.561, 0.482, 1, 1)
CYAN = (0.31, 0.89, 1, 1)

Window.clearcolor = BG
Window.softinput_mode = "below_target"

EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2300-\u27BF\u2B00-\u2BFF\uFE0F]+")
SECRET = re.compile(r"(?i)^(set .*?(?:key|token|api) to ).+")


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
        self.fill.rgba = (*VIOLET[:3], 0.55) if on else GLASS


class Orb(Widget):
    """Particle sphere. Its speed and ripple show what BB is doing."""
    MODES = {"idle": (0.5, 0.05), "listening": (1.2, 0.18),
             "thinking": (3.5, 0.08), "speaking": (1.8, 0.13)}
    N = 360

    def __init__(self, **kw):
        super().__init__(**kw)
        self.state, self.t, self.speed, self.amp = "idle", 0.0, 0.5, 0.05
        self.pts = []
        for i in range(self.N):
            y = 1 - 2 * (i + 0.5) / self.N
            r, a = math.sqrt(1 - y * y), i * 2.39996
            self.pts.append((math.cos(a) * r, y, math.sin(a) * r))
        Clock.schedule_interval(self._tick, 1 / 30)

    def _tick(self, dt):
        speed, amp = self.MODES[self.state]
        self.speed += (speed - self.speed) * 0.08
        self.amp += (amp - self.amp) * 0.08
        self.t += dt * 0.6 * self.speed
        t = self.t
        radius = min(self.width, self.height) * 0.36
        cx, cy = self.center
        groups = {}
        for px, py, pz in self.pts:
            k = 1 + self.amp * math.sin(py * 6 + t * 6) * math.cos(px * 4 + t * 3)
            x = px * math.cos(t) + pz * math.sin(t)
            z = pz * math.cos(t) - px * math.sin(t)
            key = (py > 0, min(3, int((z + 1) * 2)))
            groups.setdefault(key, []).extend(
                (cx + x * radius * k, cy - py * radius * k))
        self.canvas.clear()
        with self.canvas:
            for (low, depth), points in groups.items():
                Color(*(CYAN if low else VIOLET)[:3], 0.3 + 0.23 * depth)
                Point(points=points, pointsize=dp(0.6 + 0.3 * depth))
            Color(*CYAN[:3], 0.45)
            for i, tilt in enumerate((0.4, -0.4)):
                start = t * 2 + i * 3
                line = []
                for s in range(33):
                    a = start + s * 4.2 / 32
                    x = math.cos(a) * radius * 1.35
                    y = math.sin(a) * radius * 0.35
                    line += [cx + x * math.cos(tilt) - y * math.sin(tilt),
                             cy + x * math.sin(tilt) + y * math.cos(tilt)]
                Line(points=line, width=1)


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
        self.attachment = None

        header = BoxLayout(size_hint_y=None, height=dp(28))
        header.add_widget(text_label("BB", 18, INK, bold=True))
        self.status = text_label("Ready", 13, SOFT, "right")
        header.add_widget(self.status)
        self.add_widget(header)

        self.orb = Orb(size_hint_y=0.36)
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
        self._chip(chips, "Model", self.pick_model)
        self.talk_tile = self._chip(chips, "Talk", self.toggle_talk)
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
        self.add_widget(strip)

        bar = BoxLayout(size_hint_y=None, height=dp(56), padding=dp(6), spacing=dp(6))
        panel(bar)
        self.input = TextInput(hint_text="Ask anything", multiline=False,
                               font_size=sp(16), padding=[dp(12), dp(11)],
                               background_normal="", background_active="",
                               background_color=(0, 0, 0, 0),
                               foreground_color=INK, cursor_color=CYAN,
                               hint_text_color=SOFT)
        self.input.bind(on_text_validate=self.send)
        plus = self._chip(bar, "+", self.attach)
        plus.width = dp(44)
        bar.add_widget(self.input)
        self.voice_tile = self._chip(bar, "Voice", self.voice_mode)
        self._chip(bar, "Send", self.send)
        self.add_widget(bar)

        register_notifier(self._on_async_notify)

    def _chip(self, parent, text, action):
        chip = Pill(text=text, size_hint_x=None, width=dp(74))
        chip.bind(on_release=action)
        parent.add_widget(chip)
        return chip

    def _say(self, who, text, typed=False):
        clean = EMOJI.sub("", str(text)).strip()
        if self.hello.parent:
            self.log.remove_widget(self.hello)
        if self._typing:  # finish the previous reply first
            self._typing()
        mine = who != "BB"
        label = Label(font_size=sp(14), color=BG if mine else INK,
                      size_hint=(None, None), padding=(dp(14), dp(10)),
                      halign="left", valign="top")
        panel(label, VIOLET if mine else GLASS, LINE, dp(18))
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
        if typed:
            self._type(label, clean)
        Clock.schedule_once(self._to_bottom, 0.05)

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

        def done(file, message):
            def show(dt):
                self.attachment = file
                self._say("BB", message)
            Clock.schedule_once(show, 0)

        pick(done)

    def _send_file(self, question):
        from attach import ask
        file, self.attachment = self.attachment, None
        self._busy = True
        self._say("You", question)
        self._set_state("thinking", "Thinking")

        def show(reply):
            self._busy = False
            self._say("BB", reply, typed=True)
            self._rest()
            if get_setting("voice_enabled"):
                speak(reply)

        def work():
            reply = ask(file, question)
            Clock.schedule_once(lambda dt: show(reply), 0)

        threading.Thread(target=work, daemon=True).start()

    def send(self, *args):
        text = self.input.text.strip()
        if self.attachment and not self._busy:
            self.input.text = ""
            self._send_file(text or "Describe this file.")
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
        self._set_state("listening", "Listening")
        start_listening(self._on_voice_result)

    def _on_voice_result(self, text, error):
        def update(dt):
            self._listening = False
            self._rest()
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
            self._say("BB", "Wake mode on. Say 'Hey BB' any time.")
            start_always_listening(self._on_wake_command, self._on_wake_state)
        else:
            stop_always_listening()
            self._say("BB", "Wake mode off.")
        self._rest()

    def _on_wake_state(self, state):
        def update(dt):
            if self._wake_on and not self._busy and state == "listening":
                self._set_state("listening", "Say 'Hey BB'")
        Clock.schedule_once(update, 0)

    def _on_wake_command(self, command):
        Clock.schedule_once(lambda dt: self.run(command, "You"), 0)

    def _on_async_notify(self, msg):
        def update(dt):
            self._say("BB", msg, typed=True)
            self._rest()
            if get_setting("voice_enabled") and "```" not in msg:
                speak(msg)
        Clock.schedule_once(update, 0)

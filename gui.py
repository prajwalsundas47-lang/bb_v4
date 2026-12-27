import datetime
import math
import re
import traceback

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup

from bb_notify import register as register_notifier
from screen_recorder_control import is_recording
from settings import get_setting
from voice import speak, start_listening, start_always_listening, stop_always_listening

IVORY = (0.980, 0.976, 0.961, 1)
IVORY_DARK = (0.910, 0.902, 0.863, 1)
SLATE = (0.078, 0.078, 0.075, 1)
MUTED = (0.45, 0.44, 0.41, 1)
CLAY = (0.851, 0.467, 0.341, 1)
CLEAR = (0, 0, 0, 0)

Window.clearcolor = IVORY
# Slides the screen up so the keyboard never covers the text box
Window.softinput_mode = "below_target"

EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2300-\u27BF\u2B00-\u2BFF\uFE0F]+")
SECRET = re.compile(r"(?i)^(set \S*(?:key|token) to ).+")


def text_label(text="", size=12, color=SLATE, halign="left", **kw):
    label = Label(text=text, font_size=sp(size), color=color, halign=halign,
                  valign="middle", **kw)
    label.bind(size=lambda w, s: setattr(w, "text_size", s))
    return label


class Tile(Button):
    """Thin outlined box that fills with slate when selected."""

    def __init__(self, outline=True, **kw):
        super().__init__(background_normal="", background_down="",
                         background_color=CLEAR, color=SLATE, font_size=sp(13),
                         halign="left", valign="middle", **kw)
        self.outline = outline
        self.selected = False
        self.padding = [dp(10), dp(4)]
        self.bind(size=self._draw, pos=self._draw, state=self._draw)
        self.bind(size=lambda w, s: setattr(w, "text_size", s))

    def select(self, on):
        self.selected = on
        self._draw()

    def _draw(self, *args):
        on = self.selected or self.state == "down"
        self.background_color = SLATE if on else CLEAR
        self.color = IVORY if on else SLATE
        self.canvas.after.clear()
        if self.outline:
            with self.canvas.after:
                Color(*(CLAY if on else SLATE))
                Line(rectangle=(self.x, self.y, self.width, self.height), width=1)


class Cube(Widget):
    """Wireframe cube on a turning ring. Its motion shows what BB is doing."""
    SPEED = {"idle": 14, "listening": 45, "thinking": 220, "speaking": 60}

    def __init__(self, on_angle, **kw):
        super().__init__(**kw)
        self.state, self.angle, self.t = "idle", 35.0, 0.0
        self.on_angle = on_angle
        Clock.schedule_interval(self._tick, 1 / 30)

    def _tick(self, dt):
        self.t += dt
        self.angle = (self.angle + self.SPEED[self.state] * dt) % 360
        self.on_angle(int(self.angle))
        self._draw()

    def _draw(self):
        pulse = {"listening": 0.10 * math.sin(self.t * 9),
                 "speaking": 0.07 * math.sin(self.t * 15)}.get(self.state, 0)
        size = min(self.width, self.height) * 0.25 * (1 + pulse)
        cx, cy = self.center_x, self.center_y + self.height * 0.08
        a = math.radians(self.angle)
        tilt = math.radians(32)
        points = []
        for x in (-1, 1):
            for y in (-1, 1):
                for z in (-1, 1):
                    rx = x * math.cos(a) + z * math.sin(a)
                    rz = z * math.cos(a) - x * math.sin(a)
                    ry = y * math.cos(tilt) - rz * math.sin(tilt)
                    depth = y * math.sin(tilt) + rz * math.cos(tilt)
                    points.append((cx + rx * size, cy + ry * size, depth))
        back = min(range(8), key=lambda i: points[i][2])
        active = self.state != "idle" or is_recording()
        rw, rh = size * 3.8, size * 1.3
        ring = (cx - rw / 2, cy - size * 1.5 - rh / 2, rw, rh)

        self.canvas.clear()
        with self.canvas:
            for i in range(4, 0, -1):  # soft shadow
                Color(0.08, 0.08, 0.07, 0.035)
                w, h = size * i * 0.6, size * i * 0.18
                Ellipse(pos=(cx - w / 2, cy - size * 1.6 - h / 2), size=(w, h))
            Color(*SLATE[:3], 0.5)
            Line(ellipse=ring, width=1)
            Color(*(CLAY if active else SLATE))
            start = self.angle
            Line(ellipse=ring + (start, start + (90 if active else 40)), width=dp(2))
            for i in range(8):
                for bit in (1, 2, 4):
                    j = i ^ bit
                    if j > i:
                        hidden = back in (i, j)
                        Color(*SLATE[:3], 0.22 if hidden else 1)
                        Line(points=points[i][:2] + points[j][:2],
                             width=1 if hidden else dp(1.3))


class BBUI(BoxLayout):
    def __init__(self, callback, **kwargs):
        super().__init__(orientation="vertical", padding=dp(16), spacing=dp(10), **kwargs)
        self.callback = callback
        self._wake_on = False
        self._busy = False
        self._idle_event = None

        texture = Texture.create(size=(1, 2), colorfmt="rgba")
        pixels = bytes(int(v * 255) for c in (IVORY_DARK, IVORY) for v in c)
        texture.blit_buffer(pixels, colorfmt="rgba", bufferfmt="ubyte")
        texture.mag_filter = "linear"
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self._bg = Rectangle(texture=texture)
        self.bind(pos=self._update_bg, size=self._update_bg)

        now = datetime.datetime.now()
        header = BoxLayout(size_hint_y=None, height=dp(24))
        self.date_label = text_label(now.strftime("%a  ——  %d %B"), 13)
        header.add_widget(self.date_label)
        header.add_widget(text_label(now.strftime("%Y"), 13, halign="right",
                                     size_hint_x=0.3))
        self.add_widget(header)

        # Tools on the left, cube in the middle
        stage = BoxLayout(size_hint_y=0.42, spacing=dp(6))
        tools = BoxLayout(orientation="vertical", size_hint_x=0.34, spacing=dp(4))
        tools.add_widget(text_label("Tools", 11, MUTED))
        self.voice_tile = self._tile(tools, "Voice", self.voice_mode)
        self.wake_tile = self._tile(tools, "Wake", self.toggle_wake)
        self.record_tile = self._tile(tools, "Record", self.toggle_record)
        self._tile(tools, "Camera", lambda *a: self.run("take a photo"))
        self._tile(tools, "Torch", self.toggle_torch)
        self._torch_on = False
        stage.add_widget(tools)

        middle = BoxLayout(orientation="vertical")
        self.degrees = text_label("35°", 26, halign="center", size_hint_y=None, height=dp(34))
        self.status = text_label("Ready", 11, MUTED, "center",
                                 size_hint_y=None, height=dp(18))
        self.cube = Cube(lambda a: setattr(self.degrees, "text", "%d°" % a))
        for widget in (self.cube, self.status, self.degrees):
            middle.add_widget(widget)
        stage.add_widget(middle)
        self.add_widget(stage)

        quick = GridLayout(cols=4, size_hint_y=None, height=dp(54), spacing=dp(6))
        for name, command in (("Time", "time"), ("Date", "date"),
                              ("Weather", "weather"), ("Memory", "what do you remember")):
            self._tile(quick, name, lambda *a, c=command: self.run(c))
        self.add_widget(quick)

        self.chat = Label(text="Welcome, Boss.", markup=True, color=SLATE,
                          font_size=sp(14), halign="left", valign="top",
                          size_hint_y=None)
        self.chat.bind(texture_size=self._on_chat_texture)
        self.scroll = ScrollView(do_scroll_x=False, size_hint_y=0.36)
        self.scroll.bind(width=lambda w, v: setattr(self.chat, "text_size", (v, None)))
        self.scroll.add_widget(self.chat)
        self.add_widget(self.scroll)

        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        self.input = TextInput(hint_text="Type a command", multiline=False,
                               font_size=sp(16), padding=[dp(12), dp(12)],
                               background_normal="", background_active="",
                               background_color=(1, 1, 1, 1),
                               foreground_color=SLATE, cursor_color=CLAY,
                               hint_text_color=MUTED)
        self.input.bind(on_text_validate=self.send)
        row.add_widget(self.input)
        send = self._tile(row, "Send", self.send)
        send.size_hint_x = None
        send.width = dp(72)
        self.add_widget(row)

        register_notifier(self._on_async_notify)

    def _tile(self, parent, text, action):
        tile = Tile(text=text)
        tile.bind(on_release=action)
        parent.add_widget(tile)
        return tile

    def _update_bg(self, *args):
        self._bg.pos, self._bg.size = self.pos, self.size

    def _on_chat_texture(self, *args):
        self.chat.height = self.chat.texture_size[1]
        Clock.schedule_once(lambda dt: setattr(self.scroll, "scroll_y", 0), 0)

    def _say(self, who, text, color="141413"):
        clean = escape_markup(EMOJI.sub("", str(text)).strip())
        self.chat.text += "\n\n[color=%s][b]%s[/b][/color]  %s" % (color, who, clean)

    def _set_state(self, state, label):
        if self._idle_event:
            self._idle_event.cancel()
        self.cube.state = state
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
        self._say(who, SECRET.sub(r"\1••••", command), "73706A")
        self._set_state("thinking", "Thinking")
        # short delay so the thinking state is drawn before the work starts
        Clock.schedule_once(lambda dt: self._finish(command), 0.4)

    def _finish(self, command):
        try:
            reply = self.callback(command)
        except Exception:
            reply = "ERROR:\n" + traceback.format_exc()
        self._busy = False
        self._say("BB", reply, "D97757")
        seconds = 0.5
        if get_setting("voice_enabled"):
            problem = speak(reply)
            if problem:
                self._say("BB", problem, "73706A")
            else:
                seconds = min(8, max(1.5, len(str(reply)) / 14))
        self._set_state("speaking", "Speaking")
        self._idle_event = Clock.schedule_once(self._rest, seconds)

    def send(self, *args):
        text = self.input.text.strip()
        if text and not self._busy:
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
            self._rest()
            if error:
                self._say("BB", error, "73706A")
            elif text:
                self.run(text, "You (voice)")
        Clock.schedule_once(update, 0)

    def toggle_wake(self, *args):
        self._wake_on = not self._wake_on
        self.wake_tile.select(self._wake_on)
        if self._wake_on:
            self._say("BB", "Wake mode on. Say 'Hey BB' any time.", "D97757")
            start_always_listening(self._on_wake_command, self._on_wake_state)
        else:
            stop_always_listening()
            self._say("BB", "Wake mode off.", "D97757")
        self._rest()

    def _on_wake_state(self, state):
        def update(dt):
            if self._wake_on and not self._busy and state == "listening":
                self._set_state("listening", "Say 'Hey BB'")
        Clock.schedule_once(update, 0)

    def _on_wake_command(self, command):
        Clock.schedule_once(lambda dt: self.run(command, "You (voice)"), 0)

    def _on_async_notify(self, msg):
        def update(dt):
            self._say("BB", msg, "D97757")
            self._rest()
        Clock.schedule_once(update, 0)

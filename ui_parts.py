"""Icons, 3D globe, file cards, share and download for BB.

Icons are drawn with lines, so they never show up as empty boxes.
"""
import io
import math
import os
import re
import time

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Ellipse, Line, Point, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

CLAY = (0.851, 0.467, 0.341, 1)
IVORY = (0.980, 0.976, 0.961, 1)
SLATE = (0.078, 0.078, 0.075, 1)
SURFACE = (0.188, 0.188, 0.180, 1)
MUTED = (0.639, 0.627, 0.600, 1)

# each icon is a list of lines on a 24 x 24 grid (0,0 is bottom left)
ICONS = {
    "plus": [(12, 5, 12, 19), (5, 12, 19, 12)],
    "up": [(12, 5, 12, 19), (6, 13, 12, 19, 18, 13)],
    "mic": [(9, 11, 9, 18, 10, 20, 12, 21, 14, 20, 15, 18, 15, 11, 14, 9,
             12, 8, 10, 9, 9, 11),
            (6, 12, 7, 8, 9, 6, 12, 5, 15, 6, 17, 8, 18, 12), (12, 5, 12, 2)],
    "copy": [(9, 3, 19, 3, 19, 15, 9, 15, 9, 3),
             (9, 8, 5, 8, 5, 21, 15, 21, 15, 15)],
    "share": [(12, 15, 12, 3), (7, 16, 12, 21, 17, 16), (12, 15, 12, 21),
              (8, 12, 5, 12, 5, 3, 19, 3, 19, 12, 16, 12)],
    "download": [(12, 21, 12, 8), (7, 13, 12, 8, 17, 13), (5, 4, 19, 4)],
    "wave": [(4, 10, 4, 14), (8, 6, 8, 18), (12, 3, 12, 21), (16, 7, 16, 17),
             (20, 10, 20, 14)],
    "speak": [(3, 9, 7, 9, 12, 5, 12, 19, 7, 15, 3, 15, 3, 9),
              (15, 9, 17, 12, 15, 15), (18, 6, 21, 12, 18, 18)],
    "retry": [(19, 8, 16, 5, 12, 4, 8, 5, 5, 8, 4, 12, 5, 16, 8, 19, 12, 20,
               16, 19, 19, 16), (19, 21, 19, 16, 14, 16)],
    "menu": [(4, 5, 20, 5, 20, 19, 4, 19, 4, 5), (9, 8, 9, 16)],
    "dots": [(5, 12, 6, 12), (11.5, 12, 12.5, 12), (18, 12, 19, 12)],
    "bolt": [(13, 21, 6, 11, 12, 11, 11, 3, 18, 13, 12, 13, 13, 21)],
    "close": [(7, 7, 17, 17), (7, 17, 17, 7)],
    "file": [(6, 3, 18, 3, 18, 16, 13, 21, 6, 21, 6, 3),
             (13, 21, 13, 16, 18, 16), (9, 12, 15, 12), (9, 8, 15, 8)],
}


class IconButton(ButtonBehavior, Widget):
    """Round button with a drawn icon."""

    def __init__(self, icon, size=40, fill=None, color=IVORY, **kw):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)), **kw)
        self.icon, self.fill, self.color = icon, fill, color
        self.selected = False
        self.bind(pos=self.draw, size=self.draw, state=self.draw)

    def select(self, on):
        self.selected = on
        self.draw()

    def draw(self, *args):
        self.canvas.clear()
        s = min(self.width, self.height) * 0.6
        x0, y0 = self.center_x - s / 2, self.center_y - s / 2
        fill = CLAY if self.selected else self.fill
        if self.state == "down":
            fill = (1, 1, 1, 0.15)
        with self.canvas:
            if fill:
                Color(*fill)
                Ellipse(pos=self.pos, size=self.size)
            Color(*self.color)
            for line in ICONS[self.icon]:
                points = []
                for i in range(0, len(line), 2):
                    points += [x0 + line[i] * s / 24, y0 + line[i + 1] * s / 24]
                Line(points=points, width=dp(1.1), cap="round", joint="round")


def rounded(widget, fill, radius=14):
    with widget.canvas.before:
        Color(*fill)
        rect = RoundedRectangle(radius=[dp(radius)])

    def move(*args):
        rect.pos, rect.size = widget.pos, widget.size

    widget.bind(pos=move, size=move)


class FileCard(BoxLayout):
    """Attached file: picture or file icon, name, type and optional remove."""

    def __init__(self, file, on_remove=None, **kw):
        super().__init__(size_hint=(None, None), size=(dp(250), dp(60)),
                         padding=dp(8), spacing=dp(8), **kw)
        mime, data, is_text, name = file
        rounded(self, SURFACE)
        self.add_widget(self._preview(mime, data))
        kind = name.rsplit(".", 1)[-1] if "." in name else mime.split("/")[-1]
        size = f"{len(data) / 1024:.0f} KB" if len(data) >= 1024 else f"{len(data)} B"
        words = BoxLayout(orientation="vertical")
        for text, font, color in ((name, 13, IVORY),
                                  (f"{kind[:8].upper()}  {size}", 11, MUTED)):
            label = Label(text=text, font_size=sp(font), color=color, shorten=True,
                          halign="left", valign="middle")
            label.bind(size=lambda w, v: setattr(w, "text_size", v))
            words.add_widget(label)
        self.add_widget(words)
        if on_remove:
            close = IconButton("close", 28, pos_hint={"center_y": 0.5})
            close.bind(on_release=lambda *a: on_remove())
            self.add_widget(close)

    def _preview(self, mime, data):
        kinds = {"image/png": "png", "image/jpeg": "jpg"}
        if mime in kinds:
            try:
                texture = CoreImage(io.BytesIO(data), ext=kinds[mime]).texture
                box = Widget(size_hint=(None, None), size=(dp(44), dp(44)))
                with box.canvas:
                    Color(1, 1, 1, 1)
                    pic = Rectangle(texture=texture)

                def move(*args):
                    pic.pos, pic.size = box.pos, box.size

                box.bind(pos=move, size=move)
                return box
            except Exception:
                pass
        return IconButton("file", 44, fill=(1, 1, 1, 0.06), color=CLAY)


class Globe(Widget):
    """3D globe with nodes and grid. Drag to rotate; speed shows BB's state."""
    MODES = {"idle": (0.5, 0.0), "listening": (1.2, 0.07),
             "thinking": (4.0, 0.02), "speaking": (1.6, 0.05)}
    N = 420

    def __init__(self, **kw):
        super().__init__(**kw)
        self.state, self.t, self.speed, self.amp = "idle", 0.0, 0.5, 0.0
        self.yaw, self.pitch = 0.0, 0.35
        self.pts = []
        for i in range(self.N):
            y = 1 - 2 * (i + 0.5) / self.N
            r, a = math.sqrt(1 - y * y), i * 2.39996
            self.pts.append((math.cos(a) * r, y, math.sin(a) * r))
        self.grid = []
        steps = [j * math.tau / 32 for j in range(33)]
        for lat in (-60, -30, 0, 30, 60):
            c, s = math.cos(math.radians(lat)), math.sin(math.radians(lat))
            self.grid.append([(math.cos(a) * c, s, math.sin(a) * c) for a in steps])
        for k in range(6):
            c, s = math.cos(k * math.pi / 6), math.sin(k * math.pi / 6)
            self.grid.append([(math.cos(a) * c, math.sin(a), math.cos(a) * s)
                              for a in steps])
        Clock.schedule_interval(self._tick, 1 / 24)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is self:
            self.yaw += touch.dx * 0.008
            self.pitch = max(-1.1, min(1.1, self.pitch - touch.dy * 0.008))
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            return True
        return super().on_touch_up(touch)

    def _tick(self, dt):
        speed, amp = self.MODES[self.state]
        self.speed += (speed - self.speed) * 0.08
        self.amp += (amp - self.amp) * 0.08
        self.t += dt
        self.yaw += dt * 0.3 * self.speed
        radius = min(self.width, self.height) * 0.4
        radius *= 1 + self.amp * math.sin(self.t * 7)
        cx, cy = self.center
        if radius < dp(10):  # hidden while the keyboard is open
            self.canvas.clear()
            return
        cos_y, sin_y = math.cos(self.yaw), math.sin(self.yaw)
        cos_p, sin_p = math.cos(self.pitch), math.sin(self.pitch)

        def project(x, y, z, k=1.0):
            x, z = x * cos_y + z * sin_y, z * cos_y - x * sin_y
            y, z = y * cos_p - z * sin_p, y * sin_p + z * cos_p
            return cx + x * radius * k, cy + y * radius * k, z

        back, front, nodes = [], [], []
        for i, point in enumerate(self.pts):
            x, y, z = project(*point)
            target = back if z < 0 else nodes if i % 9 == 0 else front
            target += (x, y)
        self.canvas.clear()
        with self.canvas:
            Color(*IVORY[:3], 0.04)
            Ellipse(pos=(cx - radius, cy - radius), size=(radius * 2, radius * 2))
            Color(*IVORY[:3], 0.11)
            for ring in self.grid:
                line = []
                for point in ring:
                    line += project(*point)[:2]
                Line(points=line, width=1)
            Color(*IVORY[:3], 0.22)
            Point(points=back, pointsize=dp(0.7))
            Color(*IVORY[:3], 0.8)
            Point(points=front, pointsize=dp(1))
            Color(*CLAY)
            Point(points=nodes, pointsize=dp(1.8))
            Color(*CLAY[:3], 0.5)
            Line(circle=(cx, cy, radius * 1.1), width=1)


def keyboard_height(state={"rest": 0}):
    """Pixels of the window that the Android keyboard is covering."""
    from jnius import autoclass
    current = autoclass("org.kivy.android.PythonActivity").mActivity
    view = current.getWindow().getDecorView()
    visible = autoclass("android.graphics.Rect")()
    view.getWindowVisibleDisplayFrame(visible)
    hidden = view.getHeight() - visible.bottom
    if hidden < view.getHeight() * 0.15:  # just the navigation bar
        state["rest"] = max(0, hidden)
        return 0
    return hidden - state["rest"]


def share(text):
    """Open the Android share sheet."""
    from jnius import autoclass
    Intent = autoclass("android.content.Intent")
    String = autoclass("java.lang.String")
    current = autoclass("org.kivy.android.PythonActivity").mActivity
    intent = Intent(Intent.ACTION_SEND)
    intent.setType("text/plain")
    intent.putExtra(Intent.EXTRA_TEXT, String(text))
    current.startActivity(Intent.createChooser(intent, String("Share")))


def save(text):
    """Save a reply (or just its code) to the phone's Downloads folder."""
    from jnius import autoclass
    String = autoclass("java.lang.String")
    Values = autoclass("android.content.ContentValues")
    Downloads = autoclass("android.provider.MediaStore$Downloads")
    current = autoclass("org.kivy.android.PythonActivity").mActivity
    ext = "txt"
    block = re.search(r"```(\w*)\n(.*?)```", text, re.S)
    if block:
        known = {"python": "py", "py": "py", "java": "java", "html": "html",
                 "json": "json", "xml": "xml", "javascript": "js"}
        ext = known.get(block.group(1).lower(), "txt")
        text = block.group(2)
    name = f"bb_{int(time.time())}.{ext}"
    values = Values()
    values.put("_display_name", String(name))
    resolver = current.getContentResolver()
    uri = resolver.insert(Downloads.EXTERNAL_CONTENT_URI, values)
    fd = resolver.openFileDescriptor(uri, "w").detachFd()
    with os.fdopen(fd, "wb") as f:
        f.write(text.encode("utf-8"))
    return name

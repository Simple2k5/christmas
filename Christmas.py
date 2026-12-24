import inspect
import math
import re
import time
import tkinter as tk
from dataclasses import dataclass
from functools import lru_cache
from typing import TypeAlias

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


def ask_name() -> str:
    """Hiển thị hộp thoại nhập tên đồng bộ với màu sắc thiệp Noel."""
    result = {"name": ""}
    dialog = tk.Tk()
    dialog.title("Merry Christmas")
    dialog.configure(bg="#03050a")
    dialog.resizable(False, False)

    w, h = 400, 230
    sw, sh = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
    dialog.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    card = tk.Frame(
        dialog, bg="#0c1624",
        highlightbackground="#f5c96b", highlightthickness=2,
        padx=24, pady=20,
    )
    card.pack(expand=True, fill="both", padx=12, pady=12)

    tk.Label(
        card, text="✦ MERRY CHRISTMAS ✦",
        font=("Consolas", 14, "bold"),
        fg="#ffcf5c", bg="#0c1624",
    ).pack(pady=(0, 6))

    tk.Label(
        card, text="Nhập tên của bạn (hoặc người nhận):",
        font=("Consolas", 10),
        fg="#b7cde4", bg="#0c1624",
    ).pack(pady=(0, 12))

    entry = tk.Entry(
        card, font=("Consolas", 12), justify="center",
        bg="#081220", fg="#fff6dc", insertbackground="#ffcf5c",
        relief="solid", bd=1, highlightbackground="#4c6d8e",
        highlightcolor="#f5c96b", highlightthickness=1,
    )
    entry.pack(fill="x", ipady=6, pady=(0, 14))
    entry.focus_set()

    def submit(event: tk.Event | None = None) -> None:
        result["name"] = entry.get().strip()
        dialog.destroy()

    btn = tk.Button(
        card, text="Mở thiệp", font=("Consolas", 11, "bold"),
        bg="#f4a43b", fg="#3a1a0e", activebackground="#ffdf7e",
        activeforeground="#3a1a0e", relief="flat", cursor="hand2",
        pady=6, command=submit,
    )
    btn.pack(fill="x")

    entry.bind("<Return>", submit)
    dialog.bind("<Escape>", lambda e: dialog.destroy())
    dialog.mainloop()

    name = result["name"]
    return f"MERRY CHRISTMAS, {name.upper()}!" if name else "MERRY CHRISTMAS!"


@dataclass(frozen=True)
class AnimationConfig:
    """Các thông số chung của animation."""

    fps: int = 30
    show_code: bool = False
    rotation: float = 0.43
    snow_count: int = 510
    seed: int = 2412


CONFIG = AnimationConfig()
FPS = CONFIG.fps
SHOW_CODE = CONFIG.show_code
ROTATION = CONFIG.rotation
SNOW_COUNT = CONFIG.snow_count
SEED = CONFIG.seed
Array: TypeAlias = NDArray[np.generic]
Point: TypeAlias = tuple[int, int]
Bounds: TypeAlias = tuple[int, int, int, int]
Palette: TypeAlias = tuple[str, str, str, str, str]


COLS, ROWS = 103, 66
CW, CH = 7, 11
WIDTH, HEIGHT = 720, ROWS * CH
CARD_HEIGHT = 900
CENTER = COLS // 2
WHITE = np.array([248, 252, 255])
TAU = 2 * math.pi


# Các mẫu trang trí được tính một lần; thứ tự điểm giữ nguyên.
ORNAMENT_SMALL = np.array([
    (j, k) for j in range(-1, 2) for k in range(-1, 2)
    if abs(j) + abs(k) != 2
])
ORNAMENT_LARGE = np.array([
    (j, k) for j in range(-1, 2) for k in range(-1, 2)
    if abs(j) + abs(k) != 2 or k <= 0
])


def smooth(x: float | Array) -> float | Array:
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


@lru_cache(maxsize=16)
def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ('DejaVuSansMono.ttf', 'consola.ttf', 'cour.ttf',
                 '/System/Library/Fonts/Menlo.ttc',
                 '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


@lru_cache(maxsize=32)
def glyphs(chars: str) -> NDArray[np.uint8]:
    result = np.array([ord(c) for c in chars], dtype=np.uint8)
    result.setflags(write=False)
    return result


@lru_cache(maxsize=1)
def alphabet() -> NDArray[np.uint8]:
    # Vẽ sẵn từng ký tự để không phải gọi hàm vẽ chữ hàng nghìn lần mỗi khung.
    masks = np.zeros((128, CH, CW), dtype=np.uint8)
    face = font(24)
    for i in range(33, 127):
        tile = Image.new('L', (CW * 3, CH * 3))
        d = ImageDraw.Draw(tile)
        d.text((CW * 1.5, 26), chr(i), font=face, fill=255, anchor='ms',
               stroke_width=0)
        tile = tile.resize((CW, CH), Image.Resampling.LANCZOS)
        masks[i] = np.minimum(255, np.asarray(tile) * 1.37)
    masks.setflags(write=False)
    return masks


class Winter:
    def __init__(self, rng: np.random.Generator) -> None:
        self.x, self.y, self.phase, self.speed = rng.random((4, SNOW_COUNT))
        self.symbol = rng.choice(glyphs('..+**+..*'), SNOW_COUNT)
        yy, xx = np.indices((ROWS, COLS))
        sky = np.exp(-((xx - CENTER) / 40)**2 - ((yy - 37) / 35)**2)
        self.sky = np.uint8([3, 5, 10] + sky[..., None] * [2, 10, 13])
        self.ground = np.where((yy >= 36) & (rng.random(xx.shape) > .10))
        self.ice = rng.uniform(.17, .64, len(self.ground[0]))[:, None]
        self.ground_ink = self.ice * [91, 131, 179]

    def snowfall(self, t: float, chars: Array, ink: Array, glow: Array) -> None:
        chars[self.ground] = ord('.')
        ink[self.ground] = self.ground_ink
        wind = np.sin(1.1 * t + TAU * self.phase)
        x = ((COLS * self.x + wind * 1.7 + t * .68) % COLS).astype(int)
        y = ((ROWS * self.y + t * (1.1 + 4 * self.speed)) % ROWS).astype(int)
        pulse = .76 + .24 * np.sin(2 * t + TAU * self.phase)
        shade = (.32 + .64 * self.speed) * pulse
        chars[y, x] = self.symbol
        ink[y, x] = shade[:, None] * [222, 237, 255]
        glow[y, x] = shade[:, None] * [12, 17, 23]


class Pine:
    def __init__(self, rng: np.random.Generator) -> None:
        # Các vòng lá có bán kính khác nhau, từ ngọn xuống gốc.
        h, a = np.mgrid[12:55.1:.48, 0:TAU:360j]
        h, a = h.ravel(), a.ravel()
        radius = np.interp(h, [12, 19, 23, 25, 32, 34, 42, 44, 52, 55],
                           [2, 7, 11, 9, 17, 15, 25, 22, 32, 30])
        r = radius * (1 + .056 * np.cos(8 * a + h * .18) + .034 * np.sin(13 * a - h * .14))
        r += .47 * np.cos(17 * a + h * .4) + rng.normal(0, .23, len(h))
        self.x = r * np.sin(a)
        self.z = r * np.cos(a)
        self.y = h + (.41 * np.sin(9 * a + h * .25) + .33 * np.cos(4 * a)) * h / 50
        self.y -= 1.8 * (h / 55)**4
        self.born = 1.48 + (55 - h) * .104 + .10 * np.sin(5 * a + h * .17)
        self.letters = rng.choice(glyphs('vxVxXvVxW%&*+'), len(h))
        self.tint = rng.uniform(.48, 1.12, len(h))
        self.tint *= .88 + .12 * np.cos(8 * a + h * .18)
        self.theta = a

        # Dây đèn quấn xoắn ốc, vị trí bóng đèn được tính trong không gian.
        angle = np.linspace(0, 4.15 * TAU, 670)
        self.wire = angle
        self.wy = 51 - 8.55 * angle / TAU + .68 * np.sin(3 * angle)
        self.wr = (self.wy - 10) * .73 + 1.1
        self.lag = rng.random(len(angle)) * TAU
        self.depth = np.empty(ROWS * COLS)
        self.bulb_mask = np.arange(len(angle)) % 7 == 0
        self.light_birth = (5.35 + .135 * self.wire) / TREE_SPEED
        self.ornament_colors = np.array([
            (255, 37, 75), (255, 191, 55),
            (205, 235, 255), (255, 87, 99),
        ])
        self.baubles = []
        for row, count in [(18, 4), (24, 6), (30, 8), (36, 10), (42, 12), (49, 14)]:
            for j in range(count):
                a = TAU * (j / count + row * .057)
                y = row + rng.uniform(-1.45, 1.45)
                r = .74 * (y - 10) + .35
                which = rng.choice(4, p=[.49, .21, .19, .11])
                self.baubles.append((a, r, y, which))

    def foliage(self, t: float, chars: Array, ink: Array, glow: Array) -> Array:
        spin = ROTATION * t
        x = self.x * np.cos(spin) + self.z * np.sin(spin)
        z = self.z * np.cos(spin) - self.x * np.sin(spin)
        row = np.rint(self.y + .107 * z).astype(int)
        col = CENTER + np.rint(x).astype(int)
        born = (self.born - .031 * z) / TREE_SPEED
        active = (t >= born) & (z > -1)
        # Giữ lại điểm gần người xem nhất trong mỗi ô ký tự.
        cells = row * COLS + col
        depth = self.depth
        depth.fill(-np.inf)
        np.maximum.at(depth, cells[active], z[active])
        ids = np.flatnonzero(active & (z == depth[cells]))
        y, x = row[ids], col[ids]
        age = t - born[ids]
        light = np.cos(self.theta[ids] + spin + .54)
        shade = (.51 + .58 * light) * self.tint[ids]
        color = shade[:, None] * [63, 201, 109] + [3, 21, 12]
        fresh = 1 - smooth(age / .52)
        color += (WHITE - color) * fresh[:, None]
        chars[y, x] = self.letters[ids]
        chars[y[fresh > .45], x[fresh > .45]] = ord('#')
        ink[y, x] = color
        glow[y, x] = color * (.067 + .23 * fresh[:, None])
        return depth.reshape(ROWS, COLS)

    def lights(self, t: float, depth: Array, chars: Array,
               ink: Array, glow: Array) -> None:
        a = self.wire + ROTATION * t
        z = self.wr * np.cos(a)
        x = CENTER + np.rint(self.wr * np.sin(a)).astype(int)
        y = np.rint(self.wy + .107 * z).astype(int)
        born = self.light_birth
        on = (t >= born) & (z >= depth[y, x] - 3.2) & (z > -1)
        pulse = (.5 + .5 * np.cos(4.2 * t + self.lag))**3
        bulb = self.bulb_mask
        for mask in (on & ~bulb, on & bulb):
            ix = np.flatnonzero(mask)
            k = (y[ix], x[ix])
            p = pulse[ix]
            lit = bulb[ix]
            chars[k] = np.where(lit, np.where(p > .52, 64, 111),
                                np.where(ix % 3, 43, 42))
            tone = (lit * .38 + .61 + .28 * p)[:, None]
            ink[k] = tone * [255, 232, 159]
            halo = (.13 + lit * (.26 + p * 1.46))[:, None]
            glow[k] = halo * [255, 189, 89]

    def ornaments(self, t: float, depth: Array, chars: Array,
                  ink: Array, glow: Array) -> None:
        for i, (a, radius, h, color) in enumerate(self.baubles):
            born = (8.35 + (51 - h) * .077) / TREE_SPEED
            if t < born:
                continue
            a += ROTATION * t
            z = radius * math.cos(a)
            if z < -1:
                continue
            x = CENTER + round(radius * math.sin(a))
            y = round(h + .107 * z)
            if depth[y, x] > z + 1.8:
                continue
            c = self.ornament_colors[color]
            shine = .83 + .16 * math.cos(i + 2 * t)
            offsets = ORNAMENT_SMALL if h < 30 else ORNAMENT_LARGE
            dy, dx = offsets.T
            base = c * (shine - .10 * (dy + dx))[:, None]
            bright = (.57 * ((dy == -1) & (dx == 0)))[:, None]
            ink[y + dy, x + dx] = base + bright * (WHITE - base)
            chars[y + dy, x + dx] = np.where(dy <= 0, ord('@'), ord('O'))
            glow[y + dy, x + dx] = base * .24

    def crown(self, t: float, chars: Array, ink: Array, glow: Array) -> None:
        if t < 11.25 / TREE_SPEED:
            return
        star = ['      *      ', '     ***     ', '    **#**    ',
                '*****###*****', ' **##@@@##** ', '   *##@##*   ',
                '  **#####**  ', '  ***   ***  ']
        for row, line in enumerate(star):
            age = t - (11.25 + (7 - row) * .115) / TREE_SPEED
            if age < 0:
                continue
            shine = .88 + .22 * math.sin(3.2 * t + row * .37)
            for col, ch in enumerate(line):
                if ch == ' ':
                    continue
                y, x = row + 5, CENTER + col - 6
                chars[y, x] = ord(ch)
                gold = [255, 231, 110]
                if ch != '*':
                    gold = [255, 253, 185]
                ink[y, x] = WHITE if age < .21 else gold
                glow[y, x] = np.array([88, 63, 14]) * shine


# Thời điểm xuất hiện, tính bằng giây kể từ khi bắt đầu.
TREE_SPEED = 1.65
GIFT_START = (.35, 1.05, 1.75)
TITLE_START = 7.8
BUNNY_START = (10.85, 11.37, 11.89)
SANTA_START = 12.41
BUNNY_DURATION = 3.25
SANTA_DURATION = 3.85


@lru_cache(maxsize=16)
def reveal_geometry(
    width: int, height: int, duration: float
) -> tuple[Array, Array, Array]:
    """Tiền tính hình học lớp tuyết theo kích thước sprite."""
    yy, xx = np.indices(((height + 1) // 2, (width + 1) // 2))
    edge = 1.6 * np.sin(.33 * xx) + 1.1 * np.sin(.61 * xx + .14 * yy)
    grain = ((xx * 31 + yy * 13 + xx * yy * 7) % 23) / 23
    level = height // 2 - 1 - yy + edge + 2.8 * grain
    born = .05 + (level + 3) / (height // 2 + 8) * (duration - .55)
    return yy, xx, born


def frost_reveal(scene: Image.Image, sprite: Image.Image, pos: Point,
                 age: float, duration: float, shadow: Bounds) -> None:
    """Tuyết tan dần để lộ màu thật."""
    if age <= 0:
        return
    x, y = pos
    w, h = sprite.size
    left, top, right, bottom = shadow
    d = ImageDraw.Draw(scene)
    if age < .34:
        old = scene.crop((left, top, right + 1, bottom + 1))
    d.ellipse(shadow, '#17283d')
    middle = (top + bottom) // 2
    d.line((left + 8, middle, right - 8, middle), '#495f7a', width=2)
    if age < .34:
        new = scene.crop((left, top, right + 1, bottom + 1))
        mix = float(smooth(age / .34))
        scene.paste(Image.blend(old, new, mix), (left, top))
    if age >= duration:
        scene.paste(sprite, pos, sprite)
        return

    # Tính trên lưới 2 x 2 để giữ đúng nét pixel của nhân vật.
    pixels = np.asarray(sprite)[::2, ::2]
    yy, xx, born = reveal_geometry(w, h, duration)
    elapsed = age - born
    solid = pixels[..., 3] > 0
    opacity = smooth(elapsed / .09) * solid
    snow = (1 - smooth((elapsed - .04) / .43)) * solid
    white = snow[..., None]
    color = pixels[..., :3] * (1 - white) + WHITE * white
    layer = np.dstack((color, opacity * 255)).astype('uint8')
    layer = Image.fromarray(layer)
    layer = layer.resize(sprite.size, Image.Resampling.NEAREST)
    scene.paste(layer, pos, layer)

    # Viền phát sáng và các dấu # giống hiệu ứng trên tán thông.
    band = snow * opacity
    halo = Image.fromarray(np.uint8(band * 180)).resize((w, h))
    halo = halo.filter(ImageFilter.GaussianBlur(3.5))
    area = scene.crop((x, y, x + w, y + h))
    red = halo.point(lambda v: v * .7)
    light = Image.merge('RGB', (red, halo, halo))
    scene.paste(ImageChops.add(area, light), pos)
    front = solid & (elapsed >= -.16) & (elapsed < .03)
    points = np.argwhere(front & (xx % 4 == 0) & (yy % 4 == 0))
    for row, col in points:
        px, py = x + int(col) * 2, y + int(row) * 2
        lit = elapsed[row, col] > -.09
        tone = '#f1fcff' if lit else '#91b7d0'
        for offset in (-1, 1):
            d.line((px + offset, py - 3, px + offset, py + 3), tone)
            d.line((px - 2, py + offset, px + 2, py + offset), tone)


class Bunny:
    """Thỏ pixel, mỗi ô vuông tương ứng 3 pixel trên khung hình."""
    def __init__(self, style: str, scale: int, flip: bool, palette: Palette) -> None:
        self.style, self.scale, self.flip = style, scale, flip
        self.palette = palette
        self.poses = {}
        self.heart = Image.new('RGBA', (9, 8))
        d = ImageDraw.Draw(self.heart)
        for y, width in enumerate([2, 4, 9, 9, 7, 5, 3, 1]):
            if y < 2:
                for x in (2, 7):
                    d.line((x - width // 2, y, x + width // 2 - 1, y), '#ff799a')
            else:
                d.line((4 - width // 2, y, 4 + width // 2, y), '#ff466b')
        d.point((2, 1), 'white')
        d.point((1, 2), '#ffd0d9')

    def pose(self, blink: bool, ears: int, rise: int, floating: bool) -> Image.Image:
        key = blink, ears, rise, floating
        if key in self.poses:
            return self.poses[key]
        tile = Image.new('RGBA', (48, 60))
        pen = ImageDraw.Draw(tile)
        edge = '#24213b'
        fur, shadow, red, ruby, trim = self.palette
        rose, pink = '#ff91a5', '#ffb6bf'
        gold = '#ffce50'

        def oval(x, y, rx, ry, fill, line=edge):
            pen.ellipse((x - rx, y - ry, x + rx, y + ry), fill, line)

        # Đuôi, thân và hai bàn chân.
        oval(36, 48, 4, 4, shadow)
        oval(36, 47, 3, 3, fur, None)
        oval(24, 46, 11, 10, shadow)
        oval(22, 46, 9, 9, fur, None)
        for x in (17, 30):
            y = 54 + int(floating)
            oval(x, y, 5, 3, shadow)
            oval(x, y - 1, 4, 2, fur, None)
            pen.line((x - 2, y + 1, x, y + 1), pink)
        # Khăn choàng và chuông nhỏ.
        pen.polygon([(29, 40), (39, 43), (37, 48), (29, 45)], red, edge)
        pen.line((35, 43, 34, 46), gold)
        pen.rounded_rectangle((12, 36, 34, 42), 3, ruby, edge)
        pen.rounded_rectangle((13, 37, 33, 40), 2, red)
        oval(21, 42, 2, 2, gold, ruby)
        pen.point((20, 41), fur)
        for x in (16, 29):
            if floating:
                oval(x + (-6 if x < 20 else 6), 41, 3, 4, fur)
            else:
                oval(x, 46, 3, 3, fur)
        # Tai nghiêng nhẹ theo nhịp nhảy.
        h = rise
        for sign in (-1, 1):
            x = 22 + sign * 6
            lean = sign * (4 + ears)
            y = h + (1 if sign == 1 else 0)
            for width, color, inset in ((4, edge, 0), (3, fur, 1), (1, pink, 4)):
                for j in range(inset, 20):
                    cx = x + round(lean * (1 - j / 20))
                    w = width - max(0, 2 - (j - inset)) if width > 1 else width
                    pen.line((cx - w, y + j, cx + w, y + j), color)
        # Má, mắt và miệng thỏ.
        y = 29 + h
        oval(22, y, 14, 11, shadow)
        oval(21, y - 1, 12, 10, fur, None)
        for x in (15, 26):
            if blink:
                pen.line((x - 1, y + 1, x + 1, y + 1), edge)
            else:
                oval(x, y, 1, 2, edge)
                pen.point((x, y - 1), 'white')
        for x in (12, 29):
            oval(x, y + 3, 2, 1, rose, None)
            pen.point((x - 1, y + 3), pink)
        pen.line((19, y + 1, 21, y + 1), '#c45369')
        pen.point((20, y + 2), '#c45369')
        pen.line([(18, y + 3), (19, y + 4), (20, y + 3),
                  (21, y + 4), (22, y + 3)], edge)
        # Mũ Noel nghiêng về phải, chừa hai tai nhô ra.
        y = 19 + h
        if self.style == 'santa':
            pen.polygon([(14, y), (19, y - 7), (26, y - 10), (33, y - 9),
                         (38, y - 4), (40, y + 1), (33, y), (33, y + 3)], ruby, edge)
            pen.polygon([(16, y), (21, y - 7), (27, y - 9), (33, y - 8),
                         (36, y - 5), (30, y - 6), (32, y + 1)], red)
            pen.line((20, y - 4, 24, y - 7), trim)
            pen.rounded_rectangle((11, y - 2, 35, y + 3), 2, shadow, edge)
            pen.rounded_rectangle((12, y - 1, 34, y + 1), 1, fur)
            oval(39, y + 1, 3, 3, shadow)
            oval(38, y, 2, 2, fur, None)
        elif self.style == 'bow':
            for sign in (-1, 1):
                oval(28 + sign * 4, 16 + h, 4, 4, red)
                pen.line((28 + sign * 3, 15 + h, 28 + sign * 5, 14 + h), trim)
            oval(28, 16 + h, 2, 2, gold)
        elif self.style == 'winter':
            pen.arc((7, 14 + h, 37, 39 + h), 180, 359, edge, width=3)
            pen.arc((8, 15 + h, 36, 38 + h), 180, 359, red, width=2)
            for x in (8, 36):
                oval(x, 28 + h, 4, 5, ruby)
                oval(x, 27 + h, 3, 4, red, None)
                pen.line((x - 1, 25 + h, x, 25 + h), trim)
        elif self.style == 'beanie':
            oval(22, y - 2, 12, 8, red)
            oval(22, y - 11, 3, 3, fur)
            pen.rounded_rectangle((9, y - 1, 35, y + 4), 2, ruby, edge)
            for x in range(12, 35, 4):
                pen.line((x, y, x, y + 2), trim)
            for x in range(15, 31, 4):
                pen.point((x, y - 4), fur)
                pen.point((x + 1, y - 3), fur)
        if self.flip:
            tile = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        size = 48 * self.scale, 60 * self.scale
        self.poses[key] = tile.resize(size, Image.Resampling.NEAREST)
        return self.poses[key]

    def draw(self, scene: Image.Image, t: float, index: int,
             x: int, ground: int) -> None:
        age = t - BUNNY_START[index]
        if age <= 0:
            return
        phase = index * .31
        lift = 0
        # Chỉ nhảy khi từng chú thỏ đã hiện đủ màu.
        for start, high in ((14.35 + index * .52, 26),
                            (16.55, 29), (18.60 + phase * .65, 17)):
            u = (t - start) / (.48 + .042 * self.scale)
            if 0 < u < 1:
                lift = 3 * high * u * (1 - u)
        u = ((t - 21.8 - phase) % 4.3) / .56
        if t >= 21.8 + phase and u < 1:
            lift = 76 * u * (1 - u)
        blink = (t + phase * 2) % (3.1 + .08 * index) < .14
        ears = int(lift > 10) + int((t + phase) % 3.7 < .25)
        rise = int(math.cos(3 * t + index) > .3 and lift == 0)
        sprite = self.pose(blink, ears, rise, lift > 4)
        if age < BUNNY_DURATION:
            sprite = self.pose(False, 0, 0, False)
        w = 16 * self.scale - round(lift * .33)
        left = x - 24 * self.scale
        top = ground - 58 * self.scale - round(lift)
        shadow = (x - w, ground - 5, x + w, ground + 6)
        frost_reveal(scene, sprite, (left, top), age,
                     BUNNY_DURATION, shadow)
        if t >= 16.72:
            u = (t - 16.72 - .11 * index) % 4.3
            if u < 1.95:
                scale = 1 + min(1, int(9 * u))
                heart = self.heart.resize((9 * scale, 8 * scale),
                                          Image.Resampling.NEAREST)
                if u > 1.4:
                    heart.putalpha(heart.getchannel('A').point(
                        lambda a: round(a * (1.95 - u) / .55)))
                px = x - 4 * scale + round(5 * math.sin(4 * u + index))
                py = ground - 58 * self.scale - 23 - round(8 * u)
                scene.paste(heart, (px, py), heart)


class Santa:
    """Ông già Noel vẫy tay, các tư thế được vẽ sẵn theo từng ô pixel."""
    def __init__(self) -> None:
        self.frames = {}

    def pose(self, wave: int, blink: bool, bob: int) -> Image.Image:
        key = wave, blink, bob
        if key in self.frames:
            return self.frames[key]
        sprite = Image.new('RGBA', (68, 74))
        d = ImageDraw.Draw(sprite)
        dark, red, wine = '#221d38', '#fb3046', '#ac1738'
        cream, ice, gold = '#fffdf1', '#c9dbef', '#ffd05a'
        skin = '#ffc495'

        def oval(x, y, rx, ry, color, border=dark):
            d.ellipse((x - rx, y - ry, x + rx, y + ry), color, border)

        def box(x, y, w, h, color, r=2, border=dark):
            d.rounded_rectangle((x, y, x + w - 1, y + h - 1), r, color, border)

        # Túi đồ chơi và ủng.
        oval(53, 51, 12, 14, '#b9693f')
        d.polygon([(48, 40), (49, 33), (60, 35), (56, 42)], '#d08b4a', dark)
        box(47, 38, 11, 4, gold)
        for x in (23, 39):
            box(x, 59, 11, 10, wine)
            box(x - 2, 65, 15, 7, dark)
            box(x, 66, 9, 2, '#68526b', 1, None)
        # Áo choàng đỏ, đai và khóa đồng.
        y = 37 + bob
        box(19, y, 33, 28, wine, 8)
        box(21, y + 1, 27, 25, red, 7, None)
        box(19, y + 23, 33, 5, cream)
        box(20, y + 15, 31, 6, dark, 1)
        box(30, y + 14, 10, 8, gold, 1)
        box(33, y + 16, 4, 4, dark, 0)
        oval(51, y + 10, 5, 8, wine)
        oval(51, y + 15, 5, 4, cream)
        oval(51, y + 18, 4, 4, '#178d77')
        # Hạ tay hoặc đưa tay lên chào.
        x0, y0 = 23, y + 9
        x1, y1 = 11 + wave, y - 2 + abs(wave) // 2
        for width, color in ((11, dark), (9, red)):
            d.line((x0, y0, x1, y1), color, width)
        oval(x1 + 1, y1 + 1, 5, 4, cream)
        oval(x1 - 1, y1 - 4, 5, 6, '#178d77')
        oval(x1 + 3, y1 - 3, 2, 3, '#21b391', None)
        d.line((x1 - 3, y1 - 7, x1 - 1, y1 - 8), '#6be2ba')
        # Râu, khuôn mặt, lông mày và ria mép.
        y = 29 + bob
        oval(35, y + 3, 17, 16, ice)
        oval(34, y + 4, 15, 15, cream, None)
        oval(34, y - 2, 14, 11, skin)
        for x in (25, 42):
            oval(x, y + 2, 3, 2, '#ff8f83', None)
        for x in (28, 39):
            box(x - 3, y - 5, 6, 2, cream, 1, None)
            if blink:
                d.line((x - 1, y, x + 1, y), dark)
            else:
                oval(x, y - 1, 1, 2, dark)
                d.point((x, y - 2), 'white')
        oval(34, y + 8, 4, 3, wine)
        d.line((32, y + 9, 36, y + 9), '#ff8086')
        for x in (28, 40):
            oval(x, y + 6, 6, 3, cream, ice)
        oval(34, y + 3, 3, 2, '#f48870', '#cf5250')
        d.point((33, y + 2), cream)
        # Mũ đỏ chóp rủ và quả bông.
        y = 17 + bob
        d.polygon([(18, y + 1), (22, y - 8), (30, y - 14), (40, y - 15),
                   (50, y - 11), (56, y - 1), (50, y + 1), (44, y - 4),
                   (49, y + 2)], wine, dark)
        d.polygon([(20, y), (24, y - 8), (31, y - 13), (40, y - 14),
                   (49, y - 10), (51, y - 6), (43, y - 9), (42, y - 4),
                   (45, y + 1)], red)
        d.line((25, y - 7, 31, y - 11), '#ff9892', 2)
        box(16, y - 2, 36, 8, ice, 3)
        box(17, y - 1, 34, 5, cream, 2, None)
        oval(55, y + 1, 4, 4, ice)
        oval(54, y, 3, 3, cream, None)
        self.frames[key] = sprite.resize((136, 148), Image.Resampling.NEAREST)
        return self.frames[key]

    def draw(self, card: Image.Image, t: float) -> None:
        age = t - SANTA_START
        if age <= 0:
            return
        motion = max(0., age - SANTA_DURATION)
        amplitude = .62 + .38 * math.cos(1.4 * motion)
        wave = round(3 * math.sin(6 * motion) * amplitude)
        blink = (motion + 1.8) % 3.84 < .15
        bob = int(math.sin(motion * 3.4) > 0)
        sprite = self.pose(wave, blink, bob)
        frost_reveal(card, sprite, (561, 711), age, SANTA_DURATION,
                     (582, 847, 683, 861))


class Postcard:
    def __init__(self, greeting: str = "MERRY CHRISTMAS") -> None:
        self.greeting = greeting
        self.title = []
        face = font(34 if len(greeting) <= 20 else 28)
        tile_h = 54
        spacing = 2
        cursor = 0

        for char in self.greeting:
            if char == " ":
                cursor += 14
                continue
            bbox = face.getbbox(char)
            cw = max(12, bbox[2] - bbox[0] + 6)
            tile = Image.new("RGBA", (cw + 8, tile_h))
            d = ImageDraw.Draw(tile)
            d.text((4, 32), char, font=face, fill="#713022", anchor="lm")
            d.text((2, 30), char, font=face, fill="#a94727", anchor="lm")
            d.text((0, 28), char, font=face, fill="#ffc04f", anchor="lm")
            self.title.append((cursor, tile))
            cursor += cw + spacing

        self.margin = (WIDTH - cursor) // 2
        self.friends = []
        snow, blue = '#fffdf2', '#c6d8ee'
        cream, tan = '#ffe3bf', '#dfab88'
        pink, rose = '#ffeaf1', '#e9c4dc'
        self.santa = Santa()
        specs = [
            (74, 843, 2, 'santa', (snow, blue, '#f02746', '#a31236', '#ff8790')),
            (177, 863, 2, 'winter', (cream, tan, '#18b893', '#087969', '#9cf9cf')),
            (510, 863, 2, 'bow', (pink, rose, '#fc467e', '#b11c58', '#ffbacf')),
        ]
        for x, y, size, style, colors in specs:
            self.friends.append((Bunny(style, size, x < 360, colors), x, y))

        self.presents = []
        for x, y, n, c, shade, ribbon in (
                (335, 853, 56, '#fa3857', '#a01c42', '#ffdb6c'),
                (285, 864, 37, '#ffcd68', '#dc7f42', '#ff4264'),
                (394, 859, 48, '#21b48b', '#107575', '#ffefae')):
            tile = Image.new('RGBA', (72, 72))
            self.gift(ImageDraw.Draw(tile), 36, 68, n, c, shade, ribbon)
            self.presents.append((tile, x, y, n))

    def heading(self, card: Image.Image, t: float) -> None:
        elapsed = t - TITLE_START
        if elapsed <= 0:
            return
        for i, (offset, tile) in enumerate(self.title):
            age = elapsed - i * .10 - (.15 if i >= 5 else 0)
            if age <= 0:
                break
            y = 29 + round(2 * math.sin(t * 2.4 - i * .42))
            pos = self.margin + offset - 2, y
            if age < .78:
                yy = np.arange(54)[:, None]
                step = age - (50 - yy) * .009
                strength = smooth(step / .17)
                face = np.asarray(tile)
                rgb = face[..., :3].astype(float)
                gleam = (1 - smooth(step / .29))[..., None]
                rgb += ([255, 189, 161] - rgb) * gleam
                alpha = face[..., 3] * strength
                rgba = np.dstack((rgb, alpha))
                tile = Image.fromarray(np.uint8(rgba))
            card.paste(tile, pos, tile)
        d = ImageDraw.Draw(card)
        for x, delay in ((33, 0), (687, 2.13)):
            f = float(smooth((elapsed - delay) / .45))
            n = round(f * (10 + 4 * math.sin(4 * t)))
            if n <= 0:
                continue
            for k in range(-n, n + 1):
                w = round(f * 7 * (1 - abs(k) / n)**3)
                d.line((x - w, 53 + k, x + w, 53 + k), '#ffce6a')
            d.rectangle((x - 2, 51, x + 2, 55), '#fffce2')

    @staticmethod
    def gift(d: ImageDraw.ImageDraw, x: int, bottom: int, size: int,
             color: str, shade: str, ribbon: str) -> None:
        a = x - size // 2
        y = bottom - size + 8
        dark = '#201931'
        d.rectangle((a, y, a + size, bottom), shade, dark, 3)
        d.rectangle((a + 3, y + 4, a + size - 8, bottom - 6), color)
        d.rectangle((a - 3, y - 3, a + size + 3, y + 10), color, dark, 3)
        d.rectangle((x - 5, y, x + 5, bottom - 3), ribbon)
        for s in (-1, 1):
            p = x + 9 * s
            d.rectangle((p - 7, y - 13, p + 7, y - 3), ribbon, dark, 2)
            d.rectangle((p - 3, y - 9, p + 2, y - 7), shade)
        d.rectangle((x - 4, y - 10, x + 4, y - 2), ribbon, dark, 2)

    def draw(self, scene: Image.Image, t: float) -> Image.Image:
        card = scene
        for start, (tile, x, y, n) in zip(GIFT_START, self.presents):
            shade = (x - n // 2, y - 3, x + n // 2, y + 3)
            frost_reveal(card, tile, (x - 36, y - 68), t - start, 2.4, shade)
        self.heading(card, t)
        self.santa.draw(card, t)
        for i, (bunny, x, y) in enumerate(self.friends):
            bunny.draw(card, t, i, x, y)
        return card


class Christmas:
    def __init__(self, greeting: str = "MERRY CHRISTMAS") -> None:
        rng = np.random.default_rng(SEED)
        self.snow = Winter(rng)
        self.tree = Pine(rng)
        self.card = Postcard(greeting)
        self.masks = alphabet()
        self.background = Image.fromarray(self.snow.sky).resize((WIDTH, CARD_HEIGHT))
        self.panel: Editor | None = None
        self.layers = (
            np.zeros((ROWS + 17, COLS), dtype=np.uint8),
            np.zeros((ROWS + 17, COLS, 3)),
            np.zeros((ROWS + 17, COLS, 3)),
        )
        self.black = Image.new('RGB', (WIDTH, CARD_HEIGHT))
        self.crop_box = (0, 7, WIDTH, 7 + CARD_HEIGHT)
        self.background_array = np.asarray(self.background)
        self.composite_buffer = np.empty((CARD_HEIGHT, WIDTH, 3), dtype=np.uint16)

    def frame(
        self, t: float, show_code: bool = SHOW_CODE
    ) -> Image.Image:
        chars, ink, glow = self.prepare_layers(t)
        self.draw_trunk(t, chars, ink, glow)
        depth = self.tree.foliage(t, chars, ink, glow)
        self.tree.lights(t, depth, chars, ink, glow)
        self.tree.ornaments(t, depth, chars, ink, glow)
        self.tree.crown(t, chars, ink, glow)
        scene = self.card.draw(self.render(*self.layers), t)
        if not show_code:
            return scene
        if self.panel is None:
            self.panel = Editor()
        full = self.panel.draw(t)
        full.paste(scene, (0, 0))
        return full

    def prepare_layers(self, t: float) -> tuple[Array, Array, Array]:
        """Xóa và tái sử dụng ba bộ đệm; sao chép nền trước khi vẽ cây."""
        for layer in self.layers:
            layer.fill(0)
        chars, ink, glow = (layer[7:7 + ROWS] for layer in self.layers)
        self.snow.snowfall(t, chars, ink, glow)
        for layer in self.layers:
            layer[:7] = layer[12:19]
            layer[7 + ROWS:] = layer[47:57]
        return chars, ink, glow

    @staticmethod
    def draw_trunk(t: float, chars: Array, ink: Array, glow: Array) -> None:
        for j in range(63, 51, -1):
            if t < .032 * (63 - j):
                continue
            half = 3 if j > 61 else 2
            k = (j, slice(CENTER - half, CENTER + half + 1))
            bark = 'H|HH|HH' if half == 3 else 'HH|HH'
            chars[k] = glyphs(bark)
            ink[k] = [221, 137, 72]
            glow[k] = [25, 11, 2]

    def render(
        self, chars: Array, ink: Array, glow: Array
    ) -> Image.Image:
        """Chuyển lưới ký tự thành ảnh RGB với hai lớp glow."""
        height = len(chars) * CH
        alpha = self.masks[chars].transpose(0, 2, 1, 3)
        alpha = alpha.reshape(height, -1)
        mask = Image.fromarray(alpha).crop(self.crop_box)

        colors = Image.fromarray(np.uint8(ink.clip(0, 255)))
        colors = colors.resize(
            (COLS * CW, height), Image.Resampling.NEAREST
        )
        colors = colors.crop(self.crop_box)

        light = Image.fromarray(np.uint8(glow.clip(0, 255)))
        buffer = self.composite_buffer
        buffer[:] = self.background_array
        for radius in (1.65, .54):
            halo = light.filter(ImageFilter.GaussianBlur(radius))
            halo = halo.resize((WIDTH, height)).crop(self.crop_box)
            np.add(buffer, np.asarray(halo), out=buffer)
        foreground = Image.composite(colors, self.black, mask)
        np.add(buffer, np.asarray(foreground), out=buffer)
        np.minimum(buffer, 255, out=buffer)
        return Image.fromarray(buffer.astype(np.uint8))


class Editor:
    """Hiển thị từng dòng mã thực tế của chương trình, không thực thi chuỗi."""
    def __init__(self) -> None:
        import textwrap
        self.base = Image.new('RGB', (WIDTH, 1280), 'black')
        d = ImageDraw.Draw(self.base)
        d.rounded_rectangle((24, 921, 696, 1258), 22, '#121217', '#36363d')
        d.rounded_rectangle((24, 921, 696, 976), 22, '#26262e')
        d.rectangle((24, 948, 696, 975), '#26262e')
        for x, c in zip((56, 80, 104), ('#ff5f57', '#febc2e', '#28c840')):
            d.ellipse((x - 7, 941, x + 7, 955), fill=c)
        d.text((360, 948), 'Christmas', font=font(18), anchor='mm', fill='#fafaff')
        d.rounded_rectangle((613, 941, 631, 955), 3, outline='#aaaab6')
        d.line((622, 941, 622, 955), fill='#aaaab6')
        d.text((661, 944), '...', font=font(18), anchor='mm', fill='#dfdfe7')
        lines = []
        for fn in (Christmas.frame, Christmas.prepare_layers, Christmas.render,
                   Pine.foliage, Postcard.draw, Bunny.draw, Santa.draw):
            code = textwrap.dedent(inspect.getsource(fn)).splitlines()
            lines.extend(line for line in code if not line.strip().startswith('#'))
            lines.append('')
        face, small = font(14), font(14)
        self.step = face.getlength('M')
        self.rows = []
        self.widths = []
        for i, line in enumerate(lines):
            strip = Image.new('RGB', (665, 28), '#121217')
            pen = ImageDraw.Draw(strip)
            pen.text((48, 14), str(i + 1), font=small, fill='#8f919f', anchor='rm')
            for m in re.finditer(r"""'[^']*'|\w+|[^\w\s]""", line):
                word = m.group()
                color = '#e3e5f2'
                if word in ('def', 'return', 'for', 'in', 'if', 'else', 'continue', 'None'):
                    color = '#fa85bc'
                elif word in ('self', 'np', 'Image', 'math', 'tree', 'snow'):
                    color = '#92d6ce'
                elif word.isnumeric():
                    color = '#ffc27c'
                elif word.startswith("'"):
                    color = '#a4dba2'
                elif line[m.end():].startswith('('):
                    color = '#9cbfff'
                pen.text((72 + self.step * m.start(), 14), word, font=face, fill=color, anchor='lm')
            self.rows.append(strip)
            self.widths.append(len(line))
        self.ends = np.cumsum(np.array(self.widths) + 8)

    def draw(self, t: float) -> Image.Image:
        frame = self.base.copy()
        n = (int(t * 83) + 135) % int(self.ends[-1])
        index = int(np.searchsorted(self.ends, n, side='right'))
        typed = min(self.widths[index], n - (int(self.ends[index - 1]) if index else 0))
        top = max(0, index - 8)
        for i in range(top, index):
            frame.paste(self.rows[i], (28, 984 + (i - top) * 28))
        y = 984 + (index - top) * 28
        end = min(656, round(72 + typed * self.step))
        frame.paste(self.rows[index].crop((0, 0, end, 28)), (28, y))
        if int(t * 4) % 4 != 3:
            ImageDraw.Draw(frame).rectangle((28 + end, y + 5, 29 + end, y + 23), fill='#ffe7a8')
        return frame


def main() -> None:
    from PIL import ImageTk

    greeting = ask_name()

    window = tk.Tk()
    window.title("Christmas  •  Space  |  C  |  R  |  Esc")
    window.configure(bg="black")
    label = tk.Label(window, bg="black", bd=0, highlightthickness=0)
    label.pack(expand=True, fill="both")
    animation = Christmas(greeting)
    show_code = SHOW_CODE
    paused = True
    elapsed = 0.0
    last = time.perf_counter()
    cached_key: tuple[float, bool] | None = None
    cached_frame: Image.Image | None = None
    displayed_key: tuple[float, bool, tuple[int, int]] | None = None

    def fit_window() -> None:
        height = 1280 if show_code else CARD_HEIGHT
        scale = min(
            1, (window.winfo_screenheight() - 112) / height,
            (window.winfo_screenwidth() - 36) / WIDTH,
        )
        window.geometry(f"{round(WIDTH * scale)}x{round(height * scale)}")

    def key(event: tk.Event) -> None:
        nonlocal show_code, paused, elapsed, last
        action = event.keysym.lower()
        if action == "escape":
            window.destroy()
        elif action == "c":
            show_code = not show_code
            fit_window()
        elif action == "space":
            paused = not paused
            last = time.perf_counter()
        elif action == "r":
            elapsed = 0.0
            paused = True
            last = time.perf_counter()

    def tick() -> None:
        nonlocal elapsed, last, cached_key, cached_frame, displayed_key
        start = time.perf_counter()
        if not paused:
            elapsed += min(.12, start - last)
        last = start

        frame_key = (elapsed, show_code)
        if cached_frame is None or frame_key != cached_key:
            cached_frame = animation.frame(elapsed, show_code)
            cached_key = frame_key
            if paused and elapsed == 0.0:
                overlay = ImageDraw.Draw(cached_frame)
                overlay.rounded_rectangle(
                    (166, 842, 554, 884), radius=10,
                    fill="#182332", outline="#f5c96b", width=2,
                )
                overlay.text(
                    (360, 863), "PRESS SPACE TO START",
                    font=font(18), fill="#ffe39a", anchor="mm",
                    stroke_width=1, stroke_fill="#713022",
                )

        ratio = min(window.winfo_width() / WIDTH,
                    window.winfo_height() / cached_frame.height)
        size = (max(1, round(WIDTH * ratio)),
                max(1, round(cached_frame.height * ratio)))
        display_key = (elapsed, show_code, size)
        if display_key != displayed_key:
            picture = cached_frame
            if size != picture.size:
                picture = picture.resize(size, Image.Resampling.BILINEAR)
            label.photo = ImageTk.PhotoImage(picture)
            label.configure(image=label.photo)
            displayed_key = display_key

        delay = 1 / FPS - (time.perf_counter() - start)
        window.after(80 if paused else max(1, round(delay * 1000)), tick)

    window.bind("<KeyPress>", key)
    fit_window()
    window.update_idletasks()
    tick()
    window.mainloop()


if __name__ == "__main__":
    main()
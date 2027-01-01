#!/usr/bin/env python3
"""Demo D — draws three 1280x769 HUD-style covers offline with Pillow.

Everything is drawn locally using fonts that ship with Windows (Bahnschrift,
Segoe UI, Consolas). No downloads, no image-generation API, no external
services. Each cover is drawn at 2x and scaled down with LANCZOS so the text
comes out crisp.

Usage:
    python gerar_capas.py

Output (written next to this script):
    cover1_private_ai.png     — private AI assistant cover
    cover2_images_to_csv.png  — invoice images -> clean CSV cover
    cover3_windows_tools.png  — Windows tools cover (uses the Demo C screenshot)
"""
from __future__ import annotations

import math
import os
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]  # repo root
# COVER_OUT lets Docker (or any script) send the PNGs to another folder.
OUT = Path(os.environ.get("COVER_OUT") or BASE)
DEMO_C = ROOT / "demos" / "C" / "capturas" / "demo_c_organizador.png"
FD = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
# Windows fonts come first; the Linux folders are only used when the Windows
# ones are missing (for example inside the Docker image, which ships DejaVu).
FONT_DIRS = [FD] + [
    Path(d)
    for d in (
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/truetype/liberation",
        "/usr/share/fonts/truetype/liberation2",
        "/usr/share/fonts/dejavu",
        "/usr/share/fonts/liberation",
    )
    if Path(d).is_dir()
]

W, H, S = 1280, 769, 2

# HUD colours as RGB tuples (we draw with Pillow here, not Tkinter)
BG = (3, 7, 15)
HEADER = (5, 13, 27)
CARD = (8, 26, 48)
CARD2 = (6, 20, 38)
BORDER = (22, 55, 92)
TEXT = (234, 246, 255)
MUTED = (134, 166, 204)
DIM = (91, 120, 153)
ACCENT = (0, 229, 255)
ACCENT_BRIGHT = (185, 246, 255)
ACCENT2 = (155, 123, 255)
OK = (47, 255, 176)
WARN = (255, 200, 87)
ERR = (255, 84, 112)
DARKTXT = (2, 19, 31)


# Everything below uses 1x coordinates (1280x769). P() scales a number to the
# 2x canvas; B() turns x, y, width, height into a 2x rectangle.
def P(v: float) -> int:
    return int(round(v * S))


def B(x: float, y: float, w: float, h: float) -> list[int]:
    return [P(x), P(y), P(x + w), P(y + h)]


_font_cache: dict[tuple, ImageFont.FreeTypeFont] = {}


_FALLBACK_FONTS = {
    "segoeuib.ttf": ("segoeui.ttf", "arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"),
    "consola.ttf": ("DejaVuSansMono.ttf",),
    "consolab.ttf": ("consola.ttf", "DejaVuSansMono-Bold.ttf", "DejaVuSansMono.ttf"),
}
_DEFAULT_FALLBACK = ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")
# Each fallback is announced only once, not for every size of the same font.
_warned: set[tuple[str, str]] = set()


def F(name: str, size: float, variation: str | None = None) -> ImageFont.FreeTypeFont:
    """Load a font from the Windows fonts folder and cache it (loading is slow).

    If the requested font is missing (for example on a Windows install without
    extra fonts, or inside Docker on Linux), fall back to Segoe UI, Arial or
    DejaVu, and finally to Pillow's built-in font.
    """
    key = (name, round(size * S), variation)
    if key not in _font_cache:
        px = int(round(size * S))
        f = None
        for candidate in (name, *_FALLBACK_FONTS.get(name, _DEFAULT_FALLBACK)):
            for folder in FONT_DIRS:
                font_path = folder / candidate
                if not font_path.is_file():
                    continue
                try:
                    f = ImageFont.truetype(str(font_path), px)
                except OSError:
                    continue
                if candidate != name and ("font", name) not in _warned:
                    _warned.add(("font", name))
                    print(f"warning: font {name} not found, using {font_path.name}")
                break
            if f is not None:
                break
        if f is None:
            if ("builtin", name) not in _warned:
                _warned.add(("builtin", name))
                print(f"warning: font {name} not found, using Pillow's built-in font")
            f = ImageFont.load_default(size=px)
        if variation:
            try:
                f.set_variation_by_name(variation)
            except Exception as exc:  # pragma: no cover
                if ("variation", str(variation)) not in _warned:
                    _warned.add(("variation", str(variation)))
                    print("warning: font variation", variation, exc)
        _font_cache[key] = f
    return _font_cache[key]


# Three small helpers so the drawing code can just say DISPLAY(82), UI(28) or MONO(13).
def DISPLAY(size: float) -> ImageFont.FreeTypeFont:
    return F("bahnschrift.ttf", size, "Bold Condensed")


def UI(size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    return F("segoeuib.ttf" if bold else "segoeui.ttf", size)


def MONO(size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    return F("consolab.ttf" if bold else "consola.ttf", size)


def tl(font: ImageFont.FreeTypeFont, text: str) -> float:
    """Width of the text in 1x pixels."""
    return font.getlength(text) / S


def fit_size(factory, text: str, max_w: float, start: float, min_size: float = 20.0, **kw) -> float:
    """Shrink the size until the text fits inside max_w, then return that size."""
    size = start
    while size > min_size:
        if tl(factory(size, **kw), text) <= max_w:
            return size
        size -= 1
    return min_size


_CUR: ImageDraw.ImageDraw | None = None


def tracked(x: float, y: float, text: str, font, fill, tracking: float = 1.2, anchor: str = "l") -> float:
    """Draw text with extra space between letters (Pillow has no tracking option). Returns the width."""
    d = _CUR
    extra = tracking * max(0, len(text) - 1)
    total = tl(font, text) + extra
    if anchor == "m":
        x -= total / 2
    elif anchor == "r":
        x -= total
    cx = x
    for ch in text:
        d.text((P(cx), P(y)), ch, font=font, fill=fill, anchor="la")
        cx += tl(font, ch) + tracking
    return total


def check(d: ImageDraw.ImageDraw, x: float, y: float, size: float, color, width: float = 2.6) -> None:
    """Draw a tick mark; used in pills and in the CSV table."""
    pts = [(P(x), P(y + size * 0.52)), (P(x + size * 0.36), P(y + size * 0.86)), (P(x + size), P(y + size * 0.12))]
    d.line(pts, fill=color, width=max(1, P(width)), joint="curve")


def down(img: Image.Image) -> Image.Image:
    """Scale the 2x canvas down to the final 1280x769."""
    return img.resize((W, H), Image.Resampling.LANCZOS)


def finish(img: Image.Image, name: str) -> Path:
    """Scale the canvas down and save the final PNG next to this script."""
    out = OUT / name
    out.parent.mkdir(parents=True, exist_ok=True)
    final = down(img)
    final.save(out, "PNG", optimize=True)
    print(f"created: {out}  {final.size[0]}x{final.size[1]}")
    return out


# ---------------------------------------------------------------------------
# Background, glow layers and the reusable HUD pieces (bars, pills, footer)
# ---------------------------------------------------------------------------
def base_bg() -> Image.Image:
    """Dark vertical gradient with a faint grid, drawn at 2x."""
    img = Image.new("RGB", (W * S, H * S), BG)
    d = ImageDraw.Draw(img)
    for i in range(H * S):
        t = i / (H * S - 1)
        t2 = t * t
        r = int(2 + 4 * t2)
        g = int(6 + 16 * t2)
        b = int(14 + 30 * t2)
        d.line([(0, i), (W * S, i)], fill=(r, g, b))
    grid = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W + 1, 64):
        gd.line([(P(x), 0), (P(x), H * S)], fill=(50, 140, 190, 15), width=1)
    for y in range(0, H + 1, 64):
        gd.line([(0, P(y)), (W * S, P(y))], fill=(50, 140, 190, 15), width=1)
    return Image.alpha_composite(img.convert("RGBA"), grid).convert("RGB")


def new_glow() -> Image.Image:
    """Black canvas for glow elements; they get blurred and added to the image at the end."""
    return Image.new("RGB", (W * S, H * S), (0, 0, 0))


def apply_glows(img: Image.Image, gb: Image.Image, gs: Image.Image, big: float = 42, small: float = 5) -> Image.Image:
    """Blur the big and small glow layers and add them to the image."""
    img = ImageChops.add(img, gb.filter(ImageFilter.GaussianBlur(P(big))))
    img = ImageChops.add(img, gs.filter(ImageFilter.GaussianBlur(P(small))))
    return img


def chrome(img: Image.Image, gs: Image.Image, left: str, right: str, left_color=ACCENT, right_color=OK,
           gl: Image.Image | None = None) -> None:
    """Draw the top bar, status text and corner brackets on the image and on the small-glow layer."""
    global _CUR
    d = ImageDraw.Draw(img)
    _CUR = d
    gd = ImageDraw.Draw(gs)
    d.rectangle([0, 0, W * S, P(44)], fill=HEADER)
    d.rectangle([0, P(44), W * S, P(46)], fill=ACCENT)
    if gl is not None:
        ImageDraw.Draw(gl).rectangle([0, P(43), W * S, P(47)], fill=(0, 70, 90))
    # little chevron on the left
    d.polygon([(P(28), P(31)), (P(28), P(14)), (P(43), P(31))], fill=left_color)
    gd.polygon([(P(28), P(31)), (P(28), P(14)), (P(43), P(31))], fill=(0, 90, 110))
    f = MONO(13, True)
    tracked(54, 15, left, f, left_color, tracking=16 / 13 * 1.0)
    # status dot + label on the right
    fr = MONO(12, True)
    rw = tl(fr, right)
    rx = 1236 - rw
    d.ellipse([P(rx - 18), P(17), P(rx - 8), P(27)], fill=right_color)
    gd.ellipse([P(rx - 20), P(15), P(rx - 6), P(29)], fill=(0, 90, 60) if right_color == OK else (0, 90, 110))
    tracked(rx, 16, right, fr, right_color, tracking=0.8)
    # footer line
    d.line([(P(56), P(731)), (P(1224), P(731))], fill=(18, 48, 80), width=max(1, P(1)))
    # HUD corner brackets
    for (cx, cy, sx, sy) in [(24, 62, 1, 1), (W - 24, 62, -1, 1), (24, H - 58, 1, -1), (W - 24, H - 58, -1, -1)]:
        d.line([(P(cx), P(cy)), (P(cx + 16 * sx), P(cy))], fill=(0, 130, 160), width=max(1, P(1.4)))
        d.line([(P(cx), P(cy)), (P(cx), P(cy + 16 * sy))], fill=(0, 130, 160), width=max(1, P(1.4)))


def footer(img: Image.Image, left: str, right: str) -> None:
    """Small dim text along the bottom edge."""
    global _CUR
    d = ImageDraw.Draw(img)
    _CUR = d
    f = MONO(11)
    tracked(60, 746, left, f, DIM, tracking=0.7)
    fr = MONO(11, True)
    rw = sum(tl(fr, c) + 0.7 for c in right) - 0.7
    tracked(1220 - rw, 746, right, fr, MUTED, tracking=0.7)


def pill(d: ImageDraw.ImageDraw, x: float, y: float, h: float, text: str, font, fg, border, bg=CARD2,
         tick=True, tick_color=OK, padx: float = 15, tracking: float = 0.9, track: bool = True) -> float:
    """Rounded label with an optional tick. Returns its total width."""
    global _CUR
    _CUR = d
    extra = tracking * max(0, len(text) - 1) if track else 0
    tw = tl(font, text) + extra
    tick_w = 19 if tick else 0
    w = padx * 2 + tick_w + tw
    d.rounded_rectangle(B(x, y, w, h), radius=P(h / 2), fill=bg, outline=border, width=max(1, P(1.4)))
    if tick:
        check(d, x + padx, y + h / 2 - 6, 11, tick_color, width=2.3)
    tx = x + padx + tick_w
    if track:
        tracked(tx, y + h / 2 - font.size / S * 0.62, text, font, fg, tracking=tracking)
    else:
        d.text((P(tx), P(y + h / 2 - 1)), text, font=font, fill=fg, anchor="lm")
    return w


# ---------------------------------------------------------------------------
# The glowing sci-fi reactor: ticks, arcs, rings and a bright core
# ---------------------------------------------------------------------------
def reactor(img: Image.Image, gb: Image.Image, gs: Image.Image, cx: float, cy: float, R: float,
            behind_plate: bool = True) -> None:
    """Draw the reactor centred at (cx, cy) with radius R."""
    db = ImageDraw.Draw(gb)
    ds = ImageDraw.Draw(gs)

    def ell(dr, r, **kw):
        dr.ellipse([P(cx - r), P(cy - r), P(cx + r), P(cy + r)], **kw)

    # soft halos
    ell(db, R * 1.28, fill=(0, 34, 50))
    db.ellipse([P(cx + R * 0.1), P(cy - R * 0.4), P(cx + R * 1.5), P(cy + R * 1.1)], fill=(16, 8, 40))
    ell(ds, R * 0.95, fill=(0, 26, 38))
    ell(ds, R * 0.42, fill=(0, 95, 125))

    d = ImageDraw.Draw(img)
    if behind_plate:
        ell(d, R * 1.02, fill=(4, 10, 20))
    # outer ring
    ell(d, R, outline=(16, 56, 90), width=max(1, P(2.4)))
    # 96 tick marks; every 8th one is longer and brighter
    for i in range(96):
        a = math.radians(i * 360 / 96)
        major = i % 8 == 0
        r1 = R * (0.955 if major else 0.945)
        r2 = R * 1.0
        col = ACCENT if major else (30, 126, 163)
        wdt = 3 if major else 2
        d.line([(P(cx + math.cos(a) * r1), P(cy + math.sin(a) * r1)),
                (P(cx + math.cos(a) * r2), P(cy + math.sin(a) * r2))], fill=col, width=P(1.0) * wdt // 1 or 1)
    # three outer arcs of 72 degrees
    ring_r = R * 0.80
    ring_w = max(2, P(12))
    for start in (18, 138, 258):
        bb = [P(cx - ring_r), P(cy - ring_r), P(cx + ring_r), P(cy + ring_r)]
        d.arc(bb, start=start, end=start + 72, fill=ACCENT, width=ring_w)
        ds.arc(bb, start=start, end=start + 72, fill=(0, 120, 150), width=P(16))
        for ang in (start, start + 72):
            a = math.radians(ang)
            ex, ey = cx + math.cos(a) * ring_r, cy + math.sin(a) * ring_r
            cap = 5.6
            d.ellipse([P(ex - cap), P(ey - cap), P(ex + cap), P(ey + cap)], fill=ACCENT)
            ds.ellipse([P(ex - cap - 2), P(ey - cap - 2), P(ex + cap + 2), P(ey + cap + 2)], fill=(0, 120, 150))
    # thin ring
    ell(d, R * 0.71, outline=(14, 58, 87), width=max(1, P(1.6)))
    # dashed violet ring
    rv = R * 0.63
    bb = [P(cx - rv), P(cy - rv), P(cx + rv), P(cy + rv)]
    for i in range(20):
        start = i * 18 + 3
        d.arc(bb, start=start, end=start + 10, fill=ACCENT2, width=max(2, P(7)))
        ds.arc(bb, start=start, end=start + 10, fill=(55, 40, 140), width=P(9))
    # bright inner arcs
    ri = R * 0.47
    bb = [P(cx - ri), P(cy - ri), P(cx + ri), P(cy + ri)]
    for start in (6, 186):
        d.arc(bb, start=start, end=start + 88, fill=ACCENT_BRIGHT, width=max(2, P(5)))
        ds.arc(bb, start=start, end=start + 88, fill=(0, 110, 140), width=P(8))
    # core
    ell(d, R * 0.36, fill=(3, 13, 24), outline=(17, 106, 134), width=max(2, P(3)))
    ell(ds, R * 0.30, fill=(20, 120, 150))
    ell(db, R * 0.55, fill=(0, 55, 75))
    ell(d, R * 0.20, outline=(127, 231, 255), width=max(1, P(2)))
    ell(d, R * 0.155, fill=(217, 251, 255))
    ell(ds, R * 0.17, fill=(120, 220, 250))
    # orbiting dots
    for ang in (-32, 148, 268):
        a = math.radians(ang)
        ox, oy = cx + math.cos(a) * R * 0.885, cy + math.sin(a) * R * 0.885
        d.ellipse([P(ox - 4.5), P(oy - 4.5), P(ox + 4.5), P(oy + 4.5)], fill=ACCENT_BRIGHT, outline=(0, 140, 170), width=max(1, P(1.5)))
        ds.ellipse([P(ox - 7), P(oy - 7), P(ox + 7), P(oy + 7)], fill=(0, 120, 150))


def hud_cross(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color=(24, 84, 122)) -> None:
    """Four tiny crosshair marks around the reactor."""
    for a in (0, 90, 180, 270):
        ang = math.radians(a)
        x1, y1 = cx + math.cos(ang) * r * 1.04, cy + math.sin(ang) * r * 1.04
        x2, y2 = cx + math.cos(ang) * r * 1.10, cy + math.sin(ang) * r * 1.10
        d.line([(P(x1), P(y1)), (P(x2), P(y2))], fill=color, width=max(1, P(2)))


# ---------------------------------------------------------------------------
# Capa 1 — Private AI for your office
# ---------------------------------------------------------------------------
def capa1() -> Path:
    """Draw the private AI assistant cover."""
    img = base_bg()
    gb, gs = new_glow(), new_glow()
    db, ds = ImageDraw.Draw(gb), ImageDraw.Draw(gs)
    # ambient glow blobs
    db.ellipse(B(-160, 330, 760, 560), fill=(0, 22, 36))
    db.ellipse(B(760, -140, 640, 560), fill=(14, 8, 38))
    reactor(img, gb, gs, cx=1006, cy=376, R=186)
    img = apply_glows(img, gb, gs)
    d = ImageDraw.Draw(img)
    gs2 = new_glow()
    chrome(img, gs2, "PRIVATE AI  ·  FOR PROFESSIONAL OFFICES", "RUNS OFFLINE  ·  DATA STAYS ON YOUR PC")
    d = ImageDraw.Draw(img)
    globals()["_CUR"] = d
    hud_cross(d, 1006, 376, 186)

    # small eyebrow line above the title
    tracked(64, 100, "ACCOUNTING  ·  LAW  ·  CLINICS  ·  SMALL TEAMS", MONO(13.5, True), ACCENT2, tracking=1.6)

    # title: fit each line to 700 px so it never runs into the reactor
    max_w = 700
    s1 = fit_size(DISPLAY, "PRIVATE AI", max_w, 122)
    s2 = fit_size(DISPLAY, "FOR YOUR", max_w, 122)
    s3 = fit_size(DISPLAY, "OFFICE", max_w, 128)
    f1, f2, f3 = DISPLAY(s1), DISPLAY(s2), DISPLAY(s3)
    # title glow (cyan + violet)
    gdt = ImageDraw.Draw(gs2)
    gdt.text((P(64), P(388)), "OFFICE", font=f3, fill=(0, 95, 120), anchor="la")
    y1, y2, y3 = 132, 244, 354
    d.text((P(64), P(y1)), "PRIVATE AI", font=f1, fill=TEXT, anchor="la")
    d.text((P(64), P(y2)), "FOR YOUR", font=f2, fill=TEXT, anchor="la")
    d.text((P(64), P(y3)), "OFFICE", font=f3, fill=ACCENT, anchor="la")

    # subtitle and accent underline
    d.text((P(66), P(500)), "Your documents never leave your PC", font=UI(28, True), fill=(207, 230, 255), anchor="la")
    d.line([(P(66), P(548)), (P(150), P(548))], fill=ACCENT, width=max(2, P(3)))

    # feature pills
    fp = MONO(13.5, True)
    x = 64
    for label in ("NO CLOUD", "NO API FEES", "WORKS OFFLINE"):
        w = pill(d, x, 578, 40, label, fp, TEXT, (0, 150, 180), tick_color=OK, padx=16, tracking=1.1)
        x += w + 12

    # caption under the reactor
    tracked(1006, 596, "LOCAL LLM  ·  127.0.0.1:11434", MONO(12, True), MUTED, tracking=1.2, anchor="m")
    tracked(1006, 620, "WINDOWS 10 / 11", MONO(11), DIM, tracking=1.6, anchor="m")

    footer(img, "PRIVATE AI  ·  LOCAL-FIRST  ·  WINDOWS 10/11", "NO CLOUD  ·  NO API FEES")
    # add the small glow layer (title + HUD chrome) and save
    img = ImageChops.add(img, gs2.filter(ImageFilter.GaussianBlur(P(4))))
    return finish(img, "cover1_private_ai.png")


# ---------------------------------------------------------------------------
# Capa 2 — Invoice images -> Clean CSV
# ---------------------------------------------------------------------------
def draw_invoice(d: ImageDraw.ImageDraw, gs: ImageDraw.ImageDraw, x: float, y: float, w: float, h: float) -> None:
    """Draw the stylised paper invoice on the left side of the cover."""
    # soft halo behind the paper
    gs.rounded_rectangle(B(x - 6, y - 6, w + 12, h + 12), radius=P(20), fill=(0, 26, 38))
    d.rounded_rectangle(B(x, y, w, h), radius=P(12), fill=(247, 244, 236))
    ink = (11, 34, 57)
    d.text((P(x + 22), P(y + 20)), "INVOICE", font=UI(23, True), fill=ink, anchor="la")
    # image tag (the demo reads clean invoice images)
    px, py, pw, ph = x + w - 68, y + 21, 46, 24
    d.rounded_rectangle(B(px, py, pw, ph), radius=P(6), fill=ACCENT)
    d.text((P(px + pw / 2), P(py + ph / 2 - 1)), "IMG", font=MONO(12, True), fill=DARKTXT, anchor="mm")
    d.rectangle(B(x + 22, y + 60, w - 44, 3), fill=(0, 168, 200))
    # supplier header
    d.rounded_rectangle(B(x + 22, y + 80, 128, 10), radius=P(5), fill=(36, 62, 88))
    d.rounded_rectangle(B(x + 22, y + 98, 86, 7), radius=P(3), fill=(180, 188, 196))
    # table rows
    rows = [(0, y + 140, (150, 160, 170)), (1, y + 170, (150, 160, 170)), (2, y + 200, (150, 160, 170)), (3, y + 230, (185, 192, 199))]
    for i, ry, col in rows:
        d.rounded_rectangle(B(x + 22, ry, 96 + (i * 17) % 34, 8), radius=P(4), fill=col)
        d.rounded_rectangle(B(x + w - 74, ry, 52, 8), radius=P(4), fill=(120, 133, 146))
        d.line([(P(x + 22), P(ry + 16)), (P(x + w - 22), P(ry + 16))], fill=(224, 220, 210), width=max(1, P(1)))
    # total line
    ty = y + h - 82
    d.line([(P(x + 22), P(ty - 10)), (P(x + w - 22), P(ty - 10))], fill=(200, 196, 186), width=max(1, P(1.4)))
    d.text((P(x + 22), P(ty + 7)), "TOTAL", font=UI(15, True), fill=ink, anchor="la")
    d.rounded_rectangle(B(x + w - 132, ty + 7, 66, 16), radius=P(5), fill=ink)
    # paper footer
    d.rounded_rectangle(B(x + 22, y + h - 34, 120, 6), radius=P(3), fill=(188, 194, 200))
    d.rounded_rectangle(B(x + w - 96, y + h - 34, 74, 6), radius=P(3), fill=(188, 194, 200))
    # violet "FT" stamp, right of the total so it does not cover it
    sx, sy = x + w - 40, ty + 15
    d.ellipse([P(sx - 17), P(sy - 17), P(sx + 17), P(sy + 17)], outline=(124, 96, 230), width=max(2, P(2.2)))
    d.text((P(sx), P(sy - 1)), "FT", font=MONO(10.5, True), fill=(124, 96, 230), anchor="mm")


def draw_sheet(d: ImageDraw.ImageDraw, gs: ImageDraw.ImageDraw, x: float, y: float, w: float, h: float) -> None:
    """Draw the stylised CSV table on the right side of the cover."""
    gs.rounded_rectangle(B(x - 5, y - 5, w + 10, h + 10), radius=P(18), fill=(0, 34, 50))
    d.rounded_rectangle(B(x, y, w, h), radius=P(12), fill=(7, 25, 45), outline=BORDER, width=max(1, P(2)))
    # window title bar with three traffic-light dots
    for i, col in enumerate((ERR, WARN, OK)):
        cx = x + 22 + i * 18
        d.ellipse([P(cx - 5), P(y + 19), P(cx + 5), P(y + 29)], fill=col)
    d.text((P(x + 84), P(y + 24)), "faturas.csv", font=MONO(13, True), fill=(207, 230, 255), anchor="lm")
    d.text((P(x + w - 18), P(y + 24)), "5 linhas  ·  UTF-8", font=MONO(11), fill=DIM, anchor="rm")
    d.line([(P(x + 1), P(y + 44)), (P(x + w - 1), P(y + 44))], fill=(14, 42, 71), width=max(1, P(1.5)))

    cols = [
        ("FILE", x + 16),
        ("VENDOR", x + 135),
        ("INVOICE", x + 266),
        ("DATE", x + 356),
        ("TOTAL", x + 486),  # alinhado à direita
    ]
    # table header
    d.rounded_rectangle(B(x + 8, y + 54, w - 16, 28), radius=P(6), fill=(11, 43, 71))
    fh = MONO(10.5, True)
    for label, cx in cols:
        if label == "TOTAL":
            d.text((P(cx), P(y + 68)), label, font=fh, fill=ACCENT, anchor="rm")
        else:
            d.text((P(cx), P(y + 68)), label, font=fh, fill=ACCENT, anchor="lm")
    d.text((P(x + w - 22), P(y + 68)), "OK", font=fh, fill=OK, anchor="rm")

    rows = [
        ("01_atlantico.png", "Atlântico Papelaria", "FT 2026/0042", "2026-11-03", "147.60"),
        ("02_douro.png", "Douro Informática", "2026-1187", "2026-11-14", "1095.32"),
        ("03_lisboa.png", "Lisboa Energia Verde", "EL-99231", "2026-10-28", "223.02"),
        ("04_sintra.png", "Sintra Limpeza", "2026/310", "2026-12-01", "565.80"),
        ("05_cafe.png", "Café Central Porto", "FC 8812", "2026-12-05", "84.75"),
    ]
    fr = MONO(11)
    frb = MONO(11, True)
    maxw = {"FILE": 112, "VENDOR": 126, "INVOICE": 84, "DATE": 76}
    ry = y + 90
    for i, row in enumerate(rows):
        rh = 40
        if i % 2 == 0:
            d.rounded_rectangle(B(x + 8, ry, w - 16, rh - 2), radius=P(5), fill=(9, 31, 54))
        for (label, cx), val in zip(cols[:4], row[:4]):
            fnt = frb if label == "FILE" else fr
            txt = val
            while tl(fnt, txt) > maxw[label] and len(txt) > 4:
                txt = txt[:-2].rstrip() + "…"
            d.text((P(cx), P(ry + 19)), txt, font=fnt, fill=TEXT if label == "FILE" else (190, 212, 235), anchor="lm")
        d.text((P(x + 486), P(ry + 19)), row[4], font=frb, fill=ACCENT_BRIGHT, anchor="rm")
        check(d, x + w - 38, ry + 11, 12, OK, width=2.6)
        d.line([(P(x + 12), P(ry + rh - 1)), (P(x + w - 12), P(ry + rh - 1))], fill=(12, 38, 64), width=max(1, P(1)))
        ry += rh
    # summary bar
    sy = y + h - 42
    d.rounded_rectangle(B(x + 12, sy, w - 24, 30), radius=P(7), fill=(6, 34, 44))
    d.ellipse([P(x + 26), P(sy + 11), P(x + 34), P(sy + 19)], fill=OK)
    d.text((P(x + 42), P(sy + 15)), "40/40 campos verificados  ·  0 correções", font=UI(13, True), fill=OK, anchor="lm")
    d.text((P(x + w - 22), P(sy + 15)), "5/5 faturas", font=MONO(11, True), fill=(190, 212, 235), anchor="rm")


def capa2() -> Path:
    """Draw the invoice images -> clean CSV cover."""
    img = base_bg()
    gb, gs = new_glow(), new_glow()
    db = ImageDraw.Draw(gb)
    db.ellipse(B(-200, 300, 760, 560), fill=(0, 22, 36))
    db.ellipse(B(700, -180, 720, 600), fill=(16, 8, 42))
    img = apply_glows(img, gb, gs)
    gs2 = new_glow()
    chrome(img, gs2, "INVOICE DATA EXTRACTION", "PROCESSED LOCALLY  ·  CHECKED BY HAND")
    d = ImageDraw.Draw(img)
    globals()["_CUR"] = d

    # eyebrow line and two-colour title
    tracked(640, 74, "INVOICES  ·  RECEIPTS  ·  IMAGES  ->  CLEAN CSV", MONO(13, True), ACCENT2, tracking=1.6, anchor="m")
    f_title = DISPLAY(82)
    parts = [("INVOICE IMAGES", TEXT), ("CLEAN CSV", ACCENT)]
    sep = 78
    w1 = tl(f_title, parts[0][0])
    w2 = tl(f_title, parts[1][0])
    total = w1 + sep + w2
    x0 = 640 - total / 2
    ty = 102
    # title glow
    gdt = ImageDraw.Draw(gs2)
    gdt.text((P(x0 + w1 + sep), P(ty)), parts[1][0], font=f_title, fill=(0, 100, 125), anchor="la")
    d.text((P(x0), P(ty)), parts[0][0], font=f_title, fill=TEXT, anchor="la")
    d.text((P(x0 + w1 + sep), P(ty)), parts[1][0], font=f_title, fill=ACCENT, anchor="la")
    # arrow between the two halves of the title
    ax1, ax2, ay = x0 + w1 + 16, x0 + w1 + sep - 16, ty + 48
    d.line([(P(ax1), P(ay)), (P(ax2 - 14), P(ay))], fill=ACCENT, width=max(3, P(7)))
    d.polygon([(P(ax2 - 20), P(ay - 15)), (P(ax2), P(ay)), (P(ax2 - 20), P(ay + 15))], fill=ACCENT)
    gdt.line([(P(ax1), P(ay)), (P(ax2), P(ay))], fill=(0, 110, 140), width=P(10))

    # invoice card and CSV card
    cy, ch = 256, 372
    draw_invoice(d, ImageDraw.Draw(gs2), 88, cy, 298, ch)
    draw_sheet(d, ImageDraw.Draw(gs2), 592, cy, 600, ch)

    # arrow linking the invoice to the sheet
    acx, acy = 488, cy + ch / 2 - 8
    dsg = ImageDraw.Draw(gs2)
    dsg.line([(P(412), P(acy)), (P(556), P(acy))], fill=(0, 110, 140), width=P(12))
    d.line([(P(416), P(acy)), (P(550), P(acy))], fill=ACCENT, width=max(3, P(9)))
    d.polygon([(P(540), P(acy - 20)), (P(578), P(acy)), (P(540), P(acy + 20))], fill=ACCENT)
    d.ellipse([P(406), P(acy - 8), P(422), P(acy + 8)], fill=ACCENT_BRIGHT)
    tracked(acx, acy - 44, "LOCAL AI", MONO(12.5, True), ACCENT, tracking=1.4, anchor="m")
    tracked(acx, acy + 28, "OLLAMA · 127.0.0.1", MONO(10.5), MUTED, tracking=0.6, anchor="m")

    # bottom trust badge
    items = ["Processed locally", "Checked by hand", "No cloud"]
    fi = UI(19, True)
    padx, gap_sep = 26, 30
    widths = []
    for it in items:
        widths.append(20 + tl(fi, it))
    total_w = sum(widths) + gap_sep * (len(items) - 1) + padx * 2
    ph = 50
    px, py = 640 - total_w / 2, 660
    dsg.rounded_rectangle(B(px, py, total_w, ph), radius=P(ph / 2), fill=(0, 42, 58))
    d.rounded_rectangle(B(px, py, total_w, ph), radius=P(ph / 2), fill=(5, 20, 36), outline=(0, 190, 215), width=max(1, P(1.8)))
    cx = px + padx
    for i, it in enumerate(items):
        check(d, cx, py + ph / 2 - 7, 14, OK, width=3.0)
        d.text((P(cx + 22), P(py + ph / 2 - 1)), it, font=fi, fill=TEXT, anchor="lm")
        cx += widths[i]
        if i < len(items) - 1:
            d.ellipse([P(cx + gap_sep / 2 - 3), P(py + ph / 2 - 3), P(cx + gap_sep / 2 + 3), P(py + ph / 2 + 3)], fill=ACCENT2)
            cx += gap_sep

    footer(img, "DEMO  ·  5 SYNTHETIC INVOICES  ·  40/40 FIELDS VERIFIED", "CSV  ·  UTF-8  ·  OPENS IN EXCEL")
    img = ImageChops.add(img, gs2.filter(ImageFilter.GaussianBlur(P(4))))
    return finish(img, "cover2_images_to_csv.png")


# ---------------------------------------------------------------------------
# Capa 3 — Private Windows tools
# ---------------------------------------------------------------------------
def capa3() -> Path:
    """Draw the private Windows tools cover (uses the real Demo C screenshot)."""
    img = base_bg()
    gb, gs = new_glow(), new_glow()
    db = ImageDraw.Draw(gb)
    db.ellipse(B(-200, 320, 780, 560), fill=(0, 22, 36))
    db.ellipse(B(640, -160, 760, 620), fill=(16, 8, 40))
    img = apply_glows(img, gb, gs)
    gs2 = new_glow()
    chrome(img, gs2, "WINDOWS AUTOMATION  ·  LOCAL AI", "NO CLOUD  ·  NO SUBSCRIPTIONS")
    d = ImageDraw.Draw(img)
    globals()["_CUR"] = d
    dsg = ImageDraw.Draw(gs2)

    # decorative arcs behind the app window
    cx, cy, R = 960, 392, 300
    for r, col in ((R, (14, 48, 76)), (R - 22, (12, 40, 64))):
        d.ellipse([P(cx - r * 0.82), P(cy - r * 0.82), P(cx + r * 0.82), P(cy + r * 0.82)], outline=col, width=max(1, P(1.4)))
    for start in (200, 340):
        d.arc([P(cx - R * 0.72), P(cy - R * 0.72), P(cx + R * 0.72), P(cy + R * 0.72)], start=start, end=start + 62, fill=(0, 130, 160), width=max(1, P(2)))

    # left column: title, subtitle and bullet list
    tracked(64, 88, "PYTHON  ·  TKINTER  ·  OLLAMA  ·  WINDOWS", MONO(13.5, True), ACCENT2, tracking=1.5)
    s = fit_size(DISPLAY, "WINDOWS", 560, 116)
    fd = DISPLAY(s)
    dsg.text((P(64), P(332)), "TOOLS", font=fd, fill=(0, 100, 125), anchor="la")
    d.text((P(64), P(116)), "PRIVATE", font=fd, fill=TEXT, anchor="la")
    d.text((P(64), P(224)), "WINDOWS", font=fd, fill=TEXT, anchor="la")
    d.text((P(64), P(332)), "TOOLS", font=fd, fill=ACCENT, anchor="la")
    d.text((P(66), P(462)), "Automation + local AI", font=UI(27, True), fill=(207, 230, 255), anchor="la")
    d.text((P(66), P(498)), "no cloud  ·  no subscriptions", font=UI(20), fill=MUTED, anchor="la")

    bullets = [
        "File & folder automation (rename, sort, backup)",
        "Excel / CSV / PDF batch jobs & reports",
        "Simple desktop apps: one button, clear log",
        "Local AI steps: summarize · classify · extract",
    ]
    fb = UI(17.5)
    by = 548
    for b in bullets:
        d.polygon([(P(68), P(by + 3)), (P(78), P(by + 9)), (P(68), P(by + 15))], fill=ACCENT)
        d.text((P(92), P(by)), b, font=fb, fill=(205, 226, 248), anchor="la")
        by += 29

    # delivery pill
    pill(d, 64, 676, 40, "TOOL + SOURCE CODE + GUIDE + LIVE TEST", MONO(12.5, True), TEXT, (0, 150, 180), padx=16, tracking=1.0)

    # paste the real Demo C screenshot, with rounded corners
    wx, wy, ww, wh = 676, 168, 570, 445
    try:
        with Image.open(DEMO_C) as shot:
            cap = shot.convert("RGB")
    except OSError as exc:
        raise SystemExit(
            f"Demo C screenshot not found or unreadable: {DEMO_C}\nRun demo C first, then run this script again. ({exc})"
        ) from exc
    cap = cap.resize((P(ww), P(wh)), Image.Resampling.LANCZOS)
    mask = Image.new("L", cap.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, cap.size[0] - 1, cap.size[1] - 1], radius=P(16), fill=255)
    img.paste(cap, (P(wx), P(wy)), mask)
    d = ImageDraw.Draw(img)
    # frame and glow
    dsg.rounded_rectangle(B(wx - 3, wy - 3, ww + 6, wh + 6), radius=P(19), outline=(0, 80, 105), width=P(9))
    d.rounded_rectangle(B(wx, wy, ww, wh), radius=P(16), outline=ACCENT, width=max(2, P(2)))
    d.rounded_rectangle(B(wx - 6, wy - 6, ww + 12, wh + 12), radius=P(21), outline=(14, 56, 90), width=max(1, P(1.5)))

    tracked(wx + ww / 2, 140, "DEMO · FOLDER ORGANIZER APP (TKINTER HUD)", MONO(12, True), MUTED, tracking=1.0, anchor="m")
    fx = pill(d, wx, 630, 30, "DRY-RUN BY DEFAULT", MONO(11, True), OK, (20, 120, 92), tick=True, tick_color=OK, padx=11, tracking=0.8)
    pill(d, wx + fx + 10, 630, 30, "6/6 FILES · 0 LOST", MONO(11, True), ACCENT_BRIGHT, (0, 120, 145), tick=False, padx=12, tracking=0.8)

    footer(img, "PYTHON  ·  TKINTER  ·  OLLAMA LOCAL", "TOOL + SOURCE CODE + GUIDE")
    img = ImageChops.add(img, gs2.filter(ImageFilter.GaussianBlur(P(4))))
    return finish(img, "cover3_windows_tools.png")


if __name__ == "__main__":
    # Generate all three covers into this folder.
    OUT.mkdir(parents=True, exist_ok=True)
    capa1()
    capa2()
    capa3()
    print("OK")

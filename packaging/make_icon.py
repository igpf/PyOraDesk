"""Regenerate packaging/pyoradesk.ico and pyoradesk.png (the PyOraDesk app icon).

Dev-only tool, needs Pillow:  py -m pip install pillow  &&  py packaging/make_icon.py
Design: black tile (the SQL editor background) with a blue database and a
white text cursor; slate edge so it stays visible on a dark taskbar.
"""
from pathlib import Path

from PIL import Image, ImageDraw

BLACK = (0, 0, 0, 255)
EDGE = (104, 120, 142, 255)       # light slate edge: keeps the tile visible on dark taskbars
BLUE = (108, 182, 255, 255)       # = EDITOR_FG in the app
TOP = (190, 225, 255, 255)
WHITE = (255, 255, 255, 255)
SS = 8

def render(size):
    n = size * SS
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    edge = (1 if size <= 48 else 2 if size <= 128 else 3) * SS
    m = n * 0.03
    r = n * 0.18
    d.rounded_rectangle([m, m, n - m, n - m], r, fill=EDGE)
    d.rounded_rectangle([m + edge, m + edge, n - m - edge, n - m - edge], r - edge, fill=BLACK)
    x0, x1, y0, y1, eh = n * 0.20, n * 0.66, n * 0.27, n * 0.71, n * 0.18
    bands = 3 if size >= 32 else 2
    lw = int(n * 0.04)
    d.ellipse([x0, y1 - eh / 2, x1, y1 + eh / 2], fill=BLUE)
    d.rectangle([x0, y0, x1, y1], fill=BLUE)
    for i in range(1, bands):
        yb = y0 + (y1 - y0) * i / bands
        d.arc([x0, yb - eh / 2, x1, yb + eh / 2], 0, 180, fill=BLACK, width=lw)
    d.ellipse([x0, y0 - eh / 2, x1, y0 + eh / 2], fill=TOP)
    d.rectangle([n * 0.72, n * 0.58, n * 0.80, n * 0.78], fill=WHITE)   # editor cursor
    return img.resize((size, size), Image.LANCZOS)

# 16x16 drawn by hand: downscaling blurs a cylinder into mush at this size.
PIX16 = [
    "..EEEEEEEEEEEE..",
    ".EKKKKKKKKKKKKE.",
    "EKKKKKKKKKKKKKKE",
    "EKKKTTTTTTKKKKKE",
    "EKKTTTTTTTTKKKKE",
    "EKKBTTTTTTBKKKKE",
    "EKKBBTTTTBBKKKKE",
    "EKKBBBBBBBBKKKKE",
    "EKKKBBBBBBKKKKKE",
    "EKKBKKKKKKBKKKKE",
    "EKKBBBBBBBBKKWKE",
    "EKKBBBBBBBBKKWKE",
    "EKKKBBBBBBKKKWKE",
    "EKKKKKKKKKKKKKKE",
    ".EKKKKKKKKKKKKE.",
    "..EEEEEEEEEEEE..",
]
def render16():
    col = {".": (0, 0, 0, 0), "E": EDGE, "K": BLACK, "B": BLUE, "T": TOP, "W": WHITE}
    img = Image.new("RGBA", (16, 16))
    img.putdata([col[c] for row in PIX16 for c in row])
    return img

SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
def build(out_ico, out_png):
    imgs = {s: (render16() if s == 16 else render(s)) for s in SIZES}
    imgs[256].save(out_ico, format="ICO", sizes=[(s, s) for s in SIZES],
                   append_images=[imgs[s] for s in SIZES if s != 256])
    imgs[256].save(out_png)
    return imgs

if __name__ == "__main__":
    here = Path(__file__).parent
    build(here / "pyoradesk.ico", here / "pyoradesk.png")

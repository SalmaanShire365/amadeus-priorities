"""THROWAWAY: render fictional Quill & Kettle paper documents as scans and phone photos."""

import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "testdocs"
OUT.mkdir(exist_ok=True)
random.seed(7)

CAVEAT = str(HERE / "fonts/Caveat.ttf")
REENIE = str(HERE / "fonts/ReenieBeanie.ttf")
PRINT = sys.argv[2] if len(sys.argv) > 2 else "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"


def paper(w, h, tone=(250, 248, 240), lined=False):
    img = Image.new("RGB", (w, h), tone)
    px = img.load()
    for _ in range(w * h // 40):  # paper grain
        x, y = random.randrange(w), random.randrange(h)
        g = random.randint(-14, 6)
        r, gg, b = px[x, y]
        px[x, y] = (max(0, r + g), max(0, gg + g), max(0, b + g))
    if lined:
        d = ImageDraw.Draw(img)
        for y in range(150, h, 62):
            d.line([(0, y), (w, y)], fill=(170, 195, 225), width=2)
        d.line([(110, 0), (110, h)], fill=(225, 150, 150), width=2)
    return img


def handwrite(img, lines, font_path, size, x0, y0, step, ink, wobble=3.0):
    """One glyph-run per word, each nudged and tilted a little, like a hand would."""
    for i, line in enumerate(lines):
        x = x0 + random.randint(-6, 6)
        y = y0 + i * step
        for word in line.split(" "):
            f = ImageFont.truetype(font_path, size + random.randint(-2, 2))
            tw = int(f.getlength(word)) + 20
            tile = Image.new("RGBA", (tw, size * 2), (0, 0, 0, 0))
            ImageDraw.Draw(tile).text((10, size // 3), word, font=f, fill=ink + (235,))
            tile = tile.rotate(random.uniform(-wobble, wobble), resample=Image.BICUBIC, expand=False)
            img.paste(tile, (x, y + random.randint(-3, 3) - size // 3), tile)
            x += tw - 20 + int(f.getlength(" ")) + random.randint(-2, 4)
    return img


def scan(img, angle=0.8):
    img = img.convert("L").rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    img = img.point(lambda v: 255 if v > 205 else int(v * 0.92))  # scanner contrast
    return img


def phone_photo(img):
    w, h = img.size
    # perspective: the page is tilted away from the camera
    # the page's corners land on this quad in the photo; the rest is table
    coeffs = find_coeffs([(40, 25), (w - 10, 60), (w - 60, h - 15), (10, h - 50)],
                         [(0, 0), (w, 0), (w, h), (0, h)])
    img = img.transform((w, h), Image.PERSPECTIVE, coeffs, Image.BICUBIC, fillcolor=(92, 80, 66))
    # uneven light: a shadow falling from one corner
    shade = Image.new("L", (w, h))
    sd = ImageDraw.Draw(shade)
    for i in range(w):
        sd.line([(i, 0), (i, h)], fill=int(255 - 70 * (1 - i / w) ** 2))
    img = Image.composite(img, Image.new("RGB", (w, h), (0, 0, 0)), shade)
    return img.filter(ImageFilter.GaussianBlur(1.1))


def perspective_coeffs(pa, pb):
    # solve the 8 perspective coefficients without numpy (Gaussian elimination)
    m = []
    for (x, y), (u, v) in zip(pa, pb):
        m.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        m.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    n = 8
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [a - f * b for a, b in zip(m[r], m[c])]
    return [m[i][8] / m[i][i] for i in range(n)]


def find_coeffs(target, source):  # PIL wants the output->input mapping
    return perspective_coeffs(target, source)


# 1. Maya's handwritten to-do list, flatbed scan
todo = paper(1240, 1000, lined=True)
handwrite(todo, ["Mon 26 Oct  -  to do (Maya)"], CAVEAT, 58, 140, 82, 62, (20, 30, 110), wobble=1.5)
handwrite(todo, [
    "Call Hollenby re Darjeeling - still 6 Nov?",
    "Pay Pinnowick invoice PP-2291 by Fri 30 Oct",
    "Pay Maya back $120 (postage top-up 3 Oct)",
    "Insurance renewal due 15 Nov - get 2 quotes!",
    "Lena / Reading Room: send wholesale prices by Thu 29th",
    "Ask Theo for hardware store receipt",
], CAVEAT, 50, 140, 206, 124, (20, 30, 110))
scan(todo).save(OUT / "maya-todo-scan.png")

# 2. Printed invoice, flatbed scan: easy for OCR, and it contradicts the to-do list
inv = paper(1240, 1100, tone=(255, 255, 255))
d = ImageDraw.Draw(inv)
big, mid, small = (ImageFont.truetype(PRINT, s) for s in (46, 30, 26))
d.text((80, 70), "PINNOWICK PACKAGING LTD", font=big, fill=(20, 20, 20))
d.text((80, 130), "Unit 4, Fenner Road, Ashcombe   accounts@pinnowick.example", font=small, fill=(70, 70, 70))
d.text((80, 220), "INVOICE PP-2291", font=mid, fill=(0, 0, 0))
d.text((80, 270), "Invoice date: 22 Oct 2026", font=small, fill=(0, 0, 0))
d.text((80, 310), "Bill to: Quill & Kettle", font=small, fill=(0, 0, 0))
d.line([(80, 380), (1160, 380)], fill=(0, 0, 0), width=2)
d.text((80, 400), "Qty   Description                          Unit      Amount", font=small, fill=(0, 0, 0))
d.text((80, 450), "600   Gift box, kraft, 20 x 15 x 8 cm      2.14      1,284.00", font=small, fill=(0, 0, 0))
d.line([(80, 510), (1160, 510)], fill=(0, 0, 0), width=2)
d.text((700, 540), "Total:  $1,284.00", font=mid, fill=(0, 0, 0))
d.text((80, 640), "Payment terms: net 30, due 21 Nov 2026", font=small, fill=(0, 0, 0))
d.text((80, 690), "PAID 22 Oct 2026 by card ending 4417. Thank you!", font=small, fill=(0, 0, 0))
stamp = Image.new("RGBA", (360, 150), (0, 0, 0, 0))
sd = ImageDraw.Draw(stamp)
sd.rectangle([5, 5, 355, 145], outline=(200, 30, 30, 200), width=7)
sd.text((40, 30), "PAID", font=ImageFont.truetype(PRINT, 80), fill=(200, 30, 30, 200))
stamp = stamp.rotate(14, expand=True, resample=Image.BICUBIC)
inv.paste(stamp, (760, 760), stamp)
scan(inv, angle=-1.2).save(OUT / "pinnowick-invoice-scan.png")

# 3. Scrawled receipt note, phone photo: the hard case
rec = paper(1000, 760, tone=(245, 240, 225))
handwrite(rec, [
    "Brightwell Hardware   27/10/26",
    "shelf brackets x4      $11.60",
    "cable ties                $6.25",
    "TOTAL  $17.85",
    "paid: Theo, cash - for packing bench",
], REENIE, 64, 60, 70, 125, (25, 25, 25), wobble=4)
phone_photo(rec).save(OUT / "hardware-receipt-photo.jpg", quality=72)

print("wrote", sorted(p.name for p in OUT.iterdir()))

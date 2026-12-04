"""Render the SMKTD farewell video (picture only; audio is mixed by mix_audio.py).

Usage:
  python3 render.py <assets_dir> <edl.json> <cues.json> <out.mp4> [--preview T1 T2 ...]

assets_dir must contain: raw.mov, salam_logo.png, school_crest.png (transparent),
poster.jpg and fonts/ (Cormorant Garamond + Montserrat TTFs).

Look: deep navy base with burgundy + champagne-gold accents (the event theme
"Olive Burgundi" blended with the brief's navy/gold), a restrained songket
border, and thin gold "road" swooshes as a quiet nod to Salam Automobile.
"""
import json
import math
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ASSETS, EDL, CUES, OUT = sys.argv[1:5]
PREVIEW = [float(x) for x in sys.argv[6:]] if len(sys.argv) > 5 and sys.argv[5] == "--preview" else None
RAW = f"{ASSETS}/raw.mov"
FONTS = f"{ASSETS}/fonts"

W, H, FPS = 1080, 1920, 30
RAW_DUR = 88.07

# ------------------------------------------------------------------ edit (EDL)
edl = json.load(open(EDL))
SEGS = edl["keep"]                                    # [[raw_a, raw_b], ...]
REMOVAL_ENDS = {round(b, 3) for a, b, _ in edl["removed"]}
SEG_START = np.cumsum([0] + [b - a for a, b in SEGS])  # output offset of each segment
D = float(SEG_START[-1])                              # edited speech length
# a "content" cut (filler/sentence removed) switches punch-in level; a tightened pause only dissolves
ZOOM = []
z = 0
for i, (a, b) in enumerate(SEGS):
    if i > 0 and round(a, 3) in REMOVAL_ENDS:
        z ^= 1
    ZOOM.append(1.0 if z == 0 else 1.075)
DISSOLVE = 0.10                                       # half-length of the cut dissolve (s)


def raw_to_out(r, side):
    """Map a raw-clip time to edited-speech time (times in removed gaps snap to the next/previous kept frame)."""
    for i, (a, b) in enumerate(SEGS):
        if a <= r <= b:
            return SEG_START[i] + (r - a)
        if r < a:
            return SEG_START[i]
    return D


# ------------------------------------------------------------------ timeline (seconds)
V0 = 7.2                       # edited speech starts here
V_END = V0 + D
WIPE_IN = (6.25, 7.25)         # opening: gold-edged wipe from title card to video
WIPE_OUT = (V_END - 0.25, V_END + 0.85)
LT_IN = V0 + raw_to_out(8.44, "start") - 0.1
LT_OUT = V0 + raw_to_out(16.95, "end")
HDR_IN, HDR_OUT = LT_OUT + 0.3, V_END - 0.3
POSTER_IN, POSTER_OUT = V_END + 0.55, V_END + 7.6
MSG_IN, MSG_OUT = V_END + 8.0, V_END + 16.2
CRED_IN, CRED_OUT = V_END + 16.6, V_END + 25.0
TOTAL = V_END + 26.0

# ------------------------------------------------------------------ palette
NAVY = np.array([10, 24, 48], np.float32)
NAVY_HI = np.array([22, 42, 78], np.float32)
BURG = np.array([92, 18, 42], np.float32)           # burgundy
BURG_D = (64, 12, 30)
GOLD = (214, 187, 140)                               # champagne gold
GOLD_HI = (240, 218, 172)
WHITE = (247, 242, 234)

SAFE_L, SAFE_R = 64, 940
SUB_BOTTOM = 1490


def font(name, size):
    return ImageFont.truetype(f"{FONTS}/{name}.ttf", size)


SERIF_SB = "CormorantGaramond-600-normal"
SERIF_IT = "CormorantGaramond-500-italic"
SERIF_SBI = "CormorantGaramond-600-italic"
SANS_LT, SANS_RG, SANS_MD, SANS_SB = "Montserrat-300", "Montserrat-400", "Montserrat-500", "Montserrat-600"


# ------------------------------------------------------------------ easing
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


# ------------------------------------------------------------------ sprites
class Sprite:
    def __init__(self, img, x, y):
        a = np.asarray(img.convert("RGBA"), np.float32) / 255.0
        self.a = a[..., 3:4].copy()
        self.rgb = a[..., :3] * self.a * 255.0
        self.x, self.y = int(round(x)), int(round(y))
        self.h, self.w = a.shape[:2]

    def sub(self, x0, y0, x1, y1):
        s = Sprite.__new__(Sprite)
        s.rgb, s.a = self.rgb[y0:y1, x0:x1], self.a[y0:y1, x0:x1]
        s.x, s.y, s.h, s.w = self.x + x0, self.y + y0, y1 - y0, x1 - x0
        return s


def blend(frame, s, alpha, dx=0, dy=0, mask=None):
    if alpha <= 0.002 or s.w <= 0 or s.h <= 0:
        return
    x, y = s.x + int(round(dx)), s.y + int(round(dy))
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + s.w, W), min(y + s.h, H)
    if x1 <= x0 or y1 <= y0:
        return
    sr = s.rgb[y0 - y:y1 - y, x0 - x:x1 - x]
    sa = s.a[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
    if mask is not None:
        m = mask[y0 - y:y1 - y, x0 - x:x1 - x]
        sa = sa * m
        sr = sr * m
    reg = frame[y0:y1, x0:x1]
    reg *= (1 - sa)
    reg += sr * alpha


def text_size(txt, f, tracking=0):
    if tracking == 0:
        return int(math.ceil(f.getlength(txt))), f.getbbox(txt)[3]
    w = sum(f.getlength(c) for c in txt) + tracking * (len(txt) - 1)
    return int(math.ceil(w)), f.getbbox(txt)[3]


def text_img(txt, f, color, tracking=0, shadow=None):
    tw, _ = text_size(txt, f, tracking)
    asc, desc = f.getmetrics()
    pad = 30
    img = Image.new("RGBA", (tw + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if tracking == 0:
        d.text((pad, pad), txt, font=f, fill=color + (255,))
    else:
        x = pad
        for c in txt:
            d.text((x, pad), c, font=f, fill=color + (255,))
            x += f.getlength(c) + tracking
    if shadow:
        blur, sa = shadow
        a = img.getchannel("A").point(lambda v: int(v * sa)).filter(ImageFilter.GaussianBlur(blur))
        out = Image.merge("RGBA", (Image.new("L", img.size, 4), Image.new("L", img.size, 8), Image.new("L", img.size, 18), a))
        out = out.transform(out.size, Image.AFFINE, (1, 0, 0, 0, 1, -3))
        out.alpha_composite(img)
        img = out
    return img, pad, tw, asc


def fit_font(txt, name, size, max_w, tracking=0):
    while size > 10:
        f = font(name, size)
        if text_size(txt, f, tracking)[0] <= max_w:
            return f
        size -= 1
    return font(name, size)


def centered(txt, f, color, cy, tracking=0, shadow=None, cx=W / 2):
    img, pad, tw, asc = text_img(txt, f, color, tracking, shadow)
    return Sprite(img, cx - tw / 2 - pad, cy - asc / 2 - pad)


SH = (10, 0.6)

# ------------------------------------------------------------------ ornaments
SS = 3  # supersampling for line art


def aa(img_big, size):
    return img_big.resize(size, Image.LANCZOS)


def songket_tile(cell=56, color=GOLD, lw=1.4):
    """One songket-style lattice cell: diamond, inner diamond, centre dot, corner stars."""
    c = cell * SS
    img = Image.new("RGBA", (c, c), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(1, int(lw * SS))
    m = c / 2
    d.polygon([(m, 0), (c, m), (m, c), (0, m)], outline=color + (255,), width=w)
    r = c * 0.22
    d.polygon([(m, m - r), (m + r, m), (m, m + r), (m - r, m)], outline=color + (255,), width=w)
    d.ellipse([m - c * 0.04, m - c * 0.04, m + c * 0.04, m + c * 0.04], fill=color + (255,))
    for (px, py) in ((0, 0), (c, 0), (0, c), (c, c)):
        s = c * 0.09
        d.polygon([(px, py - s), (px + s, py), (px, py + s), (px - s, py)], fill=color + (255,))
    return aa(img, (cell, cell))


def pattern_layer(w, h, cell=56, color=GOLD):
    tile = songket_tile(cell, color)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for yy in range(0, h + cell, cell):
        for xx in range(-cell, w + cell, cell):
            img.paste(tile, (xx, yy), tile)
    return img


def border_band(w, h, top=True):
    """Burgundy band with a faint songket lattice, a gold double rule and a row of
    'pucuk rebung' triangles on its inner edge."""
    fill = np.zeros((h + 40, w, 4), np.float32)
    k = np.linspace(0, 1, h)[:, None]
    k = 1 - k if top else k
    col = np.array(BURG_D, np.float32) * (1 - 0.35 * k[..., None]) + BURG * 0.35 * k[..., None]
    rows = slice(0, h) if top else slice(40, 40 + h)
    fill[rows, :, :3] = col
    fill[rows, :, 3] = 235
    band = Image.fromarray(fill.astype(np.uint8))
    pa = np.asarray(pattern_layer(w, h, 48, GOLD)).astype(np.float32)
    pa[..., 3] *= 0.30
    band.alpha_composite(Image.fromarray(pa.astype(np.uint8)), (0, 0 if top else 40))
    big = Image.new("RGBA", (w * SS, (h + 40) * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    edge = h * SS if top else 40 * SS
    sgn = 1 if top else -1
    d.line([(0, edge), (w * SS, edge)], fill=GOLD + (255,), width=int(2.2 * SS))
    d.line([(0, edge - sgn * 7 * SS), (w * SS, edge - sgn * 7 * SS)], fill=GOLD + (200,), width=int(1.0 * SS))
    tw_, th_ = 30 * SS, 16 * SS
    for x in range(0, w * SS + tw_, tw_):
        d.polygon([(x, edge + sgn * 3 * SS), (x + tw_, edge + sgn * 3 * SS), (x + tw_ / 2, edge + sgn * (3 * SS + th_))],
                  outline=GOLD + (190,), width=int(1.1 * SS))
        cy = edge + sgn * (3 * SS + th_ * 0.42)
        d.ellipse([x + tw_ / 2 - 2 * SS, cy - 2 * SS, x + tw_ / 2 + 2 * SS, cy + 2 * SS], fill=GOLD + (200,))
    band.alpha_composite(aa(big, (w, h + 40)))
    return band


def bezier(p0, p1, p2, p3, n=900):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


class Stroke:
    """A tapered curve that can be 'drawn on': alpha plus a per-pixel arc parameter (0..1)."""

    def __init__(self, pts, width, color, x0, y0, w, h):
        bw, bh = w * SS, h * SS
        alpha = np.zeros((bh, bw), np.float32)
        param = np.full((bh, bw), 2.0, np.float32)
        n = len(pts)
        r = width * SS / 2
        for i, (px, py) in enumerate(pts):
            k = i / (n - 1)
            amp = math.sin(math.pi * k) ** 0.6
            rr = max(0.6 * SS, r * (0.35 + 0.65 * amp))
            cx, cy = (px - x0) * SS, (py - y0) * SS
            xa, xb = int(max(0, cx - rr - 2)), int(min(bw, cx + rr + 3))
            ya, yb = int(max(0, cy - rr - 2)), int(min(bh, cy + rr + 3))
            if xa >= xb or ya >= yb:
                continue
            gy, gx = np.mgrid[ya:yb, xa:xb]
            dist = np.sqrt((gx - cx) ** 2 + (gy - cy) ** 2)
            cov = np.clip(rr - dist + 0.5, 0, 1) * (0.25 + 0.75 * amp)
            sub = alpha[ya:yb, xa:xb]
            np.maximum(sub, cov, out=sub)
            psub = param[ya:yb, xa:xb]
            np.minimum(psub, np.where(cov > 0, k, 2.0), out=psub)
        a = cv2.resize(alpha, (w, h), interpolation=cv2.INTER_AREA)
        p = cv2.resize(param, (w, h), interpolation=cv2.INTER_NEAREST)
        self.param = p[..., None]
        img = np.zeros((h, w, 4), np.float32)
        img[..., :3] = color
        img[..., 3] = a * 255
        self.sprite = Sprite(Image.fromarray(img.astype(np.uint8)), x0, y0)

    def draw(self, frame, progress, alpha=1.0):
        if progress <= 0:
            return
        m = np.clip((progress - self.param) / 0.04, 0, 1)
        blend(frame, self.sprite, alpha, mask=m)


def swooshes(region_y, h=420):
    """Two parallel flowing gold lines, like a road curving away."""
    strokes = []
    specs = [((-60, 330), (300, 360), (600, 40), (1140, 120), 2.6, 0.95),
             ((-60, 372), (330, 398), (640, 82), (1140, 172), 1.4, 0.6)]
    for p0, p1, p2, p3, wdt, al in specs:
        pts = bezier(*(np.array(p, np.float32) for p in (p0, p1, p2, p3)))
        pts[:, 1] += region_y
        st = Stroke(pts, wdt, GOLD, 0, region_y, W, h)
        st.sprite.a *= al
        st.sprite.rgb *= al
        strokes.append(st)
    return strokes


def divider_sprite(cx, cy, half=110):
    """Gold rule fading toward both ends with a centred diamond and two small satellites."""
    w = 2 * half + 40
    big = Image.new("RGBA", (w * SS, 60 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    mid = 30 * SS
    for i in range((half - 22) * SS):
        a = int(235 * clamp(i / (half * 0.55 * SS)))
        d.line([(20 * SS + i, mid - 1), (20 * SS + i, mid + 1)], fill=GOLD + (a,))
        d.line([(w * SS - 21 * SS - i, mid - 1), (w * SS - 21 * SS - i, mid + 1)], fill=GOLD + (a,))
    m = w * SS / 2
    s = 7 * SS
    d.polygon([(m, mid - s), (m + s, mid), (m, mid + s), (m - s, mid)], fill=GOLD + (255,))
    s2 = 3 * SS
    for off in (-14 * SS, 14 * SS):
        d.polygon([(m + off, mid - s2), (m + off + s2, mid), (m + off, mid + s2), (m + off - s2, mid)], fill=GOLD + (220,))
    return Sprite(aa(big, (w, 60)), cx - w / 2, cy - 30)


def hairline(w, cx, cy, color=GOLD, thick=2):
    big = Image.new("RGBA", ((w + 40) * SS, 20 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    for i in range(w * SS):
        k = min(i, w * SS - 1 - i) / (w * SS * 0.2)
        d.line([(20 * SS + i, 10 * SS - thick * SS / 2), (20 * SS + i, 10 * SS + thick * SS / 2)], fill=color + (int(255 * clamp(k)),))
    return Sprite(aa(big, (w + 40, 20)), cx - w / 2 - 20, cy - 10)


def logo_card(logo, card_w, card_h, radius, shadow=True):
    """Salam Automobile logo, untouched, on a white card matching its own white background."""
    src = logo.convert("RGB")
    arr = np.asarray(src).astype(np.int16)
    ys, xs = np.where((arr < 235).any(axis=2))
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    m = int(0.04 * (bx1 - bx0))
    crop = src.crop((max(0, bx0 - m), max(0, by0 - m), min(src.width, bx1 + m), min(src.height, by1 + m)))
    sc = min(card_w * 0.86 / crop.width, card_h * 0.80 / crop.height)
    lw, lh = int(crop.width * sc), int(crop.height * sc)
    crop = crop.resize((lw, lh), Image.LANCZOS)
    pad = 40
    img = Image.new("RGBA", (card_w + 2 * pad, card_h + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("L", img.size, 0)
        ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 8, pad + card_w, pad + card_h + 8], radius, fill=140)
        sh = sh.filter(ImageFilter.GaussianBlur(16))
        img = Image.merge("RGBA", (Image.new("L", img.size, 2), Image.new("L", img.size, 6), Image.new("L", img.size, 16), sh))
    cm = Image.new("L", img.size, 0)
    ImageDraw.Draw(cm).rounded_rectangle([pad, pad, pad + card_w, pad + card_h], radius, fill=255)
    white = Image.new("RGBA", img.size, (254, 254, 255, 255))
    white.paste(crop, (pad + (card_w - lw) // 2, pad + (card_h - lh) // 2))
    card = Image.new("RGBA", img.size, (0, 0, 0, 0))
    card.paste(white, (0, 0), cm)
    kl = Image.new("RGBA", (img.size[0] * SS, img.size[1] * SS), (0, 0, 0, 0))
    ImageDraw.Draw(kl).rounded_rectangle([pad * SS, pad * SS, (pad + card_w) * SS, (pad + card_h) * SS], radius * SS,
                                         outline=GOLD + (255,), width=int(1.6 * SS))
    img.alpha_composite(card)
    img.alpha_composite(aa(kl, img.size))
    return img, pad


def crest_sprite(crest, height, cx, cy, glow=True):
    sc = height / crest.height
    im = crest.resize((int(crest.width * sc), height), Image.LANCZOS)
    pad = 60
    canvas = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    if glow:
        a = Image.new("L", canvas.size, 0)
        a.paste(im.getchannel("A"), (pad, pad))
        a = a.filter(ImageFilter.GaussianBlur(height * 0.09)).point(lambda v: int(v * 0.45))
        canvas = Image.merge("RGBA", (Image.new("L", canvas.size, GOLD[0]), Image.new("L", canvas.size, GOLD[1]), Image.new("L", canvas.size, GOLD[2]), a))
    sh = Image.new("L", canvas.size, 0)
    sh.paste(im.getchannel("A"), (pad, pad + 5))
    sh = sh.filter(ImageFilter.GaussianBlur(7)).point(lambda v: int(v * 0.5))
    canvas.alpha_composite(Image.merge("RGBA", (Image.new("L", canvas.size, 0), Image.new("L", canvas.size, 0), Image.new("L", canvas.size, 8), sh)))
    canvas.alpha_composite(im, (pad, pad))
    return Sprite(canvas, cx - canvas.width / 2, cy - canvas.height / 2)


# ------------------------------------------------------------------ backgrounds
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
rr = np.sqrt(((xx - W * 0.5) / (W * 0.9)) ** 2 + ((yy - H * 0.47) / (H * 0.6)) ** 2)
k = np.clip(1 - rr, 0, 1) ** 1.5
BG = NAVY[None, None, :] * (1 - k[..., None]) + NAVY_HI[None, None, :] * k[..., None]
for (cx, cy, s) in ((0, H, 620), (W, 0, 560)):        # burgundy warmth from two corners
    g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * s ** 2))[..., None]
    BG = BG * (1 - 0.42 * g) + BURG[None, None, :] * 0.42 * g
BG *= (1 - 0.30 * np.clip(rr - 0.65, 0, 1)[..., None])
lat = np.asarray(pattern_layer(W, H, 90, GOLD)).astype(np.float32) / 255   # faint lattice, kept off the centre
lat_mask = np.clip((rr - 0.38) / 0.5, 0, 1)[..., None] * 0.05
BG = BG * (1 - lat[..., 3:4] * lat_mask) + lat[..., :3] * 255 * lat[..., 3:4] * lat_mask
del lat, lat_mask, yy, xx, rr, k
rng = np.random.default_rng(3)
GRAIN = [rng.normal(0, 1.5, (H, W, 1)).astype(np.float32) for _ in range(4)]
GLOW_R = 560
gy, gx = np.mgrid[-GLOW_R:GLOW_R, -GLOW_R:GLOW_R].astype(np.float32)
GLOW = np.exp(-(gx ** 2 + gy ** 2) / (2 * (GLOW_R * 0.42) ** 2))[..., None] * np.array(GOLD, np.float32)[None, None, :] * 0.09
del gx, gy

BAND_H = 120
BAND_TOP = Sprite(border_band(W, BAND_H, top=True), 0, 0)
BAND_BOT = Sprite(border_band(W, BAND_H, top=False), 0, H - BAND_H - 40)


def bg_frame(t, n, bands=1.0):
    f = BG.copy()
    cx = int(W * 0.5 + 230 * math.sin(t * 0.21))
    cy = int(H * 0.42 + 170 * math.cos(t * 0.17))
    x0, y0 = cx - GLOW_R, cy - GLOW_R
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0, dx1, dy1 = max(0, x0), max(0, y0), min(W, x0 + 2 * GLOW_R), min(H, y0 + 2 * GLOW_R)
    f[dy0:dy1, dx0:dx1] += GLOW[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
    if bands > 0:
        blend(f, BAND_TOP, 1.0, dy=-(BAND_H + 40) * (1 - ease_out(bands)))
        blend(f, BAND_BOT, 1.0, dy=(BAND_H + 40) * (1 - ease_out(bands)))
    f += GRAIN[n % 4]
    return f


# ------------------------------------------------------------------ assets & sprites
salam = Image.open(f"{ASSETS}/salam_logo.png")
crest = Image.open(f"{ASSETS}/school_crest.png").convert("RGBA")
poster = Image.open(f"{ASSETS}/poster.jpg").convert("RGB")

# --- opening title
T = {}
T["crest"] = crest_sprite(crest, 250, W / 2, 500)
T["rule"] = hairline(150, W / 2, 700)
f1 = fit_font("SETULUS PENGHARGAAN,", SERIF_SB, 84, 900, tracking=5)
T["l1"] = centered("SETULUS PENGHARGAAN,", f1, WHITE, 790, tracking=5, shadow=SH)
T["l2"] = centered("SEJUTA KENANGAN", f1, GOLD, 893, tracking=5, shadow=SH)
T["l2_hi"] = centered("SEJUTA KENANGAN", f1, GOLD_HI, 893, tracking=5)
T["div"] = divider_sprite(W / 2, 990)
f3 = fit_font("Majlis Perpisahan Guru Tingkatan Enam", SERIF_IT, 48, 880)
T["l3"] = centered("Majlis Perpisahan Guru Tingkatan Enam", f3, WHITE, 1070, shadow=SH)
f4 = fit_font("SMK TAMAN DESA (SMKTD)", SANS_MD, 26, 860, tracking=7)
T["l4"] = centered("SMK TAMAN DESA (SMKTD)", f4, GOLD, 1145, tracking=7, shadow=SH)
SWOOSH = swooshes(1230)

# --- lower third
LT_X, LT_Y, LT_H = SAFE_L, 1176, 190
lt_name_f = fit_font("MUHAMMAD NABIL AHNAF", SANS_SB, 38, 540, tracking=3)
lt_sub_f = font(SERIF_SBI, 34)
n_img, n_pad, n_w, _ = text_img("MUHAMMAD NABIL AHNAF", lt_name_f, WHITE, tracking=3)
a_img, a_pad, a_w, _ = text_img("Alumni Pelajar Tingkatan 6 SMKTD", lt_sub_f, GOLD)
b_img, b_pad, b_w, _ = text_img("Founder Salam Automobile", lt_sub_f, WHITE)
LOGO_W, LOGO_H = 156, 122
lt_w = min(SAFE_R - SAFE_L, 38 + max(n_w, a_w, b_w) + 34 + LOGO_W + 24)
tx = LT_X + 38
LT = {
    "name": Sprite(n_img, tx - n_pad, LT_Y + 26 - n_pad),
    "l2": Sprite(a_img, tx - a_pad, LT_Y + 84 - a_pad),
    "l3": Sprite(b_img, tx - b_pad, LT_Y + 128 - b_pad),
}
lc, lc_pad = logo_card(salam, LOGO_W, LOGO_H, 10, shadow=False)
LT["logo"] = Sprite(lc, LT_X + lt_w - 24 - LOGO_W - lc_pad, LT_Y + (LT_H - LOGO_H) / 2 - lc_pad)
pg = np.zeros((LT_H, lt_w, 4), np.float32)              # navy -> burgundy panel
gx_ = np.linspace(0, 1, lt_w)[None, :, None]
pg[..., :3] = NAVY * (1 - gx_ * 0.85) + BURG * (gx_ * 0.85)
pg[..., 3] = 255 * (0.86 - 0.06 * gx_[..., 0])
panel = Image.fromarray(pg.astype(np.uint8))
pat = np.asarray(pattern_layer(lt_w, LT_H, 38, GOLD)).astype(np.float32)
pat[..., 3] *= 0.10
panel.alpha_composite(Image.fromarray(pat.astype(np.uint8)))
pm = Image.new("L", (lt_w, LT_H), 0)
ImageDraw.Draw(pm).rounded_rectangle([0, 0, lt_w - 1, LT_H - 1], 8, fill=255)
panel.putalpha(Image.fromarray((np.asarray(panel.getchannel("A")).astype(np.float32) * np.asarray(pm) / 255).astype(np.uint8)))
LT["panel"] = Sprite(panel, LT_X, LT_Y)
LT["top"] = Sprite(Image.new("RGBA", (lt_w, 2), GOLD + (255,)), LT_X, LT_Y - 5)
LT["bot"] = Sprite(Image.new("RGBA", (lt_w, 2), GOLD + (200,)), LT_X, LT_Y + LT_H + 3)
LT["bar"] = Sprite(Image.new("RGBA", (6, LT_H), GOLD + (255,)), LT_X, LT_Y)
LT["rule"] = Sprite(Image.new("RGBA", (64, 2), GOLD + (230,)), tx, LT_Y + 70)

# --- top header during the speech (school identity)
HDR = {}
HDR["crest"] = crest_sprite(crest, 78, SAFE_L + 34, 268, glow=False)
img, pad, _, _ = text_img("MAJLIS PERPISAHAN GURU TINGKATAN ENAM", font(SANS_SB, 18), GOLD_HI, tracking=3, shadow=(5, 0.9))
HDR["t1"] = Sprite(img, SAFE_L + 86 - pad, 240 - pad)
img, pad, _, _ = text_img("SMK Taman Desa", font(SERIF_SB, 34), WHITE, tracking=1, shadow=(5, 0.9))
HDR["t2"] = Sprite(img, SAFE_L + 86 - pad, 264 - pad)
TOPSHADE = (np.linspace(1, 0, 420) ** 1.3)[:, None, None].astype(np.float32) * 0.78

# --- subtitles
SUB_F = font(SANS_MD, 40)
SUB_MAXW = 800
SUB_CX = (SAFE_L + SAFE_R) / 2


def wrap(txt, f, maxw):
    words = txt.split()
    if f.getlength(txt) <= maxw:
        return [txt]
    for n in (2, 3):
        lines, rem = [], words[:]
        target = f.getlength(" ".join(words)) / n
        for _ in range(n - 1):
            acc, j = [], 0
            while j < len(rem) and (f.getlength(" ".join(acc + [rem[j]])) <= target * 1.08 or not acc):
                acc.append(rem[j])
                j += 1
            lines.append(" ".join(acc))
            rem = rem[j:]
        lines.append(" ".join(rem))
        if all(f.getlength(l) <= maxw for l in lines):
            return lines
    return lines


def sub_sprite(txt):
    parts = txt.split("\n")
    lines = parts if all(SUB_F.getlength(p) <= SUB_MAXW for p in parts) else wrap(txt.replace("\n", " "), SUB_F, SUB_MAXW)
    asc, desc = SUB_F.getmetrics()
    lh = int(SUB_F.size * 1.32)
    tw = int(max(SUB_F.getlength(l) for l in lines))
    px, py = 28, 16
    bw, bh = tw + 2 * px, lh * len(lines) + 2 * py - (lh - asc - desc) - 4
    pad = 30
    m = Image.new("L", (bw + 2 * pad, bh + 2 * pad), 0)
    ImageDraw.Draw(m).rounded_rectangle([pad, pad, pad + bw, pad + bh], 14, fill=int(255 * 0.62))
    img = Image.merge("RGBA", (Image.new("L", m.size, 10), Image.new("L", m.size, 24), Image.new("L", m.size, 48), m))
    d = ImageDraw.Draw(img)
    d.line([(pad + bw / 2 - 18, pad + bh - 1), (pad + bw / 2 + 18, pad + bh - 1)], fill=GOLD + (230,), width=2)
    for i, l in enumerate(lines):
        d.text((pad + (bw - SUB_F.getlength(l)) / 2, pad + py + i * lh - 3), l, font=SUB_F, fill=WHITE + (255,))
    return Sprite(img, SUB_CX - bw / 2 - pad, SUB_BOTTOM - bh - pad)


SUBS = []
for a, b, txt in json.load(open(CUES)):
    oa, ob = raw_to_out(a, "start"), raw_to_out(b, "end")
    if ob - oa >= 0.3:
        SUBS.append([V0 + oa, V0 + ob, sub_sprite(txt)])
SUB_FADE = 0.15
# back-to-back captions switch cleanly (no overlap); isolated ones fade in/out
SUBS = [(a, b, s, i > 0 and a - SUBS[i - 1][1] < 0.3, i + 1 < len(SUBS) and SUBS[i + 1][0] - b < 0.3)
        for i, (a, b, s) in enumerate(SUBS)]


def sub_alpha(t, a, b, joined_prev, joined_next):
    if joined_prev and t < a or joined_next and t >= b:
        return 0.0
    fin = 1.0 if joined_prev else clamp((t - a + SUB_FADE) / SUB_FADE)
    fout = 1.0 if joined_next else clamp((b + SUB_FADE - t) / SUB_FADE)
    return fin * fout

# --- closing: poster (framed, slow Ken Burns)
PW = 820
PH = int(poster.height * PW / poster.width)
PY = (H - PH) // 2 + 20
POSTER_BIG = np.asarray(poster.resize((int(PW * 1.12), int(PH * 1.12)), Image.LANCZOS)).astype(np.float32)
pf = Image.new("RGBA", (PW + 120, PH + 120), (0, 0, 0, 0))
sh = Image.new("L", pf.size, 0)
ImageDraw.Draw(sh).rectangle([60, 72, 60 + PW, 72 + PH], fill=170)
sh = sh.filter(ImageFilter.GaussianBlur(22))
pf = Image.merge("RGBA", (Image.new("L", pf.size, 2), Image.new("L", pf.size, 4), Image.new("L", pf.size, 12), sh))
fr = Image.new("RGBA", (pf.size[0] * SS, pf.size[1] * SS), (0, 0, 0, 0))
fd = ImageDraw.Draw(fr)
fd.rectangle([50 * SS, 50 * SS, (70 + PW) * SS, (70 + PH) * SS], outline=GOLD + (255,), width=int(2 * SS))
fd.rectangle([56 * SS, 56 * SS, (64 + PW) * SS, (64 + PH) * SS], outline=GOLD + (150,), width=int(1 * SS))
for (cx_, cy_) in ((50, 50), (70 + PW, 50), (50, 70 + PH), (70 + PW, 70 + PH)):
    s = 9 * SS
    fd.polygon([(cx_ * SS, cy_ * SS - s), (cx_ * SS + s, cy_ * SS), (cx_ * SS, cy_ * SS + s), (cx_ * SS - s, cy_ * SS)], fill=GOLD + (255,))
pf.alpha_composite(aa(fr, pf.size))
POSTER_FRAME = Sprite(pf, (W - PW) / 2 - 60, PY - 60)
POSTER_CAP = centered("GURU TINGKATAN 6  ·  SMK TAMAN DESA", font(SANS_MD, 21), GOLD, PY - 62, tracking=5, shadow=SH)

# --- closing: message
msg_f = fit_font("pengorbanan dan kenangan yang", SERIF_IT, 62, 880)
MSG = [("crest", crest_sprite(crest, 150, W / 2, 520))]
y = 700
for item in [("Terima kasih atas segala ilmu,", WHITE), ("pengorbanan dan kenangan", WHITE), ("yang telah diberikan.", WHITE), None,
             ("Jasa dan bakti kalian akan", GOLD), ("sentiasa terpahat dalam ingatan.", GOLD)]:
    if item is None:
        MSG.append(("div", divider_sprite(W / 2, y + 20, half=90)))
        y += 112
        continue
    MSG.append(("txt", centered(item[0], fit_font(item[0], SERIF_IT, msg_f.size, 900), item[1], y, shadow=SH)))
    y += 78

# --- closing: credit
C = {}
C["by"] = centered("DISAMPAIKAN OLEH", font(SANS_MD, 24), GOLD, 600, tracking=8, shadow=SH)
C["name"] = centered("MUHAMMAD NABIL AHNAF", fit_font("MUHAMMAD NABIL AHNAF", SERIF_SB, 70, 900, tracking=3), WHITE, 684, tracking=3, shadow=SH)
C["rule"] = hairline(100, W / 2, 752)
C["a1"] = centered("Alumni Pelajar Tingkatan 6 SMKTD", font(SANS_RG, 31), WHITE, 806, shadow=SH)
C["a2"] = centered("Founder Salam Automobile", font(SANS_RG, 31), GOLD, 856, shadow=SH)
cl, cl_pad = logo_card(salam, 300, 214, 16)
C["logo"] = Sprite(cl, W / 2 - 150 - cl_pad, 935 - cl_pad)
C["div"] = divider_sprite(W / 2, 1238, half=70)
C["crest"] = crest_sprite(crest, 92, W / 2, 1330, glow=False)
foot = "Majlis Perpisahan Guru Tingkatan Enam  ·  SMK Taman Desa"
C["foot"] = centered(foot, fit_font(foot, SANS_LT, 22, 860), WHITE, 1420, shadow=SH)


# ------------------------------------------------------------------ animation helpers
def light_sweep(frame, s_base, s_hi, t, t0, dur=1.3, alpha=1.0):
    """Gold text with a soft bright band sliding across it once."""
    blend(frame, s_base, alpha)
    p = (t - t0) / dur
    if 0 < p < 1:
        xs = np.arange(s_hi.w, dtype=np.float32)[None, :, None]
        ys = np.arange(s_hi.h, dtype=np.float32)[:, None, None]
        c = -200 + p * (s_hi.w + 400)
        blend(frame, s_hi, alpha * 0.9, mask=np.exp(-(((xs + 0.35 * ys) - c) / 70) ** 2))


YS = np.arange(H, dtype=np.float32)[:, None, None]


def wipe(frame_a, frame_b, p):
    """Soft upward wipe from a to b, led by a thin glowing gold line."""
    if p <= 0:
        return frame_a
    if p >= 1:
        return frame_b
    edge = (H + 160) * (1 - ease_in_out(p)) - 80
    m = np.clip((YS - edge) / 90 + 0.5, 0, 1)
    out = frame_a * (1 - m) + frame_b * m
    glow = np.exp(-((YS - edge) / 5) ** 2) * 0.8 + np.exp(-((YS - edge) / 38) ** 2) * 0.22
    return out + glow * np.array(GOLD_HI, np.float32)[None, None, :] * 0.9


# ------------------------------------------------------------------ speech video frames
GRADE = ("fps=30,"
         "zscale=tin=arib-std-b67:t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
         "tonemap=tonemap=mobius:param=0.3:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv444p,"
         "colortemperature=temperature=5700:mix=0.4,"
         "huesaturation=colors=c+b:saturation=-0.35,huesaturation=colors=g:saturation=-0.10,"
         "curves=all='0/0.02 0.25/0.225 0.5/0.5 0.78/0.795 1/0.955',"
         "eq=contrast=1.03:saturation=0.96:gamma=0.985,"
         "vignette=angle=PI/5.5:mode=forward,"
         "scale=in_color_matrix=bt709:in_range=tv:flags=accurate_rnd+full_chroma_int,format=rgb24")
RAW_FRAMES = int(RAW_DUR * FPS) - 1


def speech_sources(u):
    """[(raw frame index, zoom, segment progress, weight)] for edited-speech time u."""
    u = clamp(u, 0, D + 1.0)
    i = min(int(np.searchsorted(SEG_START, u, side="right") - 1), len(SEGS) - 1)

    def src(seg, uu):
        sa, sb = SEGS[seg]
        r = sa + (uu - SEG_START[seg])
        return clamp(int(round(r * FPS)), 0, RAW_FRAMES), ZOOM[seg], (uu - SEG_START[seg]) / max(0.1, sb - sa)

    if i + 1 < len(SEGS) and u > SEG_START[i + 1] - DISSOLVE:
        w = ease((u - (SEG_START[i + 1] - DISSOLVE)) / (2 * DISSOLVE))
        return [(*src(i, u), 1 - w), (*src(i + 1, u), w)]
    if i > 0 and u < SEG_START[i] + DISSOLVE:
        w = ease((u - (SEG_START[i] - DISSOLVE)) / (2 * DISSOLVE))
        return [(*src(i - 1, u), 1 - w), (*src(i, u), w)]
    return [(*src(i, u), 1.0)]


def transform(img, zoom, prog):
    """Gentle push-in through each segment on top of the punch-in level, centred on the face."""
    z = zoom * (1.0 + 0.018 * clamp(prog, 0, 1.3))
    cx, cy = W / 2, 820
    M = np.array([[z, 0, cx - z * cx], [0, z, cy - z * cy]], np.float32)
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


class FrameStore:
    """Sequential decode of the graded raw clip, keeping only the frames the edit uses."""

    def __init__(self, needed, start_idx=0):
        self.needed = needed
        cmd = ["ffmpeg", "-v", "error", "-ss", f"{start_idx / FPS:.4f}", "-i", RAW, "-vf", GRADE, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=W * H * 3 * 2)
        self.next = start_idx
        self.cache = {}
        self.last = None

    def get(self, idx):
        while self.next <= idx:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                self.next = 10 ** 9
                break
            fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            if self.next in self.needed:
                self.cache[self.next] = fr
            self.last = fr
            self.next += 1
        return self.cache.get(idx, self.last)

    def drop_before(self, idx):
        for k in [k for k in self.cache if k < idx]:
            del self.cache[k]


def speech_frame(u, store):
    srcs = speech_sources(u)
    acc = None
    for idx, zoom, prog, w in srcs:
        fr = transform(store.get(idx), zoom, prog).astype(np.float32)
        acc = fr * w if acc is None else acc + fr * w
    store.drop_before(min(s[0] for s in srcs) - 2)
    return acc


# ------------------------------------------------------------------ layers
def title_layer(frame, t):
    out = 1 - ease((t - 5.7) / 0.6)
    if out <= 0:
        return
    for i, st in enumerate(SWOOSH):
        st.draw(frame, ease_in_out((t - 1.0 - 0.25 * i) / 2.4), alpha=out)
    blend(frame, T["crest"], ease((t - 0.5) / 1.1) * out, dy=16 * (1 - ease_out((t - 0.5) / 1.4)))
    rw = ease_out((t - 1.3) / 1.0)
    if rw > 0:
        s = T["rule"]
        cut = int(s.w / 2 * (1 - rw))
        blend(frame, s.sub(cut, 0, s.w - cut, s.h), out)
    blend(frame, T["l1"], ease((t - 1.5) / 1.0) * out, dy=14 * (1 - ease_out((t - 1.5) / 1.4)))
    a2 = ease((t - 2.0) / 1.0) * out
    if a2 > 0:
        light_sweep(frame, T["l2"], T["l2_hi"], t, 3.1, alpha=a2)
    for key, t0 in (("div", 2.6), ("l3", 2.9), ("l4", 3.25)):
        blend(frame, T[key], ease((t - t0) / 1.0) * out, dy=12 * (1 - ease_out((t - t0) / 1.4)))


def lower_third(frame, t):
    tin = t - LT_IN
    aout = 1 - ease((t - (LT_OUT - 0.55)) / 0.55)
    lw = int(LT["top"].w * ease_out(tin / 0.55))          # gold keyline draws in
    if lw > 1:
        blend(frame, LT["top"].sub(0, 0, lw, 2), aout)
    ph = int(LT_H * ease_out((tin - 0.25) / 0.55))        # panel unfolds down from it
    if ph > 1:
        blend(frame, LT["panel"].sub(0, 0, LT["panel"].w, ph), aout)
        blend(frame, LT["bar"].sub(0, 0, 6, ph), aout)
    bw = int(LT["bot"].w * ease_out((tin - 0.75) / 0.5))
    if bw > 1:
        blend(frame, LT["bot"].sub(LT["bot"].w - bw, 0, LT["bot"].w, 2), aout)
    for key, t0 in (("name", 0.55), ("rule", 0.75), ("l2", 0.8), ("l3", 0.95)):
        blend(frame, LT[key], ease((tin - t0) / 0.5) * aout, dx=-14 * (1 - ease_out((tin - t0) / 0.7)))
    a = ease((tin - 1.0) / 0.6) * aout
    if a > 0:
        s = 0.92 + 0.08 * ease_out((tin - 1.0) / 0.8)
        lg = LT["logo"]
        if s < 0.999:
            img = cv2.resize(np.concatenate([lg.rgb, lg.a * 255], 2), None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            sp = Sprite.__new__(Sprite)
            sp.rgb, sp.a = img[..., :3], img[..., 3:4] / 255
            sp.h, sp.w = img.shape[:2]
            sp.x, sp.y = int(lg.x + (lg.w - sp.w) / 2), int(lg.y + (lg.h - sp.h) / 2)
            blend(frame, sp, a)
        else:
            blend(frame, lg, a)


def header(frame, t):
    a = ease((t - HDR_IN) / 0.9) * (1 - ease((t - (HDR_OUT - 0.6)) / 0.6))
    if a <= 0:
        return
    frame[:420] = frame[:420] * (1 - TOPSHADE * a) + TOPSHADE * a * NAVY
    blend(frame, HDR["crest"], a)
    blend(frame, HDR["t1"], a, dx=-10 * (1 - ease_out((t - HDR_IN) / 1.0)))
    blend(frame, HDR["t2"], a, dx=-10 * (1 - ease_out((t - HDR_IN - 0.15) / 1.0)))


def poster_layer(frame, t):
    tin = t - POSTER_IN
    a = ease(tin / 1.0) * (1 - ease((t - (POSTER_OUT - 0.8)) / 0.8))
    if a <= 0:
        return
    rise = 30 * (1 - ease_out(tin / 1.4))
    blend(frame, POSTER_CAP, ease((tin - 0.4) / 1.0) * a)
    blend(frame, POSTER_FRAME, a, dy=rise)
    p = clamp(tin / (POSTER_OUT - POSTER_IN))
    z = 1.0 + 0.10 * ease_in_out(p)                        # slow push toward the teachers
    bh, bw = POSTER_BIG.shape[:2]
    cw, ch = bw / z, bh / z
    cx, cy = bw / 2, bh * (0.5 + 0.06 * ease_in_out(p))
    x0, y0 = int(clamp(cx - cw / 2, 0, bw - cw)), int(clamp(cy - ch / 2, 0, bh - ch))
    img = cv2.resize(POSTER_BIG[y0:y0 + int(ch), x0:x0 + int(cw)], (PW, PH), interpolation=cv2.INTER_AREA)
    X, Y = (W - PW) // 2, int(PY + rise)
    frame[Y:Y + PH, X:X + PW] = frame[Y:Y + PH, X:X + PW] * (1 - a) + img * a


def message_layer(frame, t):
    out = 1 - ease((t - (MSG_OUT - 0.8)) / 0.8)
    for i, st in enumerate(SWOOSH):
        st.draw(frame, ease_in_out((t - MSG_IN - 0.6 - 0.25 * i) / 2.6), alpha=0.6 * out)
    for i, (kind, s) in enumerate(MSG):
        t0 = MSG_IN + 0.1 + i * 0.36 + (0.3 if i > 4 else 0)
        blend(frame, s, ease((t - t0) / 1.1) * out, dy=12 * (1 - ease_out((t - t0) / 1.5)))


def credit_layer(frame, t):
    out = 1 - ease((t - (CRED_OUT - 1.0)) / 1.0)
    for key, d0 in (("by", 0.0), ("name", 0.3), ("rule", 0.6), ("a1", 0.8), ("a2", 1.0), ("logo", 1.35), ("div", 1.8), ("crest", 2.0), ("foot", 2.2)):
        t0 = CRED_IN + d0
        blend(frame, C[key], ease((t - t0) / 1.0) * out, dy=10 * (1 - ease_out((t - t0) / 1.4)))


def compose(t, n, store):
    vid = None
    if WIPE_IN[0] <= t <= WIPE_OUT[1]:
        vid = speech_frame(t - V0, store)
        if LT_IN <= t <= LT_OUT:
            lower_third(vid, t)
        header(vid, t)
        for a, b, s, jp, jn in SUBS:
            if a - SUB_FADE <= t <= b + SUB_FADE:
                blend(vid, s, sub_alpha(t, a, b, jp, jn))

    if t < WIPE_IN[1]:
        bg = bg_frame(t, n, bands=ease_out((t - 0.2) / 1.2))
        title_layer(bg, t)
        if t < 0.9:
            bg *= ease(t / 0.9)
        return bg if vid is None else wipe(bg, vid, (t - WIPE_IN[0]) / (WIPE_IN[1] - WIPE_IN[0]))

    if t <= WIPE_OUT[0]:
        return vid

    bg = bg_frame(t, n)
    if POSTER_IN - 0.1 < t < POSTER_OUT + 0.1:
        poster_layer(bg, t)
    if MSG_IN - 0.1 < t < MSG_OUT + 0.1:
        message_layer(bg, t)
    if CRED_IN - 0.1 < t < CRED_OUT + 0.1:
        credit_layer(bg, t)
    if t > TOTAL - 1.5:
        bg *= 1 - ease((t - (TOTAL - 1.5)) / 1.4)
    if vid is not None and t < WIPE_OUT[1]:
        return wipe(vid, bg, (t - WIPE_OUT[0]) / (WIPE_OUT[1] - WIPE_OUT[0]))
    return bg


def to_u8(f):
    return np.clip(f + 0.5, 0, 255).astype(np.uint8)


print(f"speech {D:.2f}s, total {TOTAL:.2f}s, V0 {V0}, V_END {V_END:.2f}", flush=True)
if PREVIEW:
    for t in PREVIEW:
        idxs = {s[0] for s in speech_sources(t - V0)} if WIPE_IN[0] <= t <= WIPE_OUT[1] else set()
        store = FrameStore(idxs, max(0, min(idxs) - 1) if idxs else 0)
        Image.fromarray(to_u8(compose(t, int(t * FPS), store))).save(f"{OUT}_{t:06.2f}.png")
        store.p.kill()
        print("preview", t, flush=True)
    sys.exit(0)

N = int(round(TOTAL * FPS))
needed = set()
for n in range(N):
    if WIPE_IN[0] <= n / FPS <= WIPE_OUT[1]:
        needed.update(s[0] for s in speech_sources(n / FPS - V0))
store = FrameStore(needed, 0)
enc = subprocess.Popen([
    "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
    "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-tune", "film", "-profile:v", "high", "-level", "4.2",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
    "-g", "60", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
for n in range(N):
    enc.stdin.write(to_u8(compose(n / FPS, n, store)).tobytes())
    if n % 150 == 0:
        print(f"frame {n}/{N}", flush=True)
enc.stdin.close()
enc.wait()
print("done", OUT, f"{TOTAL:.2f}s")

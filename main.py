#!/usr/bin/env python3
"""It's a Loaf! — a tiny earnest kitchen robot cradling its first
lopsided sourdough like a newborn, cheek squished proudly against
the crust, presenting it to the viewer.

Pure Python standard library only (math, os, random, struct, zlib):
a small hand-written rasteriser draws the scene at 2048x2048, the
image is box-downsampled to 1024x1024 for anti-aliasing, and the PNG
is encoded by hand. Fully deterministic: every run writes identical
bytes to /output/entry.png.
"""

import math
import os
import random
import struct
import zlib

SS = 2                 # supersampling factor
W = 1024               # final size
S = W * SS             # render size

# ---------------------------------------------------------------- canvas


class Canvas:
    def __init__(self, size):
        self.size = size
        self.px = bytearray(size * size * 3)

    def blend(self, x, y, color, alpha):
        if alpha <= 0:
            return
        i = (y * self.size + x) * 3
        if alpha >= 255:
            self.px[i] = color[0]
            self.px[i + 1] = color[1]
            self.px[i + 2] = color[2]
        else:
            inv = 255 - alpha
            self.px[i] = (color[0] * alpha + self.px[i] * inv) // 255
            self.px[i + 1] = (color[1] * alpha + self.px[i + 1] * inv) // 255
            self.px[i + 2] = (color[2] * alpha + self.px[i + 2] * inv) // 255

    def span(self, x0, x1, y, color, alpha=255):
        """Fill a horizontal run [x0, x1] on row y (render coords)."""
        if y < 0 or y >= self.size:
            return
        x0 = max(0, x0)
        x1 = min(self.size - 1, x1)
        if x1 < x0:
            return
        i = (y * self.size + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[i:i + n * 3] = bytes(color) * n
        else:
            # per-channel blend tables + bytes.translate: C-speed alpha
            tables = _blend_tables(color, alpha)
            px = self.px
            for ch in range(3):
                seg = bytes(px[i + ch:i + n * 3:3])
                px[i + ch:i + n * 3:3] = seg.translate(tables[ch])


_TABLE_CACHE = {}


def _blend_tables(color, alpha):
    key = (color, alpha)
    tables = _TABLE_CACHE.get(key)
    if tables is None:
        inv = 255 - alpha
        tables = tuple(
            bytes((c * alpha + v * inv) // 255 for v in range(256))
            for c in color)
        _TABLE_CACHE[key] = tables
    return tables


def lerp(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


def shade(color, f):
    return (min(255, int(color[0] * f)),
            min(255, int(color[1] * f)),
            min(255, int(color[2] * f)))


# ---------------------------------------------------------------- shapes
# All shape coordinates are in final-image (1024) space; helpers scale
# by SS internally.


def vgrad(cv, top, bottom, y0=0, y1=W):
    for y in range(int(y0 * SS), int(y1 * SS)):
        t = (y / SS - y0) / max(1.0, (y1 - y0))
        cv.span(0, S - 1, y, lerp(top, bottom, t))


def ellipse(cv, cx, cy, rx, ry, color, alpha=255, bottom=None):
    """Filled ellipse; optional vertical gradient to `bottom`."""
    y_lo = int((cy - ry) * SS)
    y_hi = int((cy + ry) * SS)
    for y in range(y_lo, y_hi + 1):
        fy = y / SS
        t = (fy - cy) / ry
        if t < -1.0 or t > 1.0:
            continue
        half = rx * math.sqrt(1.0 - t * t)
        c = color
        if bottom is not None:
            c = lerp(color, bottom, (t + 1.0) / 2.0)
        cv.span(int((cx - half) * SS), int((cx + half) * SS), y, c, alpha)


def feather_ellipse(cv, cx, cy, rx, ry, color, alpha, steps=14):
    """Soft-edged ellipse built from concentric alpha layers."""
    per = max(1, alpha // steps)
    for k in range(steps, 0, -1):
        f = k / steps
        ellipse(cv, cx, cy, rx * f, ry * f, color, per)


def polygon(cv, pts, color, alpha=255, bottom=None, y_grad=None):
    """Scanline-filled polygon, optional vertical gradient."""
    ys = [p[1] for p in pts]
    y_lo = int(min(ys) * SS)
    y_hi = int(max(ys) * SS)
    n = len(pts)
    gy0, gy1 = y_grad if y_grad else (min(ys), max(ys))
    for y in range(y_lo, y_hi + 1):
        fy = y / SS + 0.25
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= fy < yy2) or (yy2 <= fy < yy1):
                xs.append(x1 + (fy - yy1) * (x2 - x1) / (yy2 - yy1))
        if len(xs) < 2:
            continue
        xs.sort()
        c = color
        if bottom is not None:
            t = min(1.0, max(0.0, (fy - gy0) / max(1.0, gy1 - gy0)))
            c = lerp(color, bottom, t)
        for i in range(0, len(xs) - 1, 2):
            cv.span(int(xs[i] * SS), int(xs[i + 1] * SS), y, c, alpha)


def capsule(cv, x1, y1, x2, y2, r, color, alpha=255):
    """Thick line segment with round caps."""
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
    for i in range(steps + 1):
        t = i / steps
        ellipse(cv, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                r, r, color, alpha)


def polyline(cv, pts, r, color, alpha=255):
    for i in range(len(pts) - 1):
        capsule(cv, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                r, color, alpha)


def bezier(p0, p1, p2, p3, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
             + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
        y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
             + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
        pts.append((x, y))
    return pts


def rrect(cv, cx, cy, hw, hh, rad, color, alpha=255, bottom=None):
    """Rounded rectangle centred at (cx, cy)."""
    y_lo = int((cy - hh) * SS)
    y_hi = int((cy + hh) * SS)
    for y in range(y_lo, y_hi + 1):
        fy = y / SS
        dy = abs(fy - cy) - (hh - rad)
        if dy <= 0:
            half = hw
        elif dy >= rad:
            continue
        else:
            half = hw - rad + math.sqrt(rad * rad - dy * dy)
        c = color
        if bottom is not None:
            c = lerp(color, bottom, (fy - (cy - hh)) / (2.0 * hh))
        cv.span(int((cx - half) * SS), int((cx + half) * SS), y, c, alpha)


def arc(cv, cx, cy, rx, ry, a0, a1, r, color, alpha=255):
    """Elliptical arc stroke, angles in degrees (0 = +x, CCW positive
    in maths orientation; screen y grows downward so angles sweep
    clockwise visually)."""
    steps = max(8, int(abs(a1 - a0) / 3))
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    polyline(cv, pts, r, color, alpha)


def blob_pts(cx, cy, rx, ry, mods, n=72):
    """Closed lopsided-blob outline. mods: list of (angle_deg, scale,
    width_deg) gaussian radius bumps."""
    pts = []
    for i in range(n):
        a = 2.0 * math.pi * i / n
        deg = math.degrees(a)
        f = 1.0
        for ang, scale, width in mods:
            d = (deg - ang + 180.0) % 360.0 - 180.0
            f *= 1.0 + (scale - 1.0) * math.exp(-(d / width) ** 2)
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    return pts


def scaled(pts, cx, cy, f):
    return [(cx + (x - cx) * f, cy + (y - cy) * f) for x, y in pts]


def heart_pts(cx, cy, size, rot=0.0):
    pts = []
    for i in range(48):
        t = 2.0 * math.pi * i / 48
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        x *= size / 16.0
        y *= -size / 16.0
        ca, sa = math.cos(rot), math.sin(rot)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return pts


def star4(cv, cx, cy, r, color, alpha=255):
    pts = []
    for i in range(8):
        a = math.pi / 2 + i * math.pi / 4
        rad = r if i % 2 == 0 else r * 0.22
        pts.append((cx + rad * math.cos(a), cy - rad * math.sin(a)))
    polygon(cv, pts, color, alpha)


# ---------------------------------------------------------------- palette

BG_TOP = (74, 44, 58)
BG_BOT = (40, 24, 34)
HALO = (255, 226, 178)
COUNTER = (96, 58, 40)
COUNTER_D = (66, 38, 28)
OUTLINE = (62, 34, 30)
CRUST_T = (238, 176, 96)
CRUST_B = (172, 100, 46)
CRUST_D = (140, 78, 36)
FLOUR = (252, 240, 216)
SCORE = (250, 226, 182)
TEAL = (44, 166, 168)
TEAL_D = (30, 122, 130)
CREAM = (252, 242, 226)
CREAM_D = (232, 214, 188)
FACE = (40, 46, 66)
PINK = (246, 152, 152)
RED = (206, 64, 62)
RED_D = (168, 44, 46)


def draw_background(cv, rng):
    vgrad(cv, BG_TOP, BG_BOT)
    # warm spotlight halo behind the pair
    feather_ellipse(cv, 520, 470, 500, 465, HALO, 170, steps=40)
    feather_ellipse(cv, 520, 470, 345, 318, (255, 240, 205), 105, steps=34)
    # faint shelf silhouettes at the edges, kept very quiet
    for sx in (36, 884):
        polygon(cv, [(sx, 330), (sx + 104, 330), (sx + 104, 342),
                     (sx, 342)], (52, 32, 42), 160)
        for j, (bw, bh) in enumerate(((30, 62), (24, 84), (34, 52))):
            bx = sx + 8 + j * 34
            rrect(cv, bx + bw / 2, 330 - bh / 2, bw / 2, bh / 2, 7,
                  (58, 36, 46), 150)
    # counter
    polygon(cv, [(0, 884), (W, 884), (W, W), (0, W)], COUNTER,
            bottom=COUNTER_D, y_grad=(884, W))
    polygon(cv, [(0, 884), (W, 884), (W, 894), (0, 894)], (128, 82, 54))
    for gx in (120, 330, 560, 790, 950):
        polyline(cv, [(gx, 930), (gx - 26, 1024)], 3, COUNTER_D, 120)
    # soft contact shadow
    feather_ellipse(cv, 520, 896, 380, 34, (20, 10, 12), 150, steps=16)
    # floating flour motes in the light
    for _ in range(90):
        x = rng.uniform(60, 964)
        y = rng.uniform(50, 820)
        r = rng.uniform(1.2, 3.4)
        ellipse(cv, x, y, r, r, (255, 240, 214), rng.randint(28, 95))


def draw_loaf(cv, rng):
    """The lopsided sourdough: high proud bulge on the left, a droopy
    flopped end sagging on the right, flour-dusted scored crust."""
    cx, cy, rx, ry = 672, 478, 262, 218
    mods = [(-122, 1.13, 52),      # proud high shoulder, top-left
            (-38, 0.90, 40),       # dip before the flop
            (34, 1.20, 40),        # droopy flopped end, sagging right
            (95, 0.94, 60)]        # flatter underside in the swaddle
    pts = blob_pts(cx, cy, rx, ry, mods)
    polygon(cv, scaled(pts, cx, cy, 1.018), OUTLINE)
    polygon(cv, pts, CRUST_T, bottom=CRUST_B, y_grad=(cy - ry, cy + ry))
    # baked shading: darker lower right, warm glow upper left
    feather_ellipse(cv, cx + 150, cy + 130, 190, 130, CRUST_D, 95)
    feather_ellipse(cv, cx - 110, cy - 110, 190, 120, (255, 205, 130), 95)
    # crease where the droopy end folds over
    crease = bezier((cx + 118, cy - 128), (cx + 196, cy - 40),
                    (cx + 205, cy + 70), (cx + 150, cy + 150))
    polyline(cv, crease, 13, CRUST_D, 42)
    polyline(cv, crease, 7, CRUST_D, 62)
    polyline(cv, [(x - 15, y) for x, y in crease], 5, (255, 214, 150), 80)
    # flour dusting across the crown
    feather_ellipse(cv, cx - 40, cy - 138, 215, 82, FLOUR, 400)
    feather_ellipse(cv, cx - 150, cy - 88, 110, 62, FLOUR, 260)
    feather_ellipse(cv, cx + 96, cy - 96, 105, 58, FLOUR, 200)
    # three scored slashes sweeping over the crown, pale opened crumb
    for k, (sx, sy, ln, ang) in enumerate((
            (cx - 158, cy - 62, 138, -34),
            (cx - 24, cy - 122, 172, -24),
            (cx + 108, cy - 92, 128, -14))):
        a = math.radians(ang)
        dx, dy = math.cos(a), math.sin(a)
        nx, ny = -dy, dx
        leaf = []
        for i in range(17):
            t = i / 16
            wdt = math.sin(math.pi * t) * 24
            leaf.append((sx + dx * ln * (t - 0.5) + nx * wdt,
                         sy + dy * ln * (t - 0.5) + ny * wdt))
        for i in range(16, -1, -1):
            t = i / 16
            wdt = math.sin(math.pi * t) * 8
            leaf.append((sx + dx * ln * (t - 0.5) - nx * wdt,
                         sy + dy * ln * (t - 0.5) - ny * wdt))
        polygon(cv, [(x, y + 7) for x, y in leaf], (122, 66, 30), 190)
        polygon(cv, leaf, SCORE)
        polygon(cv, scaled(leaf, sx, sy, 0.55), (255, 240, 205))
        # crisp ear ridge along the upper lip of the main slash
        if k == 1:
            lip = [(sx + dx * ln * (i / 16 - 0.5)
                    + nx * (math.sin(math.pi * i / 16) * 24 + 3),
                    sy + dy * ln * (i / 16 - 0.5)
                    + ny * (math.sin(math.pi * i / 16) * 24 + 3))
                   for i in range(17)]
            polyline(cv, lip, 5, (255, 222, 168), 200)
    # toasted speckles + stray flour flecks on the crust
    for _ in range(150):
        a = rng.uniform(0, 2 * math.pi)
        f = math.sqrt(rng.uniform(0, 1)) * 0.92
        x = cx + rx * f * math.cos(a)
        y = cy + ry * f * math.sin(a)
        if rng.random() < 0.55:
            ellipse(cv, x, y, rng.uniform(1.5, 3.5), rng.uniform(1.2, 2.6),
                    CRUST_D, rng.randint(60, 130))
        else:
            ellipse(cv, x, y, rng.uniform(1.5, 4.0), rng.uniform(1.2, 3.0),
                    FLOUR, rng.randint(50, 120))
    return pts


def draw_swaddle(cv):
    """Red gingham tea towel wrapped under the loaf like a newborn's
    blanket, with a knot and one hanging corner."""
    band = [(440, 566), (596, 646), (770, 672), (914, 606),
            (918, 692), (838, 788), (660, 822), (508, 788),
            (442, 688)]
    polygon(cv, scaled(band, 672, 712, 1.02), OUTLINE)
    polygon(cv, band, (250, 244, 232), bottom=(226, 208, 190),
            y_grad=(592, 826))
    # gingham checks, clipped by re-drawing the band silhouette test
    def inside(x, y):
        c = False
        n = len(band)
        for i in range(n):
            x1, y1 = band[i]
            x2, y2 = band[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    c = not c
        return c

    step = 27
    for gx in range(420, 940, step):
        for gy in range(550, 840, step):
            if (gx // step + gy // step) % 2 == 0:
                continue
            cell = [(gx, gy), (gx + step, gy), (gx + step, gy + step),
                    (gx, gy + step)]
            # keep only cells whose centre lies in the band, then
            # overpaint the band edge afterwards with the fold lines
            if inside(gx + step / 2, gy + step / 2):
                polygon(cv, cell, RED, 128)
    # re-assert the silhouette edge over any check spill
    edge = band + [band[0]]
    polyline(cv, edge, 4, OUTLINE, 220)
    # soft fold shading
    for fx, fy0, fy1 in ((560, 650, 800), (672, 664, 822), (790, 652, 792)):
        fold = bezier((fx, fy0), (fx - 14, (fy0 + fy1) / 2),
                      (fx + 10, (fy0 + fy1) / 2), (fx - 4, fy1))
        polyline(cv, fold, 9, (150, 70, 66), 70)
        polyline(cv, [(x + 16, y) for x, y in fold], 7,
                  (255, 255, 250), 80)
    feather_ellipse(cv, 672, 800, 240, 42, (120, 60, 58), 70)
    # top wrap edge highlight where towel meets crust
    wrap = bezier((440, 566), (596, 646), (770, 672), (914, 606))
    polyline(cv, wrap, 10, (255, 252, 244), 235)
    polyline(cv, [(x, y + 12) for x, y in wrap], 5, RED, 150)
    # diagonal swaddle flap folded across the front, like a blanket
    flap = [(452, 612), (700, 700), (884, 664), (852, 764),
            (640, 800), (486, 736)]
    polygon(cv, flap, (252, 247, 238), 120)
    fold_edge = bezier((452, 612), (620, 692), (780, 700), (884, 664))
    polyline(cv, fold_edge, 9, (255, 253, 246), 165)
    polyline(cv, [(x, y + 11) for x, y in fold_edge], 5, RED, 70)
    # hanging corner below the knot
    corner = [(588, 764), (688, 788), (640, 892), (574, 832)]
    polygon(cv, scaled(corner, 632, 828, 1.03), OUTLINE)
    polygon(cv, corner, (250, 244, 232), bottom=(222, 202, 182),
            y_grad=(764, 892))
    def in_corner(x, y):
        c = False
        for i in range(len(corner)):
            x1, y1 = corner[i]
            x2, y2 = corner[(i + 1) % len(corner)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    c = not c
        return c

    for gx in range(574, 700, step):
        for gy in range(764, 900, step):
            if (gx // step + gy // step) % 2 == 0:
                continue
            if (in_corner(gx + 4, gy + 4)
                    and in_corner(gx + step - 4, gy + step - 4)):
                polygon(cv, [(gx, gy), (gx + step, gy),
                             (gx + step, gy + step), (gx, gy + step)],
                        RED, 140)
    polyline(cv, corner + [corner[0]], 4, OUTLINE, 200)
    # knot at the centre front, tying the swaddle shut
    ellipse(cv, 706, 714, 36, 30, OUTLINE)
    ellipse(cv, 706, 714, 32, 26, RED, bottom=RED_D)
    ellipse(cv, 692, 702, 12, 8, (255, 170, 160), 170)
    polyline(cv, [(684, 700), (706, 728)], 4, RED_D, 200)
    polyline(cv, [(728, 700), (706, 728)], 4, RED_D, 200)


def draw_robot_body(cv):
    # little legs and shoes on the counter
    for lx in (322, 428):
        capsule(cv, lx, 796, lx, 852, 21, TEAL_D)
        ellipse(cv, lx + 4, 868, 44, 20, OUTLINE)
        ellipse(cv, lx + 4, 864, 42, 19, RED, bottom=RED_D)
        ellipse(cv, lx - 12, 856, 15, 7, (255, 180, 168), 160)
    # torso: teal enamel, cream apron
    body = blob_pts(378, 712, 128, 118,
                    [(-90, 0.92, 70), (90, 1.04, 70)])
    polygon(cv, scaled(body, 378, 712, 1.03), OUTLINE)
    polygon(cv, body, TEAL, bottom=TEAL_D, y_grad=(594, 830))
    feather_ellipse(cv, 322, 660, 70, 80, (140, 225, 220), 80)
    apron = [(318, 640), (440, 640), (462, 800), (296, 800)]
    polygon(cv, apron, CREAM, bottom=CREAM_D, y_grad=(640, 800))
    polyline(cv, apron + [apron[0]], 4, (196, 172, 146), 200)
    # apron straps and a heart pocket
    capsule(cv, 330, 642, 352, 606, 9, CREAM)
    capsule(cv, 428, 642, 408, 606, 9, CREAM)
    polygon(cv, heart_pts(379, 724, 30), RED)
    polygon(cv, heart_pts(379, 720, 30), (232, 92, 90))
    ellipse(cv, 366, 708, 8, 6, (255, 190, 180), 180)
    # flour dusting across the apron front
    feather_ellipse(cv, 348, 690, 52, 40, FLOUR, 130)
    feather_ellipse(cv, 428, 762, 44, 32, FLOUR, 110)


def draw_robot_head(cv, rng):
    cx, cy = 392, 452
    # ear caps
    for ex in (cx - 178, cx + 178):
        ellipse(cv, ex, cy + 18, 34, 46, OUTLINE)
        ellipse(cv, ex, cy + 18, 30, 42, TEAL, bottom=TEAL_D)
        ellipse(cv, ex, cy + 18, 15, 24, (255, 196, 92))
    # head shell: cream enamel dome
    head = blob_pts(cx, cy, 182, 168, [(-90, 1.02, 80), (90, 0.97, 80)])
    polygon(cv, scaled(head, cx, cy, 1.022), OUTLINE)
    polygon(cv, head, (255, 248, 234), bottom=(236, 216, 192),
            y_grad=(cy - 168, cy + 168))
    feather_ellipse(cv, cx - 84, cy - 96, 96, 62, (255, 255, 252), 130)
    feather_ellipse(cv, cx + 96, cy + 108, 104, 66, (214, 186, 158), 80)
    # face screen
    face = blob_pts(cx, cy + 14, 142, 122, [(-90, 0.98, 80)])
    polygon(cv, face, (52, 60, 86), bottom=FACE, y_grad=(cy - 108, cy + 136))
    feather_ellipse(cv, cx - 62, cy - 58, 78, 40, (120, 140, 190), 70)
    # brows, raised in pride
    arc(cv, cx - 62, cy - 44, 40, 30, 205, 320, 7, (255, 240, 220))
    arc(cv, cx + 62, cy - 44, 40, 30, 220, 335, 7, (255, 240, 220))
    # big sparkly eyes looking out at the viewer
    for ex in (cx - 62, cx + 62):
        ellipse(cv, ex, cy + 2, 37, 47, (255, 255, 255))
        ellipse(cv, ex + 7, cy + 8, 20, 27, (34, 30, 44))
        ellipse(cv, ex + 13, cy - 4, 8, 10, (255, 255, 255))
        ellipse(cv, ex - 2, cy + 20, 4, 5, (255, 255, 255), 220)
        arc(cv, ex, cy + 2, 37, 47, 180, 360, 6, (30, 28, 40))
    # rosy cheeks; the right one squished flat against the crust
    feather_ellipse(cv, cx - 104, cy + 66, 36, 24, PINK, 300)
    feather_ellipse(cv, cx + 112, cy + 62, 28, 32, PINK, 330)
    # open proud grin with one tooth and a tongue
    mouth = []
    for i in range(25):
        a = math.pi * i / 24
        mouth.append((cx + 52 * math.cos(a), cy + 62 + 44 * math.sin(a)))
    mouth.append((cx - 52, cy + 58))
    polygon(cv, mouth, (122, 38, 44))
    tongue = []
    for i in range(19):
        a = math.pi * i / 18
        tongue.append((cx + 34 * math.cos(a), cy + 96 + 12 * math.sin(a)))
    tongue.append((cx - 34, cy + 92))
    polygon(cv, tongue, (244, 128, 140))
    rrect(cv, cx - 16, cy + 66, 15, 10, 4, (255, 255, 255))
    arc(cv, cx, cy + 62, 52, 44, 8, 172, 6, (90, 26, 32))
    # flour smudges: forehead, nose bridge, left cheek
    feather_ellipse(cv, cx - 96, cy - 128, 52, 26, FLOUR, 150)
    feather_ellipse(cv, cx + 6, cy + 34, 16, 22, FLOUR, 130)
    feather_ellipse(cv, cx - 128, cy + 40, 30, 24, FLOUR, 120)
    for _ in range(46):
        a = rng.uniform(0, 2 * math.pi)
        f = math.sqrt(rng.uniform(0, 1))
        x = cx + 172 * f * math.cos(a)
        y = cy + 158 * f * math.sin(a)
        if ((x - cx) / 146) ** 2 + ((y - cy - 14) / 126) ** 2 > 1.0:
            ellipse(cv, x, y, rng.uniform(1.6, 4.2), rng.uniform(1.4, 3.2),
                    FLOUR, rng.randint(90, 190))
    # tilted chef hat, slipping proudly to one side
    hat_cx, hat_cy = cx - 66, cy - 168
    for hx, hy, hr in ((-72, 6, 52), (-24, -30, 62), (30, -22, 56),
                       (72, 8, 44), (0, 16, 58)):
        ellipse(cv, hat_cx + hx, hat_cy + hy, hr, hr * 0.86, OUTLINE)
    for hx, hy, hr in ((-72, 6, 52), (-24, -30, 62), (30, -22, 56),
                       (72, 8, 44), (0, 16, 58)):
        ellipse(cv, hat_cx + hx, hat_cy + hy, hr - 4, (hr - 4) * 0.86,
                (255, 253, 248), bottom=(233, 224, 208))
    feather_ellipse(cv, hat_cx - 30, hat_cy - 34, 58, 34,
                    (255, 255, 255), 160)
    band = [(hat_cx - 104, hat_cy + 30), (hat_cx + 100, hat_cy + 52),
            (hat_cx + 92, hat_cy + 96), (hat_cx - 96, hat_cy + 74)]
    polygon(cv, scaled(band, hat_cx, hat_cy + 62, 1.04), OUTLINE)
    polygon(cv, band, (255, 251, 242), bottom=(230, 218, 198),
            y_grad=(hat_cy + 30, hat_cy + 96))
    feather_ellipse(cv, hat_cx - 58, hat_cy + 52, 40, 16, FLOUR, 120)


def draw_arms(cv):
    """Both arms cradling under the swaddle, hands spread in support."""
    # far arm reaching under the loaf's right side
    arm_r = bezier((458, 656), (566, 742), (692, 796), (800, 770))
    polyline(cv, arm_r, 26, OUTLINE)
    polyline(cv, arm_r, 21, TEAL_D)
    polyline(cv, [(x, y - 8) for x, y in arm_r], 8, TEAL, 200)
    # near arm under the knot
    arm_l = bezier((296, 672), (336, 778), (446, 822), (548, 800))
    polyline(cv, arm_l, 28, OUTLINE)
    polyline(cv, arm_l, 23, TEAL)
    polyline(cv, [(x, y - 9) for x, y in arm_l], 9,
              (120, 214, 210), 200)
    # hands: cream mittens with finger grooves, palms up under the loaf
    for hx, hy, tilt in ((552, 796, -0.3), (808, 766, 0.35)):
        # thumb bump on the inner side, then the palm
        ellipse(cv, hx - 34 * math.cos(tilt), hy - 12, 17, 14, OUTLINE)
        ellipse(cv, hx - 34 * math.cos(tilt), hy - 12, 14, 11, CREAM)
        ellipse(cv, hx, hy, 42, 32, OUTLINE)
        ellipse(cv, hx, hy, 38, 28, CREAM, bottom=CREAM_D)
        for k in (-1, 0, 1):
            gx = hx + k * 18 * math.cos(tilt)
            gy = hy - 20 + k * 18 * math.sin(tilt)
            polyline(cv, [(gx, gy), (gx + 3, gy + 15)], 4,
                      (196, 172, 146), 200)
        ellipse(cv, hx - 14, hy - 14, 14, 9, (255, 255, 250), 170)
    # flour dust on the forearms
    feather_ellipse(cv, 420, 824, 56, 20, FLOUR, 110)
    feather_ellipse(cv, 690, 806, 60, 20, FLOUR, 90)


def draw_finishing(cv, rng):
    # steam curls rising off the crust, one curling into a heart
    for sx, ph in ((560, 0.0), (742, 1.7)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((sx + 26 * math.sin(ph + t * 4.4),
                        252 - t * 118))
        polyline(cv, pts, 7, (255, 246, 230), 44)
        polyline(cv, pts, 4, (255, 250, 240), 58)
    polygon(cv, heart_pts(652, 150, 34, rot=0.12), (255, 246, 230), 120)
    polygon(cv, heart_pts(652, 150, 26, rot=0.12), (255, 252, 244), 130)
    # little hearts floating by the robot's cheek
    polygon(cv, heart_pts(150, 330, 26, rot=-0.18), (240, 110, 122), 235)
    polygon(cv, heart_pts(196, 262, 18, rot=0.14), (246, 140, 148), 225)
    polygon(cv, heart_pts(918, 392, 21, rot=0.2), (240, 110, 122), 215)
    ellipse(cv, 141, 320, 6, 5, (255, 205, 205), 200)
    # sparkles
    for sx, sy, sr in ((238, 168, 22), (884, 210, 26), (946, 540, 18),
                       (96, 560, 17), (520, 108, 16)):
        star4(cv, sx, sy, sr, (255, 232, 186), 225)
        ellipse(cv, sx, sy, 4, 4, (255, 250, 235), 240)
    # flour dust puffs kicked up at the base + a few crumbs
    for px, py, pr in ((250, 884, 54), (368, 898, 66), (806, 890, 58),
                       (902, 876, 42)):
        feather_ellipse(cv, px, py, pr, pr * 0.34, FLOUR, 84)
    for _ in range(26):
        x = rng.uniform(180, 920)
        y = rng.uniform(884, 930)
        ellipse(cv, x, y, rng.uniform(2, 5), rng.uniform(1.6, 3.6),
                (216, 150, 92), rng.randint(120, 210))
    # gentle corner darkening, kept far outside the subjects
    for cx, cy in ((0, 0), (W, 0), (0, W), (W, W)):
        feather_ellipse(cv, cx, cy, 430, 430, (18, 8, 14), 120, steps=20)


def render():
    rng = random.Random(20261218)
    cv = Canvas(S)
    draw_background(cv, rng)
    draw_loaf(cv, rng)
    draw_swaddle(cv)
    draw_robot_body(cv)
    draw_robot_head(cv, rng)
    draw_arms(cv)
    draw_finishing(cv, rng)
    # box downsample SS x SS -> 1024
    out = bytearray(W * W * 3)
    px = cv.px
    for y in range(W):
        row = y * W * 3
        base = y * SS * S * 3
        for x in range(W):
            i = base + x * SS * 3
            r = g = b = 0
            for dy in range(SS):
                j = i + dy * S * 3
                for dx in range(SS):
                    k = j + dx * 3
                    r += px[k]
                    g += px[k + 1]
                    b += px[k + 2]
            o = row + x * 3
            n = SS * SS
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    rgb = render()
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", rgb)
    print("wrote /output/entry.png 1024x1024 %d bytes" % size)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Look What I Made - a tiny kitchen robot offering a lopsided sourdough.

Pure standard library. Renders at 2048x2048, box-downsamples to 1024x1024,
and writes a hand-encoded PNG. No text anywhere in the picture.
"""
import math
import os
import random
import struct
import sys
import zlib

SS = 2                 # supersampling factor
OUT = 1024
W = OUT * SS
H = OUT * SS

buf = bytearray(W * H * 3)
_blend_tables = {}

# ---------------------------------------------------------------- palette
CREAM_BG_TOP = (255, 243, 219)
CREAM_BG_BOT = (255, 222, 183)
ARCH_OUT = (255, 231, 188)
ARCH_IN = (255, 247, 224)
COUNTER_TOP = (196, 132, 79)
COUNTER_BOT = (150, 92, 52)
WOOD_LINE = (128, 76, 42)
TEAL_TOP = (72, 196, 190)
TEAL_BOT = (24, 138, 142)
TEAL_DARK = (16, 105, 112)
FACE_TOP = (255, 250, 238)
FACE_BOT = (255, 236, 205)
APRON_TOP = (255, 252, 244)
APRON_BOT = (242, 226, 196)
OUTLINE = (74, 42, 28)
CRUST_TOP = (238, 183, 102)
CRUST_MID = (205, 130, 62)
CRUST_BOT = (146, 82, 38)
CRUMB = (252, 238, 202)
CRUMB_SHADOW = (226, 196, 145)
MITT_TOP = (232, 84, 72)
MITT_BOT = (186, 45, 44)
CHEEK = (250, 150, 140)
EYE_DARK = (38, 32, 40)
WHITE = (255, 255, 255)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def hline(y, x0, x1, col, alpha=1.0):
    """Fill a horizontal span in supersampled coordinates."""
    if y < 0 or y >= H:
        return
    if x0 > x1:
        x0, x1 = x1, x0
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    base = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 0.999:
        px = bytes((clamp(col[0]), clamp(col[1]), clamp(col[2])))
        buf[base:base + n * 3] = px * n
    else:
        # alpha blend via cached per-channel translation tables (C speed)
        key = (clamp(col[0]), clamp(col[1]), clamp(col[2]),
               round(alpha, 3))
        tables = _blend_tables.get(key)
        if tables is None:
            ia = 1.0 - alpha
            tables = tuple(
                bytes(clamp(i * ia + key[ch] * alpha) for i in range(256))
                for ch in range(3))
            _blend_tables[key] = tables
        end = base + n * 3
        for ch in range(3):
            buf[base + ch:end:3] = bytes(
                buf[base + ch:end:3]).translate(tables[ch])


def rect(x0, y0, x1, y1, col_top, col_bot=None, alpha=1.0):
    if col_bot is None:
        col_bot = col_top
    ya, yb = int(y0 * SS), int(y1 * SS)
    span = max(1, yb - ya)
    for y in range(ya, yb + 1):
        hline(y, x0 * SS, x1 * SS, mix(col_top, col_bot, (y - ya) / span), alpha)


def ellipse(cx, cy, rx, ry, col_top, col_bot=None, alpha=1.0):
    if col_bot is None:
        col_bot = col_top
    ya = int((cy - ry) * SS)
    yb = int((cy + ry) * SS)
    for y in range(ya, yb + 1):
        v = (y / SS - cy) / ry
        if v < -1.0 or v > 1.0:
            continue
        half = rx * math.sqrt(max(0.0, 1.0 - v * v))
        t = (v + 1.0) / 2.0
        hline(y, (cx - half) * SS, (cx + half) * SS,
              mix(col_top, col_bot, t), alpha)


def rot_ellipse(cx, cy, rx, ry, angle_deg, col_top, col_bot=None, alpha=1.0):
    """Rotated ellipse, per-pixel (used for mitts, cheeks, smudges)."""
    if col_bot is None:
        col_bot = col_top
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    ext = math.sqrt(rx * rx + ry * ry)
    ya, yb = int((cy - ext) * SS), int((cy + ext) * SS)
    # per row, u^2+v^2<=1 is a quadratic in dx; solve it for the span
    qa = (ca / rx) ** 2 + (sa / ry) ** 2
    for y in range(max(0, ya), min(H - 1, yb) + 1):
        dy = y / SS - cy
        qb = 2.0 * dy * ca * sa * (1.0 / (rx * rx) - 1.0 / (ry * ry))
        qc = dy * dy * ((sa / rx) ** 2 + (ca / ry) ** 2) - 1.0
        discr = qb * qb - 4.0 * qa * qc
        if discr < 0:
            continue
        root = math.sqrt(discr)
        dx0 = (-qb - root) / (2.0 * qa)
        dx1 = (-qb + root) / (2.0 * qa)
        vmid = dy * ca / ry
        t = max(0.0, min(1.0, (vmid + 1.0) / 2.0))
        hline(y, (cx + dx0) * SS, (cx + dx1) * SS,
              mix(col_top, col_bot, t), alpha)


def polygon(points, col_top, col_bot=None, alpha=1.0):
    """Scanline polygon fill with optional vertical gradient."""
    if col_bot is None:
        col_bot = col_top
    ys = [p[1] for p in points]
    y_top, y_bot = min(ys), max(ys)
    ya, yb = int(y_top * SS), int(y_bot * SS)
    n = len(points)
    for y in range(ya, yb + 1):
        fy = y / SS
        nodes = []
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= fy < y2) or (y2 <= fy < y1):
                nodes.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
        if len(nodes) < 2:
            continue
        nodes.sort()
        t = (fy - y_top) / max(1.0, y_bot - y_top)
        col = mix(col_top, col_bot, t)
        for i in range(0, len(nodes) - 1, 2):
            hline(y, nodes[i] * SS, nodes[i + 1] * SS, col, alpha)


def disc(cx, cy, r, col, alpha=1.0):
    ellipse(cx, cy, r, r, col, col, alpha)


def capsule(x1, y1, x2, y2, r, col, alpha=1.0):
    """Thick line: stamp discs along the segment."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / max(2.0, r * 0.7)))
    for i in range(steps + 1):
        t = i / steps
        disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col, alpha)


def polyline(points, r, col, alpha=1.0, closed=False):
    pts = list(points)
    if closed:
        pts.append(pts[0])
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                r, col, alpha)


def bezier(p0, p1, p2, p3, r, col, alpha=1.0, steps=60):
    prev = None
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
             + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
        y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
             + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
        if prev is not None:
            capsule(prev[0], prev[1], x, y, r, col, alpha)
        prev = (x, y)


def arc(cx, cy, rx, ry, a0, a1, r, col, alpha=1.0, steps=70):
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        x = cx + rx * math.cos(t)
        y = cy + ry * math.sin(t)
        if prev is not None:
            capsule(prev[0], prev[1], x, y, r, col, alpha)
        prev = (x, y)


def smooth_closed(points, samples_per=14):
    """Catmull-Rom closed spline through the control points."""
    out = []
    n = len(points)
    for i in range(n):
        p0 = points[(i - 1) % n]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n]
        for j in range(samples_per):
            t = j / samples_per
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    return out


def point_in_poly(x, y, points):
    inside = False
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            if x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


# ------------------------------------------------------------------- scene
def draw_background():
    rect(0, 0, 1024, 1024, CREAM_BG_TOP, CREAM_BG_BOT)
    # soft arched window glow behind the robot
    arch = []
    for i in range(41):
        t = math.pi * i / 40.0
        arch.append((512 - 330 * math.cos(t), 470 - 400 * math.sin(t)))
    arch += [(842, 880), (182, 880)]
    polygon(arch, ARCH_OUT, (255, 216, 168))
    arch2 = []
    for i in range(41):
        t = math.pi * i / 40.0
        arch2.append((512 - 285 * math.cos(t), 470 - 355 * math.sin(t)))
    arch2 += [(797, 880), (227, 880)]
    polygon(arch2, ARCH_IN, (255, 232, 190))
    # window mullion hints, very pale
    capsule(512, 128, 512, 470, 7, (244, 205, 155), 0.55)
    capsule(238, 470, 786, 470, 7, (244, 205, 155), 0.55)
    # hanging utensil silhouettes far at the edges, faint and simple
    for x, flip in ((86, 1), (938, -1)):
        capsule(x, 60, x, 210, 5, (214, 164, 116), 0.7)
        ellipse(x, 258, 34, 52, (222, 176, 128), (205, 152, 104), 0.7)
        capsule(x + 62 * flip, 60, x + 62 * flip, 190, 5,
                (214, 164, 116), 0.55)
        for k in range(4):
            capsule(x + (44 + k * 12) * flip, 190,
                    x + (44 + k * 12) * flip, 262, 4, (214, 164, 116), 0.55)


def draw_counter():
    rect(0, 848, 1024, 1024, COUNTER_TOP, COUNTER_BOT)
    rect(0, 848, 1024, 862, (224, 164, 105), (205, 140, 84))
    rng = random.Random(7)
    for _ in range(26):
        y = rng.uniform(880, 1006)
        x = rng.uniform(-40, 760)
        ln = rng.uniform(120, 340)
        capsule(x, y, x + ln, y + rng.uniform(-4, 4), rng.uniform(2, 4),
                WOOD_LINE, 0.28)
    # soft contact shadow where robot and loaf meet the counter
    ellipse(512, 892, 392, 58, (110, 62, 34), (110, 62, 34), 0.35)
    ellipse(512, 886, 320, 44, (96, 52, 28), (96, 52, 28), 0.35)


def draw_body():
    # teal torso, mostly hidden behind the loaf, visible at both sides
    torso = smooth_closed([(352, 520), (512, 468), (672, 520), (712, 720),
                           (676, 908), (348, 908), (312, 720)])
    polygon(torso, TEAL_TOP, TEAL_BOT)
    polyline(torso, 5, OUTLINE, 0.85, closed=True)
    # cream apron panel with straps
    apron = smooth_closed([(398, 566), (512, 540), (626, 566), (648, 760),
                           (620, 902), (404, 902), (376, 760)])
    polygon(apron, APRON_TOP, APRON_BOT)
    polyline(apron, 4, (190, 160, 120), 0.8, closed=True)
    capsule(430, 560, 452, 492, 13, APRON_TOP, 1.0)
    capsule(594, 560, 572, 492, 13, APRON_TOP, 1.0)
    # little shoes peeking out under the apron
    for cx in (396, 628):
        ellipse(cx, 924, 62, 28, (122, 76, 54), (88, 52, 36))
        ellipse(cx - 16, 912, 32, 13, (168, 118, 86), (168, 118, 86), 0.85)
        polyline(smooth_closed([(cx - 62, 924), (cx, 896), (cx + 62, 924),
                                (cx, 950)]), 4, OUTLINE, 0.65, closed=True)


def draw_head():
    # antenna-less round head, teal shell with a cream face panel
    ellipse(512, 306, 196, 188, TEAL_TOP, TEAL_BOT)
    # ear knobs
    for cx in (322, 702):
        ellipse(cx, 330, 34, 48, TEAL_TOP, TEAL_DARK)
        ellipse(cx, 330, 16, 26, (255, 205, 120), (240, 170, 84))
    ellipse(512, 316, 158, 148, FACE_TOP, FACE_BOT)
    arc(512, 306, 196, 188, math.pi * 0.95, math.pi * 2.05, 5, OUTLINE, 0.8)
    # rim light on the shell, upper left
    arc(512, 306, 186, 178, math.pi * 1.08, math.pi * 1.55, 9,
        (190, 250, 240), 0.75)
    # huge friendly eyes looking straight at the viewer
    for cx in (448, 576):
        ellipse(cx, 310, 47, 58, WHITE, (238, 244, 248))
        ellipse(cx, 318, 27, 36, EYE_DARK, (20, 16, 26))
        disc(cx - 10, 300, 11, WHITE)
        disc(cx + 9, 332, 6, WHITE, 0.9)
        # upper eyelid line
        arc(cx, 306, 47, 56, math.pi * 1.12, math.pi * 1.88, 6, OUTLINE, 0.9)
    # raised happy brows
    arc(448, 238, 44, 26, math.pi * 1.15, math.pi * 1.85, 8, OUTLINE, 0.9)
    arc(576, 238, 44, 26, math.pi * 1.15, math.pi * 1.85, 8, OUTLINE, 0.9)
    # open happy grin with a tongue
    grin = []
    for i in range(31):
        t = math.pi * i / 30.0
        grin.append((512 - 62 * math.cos(t), 388 + 58 * math.sin(t)))
    grin.append((574, 388))
    polygon(grin, (122, 52, 44), (96, 38, 34))
    ellipse(512, 428, 34, 18, (244, 130, 128), (226, 104, 108))
    arc(512, 388, 62, 58, 0, math.pi, 6, OUTLINE, 0.9)
    capsule(450, 388, 574, 388, 5, OUTLINE, 0.85)
    # rosy cheeks
    rot_ellipse(398, 392, 42, 26, -12, CHEEK, CHEEK, 0.65)
    rot_ellipse(626, 392, 42, 26, 12, CHEEK, CHEEK, 0.65)
    # flour smudges: one cheek, one on the forehead
    rot_ellipse(640, 362, 24, 11, 24, WHITE, WHITE, 0.55)
    rot_ellipse(452, 206, 30, 12, -14, WHITE, WHITE, 0.6)
    disc(420, 220, 7, WHITE, 0.55)
    disc(654, 386, 6, WHITE, 0.5)


def draw_hat():
    # jauntily tilted chef hat: three puffy lobes over a band
    tilt = -10
    for cx, cy, rx, ry in ((428, 108, 74, 62), (512, 76, 88, 74),
                           (596, 104, 74, 62)):
        rot_ellipse(cx, cy, rx + 6, ry + 6, tilt, (214, 222, 230),
                    (214, 222, 230), 0.9)
    for cx, cy, rx, ry in ((428, 108, 74, 62), (512, 76, 88, 74),
                           (596, 104, 74, 62)):
        rot_ellipse(cx, cy, rx, ry, tilt, WHITE, (232, 238, 244))
    # soft shading creases between lobes
    arc(470, 108, 40, 52, math.pi * 0.2, math.pi * 0.9, 6,
        (205, 216, 228), 0.8)
    arc(556, 104, 40, 52, math.pi * 0.1, math.pi * 0.8, 6,
        (205, 216, 228), 0.8)
    # band, tilted with the hat
    band = [(404, 168), (622, 128), (634, 186), (416, 226)]
    polygon(band, WHITE, (226, 233, 240))
    polyline(band, 5, (170, 184, 200), 0.9, closed=True)
    capsule(412, 200, 628, 160, 4, (205, 216, 228), 0.8)


def draw_arms():
    # upper arms behind the loaf, reaching out to the sides
    for pts in (((352, 590), (268, 640), (232, 668)),
                ((672, 590), (756, 652), (792, 692))):
        capsule(pts[0][0], pts[0][1], pts[1][0], pts[1][1], 44, TEAL_DARK)
        capsule(pts[1][0], pts[1][1], pts[2][0], pts[2][1], 40, TEAL_DARK)
        capsule(pts[0][0], pts[0][1] - 8, pts[1][0], pts[1][1] - 8, 34,
                TEAL_TOP)
        capsule(pts[1][0], pts[1][1] - 8, pts[2][0], pts[2][1] - 8, 31,
                TEAL_TOP)


def draw_forearms():
    # forearms in front of the apron sides, running up into the mitts,
    # so the offering gesture reads clearly
    for (x1, y1, x2, y2) in ((348, 822, 240, 702), (676, 832, 796, 756)):
        capsule(x1, y1, x2, y2, 37, OUTLINE, 0.85)
        capsule(x1, y1, x2, y2, 32, TEAL_DARK)
        capsule(x1 - 6, y1 - 10, x2 - 6, y2 - 6, 24, TEAL_TOP)
        capsule(x1 - 13, y1 - 20, x2 - 13, y2 - 14, 9, (150, 232, 224), 0.8)
        # elbow joint where the arm meets the torso
        disc(x1, y1, 30, TEAL_DARK)
        disc(x1 - 8, y1 - 10, 17, TEAL_TOP)


LOAF_CTRL = [
    (238, 742),   # bottom left
    (196, 622),   # left wall
    (252, 500),   # left shoulder rising
    (372, 428),   # high proud left dome
    (528, 446),   # crown, already sloping down
    (676, 514),   # right shoulder sagging
    (812, 606),   # right end drooping
    (852, 728),   # flop tip hanging down over the mitt
    (764, 792),   # underside of the flop
    (560, 806),   # bottom
    (368, 796),   # bottom left
]


def draw_loaf():
    loaf = smooth_closed(LOAF_CTRL, 16)
    # drop shadow the loaf casts on the apron/counter
    shadow = [(x + 10, y + 26) for x, y in loaf]
    polygon(shadow, (120, 66, 36), (120, 66, 36), 0.30)
    # crust: three stacked gradient passes for a toasted gradient
    polygon(loaf, CRUST_TOP, CRUST_BOT)
    # deeper-brown toasted band along the bottom and right flop
    band = [(x, y) for x, y in loaf if y > 660]
    if len(band) > 2:
        polygon(band + [(800, 820), (240, 820)], CRUST_MID, CRUST_BOT, 0.55)
    # pale flour-dusted crown on the high left dome
    rot_ellipse(408, 478, 190, 74, -9, (250, 226, 178), (250, 226, 178), 0.55)
    rot_ellipse(560, 512, 150, 58, 8, (248, 218, 166), (248, 218, 166), 0.35)
    # warm rim light along the top-left silhouette
    rim = [(x, y) for x, y in loaf if y < 560 and x < 620]
    if len(rim) > 2:
        polyline(rim, 8, (255, 224, 160), 0.8)
    polyline(loaf, 6, OUTLINE, 0.9, closed=True)

    # three deep diagonal scores with pale opened crumb
    scores = [((330, 520), (470, 612)),
              ((492, 512), (632, 616)),
              ((646, 556), (762, 656))]
    for (x1, y1), (x2, y2) in scores:
        # tapered score: stamp discs whose radius swells then narrows
        def tapered(ox, oy, rmax, col, alpha=1.0):
            steps = 26
            for i in range(steps + 1):
                t = i / steps
                r = rmax * (0.35 + 0.65 * math.sin(math.pi * t) ** 0.7)
                disc(x1 + (x2 - x1) * t + ox, y1 + (y2 - y1) * t + oy,
                     r, col, alpha)
        tapered(-8, -14, 29, (128, 70, 34), 0.95)   # dark crust lip / ear
        tapered(0, 0, 26, CRUMB_SHADOW)             # opened crumb shadow
        tapered(-3, -5, 20, CRUMB)                  # pale crumb interior
        tapered(4, 7, 8, (240, 216, 168), 0.9)      # crumb shading
        tapered(-10, -25, 5.5, (255, 230, 180), 0.9)  # crisp lip highlight

    # flour dusting + crust texture speckles, clipped to the loaf
    rng = random.Random(42)
    placed = 0
    while placed < 230:
        x = rng.uniform(210, 840)
        y = rng.uniform(420, 810)
        if not point_in_poly(x, y, loaf):
            continue
        if y < 580 and rng.random() < 0.72:
            disc(x, y, rng.uniform(2.5, 6.5), WHITE, rng.uniform(0.35, 0.8))
        else:
            disc(x, y, rng.uniform(2.0, 5.0), (122, 68, 34),
                 rng.uniform(0.25, 0.55))
        placed += 1
    return loaf


def draw_mitt(cx, cy, angle, flip):
    """Red oven mitt gripping the loaf side, thumb on top."""
    # main mitt body with outline pass
    rot_ellipse(cx, cy, 66, 82, angle, OUTLINE, OUTLINE, 0.9)
    rot_ellipse(cx, cy, 60, 76, angle, MITT_TOP, MITT_BOT)
    # thumb bump pressing into the crust
    tx, ty = cx + 34 * flip, cy - 52
    rot_ellipse(tx, ty, 34, 30, angle, OUTLINE, OUTLINE, 0.85)
    rot_ellipse(tx, ty, 29, 25, angle, MITT_TOP, MITT_BOT)
    # quilt stitching
    for dy in (-38, -6, 26):
        capsule(cx - 42, cy + dy, cx + 42, cy + dy + 14 * flip, 4,
                (160, 34, 36), 0.65)
    # highlight
    rot_ellipse(cx - 20 * flip, cy - 34, 22, 34, angle, (255, 170, 150),
                (255, 170, 150), 0.55)
    # a dusting of flour on the mitt
    rng = random.Random(int(cx))
    for _ in range(14):
        disc(cx + rng.uniform(-44, 44), cy + rng.uniform(-58, 58),
             rng.uniform(2.5, 5.5), WHITE, 0.55)


def draw_steam():
    # curls rise beside the head, never across the face
    for x, y0, sway in ((282, 452, -30), (742, 512, 28), (806, 566, -20)):
        bezier((x, y0), (x + sway, y0 - 62), (x - sway, y0 - 116),
               (x + sway * 0.6, y0 - 176), 10, WHITE, 0.42)
        bezier((x, y0), (x + sway, y0 - 62), (x - sway, y0 - 116),
               (x + sway * 0.6, y0 - 176), 4.5, WHITE, 0.55)


def draw_counter_details():
    rng = random.Random(99)
    # flour dusting patches on the counter
    for cx, cy, rx in ((238, 902, 72), (792, 916, 84), (512, 952, 110)):
        ellipse(cx, cy, rx, 12, WHITE, WHITE, 0.12)
        ellipse(cx, cy, rx * 0.55, 8, WHITE, WHITE, 0.14)
    # crumbs
    for _ in range(46):
        x = rng.uniform(120, 904)
        y = rng.uniform(872, 986)
        r = rng.uniform(3, 8)
        disc(x, y + r * 0.5, r, (110, 62, 34), 0.35)
        disc(x, y, r, rng.choice([CRUST_MID, CRUMB, CRUST_TOP]), 0.95)


def render():
    draw_background()
    draw_counter()
    draw_body()
    draw_head()
    draw_hat()
    draw_arms()
    draw_loaf()
    draw_forearms()
    # mitts grip over the loaf's sides: holding is unmistakable
    draw_mitt(222, 652, -16, 1)
    draw_mitt(804, 738, 20, -1)
    draw_steam()
    draw_counter_details()


# ------------------------------------------------------------------- output
def downsample():
    out = bytearray(OUT * OUT * 3)
    for y in range(OUT):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        base = y * OUT * 3
        for x in range(OUT):
            i0 = row0 + x * 6
            i1 = row1 + x * 6
            o = base + x * 3
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    render()
    write_png(path, downsample())


if __name__ == "__main__":
    main()

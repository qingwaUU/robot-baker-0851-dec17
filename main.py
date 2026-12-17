#!/usr/bin/env python3
"""The Loaf Is Bigger Than the Baker.

A tiny earnest kitchen robot, dusted in flour and standing on stacked
cookbooks, proudly lifts a hilariously lopsided sourdough loaf that is
wider than the robot itself.

Pure Python standard library only. The scene is rasterised by hand at
2048x2048 (filled ellipses, polygons, rounded rectangles, capsules,
vertical gradients and soft alpha shadows), box-downsampled to
1024x1024 for anti-aliasing, and encoded as a PNG with zlib + struct.
Fully deterministic: every run produces byte-identical output.
"""

import math
import os
import struct
import zlib

S = 2                      # supersampling factor
W = 1024 * S
H = 1024 * S
buf = bytearray(W * H * 3)

OUTLINE = (84, 44, 32)


def _blend_row(y, x0, x1, color, alpha):
    """Fill a horizontal span on row y (supersampled coords)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    base = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 0.999:
        buf[base:base + n * 3] = bytes(color) * n
    else:
        ia = 1.0 - alpha
        r, g, b = color
        for i in range(base, base + n * 3, 3):
            buf[i] = int(buf[i] * ia + r * alpha)
            buf[i + 1] = int(buf[i + 1] * ia + g * alpha)
            buf[i + 2] = int(buf[i + 2] * ia + b * alpha)


def _grad_color(top, bottom, t):
    return (int(top[0] + (bottom[0] - top[0]) * t),
            int(top[1] + (bottom[1] - top[1]) * t),
            int(top[2] + (bottom[2] - top[2]) * t))


def background(top, bottom):
    for y in range(H):
        c = _grad_color(top, bottom, y / (H - 1))
        base = y * W * 3
        buf[base:base + W * 3] = bytes(c) * W


def ellipse(cx, cy, rx, ry, color, alpha=1.0, grad=None):
    """Filled ellipse; grad=(top,bottom) gives a vertical gradient."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    y0, y1 = int(cy - ry), int(cy + ry)
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        c = _grad_color(grad[0], grad[1], (t + 1) / 2) if grad else color
        _blend_row(y, int(cx - dx), int(cx + dx), c, alpha)


def circle(cx, cy, r, color, alpha=1.0, grad=None):
    ellipse(cx, cy, r, r, color, alpha, grad)


def rrect(x, y, w, h, r, color, alpha=1.0, grad=None):
    x, y, w, h, r = x * S, y * S, w * S, h * S, r * S
    for yy in range(int(y), int(y + h) + 1):
        if yy < y + r:
            dy = (y + r) - yy
            inset = r - math.sqrt(max(0.0, r * r - dy * dy))
        elif yy > y + h - r:
            dy = yy - (y + h - r)
            inset = r - math.sqrt(max(0.0, r * r - dy * dy))
        else:
            inset = 0
        c = (_grad_color(grad[0], grad[1], (yy - y) / h)
             if grad else color)
        _blend_row(yy, int(x + inset), int(x + w - inset), c, alpha)


def rect(x, y, w, h, color, alpha=1.0, grad=None):
    rrect(x, y, w, h, 0.1, color, alpha, grad)


def polygon(points, color, alpha=1.0, grad=None):
    """Scanline-filled polygon; grad spans the polygon's y-extent."""
    pts = [(px * S, py * S) for px, py in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    span = max(1.0, max(ys) - min(ys))
    n = len(pts)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        if len(xs) < 2:
            continue
        xs.sort()
        c = (_grad_color(grad[0], grad[1], (y - min(ys)) / span)
             if grad else color)
        for i in range(0, len(xs) - 1, 2):
            _blend_row(y, int(xs[i]), int(xs[i + 1]), c, alpha)


def capsule(x1, y1, x2, y2, width, color, alpha=1.0):
    """Thick round-capped line segment."""
    x1, y1, x2, y2 = x1 * S, y1 * S, x2 * S, y2 * S
    r = width * S / 2
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy or 1.0
    for y in range(int(min(y1, y2) - r), int(max(y1, y2) + r) + 1):
        if y < 0 or y >= H:
            continue
        for x in range(int(min(x1, x2) - r), int(max(x1, x2) + r) + 1):
            if x < 0 or x >= W:
                continue
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
            px, py = x1 + t * dx, y1 + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                i = (y * W + x) * 3
                if alpha >= 0.999:
                    buf[i:i + 3] = bytes(color)
                else:
                    ia = 1.0 - alpha
                    for k in range(3):
                        buf[i + k] = int(buf[i + k] * ia + color[k] * alpha)


def blob(cx, cy, rx, ry, tilt_deg, wobble, phase=0.0):
    """Closed blob outline: a tilted ellipse with a lopsided wobble."""
    pts = []
    tilt = math.radians(tilt_deg)
    for i in range(72):
        a = 2 * math.pi * i / 72
        scale = 1.0 + wobble * math.sin(3 * a + phase) \
            + 0.5 * wobble * math.sin(5 * a + phase * 2)
        ex, ey = rx * scale * math.cos(a), ry * scale * math.sin(a)
        pts.append((cx + ex * math.cos(tilt) - ey * math.sin(tilt),
                    cy + ex * math.sin(tilt) + ey * math.cos(tilt)))
    return pts


def outlined_poly(points, color, grow=1.035, grad=None, outline=OUTLINE):
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    big = [(cx + (px - cx) * grow, cy + (py - cy) * grow)
           for px, py in points]
    polygon(big, outline)
    polygon(points, color, grad=grad)


def outlined_ellipse(cx, cy, rx, ry, color, pad=7, grad=None,
                     outline=OUTLINE, alpha=1.0):
    ellipse(cx, cy, rx + pad, ry + pad, outline, alpha)
    ellipse(cx, cy, rx, ry, color, alpha, grad)


def outlined_rrect(x, y, w, h, r, color, pad=7, grad=None,
                   outline=OUTLINE):
    rrect(x - pad, y - pad, w + 2 * pad, h + 2 * pad, r + pad, outline)
    rrect(x, y, w, h, r, color, grad=grad)


def sparkle(cx, cy, r, color=(255, 244, 200)):
    pts = []
    for i in range(8):
        a = math.pi * i / 4
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    polygon(pts, color, alpha=0.95)


def draw():
    # ---- warm bakery backdrop -------------------------------------------
    background((255, 231, 188), (255, 176, 118))
    # big arched window glow behind the heroes
    ellipse(512, 470, 415, 430, (255, 243, 214), alpha=0.85)
    ellipse(512, 470, 378, 394, (255, 248, 226), alpha=0.9)
    # window mullions, kept faint so the silhouette stays clean
    capsule(512, 90, 512, 850, 10, (244, 205, 155), alpha=0.55)
    capsule(150, 470, 874, 470, 10, (244, 205, 155), alpha=0.45)
    # hanging lamps
    for lx in (128, 896):
        capsule(lx, 0, lx, 118, 6, (140, 84, 52))
        polygon([(lx - 52, 168), (lx + 52, 168), (lx + 26, 112),
                 (lx - 26, 112)], (196, 84, 58))
        circle(lx, 178, 17, (255, 226, 140))
        ellipse(lx, 205, 95, 60, (255, 226, 140), alpha=0.16)
    # faint side shelves with jars
    for sx, sy in ((58, 330), (838, 330)):
        rect(sx, sy + 74, 128, 12, (196, 128, 84), alpha=0.75)
        for jx, jh, jc in ((sx + 8, 58, (214, 150, 96)),
                           (sx + 52, 74, (188, 128, 84)),
                           (sx + 94, 50, (224, 164, 104))):
            rrect(jx, sy + 74 - jh, 30, jh, 8, jc, alpha=0.75)
            rect(jx + 3, sy + 74 - jh - 9, 24, 10, (150, 92, 58), alpha=0.75)

    # ---- counter ---------------------------------------------------------
    rect(0, 862, 1024, 162, (146, 86, 50),
         grad=((176, 108, 62), (122, 68, 38)))
    rect(0, 862, 1024, 16, (214, 150, 92))
    for px in (120, 340, 560, 780):
        capsule(px, 892, px - 26, 1010, 5, (110, 60, 34), alpha=0.5)
    ellipse(430, 884, 300, 30, (90, 48, 26), alpha=0.30)   # soft shadow
    ellipse(790, 884, 150, 24, (90, 48, 26), alpha=0.28)

    # ---- stacked cookbooks (the robot's step stool) ----------------------
    books = [
        (252, 806, 356, 62, (178, 62, 58), (150, 46, 46)),    # bottom, red
        (282, 752, 316, 58, (52, 138, 140), (38, 112, 116)),  # teal
        (306, 700, 272, 56, (232, 168, 56), (204, 140, 40)),  # mustard
    ]
    for bx, by, bw, bh, ctop, cbot in books:
        outlined_rrect(bx, by, bw, bh, 10, ctop, pad=6,
                       grad=(ctop, cbot))
        rect(bx + bw - 34, by + 8, 24, bh - 16, (255, 246, 224))  # pages
        rect(bx + 18, by + 10, 10, bh - 20, (255, 240, 205), alpha=0.8)
    # flour pawprints wandering across the counter
    for px, py, pa in ((648, 906, 0), (706, 930, 1), (764, 908, 0),
                       (820, 934, 1)):
        ellipse(px, py, 13, 10, (255, 250, 238), alpha=0.85)
        for ox, oy in ((-15, -11), (-5, -16), (6, -16), (16, -10)):
            circle(px + ox, py + oy + pa * 3, 5, (255, 250, 238), alpha=0.85)

    # ---- flour sack + rolling pin, right side ----------------------------
    outlined_poly([(716, 868), (724, 762), (756, 730), (824, 730),
                   (856, 762), (864, 868)], (238, 220, 188),
                  grad=((248, 234, 204), (222, 198, 160)))
    ellipse(790, 738, 62, 24, (255, 252, 244))          # heaped flour
    ellipse(790, 730, 40, 16, (255, 255, 250))
    rect(728, 758, 124, 16, (214, 192, 152))            # folded sack cuff
    # golden wheat emblem stamped on the sack (drawn, no lettering)
    capsule(790, 848, 790, 792, 6, (196, 140, 56))
    for wy, side in ((800, -1), (800, 1), (818, -1), (818, 1),
                     (836, -1), (836, 1)):
        ellipse(790 + side * 14, wy, 15, 8, (222, 168, 72))
    ellipse(790, 786, 9, 15, (232, 182, 84))
    capsule(700, 946, 884, 922, 30, (222, 170, 108))    # rolling pin
    capsule(668, 951, 706, 945, 15, (168, 104, 60))
    capsule(878, 923, 916, 917, 15, (168, 104, 60))

    # ---- arms first (behind loaf and body) -------------------------------
    # left arm reaching up-left, right arm up under the loaf
    capsule(352, 596, 282, 442, 40, OUTLINE)
    capsule(352, 596, 282, 442, 29, (92, 178, 176))
    capsule(488, 596, 628, 420, 40, OUTLINE)
    capsule(488, 596, 628, 420, 29, (92, 178, 176))
    # elbow rivets
    circle(316, 520, 11, (255, 214, 120))
    circle(558, 508, 11, (255, 214, 120))

    # ---- the enormous lopsided loaf --------------------------------------
    # droopy right end first, so the main loaf overlaps and swallows its
    # inner outline: one sagging mass, not a separate ball
    outlined_ellipse(842, 322, 76, 90, (226, 146, 66), pad=6,
                     grad=((244, 182, 96), (192, 112, 46)))
    loaf = blob(572, 252, 338, 168, -11, 0.055, phase=0.7)
    outlined_poly(loaf, (232, 156, 74), grow=1.028,
                  grad=((250, 192, 102), (196, 116, 48)))
    # toasted belly shading + golden top highlight
    belly = blob(590, 306, 296, 116, -11, 0.05, phase=0.7)
    polygon(belly, (198, 118, 50), alpha=0.45)
    shine = blob(512, 176, 238, 82, -13, 0.04, phase=1.2)
    polygon(shine, (255, 216, 138), alpha=0.75)
    ellipse(856, 292, 38, 32, (255, 212, 132), alpha=0.65)
    # toasted crust speckles for baked texture
    for tx, ty, tr in ((330, 300, 7), (430, 340, 6), (560, 356, 8),
                       (690, 340, 6), (790, 356, 7), (880, 368, 6),
                       (380, 262, 5), (620, 300, 5), (730, 282, 6)):
        circle(tx, ty, tr, (170, 96, 40), alpha=0.55)
    # flour dusting across the crust, kept faint so it reads as dust
    for fx, fy, fr in ((400, 168, 40), (540, 140, 46), (680, 168, 38),
                       (770, 220, 30), (470, 210, 26)):
        ellipse(fx, fy, fr, fr * 0.42, (255, 248, 230), alpha=0.28)
    # proud scoring slashes: tapered leaf shapes, shadowed underneath,
    # opened pale like a real sourdough score
    for sx, sy, ang in ((378, 232, -0.5), (514, 202, -0.42),
                        (652, 214, -0.34), (778, 268, -0.25)):
        ux, uy = math.cos(ang), math.sin(ang)      # along the slash
        vx, vy = -uy, ux                           # across the slash
        for off, wid, col, alp in ((7, 15, (176, 104, 44), 0.55),
                                   (0, 13, (255, 232, 184), 1.0),
                                   (0, 6, (255, 246, 214), 1.0)):
            leaf = []
            for t in (-1.0, -0.55, 0.0, 0.55, 1.0):
                leaf.append((sx + 46 * t * ux + wid * (1 - t * t) * vx,
                             sy + off + 46 * t * uy
                             + wid * (1 - t * t) * vy))
            for t in (0.55, 0.0, -0.55):
                leaf.append((sx + 46 * t * ux - wid * (1 - t * t) * vx,
                             sy + off + 46 * t * uy
                             - wid * (1 - t * t) * vy))
            polygon(leaf, col, alpha=alp)
    # crumbs tumbling off the loaf
    for cx, cy, cr in ((330, 420, 9), (700, 448, 8), (806, 470, 10),
                       (452, 452, 7), (880, 520, 8), (262, 500, 7)):
        circle(cx, cy, cr, (214, 140, 64))
        circle(cx - cr * 0.3, cy - cr * 0.3, cr * 0.45, (250, 202, 124))

    # ---- robot legs and feet on the top book ------------------------------
    capsule(392, 668, 388, 706, 30, OUTLINE)
    capsule(392, 668, 388, 706, 20, (70, 140, 144))
    capsule(452, 668, 458, 706, 30, OUTLINE)
    capsule(452, 668, 458, 706, 20, (70, 140, 144))
    outlined_ellipse(384, 712, 42, 17, (214, 84, 64), pad=6,
                     grad=((236, 108, 82), (188, 66, 50)))
    outlined_ellipse(462, 712, 42, 17, (214, 84, 64), pad=6,
                     grad=((236, 108, 82), (188, 66, 50)))

    # ---- robot body --------------------------------------------------------
    outlined_rrect(330, 556, 184, 128, 46, (110, 196, 192), pad=7,
                   grad=((140, 216, 210), (76, 162, 166)))
    # belly panel with a heart-shaped oven dial (drawn, no text)
    outlined_rrect(368, 584, 108, 76, 24, (255, 244, 216), pad=5)
    circle(422, 616, 21, (255, 255, 250))
    circle(422, 616, 21, OUTLINE)  # ring base, redrawn smaller below
    circle(422, 616, 16, (255, 255, 250))
    capsule(422, 616, 433, 604, 6, (214, 84, 64))       # needle: DONE!
    circle(422, 616, 5, (84, 44, 32))
    for bx, bc in ((392, 214), (422, 232), (452, 214)):
        circle(bx, 646, 8, (bc, 120, 70) if bx != 422 else (96, 190, 120))
    # flour handprint slapped on the body
    ellipse(356, 640, 15, 18, (255, 252, 244), alpha=0.9)
    for ox, oy in ((-17, -16), (-6, -23), (6, -23), (17, -15)):
        circle(356 + ox, 640 + oy, 6, (255, 252, 244), alpha=0.9)
    # flour smears
    ellipse(486, 586, 26, 12, (255, 252, 244), alpha=0.75)
    ellipse(352, 576, 18, 9, (255, 252, 244), alpha=0.7)

    # ---- robot head --------------------------------------------------------
    # ear knobs
    outlined_ellipse(300, 492, 24, 34, (240, 168, 64), pad=6,
                     grad=((252, 196, 96), (222, 140, 44)))
    outlined_ellipse(544, 492, 24, 34, (240, 168, 64), pad=6,
                     grad=((252, 196, 64 + 32), (222, 140, 44)))
    outlined_rrect(312, 402, 220, 172, 62, (128, 208, 204), pad=7,
                   grad=((158, 226, 220), (92, 178, 182)))
    # face screen
    outlined_rrect(336, 428, 172, 122, 48, (52, 62, 78), pad=5,
                   grad=((66, 78, 98), (38, 46, 62)))
    # big eyes gazing UP at the loaf in awe
    for ex in (384, 462):
        ellipse(ex, 486, 27, 34, (255, 255, 252))
        circle(ex + 3, 468, 15, (38, 34, 44))           # pupil, raised
        circle(ex + 8, 461, 6, (255, 255, 255))         # sparkle
        circle(ex - 4, 478, 3.5, (255, 255, 255))
    # raised brows
    capsule(356, 442, 408, 432, 9, (255, 226, 150))
    capsule(436, 432, 488, 442, 9, (255, 226, 150))
    # proud open grin
    ellipse(423, 528, 26, 18, (255, 240, 220))
    polygon([(397, 520), (449, 520), (440, 544), (406, 544)],
            (150, 52, 48))
    ellipse(423, 538, 14, 7, (244, 130, 130))           # tongue
    rect(404, 518, 38, 9, (255, 255, 252))              # top teeth
    # rosy cheeks
    ellipse(356, 522, 17, 11, (255, 150, 140), alpha=0.85)
    ellipse(490, 522, 17, 11, (255, 150, 140), alpha=0.85)
    # flour dust on the head
    ellipse(344, 428, 30, 13, (255, 252, 244), alpha=0.85)
    circle(508, 444, 10, (255, 252, 244), alpha=0.8)
    circle(330, 540, 8, (255, 252, 244), alpha=0.8)

    # ---- chef hat, slipping over one eye ----------------------------------
    hat = blob(430, 366, 118, 66, 14, 0.10, phase=2.1)
    outlined_poly(hat, (255, 252, 246), grow=1.04,
                  grad=((255, 255, 252), (232, 224, 210)))
    for hx, hy, hr in ((362, 344, 42), (430, 322, 50), (498, 350, 40)):
        circle(hx, hy, hr, (255, 255, 252))
        ellipse(hx - 12, hy - 14, hr * 0.5, hr * 0.3,
                (255, 255, 255), alpha=0.9)
    # tilted band sliding down over the top of the right eye
    band = [(330, 386), (540, 442), (534, 486), (324, 426)]
    outlined_poly(band, (248, 246, 240), grow=1.03,
                  grad=((255, 255, 250), (226, 218, 204)))
    capsule(340, 404, 528, 446, 6, (216, 206, 190), alpha=0.8)
    # flour puff bursting off the hat
    for px, py, pr in ((318, 318, 16), (292, 344, 12), (344, 292, 11)):
        circle(px, py, pr, (255, 252, 244), alpha=0.85)

    # ---- the far-too-big oven mitt (left hand, under the loaf) ------------
    mitt = blob(264, 398, 62, 76, -18, 0.06, phase=0.4)
    outlined_poly(mitt, (214, 70, 60), grow=1.045,
                  grad=((236, 96, 80), (186, 54, 48)))
    outlined_ellipse(318, 438, 25, 36, (214, 70, 60), pad=6,
                     grad=((236, 96, 80), (186, 54, 48)))   # thumb
    for qx, qy in ((240, 370), (274, 358), (250, 406), (286, 396),
                   (240, 440)):
        circle(qx, qy, 7, (255, 214, 190), alpha=0.85)      # quilting dots
    rrect(226, 460, 78, 30, 10, (255, 240, 216))            # cuff
    capsule(234, 475, 296, 475, 5, (214, 150, 96), alpha=0.8)
    # bare right hand pressed flat against the loaf's underside
    outlined_ellipse(634, 410, 34, 26, (110, 196, 192), pad=6,
                     grad=((140, 216, 210), (76, 162, 166)))
    for fx in (612, 634, 656):
        capsule(fx, 416, fx + 4, 386, 15, OUTLINE)
        capsule(fx, 416, fx + 4, 386, 9, (128, 208, 204))
    # effort sweat drops flying off the little baker
    for dx, dy in ((252, 548), (578, 566)):
        polygon([(dx, dy - 22), (dx + 13, dy + 8), (dx - 13, dy + 8)],
                (140, 204, 240))
        circle(dx, dy + 8, 13, (140, 204, 240))
        circle(dx - 4, dy + 4, 4, (235, 250, 255))

    # ---- finishing sparkles ------------------------------------------------
    sparkle(196, 250, 26)
    sparkle(924, 150, 22)
    sparkle(150, 620, 18)
    sparkle(902, 636, 20)
    sparkle(640, 96, 16)


def downsample():
    """Box-downsample the supersampled buffer to 1024x1024 RGB bytes."""
    out = bytearray(1024 * 1024 * 3)
    row = W * 3
    for y in range(1024):
        src = (2 * y) * row
        dst = y * 1024 * 3
        for x in range(1024):
            i = src + 6 * x
            j = dst + 3 * x
            out[j] = (buf[i] + buf[i + 3] + buf[i + row] +
                      buf[i + row + 3]) >> 2
            out[j + 1] = (buf[i + 1] + buf[i + 4] + buf[i + row + 1] +
                          buf[i + row + 4]) >> 2
            out[j + 2] = (buf[i + 2] + buf[i + 5] + buf[i + row + 2] +
                          buf[i + row + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw()
    rgb = downsample()
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", rgb)
    print(f"wrote /output/entry.png 1024x1024 {size} bytes")


if __name__ == "__main__":
    main()

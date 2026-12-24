#!/usr/bin/env python3
"""His Snore Blew Out the Candles.

A giant grandpa naps dead-center in his armchair, mouth open mid-snore,
while his family freezes mid-whisper-shout around him and the gust of his
snore bends the birthday candle flames flat and blows most of them out.
Pure stdlib renderer: supersampled scanline shapes, layered shading,
seeded grain, hand-rolled PNG writer.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor for anti-aliasing
CW, CH = W * SS, H * SS
rng = random.Random(20261224)


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def shade(c, f):
    return (min(255, max(0, c[0] * f)), min(255, max(0, c[1] * f)),
            min(255, max(0, c[2] * f)))


# warm palette
INK = (74, 44, 34)
CREAM = (252, 238, 205)
WALL_T = (250, 222, 168)
WALL_B = (238, 183, 116)
FLOOR = (146, 92, 58)
SKIN = (246, 196, 152)
SKIN_D = (222, 158, 112)
CHEEK = (240, 138, 116)
HAIR_W = (246, 244, 238)
HAIR_WD = (205, 202, 196)
CHAIR = (154, 62, 52)
CHAIR_D = (116, 42, 38)
CHAIR_L = (186, 92, 74)
CARDIGAN = (44, 112, 116)
CARDIGAN_D = (30, 82, 88)
SHIRT = (250, 240, 214)
TEAL = (36, 138, 140)
RED = (198, 64, 54)
GOLD = (238, 170, 60)
PINK = (238, 130, 150)
PLUM = (128, 74, 128)
GREEN = (96, 156, 92)
NAVY = (52, 70, 110)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def _row_span(self, y, x0, x1, col):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        r, g, b = int(col[0]), int(col[1]), int(col[2])
        base = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[base:base + n * 3] = bytes((r, g, b)) * n

    def _blend_span(self, y, x0, x1, col, alpha):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        ia = 1.0 - alpha
        for x in range(x0, x1 + 1):
            i = (y * CW + x) * 3
            self.px[i] = int(self.px[i] * ia + col[0] * alpha)
            self.px[i + 1] = int(self.px[i + 1] * ia + col[1] * alpha)
            self.px[i + 2] = int(self.px[i + 2] * ia + col[2] * alpha)

    def rect(self, x, y, w, h, top, bottom=None, alpha=1.0):
        bottom = bottom or top
        x0, x1 = int(x * SS), int((x + w) * SS)
        y0, y1 = int(y * SS), int((y + h) * SS)
        for yy in range(y0, y1):
            t = (yy - y0) / max(1, y1 - y0)
            col = mix(top, bottom, t)
            if alpha >= 1.0:
                self._row_span(yy, x0, x1, col)
            else:
                self._blend_span(yy, x0, x1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, top, bottom=None, alpha=1.0,
                outline=None, ow=5):
        bottom = bottom or top
        if outline is not None:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline,
                         shade(outline, 0.85), alpha)
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            fy = (yy / SS - cy) / ry
            if abs(fy) > 1:
                continue
            dx = rx * math.sqrt(1 - fy * fy)
            t = (fy + 1) / 2
            col = mix(top, bottom, t)
            # soft top-left light
            col = shade(col, 1.0 + 0.05 * (1 - t))
            x0, x1 = int((cx - dx) * SS), int((cx + dx) * SS)
            if alpha >= 1.0:
                self._row_span(yy, x0, x1, col)
            else:
                self._blend_span(yy, x0, x1, col, alpha)

    def circle(self, cx, cy, r, top, bottom=None, alpha=1.0, outline=None,
               ow=5):
        self.ellipse(cx, cy, r, r, top, bottom, alpha, outline, ow)

    def poly(self, pts, top, bottom=None, alpha=1.0, outline=None, ow=5):
        bottom = bottom or top
        if outline is not None:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            big = []
            for (x, y) in pts:
                d = math.hypot(x - cx, y - cy) or 1
                big.append((x + (x - cx) / d * ow, y + (y - cy) / d * ow))
            self.poly(big, outline, shade(outline, 0.85), alpha)
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            fy = yy / SS
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= fy < y2p) or (y2p <= fy < y1p):
                    xs.append(x1 + (fy - y1p) / (y2p - y1p) * (x2 - x1))
            if len(xs) < 2:
                continue
            xs.sort()
            t = (fy - min(ys)) / max(1.0, max(ys) - min(ys))
            col = mix(top, bottom, t)
            for i in range(0, len(xs) - 1, 2):
                x0, x1 = int(xs[i] * SS), int(xs[i + 1] * SS)
                if alpha >= 1.0:
                    self._row_span(yy, x0, x1, col)
                else:
                    self._blend_span(yy, x0, x1, col, alpha)

    def rrect(self, x, y, w, h, r, top, bottom=None, alpha=1.0,
              outline=None, ow=5):
        if outline is not None:
            self.rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow,
                       outline, shade(outline, 0.85), alpha)
        self.rect(x + r, y, w - 2 * r, h, top, bottom, alpha)
        self.rect(x, y + r, w, h - 2 * r, top, bottom, alpha)
        for (cx, cy) in ((x + r, y + r), (x + w - r, y + r),
                         (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, top, bottom, alpha)

    def line(self, x1, y1, x2, y2, wdt, col, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(2.0, wdt * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        wdt / 2, col, col, alpha)

    def curve(self, pts, wdt, col, alpha=1.0, taper=1.0):
        """Quadratic-bezier-ish smooth path through pts (Catmull-Rom)."""
        if len(pts) < 3:
            self.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], wdt, col,
                      alpha)
            return
        ext = [pts[0]] + list(pts) + [pts[-1]]
        total = len(ext) - 3
        for s in range(total):
            p0, p1, p2, p3 = ext[s], ext[s + 1], ext[s + 2], ext[s + 3]
            seg = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            steps = max(4, int(seg / 4))
            for i in range(steps):
                t = i / steps
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                           (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                           (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                           (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                           (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                frac = (s + t) / total
                r = wdt / 2 * (1 - (1 - taper) * frac)
                self.circle(x, y, max(1.2, r), col, col, alpha)


cv = Canvas()


# ---------------------------------------------------------------- background
def background():
    cv.rect(0, 0, W, 800, WALL_T, WALL_B)
    # wallpaper dots, subtle
    for gy in range(40, 780, 64):
        for gx in range(32 + (gy // 64 % 2) * 32, W, 64):
            cv.circle(gx, gy, 5, (244, 203, 140), (240, 196, 128), 0.55)
    # warm lamp glow behind grandpa
    for r, a in ((430, 0.10), (350, 0.12), (270, 0.14)):
        cv.circle(512, 430, r, (255, 236, 180), (255, 226, 160), a)
    # wainscot + floor
    cv.rect(0, 764, W, 16, (196, 130, 80), (170, 108, 64))
    cv.rect(0, 780, W, 244, shade(FLOOR, 1.12), shade(FLOOR, 0.72))
    for i in range(9):
        y = 796 + i * 28
        cv.line(0, y, W, y, 3, shade(FLOOR, 0.62), 0.7)
    for i in range(14):
        x = i * 78 + (i % 2) * 30
        cv.line(x, 782, x - 26, 1024, 3, shade(FLOOR, 0.68), 0.55)
    # rug
    cv.ellipse(512, 952, 470, 96, (172, 74, 62), (138, 54, 48))
    cv.ellipse(512, 952, 408, 76, (196, 102, 78), (164, 76, 60))
    cv.ellipse(512, 952, 330, 56, (222, 150, 96), (192, 116, 74))
    for i in range(26):
        ang = i / 26 * math.tau
        cv.circle(512 + math.cos(ang) * 368, 952 + math.sin(ang) * 66,
                  7, CREAM, shade(CREAM, 0.9), 0.8)
    # framed photo on the wall, left
    cv.rrect(56, 120, 128, 104, 8, (120, 76, 44), (96, 58, 32),
             outline=INK, ow=3)
    cv.rect(68, 132, 104, 80, (214, 232, 226), (168, 204, 198))
    cv.circle(102, 164, 17, SKIN, SKIN_D)          # tiny grandpa in photo
    cv.ellipse(102, 196, 22, 16, CARDIGAN, CARDIGAN_D)
    cv.circle(140, 170, 13, (244, 206, 170), SKIN_D)
    cv.ellipse(140, 198, 17, 13, RED, shade(RED, 0.8))
    # clock right
    cv.circle(918, 168, 52, CREAM, shade(CREAM, 0.92), outline=INK, ow=4)
    for i in range(12):
        a = i / 12 * math.tau
        cv.circle(918 + math.cos(a) * 40, 168 + math.sin(a) * 40, 3.4, INK)
    cv.line(918, 168, 918, 134, 6, INK)
    cv.line(918, 168, 944, 182, 6, INK)
    cv.circle(918, 168, 6, RED)


def bunting():
    cols = [RED, GOLD, TEAL, PINK, GREEN, PLUM]
    for (x0, x1, sag) in ((-30, 540, 118), (484, 1054, 118)):
        pts = []
        for i in range(25):
            t = i / 24
            x = x0 + (x1 - x0) * t
            y = 6 + math.sin(t * math.pi) * sag
            pts.append((x, y))
        cv.curve(pts, 5, INK, 0.85)
        for i in range(9):
            t = (i + 0.5) / 9
            x = x0 + (x1 - x0) * t
            y = 6 + math.sin(t * math.pi) * sag
            tilt = math.cos(t * math.pi) * 16
            c = cols[i % len(cols)]
            cv.poly([(x - 34, y), (x + 34, y), (x + tilt, y + 74)],
                    shade(c, 1.12), shade(c, 0.8), outline=INK, ow=3)


def balloon(cx, cy, r, col, string_to=None):
    if string_to:
        mid = ((cx + string_to[0]) / 2 + 26, (cy + string_to[1]) / 2)
        cv.curve([(cx, cy + r * 1.12), mid, string_to], 3.5, INK, 0.75)
    cv.ellipse(cx, cy, r * 0.86, r, shade(col, 1.18), shade(col, 0.72),
               outline=INK, ow=4)
    cv.ellipse(cx - r * 0.34, cy - r * 0.38, r * 0.2, r * 0.34,
               (255, 255, 255), (255, 244, 230), 0.55)
    cv.poly([(cx - 9, cy + r - 2), (cx + 9, cy + r - 2),
             (cx, cy + r + 16)], shade(col, 0.8), shade(col, 0.65),
            outline=INK, ow=3)


def confetti(n=90):
    cols = [RED, GOLD, TEAL, PINK, GREEN, PLUM, (250, 240, 214)]
    for _ in range(n):
        x = rng.uniform(20, 1004)
        y = rng.uniform(90, 760)
        if 300 < x < 724 and 210 < y < 640:
            continue                      # keep grandpa's face clean
        if (70 < x < 240 or 784 < x < 954) and 350 < y < 540:
            continue                      # and the adults' faces
        if (100 < x < 250 or 774 < x < 924) and 640 < y < 800:
            continue                      # and the kids' faces
        a = rng.uniform(0, math.tau)
        L, wd = rng.uniform(11, 20), rng.uniform(5, 8)
        dx, dy = math.cos(a) * L / 2, math.sin(a) * L / 2
        px, py = -math.sin(a) * wd / 2, math.cos(a) * wd / 2
        c = rng.choice(cols)
        cv.poly([(x - dx - px, y - dy - py), (x + dx - px, y + dy - py),
                 (x + dx + px, y + dy + py), (x - dx + px, y - dy + py)],
                shade(c, 1.1), shade(c, 0.85))


# ------------------------------------------------------------------- family
def party_hat(cx, cy, wdt, hgt, col, tilt=0.0):
    tip = (cx + tilt, cy - hgt)
    cv.poly([(cx - wdt / 2, cy), (cx + wdt / 2, cy), tip],
            shade(col, 1.15), shade(col, 0.78), outline=INK, ow=4)
    for i, t in enumerate((0.28, 0.52, 0.76)):
        y = cy - hgt * t
        half = wdt / 2 * (1 - t)
        xc = cx + tilt * t
        cv.line(xc - half, y, xc + half, y, 9,
                CREAM if i % 2 == 0 else shade(col, 0.62), 0.9)
    cv.circle(tip[0], tip[1], 13, CREAM, shade(CREAM, 0.88),
              outline=INK, ow=3)


def person(cx, head_y, scale, skin, hair, hair_style, shirt, pose, hat_col,
           hat_tilt=14):
    """One family member, frozen mid-whisper-shout. pose: mouth|shhh|cheeks|hold"""
    hr = 62 * scale
    body_y = head_y + hr * 0.92
    # body
    cv.poly([(cx - 78 * scale, 1024), (cx - 62 * scale, body_y),
             (cx + 62 * scale, body_y), (cx + 78 * scale, 1024)],
            shade(shirt, 1.1), shade(shirt, 0.74), outline=INK, ow=5)
    # shirt pattern dots
    for i in range(14):
        x = cx + rng.uniform(-58, 58) * scale
        y = body_y + rng.uniform(30, 300) * scale
        if y < 1000:
            cv.circle(x, y, 6 * scale, shade(shirt, 1.28), shade(shirt, 1.1),
                      0.7)
    cv.ellipse(cx, body_y + 8 * scale, 30 * scale, 20 * scale,
               shade(shirt, 0.8), shade(shirt, 0.66))
    # neck + head
    cv.rect(cx - 17 * scale, head_y + hr * 0.55, 34 * scale, 44 * scale,
            skin, SKIN_D)
    cv.ellipse(cx - hr, head_y + 4 * scale, 15 * scale, 20 * scale,
               skin, SKIN_D, outline=INK, ow=3)
    cv.ellipse(cx + hr, head_y + 4 * scale, 15 * scale, 20 * scale,
               skin, SKIN_D, outline=INK, ow=3)
    cv.ellipse(cx, head_y, hr, hr * 1.08, shade(skin, 1.06), SKIN_D,
               outline=INK, ow=5)
    # hair
    if hair_style == "bun":
        cv.circle(cx, head_y - hr * 1.02, 30 * scale, shade(hair, 1.15),
                  shade(hair, 0.75), outline=INK, ow=4)
        cv.ellipse(cx, head_y - hr * 0.62, hr * 1.0, hr * 0.52,
                   shade(hair, 1.12), shade(hair, 0.8))
        cv.ellipse(cx, head_y - hr * 0.34, hr * 0.92, hr * 0.4, skin,
                   shade(skin, 1.02))
    elif hair_style == "long":
        cv.ellipse(cx - hr * 0.95, head_y + hr * 0.55, 26 * scale,
                   92 * scale, shade(hair, 1.1), shade(hair, 0.72),
                   outline=INK, ow=4)
        cv.ellipse(cx + hr * 0.95, head_y + hr * 0.55, 26 * scale,
                   92 * scale, shade(hair, 1.1), shade(hair, 0.72),
                   outline=INK, ow=4)
        cv.ellipse(cx, head_y - hr * 0.6, hr * 1.02, hr * 0.55,
                   shade(hair, 1.14), shade(hair, 0.8))
        cv.ellipse(cx, head_y - hr * 0.3, hr * 0.9, hr * 0.42, skin,
                   shade(skin, 1.02))
    elif hair_style == "short":
        cv.ellipse(cx, head_y - hr * 0.66, hr * 0.98, hr * 0.5,
                   shade(hair, 1.14), shade(hair, 0.78))
        cv.ellipse(cx, head_y - hr * 0.36, hr * 0.9, hr * 0.4, skin,
                   shade(skin, 1.02))
    else:  # curly kid
        for i in range(9):
            a = math.pi * (0.08 + 0.84 * i / 8)
            cv.circle(cx - math.cos(a) * hr * 0.82,
                      head_y - math.sin(a) * hr * 0.86, 24 * scale,
                      shade(hair, 1.16), shade(hair, 0.76),
                      outline=INK, ow=3)
    party_hat(cx + 16 * scale, head_y - hr * 0.78, 74 * scale, 104 * scale,
              hat_col, tilt=hat_tilt * scale)
    # face: wide eyes looking toward grandpa (toward center)
    look = 9 * scale if cx < 512 else -9 * scale
    for sgn in (-1, 1):
        ex = cx + sgn * 27 * scale
        ey = head_y + 2 * scale
        cv.ellipse(ex, ey, 15 * scale, 17 * scale, (255, 252, 246),
                   (240, 232, 218), outline=INK, ow=3)
        cv.circle(ex + look, ey + 2 * scale, 7.5 * scale, (52, 36, 28))
        cv.circle(ex + look + 3 * scale, ey - 2 * scale, 2.6 * scale,
                  (255, 255, 255))
        # raised brow
        cv.curve([(ex - 16 * scale, ey - 30 * scale),
                  (ex, ey - 40 * scale), (ex + 16 * scale, ey - 30 * scale)],
                 7 * scale, shade(hair, 0.85))
    cv.ellipse(cx + look * 0.5, head_y + 24 * scale, 9 * scale, 13 * scale,
               shade(skin, 0.94), SKIN_D)
    for sgn in (-1, 1):
        cv.ellipse(cx + sgn * 42 * scale, head_y + 34 * scale, 15 * scale,
                   10 * scale, CHEEK, shade(CHEEK, 0.92), 0.55)
    mouth_y = head_y + 48 * scale
    if pose == "mouth":        # both hands clamped over mouth
        cv.ellipse(cx, mouth_y, 15 * scale, 11 * scale, (120, 52, 44),
                   (92, 36, 32), outline=INK, ow=3)
        for sgn in (-1, 1):
            hx = cx + sgn * 26 * scale
            cv.curve([(cx + sgn * 66 * scale, body_y + 96 * scale),
                      (cx + sgn * 92 * scale, mouth_y + 66 * scale),
                      (hx, mouth_y + 16 * scale)], 34 * scale,
                     shade(shirt, 0.96))
            cv.ellipse(hx, mouth_y + 6 * scale, 27 * scale, 21 * scale,
                       shade(skin, 1.05), SKIN_D, outline=INK, ow=4)
            for f in range(4):
                fx = hx + (f - 1.5) * 12 * scale
                cv.line(fx, mouth_y - 8 * scale, fx, mouth_y + 12 * scale,
                         4.5 * scale, shade(SKIN_D, 0.9))
    elif pose == "shhh":       # one finger to lips, other arm waving down
        cv.ellipse(cx, mouth_y, 13 * scale, 15 * scale, (120, 52, 44),
                   (92, 36, 32), outline=INK, ow=3)
        sgn = 1 if cx < 512 else -1
        cv.curve([(cx + sgn * 64 * scale, body_y + 90 * scale),
                  (cx + sgn * 88 * scale, mouth_y + 80 * scale),
                  (cx + sgn * 20 * scale, mouth_y + 34 * scale)],
                 32 * scale, shade(shirt, 0.96))
        cv.ellipse(cx + sgn * 16 * scale, mouth_y + 26 * scale, 24 * scale,
                   19 * scale, shade(skin, 1.05), SKIN_D, outline=INK, ow=4)
        cv.line(cx + sgn * 4 * scale, mouth_y + 22 * scale,
                cx - sgn * 2 * scale, mouth_y - 26 * scale, 13 * scale,
                shade(skin, 1.06))
        cv.circle(cx - sgn * 2 * scale, mouth_y - 28 * scale, 8 * scale,
                   shade(skin, 1.06), SKIN_D, outline=INK, ow=3)
        cv.curve([(cx - sgn * 64 * scale, body_y + 90 * scale),
                  (cx - sgn * 104 * scale, body_y + 170 * scale),
                  (cx - sgn * 96 * scale, body_y + 240 * scale)],
                 32 * scale, shade(shirt, 0.96))
        cv.circle(cx - sgn * 96 * scale, body_y + 252 * scale, 19 * scale,
                  shade(skin, 1.05), SKIN_D, outline=INK, ow=4)
    elif pose == "cheeks":     # hands on cheeks, whisper-scream
        cv.ellipse(cx, mouth_y, 17 * scale, 21 * scale, (120, 52, 44),
                   (88, 34, 30), outline=INK, ow=3)
        cv.ellipse(cx, mouth_y + 10 * scale, 10 * scale, 8 * scale,
                   (196, 96, 92), (170, 74, 72))
        for sgn in (-1, 1):
            hx = cx + sgn * 52 * scale
            cv.curve([(cx + sgn * 66 * scale, body_y + 96 * scale),
                      (cx + sgn * 98 * scale, mouth_y + 70 * scale),
                      (hx, mouth_y + 6 * scale)], 34 * scale,
                     shade(shirt, 0.96))
            cv.ellipse(hx, mouth_y - 2 * scale, 23 * scale, 30 * scale,
                       shade(skin, 1.05), SKIN_D, outline=INK, ow=4)
            for f in range(3):
                fy = mouth_y - 20 * scale + f * 15 * scale
                cv.line(hx - sgn * 12 * scale, fy, hx + sgn * 10 * scale, fy,
                         4.5 * scale, shade(SKIN_D, 0.9))
    else:  # hold: one arm up holding balloon string / confetti popper
        cv.ellipse(cx, mouth_y, 16 * scale, 13 * scale, (120, 52, 44),
                   (92, 36, 32), outline=INK, ow=3)
        cv.rect(cx - 13 * scale, mouth_y - 13 * scale, 26 * scale,
                9 * scale, (255, 252, 246), (238, 230, 214))
        sgn = -1 if cx < 512 else 1
        cv.curve([(cx + sgn * 64 * scale, body_y + 90 * scale),
                  (cx + sgn * 112 * scale, body_y + 10 * scale),
                  (cx + sgn * 118 * scale, head_y - 66 * scale)],
                 32 * scale, shade(shirt, 0.96))
        cv.circle(cx + sgn * 118 * scale, head_y - 74 * scale, 20 * scale,
                  shade(skin, 1.05), SKIN_D, outline=INK, ow=4)
        cv.curve([(cx - sgn * 64 * scale, body_y + 90 * scale),
                  (cx - sgn * 92 * scale, mouth_y + 76 * scale),
                  (cx - sgn * 24 * scale, mouth_y + 18 * scale)],
                 32 * scale, shade(shirt, 0.96))
        cv.ellipse(cx - sgn * 20 * scale, mouth_y + 8 * scale, 25 * scale,
                   20 * scale, shade(skin, 1.05), SKIN_D, outline=INK, ow=4)


def family():
    # adults behind the chair: daughter (hands over mouth), son (cheeks)
    person(150, 430, 1.06, (248, 202, 164), (96, 56, 36), "bun",
           (198, 84, 92), "mouth", TEAL, hat_tilt=-18)
    person(874, 430, 1.06, (236, 178, 132), (44, 34, 30), "short",
           (84, 122, 178), "cheeks", GOLD, hat_tilt=18)


def family_kids():
    # kids in front at the corners, clear of the chair wings
    person(172, 716, 0.8, (240, 184, 138), (52, 36, 28), "curly",
           GOLD, "shhh", RED, hat_tilt=20)
    person(852, 716, 0.8, (250, 208, 170), (140, 82, 44), "long",
           (150, 96, 168), "hold", PINK, hat_tilt=-20)


# ------------------------------------------------------------------ grandpa
def armchair():
    # shadow
    cv.ellipse(512, 918, 300, 52, (60, 34, 26), (60, 34, 26), 0.35)
    # tall back with wings
    cv.rrect(268, 268, 488, 560, 120, CHAIR_L, CHAIR_D, outline=INK, ow=6)
    cv.rrect(306, 306, 412, 500, 96, shade(CHAIR, 1.08), shade(CHAIR, 0.82))
    # plaid-ish upholstery lines
    for x in range(330, 710, 46):
        cv.line(x, 330, x, 790, 5, shade(CHAIR_D, 1.05), 0.45)
    for y in range(356, 800, 46):
        cv.line(322, y, 702, y, 5, shade(CHAIR_L, 1.1), 0.4)
    # buttons
    for gy in (400, 500, 600):
        for gx in (380, 512, 644):
            cv.circle(gx, gy, 9, shade(CHAIR_D, 0.8), shade(CHAIR_D, 0.62),
                      outline=INK, ow=2)
    # wings
    cv.ellipse(292, 470, 62, 190, CHAIR_L, CHAIR_D, outline=INK, ow=6)
    cv.ellipse(732, 470, 62, 190, CHAIR_L, CHAIR_D, outline=INK, ow=6)
    cv.ellipse(300, 470, 34, 150, shade(CHAIR, 1.12), shade(CHAIR, 0.86))
    cv.ellipse(724, 470, 34, 150, shade(CHAIR, 1.12), shade(CHAIR, 0.86))
    # arms
    for cx in (300, 724):
        cv.rrect(cx - 66, 640, 132, 240, 58, CHAIR_L, CHAIR_D,
                 outline=INK, ow=6)
        cv.ellipse(cx, 656, 62, 40, shade(CHAIR_L, 1.14), CHAIR)
    # seat cushion
    cv.rrect(352, 760, 320, 110, 44, shade(CHAIR_L, 1.1), CHAIR,
             outline=INK, ow=5)
    # wooden feet
    for cx in (330, 694):
        cv.poly([(cx - 26, 880), (cx + 26, 880), (cx + 16, 936),
                 (cx - 16, 936)], (110, 68, 40), (84, 50, 28),
                outline=INK, ow=4)


def grandpa():
    # legs: trousers + slippers peeking either side of the cake table
    for sgn in (-1, 1):
        hip = (512 + sgn * 96, 800)
        knee = (512 + sgn * 196, 862)
        ankle = (512 + sgn * 252, 946)
        cv.curve([hip, knee, ankle], 92, (104, 88, 96))
        cv.curve([hip, knee, ankle], 92, (0, 0, 0), 0.0)
        for i in range(6):  # trouser crease ticks
            t = i / 5
            x = hip[0] + (ankle[0] - hip[0]) * t
            y = hip[1] + (ankle[1] - hip[1]) * t
            cv.line(x - 30, y, x + 30, y + 8, 4, (84, 70, 78), 0.6)
    # slippers (the right one wears the mini party hat: the second detail)
    for sgn in (-1, 1):
        cx = 512 + sgn * 252
        cv.ellipse(cx, 972, 72, 34, (150, 96, 62), (116, 70, 44),
                   outline=INK, ow=5)
        cv.ellipse(cx + sgn * 18, 954, 52, 26, (176, 120, 80),
                   (140, 92, 58))
        cv.ellipse(cx - sgn * 34, 948, 26, 18, CREAM, shade(CREAM, 0.9),
                   outline=INK, ow=3)          # sock
    # (the slipper's own party hat is drawn last, in slipper_detail)
    # torso: big cardigan belly
    cv.ellipse(512, 668, 196, 190, shade(CARDIGAN, 1.14), CARDIGAN_D,
               outline=INK, ow=6)
    # knit texture arcs
    for i in range(7):
        y = 560 + i * 42
        half = 168 * math.sqrt(max(0.05, 1 - ((y - 668) / 190) ** 2))
        cv.curve([(512 - half, y), (512, y + 22), (512 + half, y)], 5,
                 shade(CARDIGAN_D, 1.12), 0.55)
    # shirt V + buttons
    cv.poly([(452, 512), (572, 512), (512, 660)], SHIRT,
            shade(SHIRT, 0.9), outline=INK, ow=4)
    cv.line(512, 660, 512, 838, 7, CARDIGAN_D)
    for y in (686, 736, 786):
        cv.circle(512, y, 11, (92, 58, 38), (70, 42, 26), outline=INK, ow=3)
        cv.circle(508, y - 4, 3.5, (220, 190, 150))
    # arms resting on chair arms, hands folded on belly sides
    for sgn in (-1, 1):
        cv.curve([(512 + sgn * 168, 580), (512 + sgn * 232, 660),
                  (512 + sgn * 214, 742)], 84, shade(CARDIGAN, 1.02))
        cv.curve([(512 + sgn * 168, 580), (512 + sgn * 232, 660),
                  (512 + sgn * 214, 742)], 84, (0, 0, 0), 0.0)
        cv.ellipse(512 + sgn * 208, 756, 44, 34, shade(SKIN, 1.04), SKIN_D,
                   outline=INK, ow=5)
        for f in range(4):
            fx = 512 + sgn * 208 + (f - 1.5) * 20
            cv.line(fx, 736, fx + sgn * 4, 764, 5, shade(SKIN_D, 0.92))
    # ---- head, huge and central
    hx, hy, hrx, hry = 512, 372, 152, 164
    cv.ellipse(hx - hrx - 6, hy + 16, 34, 48, SKIN, SKIN_D,
               outline=INK, ow=5)
    cv.ellipse(hx + hrx + 6, hy + 16, 34, 48, SKIN, SKIN_D,
               outline=INK, ow=5)
    cv.ellipse(hx - hrx - 6, hy + 16, 17, 28, shade(SKIN_D, 1.02), SKIN_D)
    cv.ellipse(hx + hrx + 6, hy + 16, 17, 28, shade(SKIN_D, 1.02), SKIN_D)
    cv.ellipse(hx, hy, hrx, hry, shade(SKIN, 1.07), SKIN_D,
               outline=INK, ow=6)
    # bald dome shine
    cv.ellipse(hx - 52, hy - 104, 62, 34, (255, 232, 204), (252, 220, 188),
               0.75)
    # white side hair tufts (many strands)
    for sgn in (-1, 1):
        for i in range(16):
            a = -0.5 + i * 0.14
            bx = hx + sgn * (hrx - 14) * math.cos(a * 0.6)
            by = hy - 70 + i * 11
            cv.curve([(bx, by), (bx + sgn * 44, by + 14),
                      (bx + sgn * 30, by + 52)], 13,
                     HAIR_W if i % 2 else HAIR_WD)
        cv.ellipse(hx + sgn * (hrx - 26), hy - 6, 34, 96, HAIR_W, HAIR_WD,
                   alpha=0.92)
    # forehead sleep wrinkles
    for i, dy in enumerate((-96, -78)):
        cv.curve([(hx - 78, hy + dy), (hx, hy + dy - 12),
                  (hx + 78, hy + dy)], 5, shade(SKIN_D, 0.98), 0.65)
    # bushy brows, relaxed
    for sgn in (-1, 1):
        for i in range(7):
            x0 = hx + sgn * (34 + i * 11)
            cv.line(x0, hy - 44 + abs(i - 3) * 3, x0 + sgn * 16,
                    hy - 56 + abs(i - 3) * 4, 9, HAIR_W)
    # closed happy eyes (curved down arcs) + crow's feet
    for sgn in (-1, 1):
        ex = hx + sgn * 66
        cv.curve([(ex - 40, hy - 16), (ex, hy + 8), (ex + 40, hy - 16)],
                 10, INK)
        for i in range(3):
            cv.line(ex + sgn * 44, hy - 20 + i * 12,
                    ex + sgn * 66, hy - 26 + i * 14, 4,
                    shade(SKIN_D, 0.95), 0.8)
        cv.ellipse(ex, hy + 34, 42, 20, shade(SKIN_D, 1.04), SKIN_D, 0.45)
    # big nose
    cv.ellipse(hx, hy + 42, 40, 52, shade(SKIN, 1.03), shade(SKIN_D, 0.98),
               outline=INK, ow=4)
    cv.ellipse(hx - 14, hy + 16, 15, 24, (255, 228, 196), (250, 214, 178),
               0.8)
    for sgn in (-1, 1):
        cv.ellipse(hx + sgn * 20, hy + 78, 11, 8, shade(SKIN_D, 0.78))
    # rosy cheeks
    for sgn in (-1, 1):
        cv.ellipse(hx + sgn * 104, hy + 58, 40, 27, CHEEK,
                   shade(CHEEK, 0.92), 0.6)
    # white beard framing the open snoring mouth
    cv.ellipse(hx, hy + 128, 118, 74, HAIR_W, HAIR_WD, outline=INK, ow=5)
    for i in range(26):
        a = math.pi * (0.06 + 0.88 * i / 25)
        x = hx - math.cos(a) * 104
        y = hy + 96 + math.sin(a) * 62
        cv.curve([(x, y), (x + rng.uniform(-8, 8), y + 24),
                  (x + rng.uniform(-14, 14), y + 40)], 8,
                 HAIR_W if i % 2 else HAIR_WD, 0.9)
    # mustache wings
    for sgn in (-1, 1):
        cv.ellipse(hx + sgn * 58, hy + 96, 58, 26, HAIR_W, HAIR_WD)
        for i in range(6):
            cv.curve([(hx + sgn * 12, hy + 88 + i * 4),
                      (hx + sgn * 66, hy + 92 + i * 5),
                      (hx + sgn * 108, hy + 108 + i * 4)], 7,
                     HAIR_WD if i % 2 else HAIR_W, 0.9)
    # open mouth, mid-snore: dark oval, tongue, one tooth
    cv.ellipse(hx, hy + 122, 46, 40, (104, 40, 38), (76, 26, 26),
               outline=INK, ow=5)
    cv.ellipse(hx, hy + 140, 30, 18, (206, 104, 104), (182, 82, 84))
    cv.rrect(hx - 20, hy + 86, 40, 20, 7, (255, 252, 244),
             (238, 232, 218), outline=INK, ow=3)
    # tilted party hat on grandpa, base sunk into the dome so it sits on him
    party_hat(hx + 54, hy - 98, 104, 140, RED, tilt=38)
    # Zzz, growing up-right
    for (zx, zy, s) in ((668, 268, 34), (726, 196, 50), (800, 104, 72)):
        wdt = s * 0.24
        for col, wd in ((CREAM, wdt + 13), (NAVY, wdt)):
            cv.line(zx - s / 2, zy - s / 2, zx + s / 2, zy - s / 2, wd, col)
            cv.line(zx + s / 2, zy - s / 2, zx - s / 2, zy + s / 2, wd, col)
            cv.line(zx - s / 2, zy + s / 2, zx + s / 2, zy + s / 2, wd, col)


# ------------------------------------------------------------- cake + gust
def cake_and_gust():
    # snore gust: pale swirling ribbons from mouth down to the candles
    for (off, wd, a) in ((-52, 20, 0.66), (0, 30, 0.78), (52, 20, 0.66)):
        cv.curve([(512 + off * 0.4, 548), (512 + off, 618),
                  (512 - off * 0.7, 686), (512 + off * 1.8, 742)],
                 wd, (255, 250, 238), a, taper=0.4)
    for (cx, cy, r) in ((430, 648, 30), (596, 676, 36), (512, 716, 26)):
        pts = []
        for i in range(20):
            t = i / 19
            ang = t * math.tau * 1.25
            rr = r * (1 - t * 0.72)
            pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr * 0.7))
        cv.curve(pts, 8, (255, 250, 238), 0.65, taper=0.4)
    # table
    cv.ellipse(512, 1006, 330, 30, (70, 42, 30), (70, 42, 30), 0.3)
    cv.poly([(252, 1024), (292, 892), (732, 892), (772, 1024)],
            (250, 244, 228), (226, 208, 182), outline=INK, ow=5)
    for x in range(320, 730, 58):      # tablecloth stripes
        cv.line(x, 900, x - 14, 1024, 12, (240, 196, 178), 0.8)
    cv.ellipse(512, 894, 252, 40, (255, 250, 240), (232, 216, 192),
               outline=INK, ow=5)
    # plate + cake tiers
    cv.ellipse(512, 884, 222, 34, (214, 226, 232), (178, 198, 208),
               outline=INK, ow=4)
    tiers = [(196, 796, 88, (246, 196, 150), (222, 160, 108)),
             (156, 726, 76, (250, 224, 196), (232, 192, 152)),
             (116, 662, 68, (246, 196, 150), (222, 160, 108))]
    for (half, top, hgt, c1, c2) in tiers:
        cv.rrect(512 - half, top, half * 2, hgt, 26, c1, c2,
                 outline=INK, ow=5)
        # icing drips along the top edge
        cv.ellipse(512, top + 8, half - 4, 24, (255, 250, 242),
                   (246, 234, 220))
        for i in range(11):
            x = 512 - half + 22 + i * (half * 2 - 44) / 10
            cv.ellipse(x, top + 26 + (i % 3) * 9, 15, 22 + (i % 3) * 8,
                       (255, 250, 242), (244, 232, 216))
        # sprinkles
        for _ in range(46):
            x = 512 + rng.uniform(-half + 18, half - 18)
            y = top + rng.uniform(34, hgt - 12)
            c = rng.choice([RED, TEAL, GOLD, PINK, PLUM])
            a = rng.uniform(0, math.tau)
            cv.line(x, y, x + math.cos(a) * 13, y + math.sin(a) * 13, 5, c)
    # cherries around the top tier
    for i in range(7):
        x = 512 - 92 + i * 31
        cv.circle(x, 656, 14, shade(RED, 1.14), shade(RED, 0.7),
                   outline=INK, ow=3)
        cv.circle(x - 5, 650, 4.5, (255, 220, 214))
    # candles: flames bent flat by the snore, most blown out, smoke curling
    candle_cols = [TEAL, RED, GOLD, PLUM, TEAL, RED, GOLD]
    for i in range(7):
        x = 512 - 90 + i * 30
        top = 596
        cv.rrect(x - 8, top, 16, 62, 6, shade(candle_cols[i], 1.16),
                 shade(candle_cols[i], 0.78), outline=INK, ow=3)
        cv.line(x - 8, top + 16, x + 8, top + 26, 6, CREAM, 0.9)
        cv.line(x - 8, top + 36, x + 8, top + 46, 6, CREAM, 0.9)
        cv.line(x, top, x + 3, top - 10, 4, INK)
        if i in (1, 5):
            # surviving flame, bent almost horizontal by the gust
            cv.poly([(x + 2, top - 14), (x + 56, top - 34),
                     (x + 74, top - 16), (x + 30, top - 2)],
                    (255, 196, 72), (246, 132, 44), outline=INK, ow=3)
            cv.poly([(x + 10, top - 14), (x + 44, top - 26),
                     (x + 30, top - 6)], (255, 240, 180), (255, 214, 120))
        else:
            # blown out: smoke ribbon curling away with the snore
            pts = [(x + 3, top - 12), (x + 28, top - 34), (x + 12, top - 54),
                   (x + 42, top - 70), (x + 78, top - 76)]
            cv.curve(pts, 15, (138, 132, 130), 0.92, taper=0.32)
            cv.curve([(p[0], p[1] - 8) for p in pts], 7, (196, 190, 184),
                     0.9, taper=0.32)


def slipper_detail():
    """The one small detail noticed second: even his slipper got a party hat.
    Drawn last so the stretched-out foot sits in front of the table edge."""
    cv.ellipse(262, 976, 66, 32, (150, 96, 62), (112, 66, 42),
               outline=INK, ow=5)
    cv.ellipse(244, 958, 48, 25, (178, 122, 82), (142, 94, 60))
    cv.ellipse(300, 952, 25, 17, CREAM, shade(CREAM, 0.9), outline=INK, ow=3)
    party_hat(236, 944, 50, 70, TEAL, tilt=-18)


def finish():
    """Downsample 2x, add seeded grain + vignette, write PNG."""
    out = bytearray(W * H * 3)
    src = cv.px
    for y in range(H):
        for x in range(W):
            i0 = ((2 * y) * CW + 2 * x) * 3
            i1 = i0 + 3
            i2 = i0 + CW * 3
            i3 = i2 + 3
            o = (y * W + x) * 3
            for ch in range(3):
                out[o + ch] = (src[i0 + ch] + src[i1 + ch] +
                               src[i2 + ch] + src[i3 + ch]) >> 2
    # grain + gentle vignette (also gives the PNG honest texture weight).
    # Noise is shared over 2x2 blocks so it reads as paper grain yet still
    # compresses; per-pixel noise blew the file past the 1 MiB gate.
    grain_vals = (-6, -3, -1, 0, 1, 3, 6)
    grain_wts = (1, 2, 4, 8, 4, 2, 1)
    blocks = rng.choices(grain_vals, grain_wts, k=512 * 512)
    for y in range(H):
        dy = (y - 512) / 512
        brow = (y // 2) * 512
        for x in range(W):
            dx = (x - 512) / 512
            vig = 1.0 - 0.13 * max(0.0, dx * dx + dy * dy - 0.55)
            n = blocks[brow + x // 2]
            o = (y * W + x) * 3
            for ch in range(3):
                v = int(out[o + ch] * vig) + n
                out[o + ch] = 0 if v < 0 else 255 if v > 255 else v
    # adaptive PNG filtering: per row pick Sub / Up / Paeth by least energy
    raw = bytearray()
    stride = W * 3
    prev = bytearray(stride)
    for y in range(H):
        row = out[y * stride:(y + 1) * stride]
        cands = []
        for ftype in (1, 2, 4):
            enc = bytearray(stride)
            energy = 0
            for i in range(stride):
                a = row[i - 3] if i >= 3 else 0
                b = prev[i]
                c = prev[i - 3] if i >= 3 else 0
                if ftype == 1:
                    pred = a
                elif ftype == 2:
                    pred = b
                else:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pred = a if (pa <= pb and pa <= pc) else \
                        b if pb <= pc else c
                d = (row[i] - pred) & 0xFF
                enc[i] = d
                energy += d if d < 128 else 256 - d
            cands.append((energy, ftype, enc))
        cands.sort(key=lambda t: t[0])
        raw.append(cands[0][1])
        raw += cands[0][2]
        prev = bytearray(row)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    return png


def main():
    background()
    bunting()
    balloon(96, 238, 74, TEAL, string_to=(196, 470))
    balloon(178, 178, 58, RED, string_to=(210, 450))
    balloon(928, 238, 74, GOLD, string_to=(828, 470))
    balloon(846, 178, 58, PINK, string_to=(814, 450))
    family()
    armchair()
    grandpa()
    family_kids()
    confetti()
    cake_and_gust()
    slipper_detail()
    png = finish()
    try:
        os.makedirs("/output", exist_ok=True)
        with open("/output/entry.png", "wb") as fh:
            fh.write(png)
    except OSError:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "entry.png"), "wb") as fh:
            fh.write(png)
    print("entry.png", len(png), "bytes")


if __name__ == "__main__":
    main()

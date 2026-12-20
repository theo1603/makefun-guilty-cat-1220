#!/usr/bin/env python3
"""Caught red-handed: a guilty cat beside a knocked-over coffee mug.

Draws one 1024x1024 PNG using ONLY the Python standard library:
a tiny scanline rasterizer (ellipses, polygons, thick lines, alpha
blending) rendered at 2x and box-downscaled for smooth edges, plus a
hand-written PNG encoder (zlib + struct). No Pillow, no third-party
imports, no network, no randomness -- byte-identical on every run.
"""
import math
import os
import struct
import zlib
from pathlib import Path

SS = 2                      # supersample factor
SIZE = 1024
W = SIZE * SS
INK = (58, 36, 28)          # warm dark-brown outline


class Canvas:
    """RGB framebuffer; all public coordinates are in 1024-space."""

    def __init__(self, color):
        self.buf = bytearray(bytes(color) * (W * W))

    # -- low level ---------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=255):
        """Fill pixels [x0, x1) on supersampled row y, clipped."""
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        i = (y * W + x0) * 3
        if alpha == 255:
            self.buf[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)
        else:
            inv = 255 - alpha
            r, g, b = color
            buf = self.buf
            for j in range(i, i + (x1 - x0) * 3, 3):
                buf[j] = (r * alpha + buf[j] * inv) // 255
                buf[j + 1] = (g * alpha + buf[j + 1] * inv) // 255
                buf[j + 2] = (b * alpha + buf[j + 2] * inv) // 255

    # -- shapes ------------------------------------------------------
    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, int(x0 * SS), int(x1 * SS), color, alpha)

    def ellipse(self, cx, cy, rx, ry, fill=None, outline=None, ow=4,
                alpha=255):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        ow *= SS
        if fill is not None:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y - cy) / ry
                if abs(t) > 1:
                    continue
                hw = rx * math.sqrt(1 - t * t)
                self._span(y, int(cx - hw), int(cx + hw) + 1, fill, alpha)
        if outline is not None:
            irx, iry = max(rx - ow, 0.1), max(ry - ow, 0.1)
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y - cy) / ry
                if abs(t) > 1:
                    continue
                hw = rx * math.sqrt(1 - t * t)
                ti = (y - cy) / iry
                if abs(ti) < 1:
                    ihw = irx * math.sqrt(1 - ti * ti)
                    self._span(y, int(cx - hw), int(cx - ihw) + 1, outline)
                    self._span(y, int(cx + ihw), int(cx + hw) + 1, outline)
                else:
                    self._span(y, int(cx - hw), int(cx + hw) + 1, outline)

    def circle(self, cx, cy, r, fill=None, outline=None, ow=4, alpha=255):
        self.ellipse(cx, cy, r, r, fill, outline, ow, alpha)

    def poly(self, pts, fill=None, outline=None, ow=4):
        if fill is not None:
            sp = [(x * SS, y * SS) for x, y in pts]
            ys = [p[1] for p in sp]
            for y in range(int(min(ys)), int(max(ys)) + 1):
                nodes = []
                for i in range(len(sp)):
                    x0, y0 = sp[i]
                    x1, y1 = sp[(i + 1) % len(sp)]
                    if (y0 <= y < y1) or (y1 <= y < y0):
                        nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
                nodes.sort()
                for i in range(0, len(nodes) - 1, 2):
                    self._span(y, int(nodes[i]), int(nodes[i + 1]) + 1, fill)
        if outline is not None:
            self.line(pts + [pts[0]], ow, outline)

    def line(self, pts, width, color):
        """Thick polyline: stamp filled circles along each segment."""
        r = width / 2
        step = max(1.5, r * 0.4)
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dist = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(dist / step))
            for i in range(n + 1):
                t = i / n
                self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r,
                            fill=color)

    def capsule(self, a, b, width, fill, outline=None, ow=4):
        if outline is not None:
            self.line([a, b], width + ow * 2, outline)
        self.line([a, b], width, fill)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, width, color):
        sweep = (end_deg - start_deg) % 360
        n = max(8, int(sweep / 4))
        pts = []
        for i in range(n + 1):
            a = math.radians(start_deg + sweep * i / n)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.line(pts, width, color)

    def rrect(self, x0, y0, x1, y1, radius, fill):
        self.rect(x0 + radius, y0, x1 - radius, y1, fill)
        self.rect(x0, y0 + radius, x1, y1 - radius, fill)
        for cx, cy in [(x0 + radius, y0 + radius), (x1 - radius, y0 + radius),
                        (x0 + radius, y1 - radius), (x1 - radius, y1 - radius)]:
            self.circle(cx, cy, radius, fill=fill)

    def downscale(self):
        """2x2 box average -> 1024x1024 RGB bytes."""
        src, out = self.buf, bytearray(SIZE * SIZE * 3)
        row = W * 3
        o = 0
        for y in range(SIZE):
            i = (2 * y) * row
            for _x in range(SIZE):
                out[o] = (src[i] + src[i + 3] + src[i + row] +
                          src[i + row + 3]) >> 2
                out[o + 1] = (src[i + 1] + src[i + 4] + src[i + row + 1] +
                              src[i + row + 4]) >> 2
                out[o + 2] = (src[i + 2] + src[i + 5] + src[i + row + 2] +
                              src[i + row + 5]) >> 2
                i += 6
                o += 3
        return bytes(out)


def bez(p0, p1, p2, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] +
                    t * t * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] +
                    t * t * p2[1]))
    return pts


def rotated_rect(cx, cy, w, h, angle_deg):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
            for dx, dy in [(-w / 2, -h / 2), (w / 2, -h / 2),
                           (w / 2, h / 2), (-w / 2, h / 2)]]


def paw_print(cv, cx, cy, size, angle_deg, col):
    """A little coffee paw print: one pad plus four toes."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    cv.ellipse(cx, cy, size * 0.82, size * 0.66, fill=col)
    for dx, dy in [(-1.35, -0.85), (-0.5, -1.45), (0.5, -1.45),
                   (1.35, -0.85)]:
        cv.circle(cx + (dx * ca - dy * sa) * size,
                  cy + (dx * sa + dy * ca) * size, size * 0.38, fill=col)


# Tiny built-in 5x7 bitmap font (only the glyphs the bubble needs).
FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00110", "00110"),
    " ": ("00000",) * 7,
}


def draw_text(cv, cx, cy, lines, scale, color):
    """Centered bitmap text; scale = pixels per font cell."""
    advance = 6 * scale
    line_h = 7 * scale + 3 * scale
    y = cy - line_h * len(lines) / 2
    for text in lines:
        x = cx - advance * len(text) / 2
        for ch in text:
            glyph = FONT[ch]
            for row_i, row in enumerate(glyph):
                for col_i, bit in enumerate(row):
                    if bit == "1":
                        cv.rect(x + col_i * scale, y + row_i * scale,
                                x + (col_i + 1) * scale,
                                y + (row_i + 1) * scale, color)
            x += advance
        y += line_h


def draw():
    cv = Canvas((250, 231, 199))

    # ---------------- kitchen wall ----------------
    top, bot = (252, 236, 205), (244, 205, 160)
    for y in range(650):
        t = y / 650
        cv.rect(0, y, 1024, y + 1,
                tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    for gx in range(0, 1025, 128):          # faint wall tiles
        cv.line([(gx, 0), (gx, 650)], 3, (238, 208, 170))
    for gy in range(64, 650, 128):
        cv.line([(0, gy), (1024, gy)], 3, (238, 208, 170))

    # tilted picture frame (also knocked askew) top-left, fish portrait
    cv.poly(rotated_rect(140, 180, 232, 272, 9), fill=(146, 92, 54),
            outline=INK, ow=6)
    cv.poly(rotated_rect(140, 180, 184, 224, 9), fill=(196, 226, 232),
            outline=INK, ow=4)
    cv.ellipse(128, 186, 52, 33, fill=(240, 140, 60), outline=INK, ow=5)
    cv.poly([(174, 186), (216, 150), (216, 222)], fill=(214, 104, 40),
            outline=INK, ow=5)
    cv.circle(104, 176, 8, fill=INK)
    cv.arc(104, 190, 18, 16, 300, 60, 4, INK)
    for bx, by, br in [(200, 116, 10), (218, 94, 7), (182, 98, 6)]:
        cv.circle(bx, by, br, outline=(120, 170, 190), ow=3)

    # wall clock, stopped at the moment of the crime
    cv.circle(952, 470, 56, fill=(255, 250, 238), outline=INK, ow=6)
    for k in range(12):
        a = math.radians(k * 30)
        cv.line([(952 + 44 * math.sin(a), 470 - 44 * math.cos(a)),
                 (952 + 50 * math.sin(a), 470 - 50 * math.cos(a))], 4, INK)
    cv.line([(952, 470), (952, 432)], 7, INK)
    cv.line([(952, 470), (980, 484)], 6, (198, 52, 52))
    cv.circle(952, 470, 7, fill=INK)

    # ---------------- table ----------------
    cv.rect(0, 648, 1024, 1024, (176, 116, 70))
    cv.rect(0, 648, 1024, 700, (196, 134, 84))
    for gy in (760, 848, 936):
        cv.line([(0, gy), (1024, gy)], 5, (148, 92, 52))
    for pts in [bez((40, 724), (300, 712), (560, 726)),
                bez((520, 812), (760, 800), (1000, 814)),
                bez((30, 900), (260, 888), (470, 902)),
                bez((640, 978), (830, 966), (1010, 980))]:
        cv.line(pts, 4, (166, 108, 64))
    cv.line([(0, 648), (1024, 648)], 8, (120, 72, 40))
    cv.rect(0, 984, 1024, 1024, (138, 84, 46))       # front edge
    cv.line([(0, 984), (1024, 984)], 6, (104, 60, 32))

    # soft shadows under cat and mug
    cv.ellipse(380, 875, 260, 47, fill=(90, 50, 26), alpha=110)
    cv.ellipse(815, 797, 175, 41, fill=(90, 50, 26), alpha=100)

    # ---------------- coffee spill ----------------
    COFFEE = (96, 52, 28)
    COFFEE_L = (132, 78, 42)
    for cx, cy, rx, ry in [(738, 854, 112, 58), (852, 829, 116, 67),
                           (785, 890, 117, 52), (901, 850, 81, 50),
                           (682, 873, 78, 43)]:
        cv.ellipse(cx, cy, rx, ry, fill=COFFEE)
    cv.ellipse(798, 846, 122, 54, fill=(108, 60, 32))
    cv.ellipse(796, 839, 84, 33, fill=(118, 68, 38))
    for x, y, r in [(618, 862, 26), (588, 892, 18), (652, 916, 20),
                    (956, 862, 22), (930, 912, 18)]:
        cv.ellipse(x, y, r, r * 0.6, fill=COFFEE)
    cv.line(bez((706, 824), (780, 806), (856, 820)), 9, (226, 176, 128))
    cv.line(bez((740, 876), (806, 864), (868, 876)), 7, (206, 152, 104))
    cv.circle(918, 848, 9, fill=(226, 176, 128))
    for x, y, r in [(612, 820, 13), (574, 856, 9), (982, 902, 13),
                    (952, 948, 9), (712, 962, 11), (560, 820, 8)]:
        cv.ellipse(x, y, r, r * 0.62, fill=COFFEE)
    cv.line([(884, 918), (884, 1006)], 17, COFFEE)   # drip off the edge
    cv.circle(884, 1012, 11, fill=COFFEE)
    cv.line([(880, 936), (880, 992)], 6, COFFEE_L)
    # coffee paw prints: the trail leads straight back to the cat
    paw_print(cv, 622, 932, 23, -84, (62, 32, 15))
    paw_print(cv, 500, 948, 23, -96, (72, 40, 19))

    # ---------------- the cat ----------------
    FUR = (242, 152, 62)        # ginger
    FUR_D = (214, 116, 38)
    FUR_DD = (186, 92, 28)
    CREAM = (255, 240, 216)

    # puffed tail, bristling out to the left
    tail = bez((216, 806), (66, 800), (62, 612), 32)
    cv.line(tail, 86, INK)
    cv.line(tail, 74, FUR)
    for i in range(3, 30, 4):
        x, y = tail[i]
        cv.line([(x - 34, y + 14), (x - 8, y - 16), (x + 22, y + 12)],
                13, FUR_D)
    cv.circle(64, 604, 42, fill=FUR, outline=INK, ow=6)
    cv.circle(64, 604, 25, fill=CREAM)
    for i in (8, 15, 22):
        x, y = tail[i]
        cv.line([(x - 30, y - 18), (x + 28, y + 22)], 12, FUR_DD)

    # body: big sitting pear, haunches, cream belly
    cv.ellipse(362, 721, 204, 181, fill=FUR, outline=INK, ow=7)
    cv.ellipse(240, 798, 90, 98, fill=FUR, outline=INK, ow=6)
    cv.ellipse(494, 798, 90, 98, fill=FUR, outline=INK, ow=6)
    cv.ellipse(363, 750, 115, 134, fill=CREAM)
    cv.ellipse(363, 755, 77, 95, fill=(255, 248, 232))
    for pts in [bez((196, 640), (238, 660), (252, 700)),
                bez((190, 716), (232, 734), (244, 772)),
                bez((528, 640), (488, 660), (474, 700)),
                bez((534, 716), (492, 734), (482, 772))]:
        cv.line(pts, 14, FUR_D)
    # feet planted in front, toes splayed
    for fx in (262, 462):
        cv.ellipse(fx, 874, 66, 32, fill=FUR, outline=INK, ow=6)
        for tx in (-34, 0, 34):
            cv.line([(fx + tx, 862), (fx + tx, 896)], 5, INK)
        cv.ellipse(fx, 894, 40, 10, fill=CREAM)

    # left paw pressed to chest: "who, me?"
    cv.capsule((252, 640), (322, 716), 62, FUR, INK, 5)
    cv.line(bez((268, 664), (292, 682), (310, 702)), 12, FUR_D)
    cv.circle(330, 724, 42, fill=CREAM, outline=INK, ow=6)
    for tx in (-18, 0, 18):
        cv.line([(330 + tx, 700), (330 + tx, 726)], 5, INK)
    cv.ellipse(330, 740, 18, 12, fill=(244, 150, 150))

    # right arm frozen mid-air, coffee dripping off the guilty paw
    cv.capsule((486, 636), (606, 556), 64, FUR, INK, 5)
    cv.line(bez((520, 612), (556, 588), (588, 566)), 13, FUR_D)
    cv.circle(632, 542, 52, fill=CREAM, outline=INK, ow=7)
    for tx, ty in [(-34, -26), (-12, -40), (14, -40), (36, -24)]:
        cv.circle(632 + tx, 542 + ty, 17, fill=CREAM, outline=INK, ow=5)
        cv.circle(632 + tx, 542 + ty + 4, 10, fill=COFFEE)
    cv.ellipse(632, 557, 26, 21, fill=COFFEE)
    cv.ellipse(632, 556, 14, 12, fill=COFFEE_L)
    cv.line([(646, 592), (646, 640)], 9, COFFEE)
    cv.circle(646, 652, 10, fill=COFFEE)
    cv.circle(616, 618, 7, fill=COFFEE)

    # ---- head ----
    # flattened ears, pressed sideways in guilt (behind head)
    cv.poly([(238, 300), (96, 356), (150, 452), (252, 420)],
            fill=FUR, outline=INK, ow=7)
    cv.poly([(486, 300), (628, 356), (574, 452), (472, 420)],
            fill=FUR, outline=INK, ow=7)
    cv.poly([(226, 336), (140, 372), (172, 428), (240, 402)],
            fill=(244, 160, 160))
    cv.poly([(498, 336), (584, 372), (552, 428), (484, 402)],
            fill=(244, 160, 160))
    cv.ellipse(362, 406, 194, 194, fill=FUR, outline=INK, ow=8)
    for pts in [[(182, 470), (128, 502), (190, 516)],
                [(196, 522), (146, 556), (214, 558)],
                [(542, 470), (596, 502), (534, 516)],
                [(528, 522), (578, 556), (510, 558)]]:
        cv.poly(pts, fill=FUR, outline=INK, ow=5)   # cheek fluff
    cv.ellipse(362, 511, 110, 81, fill=CREAM)       # muzzle
    cv.ellipse(362, 520, 70, 58, fill=(255, 248, 232))
    for pts in [bez((318, 232), (314, 272), (320, 304)),
                bez((362, 224), (362, 266), (362, 300)),
                bez((406, 232), (410, 272), (404, 304))]:
        cv.line(pts, 15, FUR_DD)                    # forehead stripes
    for pts in [bez((196, 402), (240, 410), (268, 430)),
                bez((200, 448), (242, 452), (266, 468)),
                bez((528, 402), (484, 410), (456, 430)),
                bez((524, 448), (482, 452), (458, 468))]:
        cv.line(pts, 12, FUR_D)                     # cheek stripes

    # huge guilty eyes, pupils slid sideways: the side-eye
    for ex in (292, 432):
        cv.ellipse(ex, 396, 56, 66, fill=(255, 255, 255), outline=INK, ow=7)
        cv.circle(ex + 30, 402, 34, fill=(74, 160, 92), outline=INK, ow=4)
        cv.ellipse(ex + 31, 402, 13, 34, fill=(24, 20, 18))
        cv.circle(ex + 20, 380, 10, fill=(255, 255, 255))
        cv.circle(ex + 40, 420, 6, fill=(255, 255, 255))
        cv.arc(ex, 381, 58, 59, 195, 345, 10, INK)  # heavy guilty lid
    # raised, worried eyebrows slanting up in the middle
    cv.line(bez((236, 336), (288, 288), (346, 300)), 15, FUR_DD)
    cv.line(bez((488, 336), (436, 288), (378, 300)), 15, FUR_DD)

    # nose + tiny "o" mouth of a cat who has been SEEN
    cv.poly([(338, 468), (386, 468), (362, 494)], fill=(232, 110, 128),
            outline=INK, ow=5)
    cv.line([(362, 494), (362, 510)], 5, INK)
    cv.ellipse(362, 534, 22, 22, fill=(122, 52, 48), outline=INK, ow=6)
    cv.ellipse(362, 543, 10, 9, fill=(240, 130, 150))
    cv.arc(318, 520, 30, 28, 20, 130, 6, INK)       # forced smile lines
    cv.arc(406, 520, 30, 28, 50, 160, 6, INK)
    cv.ellipse(247, 493, 35, 21, fill=(246, 150, 120), alpha=170)
    cv.ellipse(477, 493, 35, 21, fill=(246, 150, 120), alpha=170)
    for pts in [bez((300, 486), (216, 478), (140, 492)),
                bez((300, 508), (222, 514), (152, 540)),
                bez((424, 486), (508, 478), (584, 492)),
                bez((424, 508), (502, 514), (572, 540))]:
        cv.line(pts, 5, (120, 84, 60))              # drooping whiskers

    # sweat drops flying off
    for x, y, r in [(128, 478, 17), (58, 352, 15), (660, 322, 18),
                    (640, 420, 14), (532, 208, 14)]:
        cv.poly([(x, y - r * 1.7), (x - r * 0.85, y + r * 0.5),
                 (x + r * 0.85, y + r * 0.5)], fill=(120, 196, 238),
                outline=INK, ow=4)
        cv.circle(x, y + r * 0.35, r * 0.72, fill=(120, 196, 238))
        cv.circle(x - r * 0.3, y, r * 0.26, fill=(225, 245, 255))

    # tilted halo, slipping off: innocence, attempted
    halo_pts = []
    ha = math.radians(-16)
    for i in range(65):
        t = 2 * math.pi * i / 64
        dx, dy = 124 * math.cos(t), 36 * math.sin(t)
        halo_pts.append((362 + dx * math.cos(ha) - dy * math.sin(ha),
                         166 + dx * math.sin(ha) + dy * math.cos(ha)))
    cv.line(halo_pts, 17, (250, 196, 64))
    cv.line(halo_pts, 5, (214, 152, 32))
    for x, y in [(252, 92), (492, 196), (524, 116)]:
        cv.line([(x - 13, y), (x + 13, y)], 5, (250, 210, 100))
        cv.line([(x, y - 13), (x, y + 13)], 5, (250, 210, 100))

    # ---------------- knocked-over mug ----------------
    MUG = (198, 52, 58)
    MUG_D = (160, 36, 44)
    cv.arc(764, 620, 64, 64, 180, 360, 34, INK)     # handle pointing up
    cv.arc(764, 620, 64, 64, 180, 360, 22, MUG_D)
    cv.poly([(692, 618), (884, 600), (884, 792), (692, 774)],
            fill=MUG, outline=INK, ow=7)            # body on its side
    cv.poly([(692, 716), (884, 706), (884, 792), (692, 774)], fill=MUG_D)
    cv.poly([(736, 614), (796, 610), (796, 782), (736, 778)],
            fill=(255, 240, 216))                   # cream band
    cv.circle(752, 742, 17, fill=MUG)               # upside-down heart
    cv.circle(780, 742, 17, fill=MUG)
    cv.poly([(738, 730), (794, 730), (766, 688)], fill=MUG)
    cv.ellipse(693, 696, 29, 84, fill=MUG_D, outline=INK, ow=7)  # base rim
    cv.ellipse(695, 696, 17, 60, fill=(176, 44, 50))
    cv.ellipse(884, 696, 46, 104, fill=(255, 240, 216), outline=INK, ow=7)
    cv.ellipse(884, 696, 32, 86, fill=COFFEE)       # open mouth of coffee
    cv.ellipse(884, 684, 22, 56, fill=COFFEE_L)
    cv.line(bez((872, 652), (888, 696), (876, 744)), 8, (226, 176, 128))
    cv.poly([(892, 782), (918, 788), (930, 852), (888, 856)],
            fill=COFFEE_L)                          # pouring into puddle
    cv.line([(906, 792), (912, 848)], 9, (170, 108, 62))
    cv.line(bez((724, 642), (772, 634), (822, 640)), 11, (244, 150, 140))
    for pts in [bez((742, 560), (688, 505), (762, 430)),
                bez((820, 548), (768, 490), (846, 414)),
                bez((886, 556), (842, 505), (894, 452))]:
        cv.line(pts, 13, (250, 252, 253))           # steam: it was FRESH
        cv.line(pts, 6, (214, 228, 236))
    for r in (52, 84):                              # just-landed arcs
        cv.arc(884, 696, r, r, 300, 30, 7, MUG)

    # ---------------- speech bubble ----------------
    cv.poly([(648, 196), (560, 300), (700, 216)], fill=(255, 255, 255),
            outline=INK, ow=6)
    cv.rrect(579, 37, 1001, 229, 49, INK)
    cv.rrect(586, 44, 994, 222, 42, (255, 255, 255))
    cv.poly([(640, 210), (574, 292), (700, 214)], fill=(255, 255, 255))
    cv.line([(640, 210), (574, 292)], 6, INK)
    cv.line([(574, 292), (700, 214)], 6, INK)
    draw_text(cv, 790, 133,
              ["IT WAS LIKE", "THAT WHEN", "I GOT HERE."], 5, INK)

    return cv.downscale()


def png_bytes(rgb):
    """Encode 1024x1024 RGB bytes as a PNG (filter 0, zlib level 9)."""
    stride = SIZE * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride]
                   for y in range(SIZE))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    data = png_bytes(draw())
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        out_dir = Path("out")
        out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "entry.png"
    path.write_bytes(data)
    print("wrote", path)


if __name__ == "__main__":
    main()

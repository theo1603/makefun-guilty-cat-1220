#!/usr/bin/env python3
"""Caught red-handed: a guilty cat beside a knocked-over coffee mug.

Draws one 1024x1024 PNG with Pillow shapes (supersampled 2x, then
downscaled for smooth edges). Deterministic: fixed coordinates only,
no randomness, no network.
"""
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 2                      # supersample factor
W = 1024 * S
INK = (58, 36, 28)         # warm dark-brown outline


def sc(v):
    return v * S


class Pen:
    """Thin wrapper: all coordinates given in 1024-space."""

    def __init__(self, draw):
        self.d = draw

    def ellipse(self, box, fill=None, outline=None, width=1):
        self.d.ellipse([sc(box[0]), sc(box[1]), sc(box[2]), sc(box[3])],
                       fill=fill, outline=outline, width=int(sc(width)))

    def circle(self, cx, cy, r, fill=None, outline=None, width=1):
        self.ellipse([cx - r, cy - r, cx + r, cy + r], fill, outline, width)

    def poly(self, pts, fill=None, outline=None, width=1):
        p = [(sc(x), sc(y)) for x, y in pts]
        self.d.polygon(p, fill=fill)
        if outline:
            self.line(pts + [pts[0]], outline, width)

    def line(self, pts, fill, width=4):
        p = [(sc(x), sc(y)) for x, y in pts]
        self.d.line(p, fill=fill, width=int(sc(width)), joint="curve")
        r = width / 2
        for x, y in (pts[0], pts[-1]):
            self.circle(x, y, r, fill=fill)

    def capsule(self, a, b, width, fill, outline=None, ow=4):
        if outline:
            self.line([a, b], outline, width + ow * 2)
        self.line([a, b], fill, width)

    def arc(self, box, start, end, fill, width=4):
        self.d.arc([sc(box[0]), sc(box[1]), sc(box[2]), sc(box[3])],
                   start, end, fill=fill, width=int(sc(width)))

    def rrect(self, box, radius, fill=None, outline=None, width=1):
        self.d.rounded_rectangle(
            [sc(box[0]), sc(box[1]), sc(box[2]), sc(box[3])],
            radius=sc(radius), fill=fill, outline=outline,
            width=int(sc(width)))

    def text(self, xy, s, size, fill):
        font = ImageFont.load_default(size=int(sc(size)))
        self.d.text((sc(xy[0]), sc(xy[1])), s, font=font, fill=fill,
                    anchor="mm", align="center", spacing=sc(6))


def bez(p0, p1, p2, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def rotated_ellipse(img, cx, cy, rx, ry, angle, fill, outline=None, ow=5):
    """Ellipse rotated by angle degrees, composited onto img."""
    pad = int(sc(max(rx, ry) + ow + 4))
    layer = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([pad - sc(rx), pad - sc(ry), pad + sc(rx), pad + sc(ry)],
              fill=fill + (255,) if len(fill) == 3 else fill,
              outline=(outline + (255,)) if outline else None,
              width=int(sc(ow)))
    layer = layer.rotate(angle, resample=Image.BICUBIC, expand=False)
    img.paste(layer, (int(sc(cx)) - pad, int(sc(cy)) - pad), layer)


def paw_print(pen, cx, cy, size, angle_deg, col):
    """A little coffee paw print: one pad plus four toes."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    pen.ellipse([cx - size * 0.82, cy - size * 0.66,
                 cx + size * 0.82, cy + size * 0.66], fill=col)
    for dx, dy in [(-1.35, -0.85), (-0.5, -1.45), (0.5, -1.45),
                   (1.35, -0.85)]:
        x = cx + (dx * ca - dy * sa) * size
        y = cy + (dx * sa + dy * ca) * size
        pen.circle(x, y, size * 0.38, fill=col)


def draw():
    img = Image.new("RGB", (W, W), (250, 231, 199))
    pen = Pen(ImageDraw.Draw(img, "RGBA"))

    # ---------------- kitchen wall ----------------
    # warm vertical gradient
    top, bot = (252, 236, 205), (244, 205, 160)
    px = img.load()
    for y in range(int(sc(650))):
        t = y / sc(650)
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        for x in range(0, W, 16):
            for dx in range(16):
                px[x + dx, y] = c
    pen = Pen(ImageDraw.Draw(img, "RGBA"))
    # faint wall tiles
    for gx in range(0, 1025, 128):
        pen.line([(gx, 0), (gx, 650)], (232, 196, 152, 110), 3)
    for gy in range(64, 650, 128):
        pen.line([(0, gy), (1024, gy)], (232, 196, 152, 110), 3)

    # tilted picture frame (also knocked askew) top-left, fish portrait
    frame = Image.new("RGBA", (int(sc(260)), int(sc(300))), (0, 0, 0, 0))
    fp = Pen(ImageDraw.Draw(frame))
    fp.rrect([18, 18, 242, 282], 10, fill=(146, 92, 54), outline=INK, width=6)
    fp.rrect([42, 42, 218, 258], 6, fill=(196, 226, 232), outline=INK, width=4)
    # fish
    fp.ellipse([66, 118, 168, 182], fill=(240, 140, 60), outline=INK, width=5)
    fp.poly([(162, 150), (204, 116), (204, 184)], fill=(214, 104, 40),
            outline=INK, width=5)
    fp.circle(92, 140, 8, fill=INK)
    fp.arc([66, 138, 104, 172], 300, 60, INK, 4)
    for bx, by, br in [(188, 84, 10), (206, 62, 7), (170, 66, 6)]:
        fp.circle(bx, by, br, outline=(120, 170, 190), width=3)
    frame = frame.rotate(9, resample=Image.BICUBIC, expand=True)
    img.paste(frame, (int(sc(6)), int(sc(28))), frame)
    pen = Pen(ImageDraw.Draw(img, "RGBA"))

    # wall clock, stopped at the moment of the crime
    pen.circle(952, 470, 56, fill=(255, 250, 238), outline=INK, width=6)
    for k in range(12):
        a = math.radians(k * 30)
        pen.line([(952 + 44 * math.sin(a), 470 - 44 * math.cos(a)),
                  (952 + 50 * math.sin(a), 470 - 50 * math.cos(a))], INK, 4)
    pen.line([(952, 470), (952, 432)], INK, 7)
    pen.line([(952, 470), (980, 484)], (198, 52, 52), 6)
    pen.circle(952, 470, 7, fill=INK)

    # ---------------- table ----------------
    pen.poly([(0, 648), (1024, 648), (1024, 1024), (0, 1024)],
             fill=(176, 116, 70))
    pen.poly([(0, 648), (1024, 648), (1024, 700), (0, 700)],
             fill=(196, 134, 84))
    # wood planks + grain
    for gy in (760, 848, 936):
        pen.line([(0, gy), (1024, gy)], (148, 92, 52), 5)
    for pts in [bez((40, 724), (300, 712), (560, 726)),
                bez((520, 812), (760, 800), (1000, 814)),
                bez((30, 900), (260, 888), (470, 902)),
                bez((640, 978), (830, 966), (1010, 980))]:
        pen.line(pts, (158, 100, 58, 160), 4)
    pen.line([(0, 648), (1024, 648)], (120, 72, 40), 8)
    # table front edge
    pen.poly([(0, 984), (1024, 984), (1024, 1024), (0, 1024)],
             fill=(138, 84, 46))
    pen.line([(0, 984), (1024, 984)], (104, 60, 32), 6)

    # soft shadows under cat and mug
    shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    sp = Pen(ImageDraw.Draw(shadow))
    sp.ellipse([120, 828, 640, 922], fill=(90, 50, 26, 120))
    sp.ellipse([640, 756, 990, 838], fill=(90, 50, 26, 110))
    blurred = shadow.filter(ImageFilter.GaussianBlur(sc(16)))
    img.paste(blurred, (0, 0), blurred)
    pen = Pen(ImageDraw.Draw(img, "RGBA"))

    # ---------------- coffee spill (under mug, over table) ----------------
    COFFEE = (96, 52, 28)
    COFFEE_L = (132, 78, 42)
    # main puddle blob spreading toward the viewer
    for box in [(626, 796, 850, 912), (736, 762, 968, 896),
                (668, 838, 902, 942), (820, 800, 982, 900),
                (604, 830, 760, 916)]:
        pen.ellipse(box, fill=COFFEE)
    pen.ellipse([676, 792, 920, 900], fill=(108, 60, 32))
    pen.ellipse([712, 806, 880, 872], fill=(118, 68, 38))
    # irregular leading edge of the spill, creeping toward the cat
    for x, y, r in [(618, 862, 26), (588, 892, 18), (652, 916, 20),
                    (956, 862, 22), (930, 912, 18)]:
        pen.ellipse([x - r, y - r * 0.6, x + r, y + r * 0.6], fill=COFFEE)
    # glossy highlights on the puddle
    pen.line(bez((706, 824), (780, 806), (856, 820)), (226, 176, 128), 9)
    pen.line(bez((740, 876), (806, 864), (868, 876)), (206, 152, 104), 7)
    pen.circle(918, 848, 9, fill=(226, 176, 128))
    # splashes + satellite droplets
    for x, y, r in [(612, 820, 13), (574, 856, 9), (982, 902, 13),
                    (952, 948, 9), (712, 962, 11), (560, 820, 8)]:
        pen.ellipse([x - r, y - r * 0.62, x + r, y + r * 0.62], fill=COFFEE)
    # drip running off the front edge of the table
    pen.line([(884, 918), (884, 1006)], COFFEE, 17)
    pen.circle(884, 1012, 11, fill=COFFEE)
    pen.line([(880, 936), (880, 992)], COFFEE_L, 6)
    # coffee paw prints: the trail leads straight back to the cat
    paw_print(pen, 622, 936, 20, -84, (62, 32, 15))
    paw_print(pen, 524, 952, 20, -96, (72, 40, 19))

    # ---------------- the cat ----------------
    FUR = (242, 152, 62)        # ginger
    FUR_D = (214, 116, 38)
    FUR_DD = (186, 92, 28)
    CREAM = (255, 240, 216)

    # puffed tail, bristling out to the left with zigzag fur
    tail = bez((216, 806), (66, 800), (62, 612), 32)
    pen.line(tail, INK, 86)
    pen.line(tail, FUR, 74)
    for i in range(3, 30, 4):
        x, y = tail[i]
        pen.line([(x - 34, y + 14), (x - 8, y - 16), (x + 22, y + 12)],
                 FUR_D, 13)
    pen.circle(64, 604, 42, fill=FUR, outline=INK, width=6)
    pen.circle(64, 604, 25, fill=CREAM)
    # tail stripes
    for i in (8, 15, 22):
        x, y = tail[i]
        pen.line([(x - 30, y - 18), (x + 28, y + 22)], FUR_DD, 12)

    # body: big sitting pear
    pen.ellipse([158, 540, 566, 902], fill=FUR, outline=INK, width=7)
    # haunches
    pen.ellipse([150, 700, 330, 896], fill=FUR, outline=INK, width=6)
    pen.ellipse([404, 700, 584, 896], fill=FUR, outline=INK, width=6)
    # cream belly
    pen.ellipse([248, 616, 478, 884], fill=CREAM)
    pen.ellipse([286, 660, 440, 850], fill=(255, 248, 232))
    # body side stripes
    for pts in [bez((196, 640), (238, 660), (252, 700)),
                bez((190, 716), (232, 734), (244, 772)),
                bez((528, 640), (488, 660), (474, 700)),
                bez((534, 716), (492, 734), (482, 772))]:
        pen.line(pts, FUR_D, 14)
    # feet planted in front, toes splayed
    for fx in (262, 462):
        pen.ellipse([fx - 66, 842, fx + 66, 906], fill=FUR, outline=INK,
                    width=6)
        for tx in (-34, 0, 34):
            pen.line([(fx + tx, 862), (fx + tx, 896)], INK, 5)
        pen.ellipse([fx - 40, 884, fx + 40, 904], fill=CREAM)

    # left paw pressed to chest: "who, me?"
    pen.capsule((252, 640), (322, 716), 62, FUR, INK, 5)
    pen.circle(330, 724, 40, fill=CREAM, outline=INK, width=6)
    for tx in (-18, 0, 18):
        pen.line([(330 + tx, 700), (330 + tx, 726)], INK, 5)
    pen.ellipse([312, 728, 348, 752], fill=(244, 150, 150))

    # right arm frozen mid-air, paw still hovering over the crime scene,
    # coffee dripping off the guilty paw
    pen.capsule((486, 636), (606, 556), 64, FUR, INK, 5)
    pen.line(bez((520, 612), (556, 588), (588, 566)), FUR_D, 13)
    pen.circle(632, 542, 52, fill=CREAM, outline=INK, width=7)
    # toes, stained with coffee
    for tx, ty in [(-34, -26), (-12, -40), (14, -40), (36, -24)]:
        pen.circle(632 + tx, 542 + ty, 17, fill=CREAM, outline=INK, width=5)
        pen.circle(632 + tx, 542 + ty + 4, 10, fill=COFFEE)
    pen.ellipse([606, 536, 658, 578], fill=COFFEE)
    pen.ellipse([618, 544, 646, 568], fill=COFFEE_L)
    # drip falling from the paw
    pen.line([(646, 592), (646, 640)], COFFEE, 9)
    pen.circle(646, 652, 10, fill=COFFEE)
    pen.circle(616, 618, 7, fill=COFFEE)

    # ---- head ----
    # flattened ears, pressed sideways in guilt (behind head)
    pen.poly([(238, 300), (96, 356), (150, 452), (252, 420)],
             fill=FUR, outline=INK, width=7)
    pen.poly([(486, 300), (628, 356), (574, 452), (472, 420)],
             fill=FUR, outline=INK, width=7)
    pen.poly([(226, 336), (140, 372), (172, 428), (240, 402)],
             fill=(244, 160, 160))
    pen.poly([(498, 336), (584, 372), (552, 428), (484, 402)],
             fill=(244, 160, 160))

    pen.ellipse([168, 212, 556, 600], fill=FUR, outline=INK, width=8)
    # cheek fluff tufts
    for pts in [[(182, 470), (128, 502), (190, 516)],
                [(196, 522), (146, 556), (214, 558)],
                [(542, 470), (596, 502), (534, 516)],
                [(528, 522), (578, 556), (510, 558)]]:
        pen.poly(pts, fill=FUR, outline=INK, width=5)
    # muzzle / chin cream
    pen.ellipse([252, 430, 472, 592], fill=CREAM)
    pen.ellipse([292, 462, 432, 578], fill=(255, 248, 232))
    # forehead stripes
    for pts in [bez((318, 232), (314, 272), (320, 304)),
                bez((362, 224), (362, 266), (362, 300)),
                bez((406, 232), (410, 272), (404, 304))]:
        pen.line(pts, FUR_DD, 15)
    # cheek stripes
    for pts in [bez((196, 402), (240, 410), (268, 430)),
                bez((200, 448), (242, 452), (266, 468)),
                bez((528, 402), (484, 410), (456, 430)),
                bez((524, 448), (482, 452), (458, 468))]:
        pen.line(pts, FUR_D, 12)

    # huge guilty eyes, pupils slid sideways toward the viewer/mug
    for ex in (292, 432):
        pen.ellipse([ex - 56, 330, ex + 56, 462], fill=(255, 255, 255),
                    outline=INK, width=7)
        # iris + pupil pushed to the right edge: the side-eye
        pen.circle(ex + 30, 402, 34, fill=(74, 160, 92), outline=INK, width=4)
        pen.ellipse([ex + 18, 368, ex + 44, 436], fill=(24, 20, 18))
        pen.circle(ex + 20, 380, 10, fill=(255, 255, 255))
        pen.circle(ex + 40, 420, 6, fill=(255, 255, 255))
        # heavy guilty upper lid line
        pen.arc([ex - 58, 322, ex + 58, 440], 195, 345, INK, 10)
    # raised, worried eyebrows slanting up in the middle
    pen.line(bez((236, 336), (288, 288), (346, 300)), FUR_DD, 15)
    pen.line(bez((488, 336), (436, 288), (378, 300)), FUR_DD, 15)

    # nose + tiny "o" mouth of a cat who has been SEEN
    pen.poly([(338, 468), (386, 468), (362, 494)], fill=(232, 110, 128),
             outline=INK, width=5)
    pen.line([(362, 494), (362, 510)], INK, 5)
    pen.ellipse([340, 512, 384, 556], fill=(122, 52, 48), outline=INK, width=6)
    pen.ellipse([352, 534, 372, 552], fill=(240, 130, 150))
    # forced innocent smile lines either side of the o
    pen.arc([288, 492, 348, 548], 20, 130, INK, 6)
    pen.arc([376, 492, 436, 548], 50, 160, INK, 6)
    # blush + whiskers drooping
    pen.ellipse([212, 472, 282, 514], fill=(246, 150, 120, 170))
    pen.ellipse([442, 472, 512, 514], fill=(246, 150, 120, 170))
    for pts in [bez((300, 486), (216, 478), (140, 492)),
                bez((300, 508), (222, 514), (152, 540)),
                bez((424, 486), (508, 478), (584, 492)),
                bez((424, 508), (502, 514), (572, 540))]:
        pen.line(pts, (120, 84, 60), 5)

    # sweat drops flying off
    for x, y, r, flip in [(128, 478, 17, -1), (108, 392, 15, -1),
                          (578, 292, 20, 1), (620, 386, 15, 1),
                          (196, 216, 14, -1), (532, 208, 14, 1)]:
        pen.poly([(x, y - r * 1.7), (x - r * 0.85, y + r * 0.5),
                  (x + r * 0.85, y + r * 0.5)], fill=(120, 196, 238),
                 outline=INK, width=4)
        pen.circle(x, y + r * 0.35, r * 0.72, fill=(120, 196, 238))
        pen.circle(x - r * 0.3, y, r * 0.26, fill=(225, 245, 255))

    # tilted halo, slipping off: innocence, attempted
    halo = Image.new("RGBA", (int(sc(300)), int(sc(140))), (0, 0, 0, 0))
    hp = Pen(ImageDraw.Draw(halo))
    hp.ellipse([26, 34, 274, 106], outline=(250, 196, 64), width=17)
    hp.ellipse([26, 34, 274, 106], outline=(214, 152, 32), width=5)
    halo = halo.rotate(-16, resample=Image.BICUBIC, expand=True)
    img.paste(halo, (int(sc(196)), int(sc(96))), halo)
    pen = Pen(ImageDraw.Draw(img, "RGBA"))
    for x, y in [(228, 140), (492, 196), (452, 128)]:
        pen.line([(x - 13, y), (x + 13, y)], (250, 210, 100), 5)
        pen.line([(x, y - 13), (x, y + 13)], (250, 210, 100), 5)

    # ---------------- knocked-over mug ----------------
    MUG = (198, 52, 58)
    MUG_D = (160, 36, 44)
    # handle, now pointing up in the air
    pen.arc([700, 556, 828, 684], 180, 360, INK, 34)
    pen.arc([700, 556, 828, 684], 180, 360, MUG_D, 22)
    # body lying on its side, mouth facing right
    pen.poly([(692, 618), (884, 600), (884, 792), (692, 774)],
             fill=MUG, outline=INK, width=7)
    pen.poly([(692, 716), (884, 706), (884, 792), (692, 774)], fill=MUG_D)
    # cream band + heart (upside down now, of course)
    pen.poly([(736, 614), (796, 610), (796, 782), (736, 778)],
             fill=(255, 240, 216))
    pen.circle(752, 742, 17, fill=MUG)
    pen.circle(780, 742, 17, fill=MUG)
    pen.poly([(738, 730), (794, 730), (766, 688)], fill=MUG)
    # base rim at the left end
    pen.ellipse([664, 612, 722, 780], fill=MUG_D, outline=INK, width=7)
    pen.ellipse([678, 636, 712, 756], fill=(176, 44, 50))
    # open mouth: ellipse of remaining coffee, spilling out
    pen.ellipse([838, 592, 930, 800], fill=(255, 240, 216), outline=INK,
                width=7)
    pen.ellipse([852, 610, 916, 782], fill=COFFEE)
    pen.ellipse([862, 628, 906, 740], fill=COFFEE_L)
    pen.line(bez((872, 652), (888, 696), (876, 744)), (226, 176, 128), 8)
    # coffee pouring from the mouth into the puddle
    pen.poly([(884, 780), (922, 786), (940, 856), (876, 862)], fill=COFFEE_L)
    pen.line([(906, 792), (916, 850)], (170, 108, 62), 10)
    # mug highlight
    pen.line(bez((724, 642), (772, 634), (822, 640)), (244, 150, 140, 170), 11)
    # steam wisps still rising: it was FRESH
    for pts in [bez((742, 560), (712, 492), (750, 424)),
                bez((820, 548), (792, 476), (832, 410)),
                bez((892, 560), (866, 500), (900, 446))]:
        pen.line(pts, (255, 255, 255, 215), 13)
        pen.line(pts, (214, 228, 236, 160), 6)

    # motion arcs: the mug has JUST landed
    for r in (52, 84):
        pen.arc([884 - r, 696 - r, 884 + r, 696 + r], 300, 30,
                (198, 52, 58), 7)

    # ---------------- speech bubble ----------------
    pen.poly([(648, 196), (560, 300), (700, 216)], fill=(255, 255, 255),
             outline=INK, width=6)
    pen.rrect([586, 44, 994, 222], 42, fill=(255, 255, 255), outline=INK,
              width=7)
    pen.poly([(640, 210), (574, 292), (700, 214)], fill=(255, 255, 255))
    pen.text((790, 104), "…it was like that", 47, INK)
    pen.text((790, 164), "when I got here.", 47, INK)

    # vignette to finish
    vig = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    vp = Pen(ImageDraw.Draw(vig))
    vp.ellipse([-260, -260, 1284, 1284], outline=(70, 40, 20, 90), width=190)
    vig = vig.filter(ImageFilter.GaussianBlur(sc(70)))
    img.paste(vig, (0, 0), vig)

    return img.resize((1024, 1024), Image.LANCZOS)


def main():
    img = draw()
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        out_dir = Path("out")
        out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "entry.png"
    img.save(path, format="PNG", optimize=True)
    print("wrote", path)


if __name__ == "__main__":
    main()

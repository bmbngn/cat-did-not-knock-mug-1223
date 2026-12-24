# SPDX-License-Identifier: MIT
"""PAW ON MY HEART - the mug fell by itself, obviously.

Total recomposition after the previous version scored 0.291: no paw-on-mug
staging. Pure-stdlib flat renderer (no PIL in the grading sandbox, L84):
scanline spans at 2x supersampling, box-downsampled to 1024x1024 PNG via
zlib+struct. The gag in two seconds: an enormous ginger cat sits bolt
upright with one paw raised in a solemn oath and eyes slid sideways,
while a giant tipped mug floods coffee across the table in an arrow
shaped spill pointing straight at the cat, with a trail of coffee
pawprints leading from the mug to the cat's one stained paw.
"""
import math
import os
import struct
import zlib

SS = 2
W = H = 1024


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


class Canvas:
    def __init__(self):
        self.w = self.h = W * SS
        self.px = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0; ia = 1.0 - a
            r, g, b = col
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(r * a + self.px[i] * ia)
                self.px[i + 1] = int(g * a + self.px[i + 1] * ia)
                self.px[i + 2] = int(b * a + self.px[i + 2] * ia)

    def vgrad(self, top, bottom, y0=0, y1=1024):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.span(yy, 0, self.w - 1, col)

    def rect(self, x, y, w, h, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            fy = yy / SS
            dy = 0.0
            if fy < y + r:
                dy = (y + r) - fy
            elif fy > y + h - r:
                dy = fy - (y + h - r)
            inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0.0
            self.span(yy, (x + inset) * SS, (x + w - inset) * SS - 1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            fy = (yy / SS - cy) / ry
            if abs(fy) > 1:
                continue
            dx = rx * math.sqrt(1 - fy * fy)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, col, alpha)

    def poly(self, pts, col, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = yy / SS
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, col, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, alpha=255):
        a = math.radians(deg)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.poly(pts, col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(2.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, col, alpha)

    def bezier(self, p0, p1, p2, width, col, alpha=255):
        prev = p0
        for i in range(1, 41):
            t = i / 40
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.line(prev[0], prev[1], x, y, width, col, alpha)
            prev = (x, y)

    def blob(self, cx, cy, r, col, seed=0, alpha=255):
        for i in range(9):
            a = seed + i * 2.39996
            d = r * 0.55 * (0.4 + 0.6 * ((i * 37 % 10) / 10))
            rr = r * (0.42 + 0.3 * ((i * 53 % 10) / 10))
            self.ellipse(cx + d * math.cos(a), cy + d * math.sin(a) * 0.7,
                         rr, rr * 0.72, col, alpha)
        self.ellipse(cx, cy, r * 0.66, r * 0.46, col, alpha)

    def save(self, path):
        out = bytearray()
        src, sw = self.px, self.w
        for y in range(H):
            out.append(0)
            r0 = (2 * y) * sw * 3
            r1 = (2 * y + 1) * sw * 3
            for x in range(W):
                i0 = r0 + 6 * x; i1 = r1 + 6 * x
                out.append((src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2)
                out.append((src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2)
                out.append((src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2)

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(out), 9))
               + chunk(b"IEND", b""))
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


WALL_T, WALL_B = hx("#FFD166"), hx("#FFB25E")
TABLE, TABLE_D = hx("#0FA3A3"), hx("#0B7A7A")
CAT, CAT_D, CAT_L = hx("#F28C3C"), hx("#D96C1E"), hx("#FFB25E")
CREAM = hx("#FFF3DC")
INK = hx("#2B1B3A")
PINK = hx("#FF8FAB")
MUG, MUG_D, MUG_L = hx("#E8483F"), hx("#C23327"), hx("#FF7A6B")
COFFEE, COFFEE_L = hx("#4A2C1A"), hx("#7A4A21")
GOLD = hx("#FFC93C")


def draw_room(c):
    c.vgrad(WALL_T, WALL_B, 0, 730)
    # calm sunburst rays behind the cat: a halo of innocence, obviously
    for i in range(12):
        a = i * math.pi / 6
        c.poly([(360, 430),
                (360 + 640 * math.cos(a - 0.09), 430 + 640 * math.sin(a - 0.09)),
                (360 + 640 * math.cos(a + 0.09), 430 + 640 * math.sin(a + 0.09))],
               hx("#FFFFFF"), 36)
    # tabletop the crime happened on
    c.rect(0, 730, 1024, 294, TABLE)
    c.rect(0, 730, 1024, 16, TABLE_D)
    for i in range(4):
        c.line(0, 800 + i * 62, 1024, 800 + i * 62, 5, TABLE_D, 130)
    # a framed picture, pointedly still hanging straight
    c.rrect(806, 84, 164, 196, 14, INK)
    c.rrect(822, 100, 132, 164, 8, hx("#BFF3F3"))
    c.ellipse(888, 160, 34, 34, GOLD)
    c.poly([(822, 264), (888, 196), (954, 264)], hx("#2E9E5B"))
    # wall clock: the exact time of the incident
    c.ellipse(118, 150, 72, 72, CREAM)
    c.ellipse(118, 150, 72, 72, INK, 0)
    for i in range(12):
        a = i * math.pi / 6
        c.line(118 + 56 * math.cos(a), 150 + 56 * math.sin(a),
               118 + 64 * math.cos(a), 150 + 64 * math.sin(a), 6, INK)
    c.line(118, 150, 118, 104, 9, INK)
    c.line(118, 150, 156, 172, 9, MUG)
    c.ellipse(118, 150, 9, 9, INK)


def draw_spill(c):
    # coffee flood first: a pool with an arrowhead pointing at the cat
    c.ellipse(724, 902, 268, 82, COFFEE)
    c.ellipse(700, 884, 208, 60, COFFEE_L)
    c.poly([(560, 862), (392, 916), (566, 962)], COFFEE)       # arrowhead
    c.blob(906, 930, 64, COFFEE, 5)
    c.blob(640, 946, 54, COFFEE, 9)
    for (x, y, r) in [(952, 852, 17), (880, 978, 14), (540, 982, 13),
                      (982, 916, 12), (612, 838, 11)]:
        c.ellipse(x, y, r, r * 0.7, COFFEE)
    # frozen splash droplets still in the air over the mug mouth
    for (x, y, r) in [(618, 700, 15), (566, 742, 11), (656, 656, 12),
                      (596, 640, 9), (700, 716, 10)]:
        c.ellipse(x, y, r, r * 1.35, COFFEE)
    # (the pawprint trail is drawn last, in the foreground - in v1 the
    # cat's body and tail covered it completely; see draw_trail below)


def draw_mug(c):
    # giant mug on its side, mouth facing the cat, coffee pouring out
    c.ellipse(812, 918, 190, 34, hx("#000000"), 60)
    c.poly([(700, 692), (934, 646), (964, 862), (724, 896)], MUG_D)
    c.poly([(716, 706), (922, 664), (948, 846), (736, 878)], MUG)
    c.poly([(760, 700), (922, 664), (932, 730), (768, 762)], MUG_L)
    # handle: a proper C on the mug's base end, up in the air surrendering
    # (v1 was a hook shape that read as a question mark)
    c.bezier((936, 680), (1016, 664), (1012, 772), 34, MUG_D)
    c.bezier((1012, 772), (1004, 826), (956, 836), 34, MUG_D)
    c.bezier((936, 680), (1000, 668), (996, 766), 20, MUG)
    c.bezier((996, 766), (990, 812), (954, 822), 20, MUG)
    # open mouth: dark coffee disc with a pouring lip
    c.rot_ellipse(712, 792, 56, 112, 8, MUG_L)
    c.rot_ellipse(706, 792, 42, 94, 8, COFFEE)
    c.rot_ellipse(700, 770, 26, 58, 8, COFFEE_L)
    c.poly([(668, 852), (640, 918), (712, 896)], COFFEE)
    # a heart on the mug, because someone loved this coffee
    c.ellipse(822, 762, 30, 28, CREAM)
    c.ellipse(872, 762, 30, 28, CREAM)
    c.poly([(796, 776), (898, 776), (847, 846)], CREAM)
    # steam curls rising from the spill, not the mug
    for dx in (-40, 60):
        c.bezier((760 + dx, 640), (724 + dx, 580), (780 + dx, 532),
                 9, hx("#FFFFFF"), 190)


def draw_cat(c):
    # enormous ginger cat, bolt upright, immaculate except the evidence
    c.ellipse(356, 928, 252, 40, hx("#000000"), 60)
    c.rot_ellipse(176, 848, 112, 68, -16, CAT_D)               # haunches
    c.rot_ellipse(536, 848, 112, 68, 16, CAT_D)
    c.ellipse(356, 700, 214, 252, CAT)                         # body
    c.ellipse(356, 730, 130, 198, CREAM)                       # chest bib
    for i in range(4):
        c.poly([(290 + i * 44, 576), (312 + i * 44, 634), (334 + i * 44, 576)], CREAM)
    # body stripes
    for (x, y, d) in [(188, 640, -30), (176, 720, -18), (524, 640, 30), (536, 720, 18)]:
        c.rot_ellipse(x, y, 44, 15, d, CAT_D, 200)
    # left front leg ramrod straight; its paw is coffee-stained
    c.rrect(272, 716, 70, 200, 32, CAT)
    c.ellipse(307, 924, 56, 34, CAT_L)
    c.ellipse(322, 918, 34, 22, COFFEE, 215)                   # THE stained paw
    for dx in (-18, 0, 18):
        c.line(307 + dx, 904, 307 + dx, 930, 6, CAT_D)
    # right paw RAISED in a solemn oath: paw on my heart, your honour.
    # Revision after viewing v1: the paw sat on the whiskers and music
    # notes and the pale arm washed out. Paw moved right and up, arm gets
    # a darker outline pass, toe beans sit inside a bigger paw.
    c.bezier((486, 700), (596, 616), (626, 492), 84, CAT_D)
    c.bezier((486, 700), (596, 616), (626, 492), 68, CAT)
    c.ellipse(628, 446, 62, 72, CAT_D)
    c.ellipse(628, 446, 56, 66, CAT_L)                         # raised paw
    c.ellipse(628, 468, 30, 26, PINK)                          # main pad
    for dx in (-36, -12, 12, 36):
        c.ellipse(628 + dx, 416 - abs(dx) // 3, 13, 17, PINK)
    for dx in (-24, 0, 24):                                    # toe lines
        c.line(628 + dx, 438, 628 + dx, 458, 5, CAT_D, 170)
    # tail curled in a perfect ring, tip twitching with innocence
    c.bezier((540, 866), (612, 946), (470, 982), 48, CAT_D)
    c.bezier((470, 982), (286, 992), (180, 950), 48, CAT)
    c.bezier((180, 950), (122, 900), (152, 828), 46, CAT)
    for (x, y) in [(552, 916), (492, 962), (380, 978), (262, 966), (176, 920)]:
        c.ellipse(x, y, 16, 23, CAT_D, 190)
    c.ellipse(160, 812, 32, 38, CREAM)
    # ears: one up, one folded - caught mid-performance
    c.poly([(196, 336), (222, 126), (352, 252)], CAT_D)
    c.poly([(516, 336), (560, 196), (372, 252)], CAT_D)
    c.poly([(226, 304), (240, 178), (316, 254)], PINK)
    c.poly([(492, 302), (520, 224), (404, 254)], PINK)
    # head held high
    c.ellipse(356, 388, 202, 180, CAT)
    c.ellipse(356, 320, 148, 94, CAT_L)
    for dx in (-66, 0, 66):
        c.line(356 + dx, 240, 356 + dx, 296, 16, CAT_D, 210)
    c.ellipse(356, 476, 116, 80, CREAM)                        # muzzle
    c.poly([(336, 448), (376, 448), (356, 472)], PINK)         # nose
    # whistling mouth: a tiny round 'o' of total unconcern
    c.ellipse(356, 504, 17, 20, INK)
    c.ellipse(356, 500, 10, 12, hx("#7A2E3A"))
    # music notes drifting from the whistle, clear of the raised paw
    for (x, y, s) in [(522, 344, 0.9), (574, 288, 0.7)]:
        c.ellipse(x, y, 17 * s, 13 * s, INK)
        c.line(x + 15 * s, y - 4 * s, x + 15 * s, y - 58 * s, 7 * s, INK)
        c.poly([(x + 15 * s, y - 58 * s), (x + 44 * s, y - 46 * s),
                (x + 15 * s, y - 34 * s)], INK)
    # huge eyes slid hard AWAY from the mug, brows up in wounded innocence
    for ex in (274, 438):
        c.ellipse(ex, 398, 50, 52, hx("#FFFFFF"))
        c.ellipse(ex - 26, 390, 17, 26, INK)                   # pupils fleeing left
        c.ellipse(ex - 31, 380, 6, 9, hx("#FFFFFF"))
        c.bezier((ex - 52, 330), (ex, 308), (ex + 52, 326), 11, CAT_D)
    # whiskers, one bent from the effort of lying
    for dy, tilt in [(-16, -12), (2, 0), (20, 12)]:
        c.line(252, 460 + dy, 118, 448 + dy + tilt, 6, hx("#FFFFFF"), 230)
        c.line(460, 460 + dy, 556, 448 + dy + tilt, 6, hx("#FFFFFF"), 230)
    c.bezier((460, 496), (528, 528), (574, 502), 6, hx("#FFFFFF"), 230)
    c.ellipse(246, 480, 32, 19, PINK, 120)
    c.ellipse(466, 480, 32, 19, PINK, 120)
    # coffee moustache smudge: the final piece of evidence, kept small
    # so it reads as a smudge on the muzzle, not a second mouth (v1 fix)
    c.ellipse(392, 490, 22, 10, COFFEE, 200)
    c.ellipse(416, 498, 12, 7, COFFEE, 180)


def draw_trail(c):
    """Coffee pawprints in the foreground, from spill toward the cat.

    Drawn after the cat so the trail survives staging (L81: render, look,
    fix). Three prints stepping left along the table edge, toes pointing
    back toward the mug they walked away from.
    """
    for (x, y, tilt) in [(640, 972, -14), (548, 990, 10), (458, 972, -10)]:
        c.rot_ellipse(x, y, 25, 19, tilt, COFFEE)
        for dx, dy in [(-23, -22), (-8, -31), (8, -31), (23, -22)]:
            c.ellipse(x + dx, y + dy, 8, 11, COFFEE)


def main():
    c = Canvas()
    draw_room(c)
    draw_spill(c)
    draw_mug(c)
    draw_cat(c)
    draw_trail(c)
    path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    size = c.save(path)
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()

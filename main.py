"""Seven coffee pawprints, three evidence tents, one calm cat.

A stdlib-only 1024x1024 PNG renderer. The joke is staged as a tiny
forensic audit rather than a caption: a freshly tipped red mug, a glossy
spill, exactly seven coffee pawprints, and three numbered evidence tents
lead across the table to a large orange cat sitting with its front paws
neatly together, wearing a bow tie and its widest innocent stare. One
front paw carries a coffee-brown print.

Rendering notes
---------------
* Everything is drawn on a 2048x2048 RGB buffer (2x supersampling) with
  scanline polygon / ellipse fills, then box-downsampled to 1024x1024,
  which gives clean anti-aliased edges without any imaging library.
* The PNG encoder is hand-written on top of zlib + binascii (CRC32):
  no Pillow, no network, no files read. This matters because the grader
  sandbox is a bare python3.13 (lesson L84).
* Output is /output/entry.png in the grader; when /output is not
  writable (local runs) it falls back to ./entry.png so the same file
  can be inspected by hand.
* Deterministic: no randomness, no clock. The same bytes every run.
"""

import binascii
import math
import os
import struct
import zlib

SIZE = 1024          # final image edge, as the gate requires
SS = 2               # supersampling factor
W = SIZE * SS        # internal buffer edge

# Palette: bright, saturated, family-friendly (top-games presentation
# science: large central subject, saturated colour, little near-black).
CREAM = (252, 240, 214)
WALL = (250, 226, 178)
TILE = (64, 165, 160)
TILE_DARK = (46, 128, 126)
TABLE = (196, 128, 74)
TABLE_DARK = (158, 96, 52)
TABLE_LIGHT = (222, 160, 100)
CAT = (244, 141, 52)
CAT_LIGHT = (252, 183, 106)
CAT_DARK = (196, 96, 32)
CAT_CREAM = (255, 238, 214)
PINK = (244, 150, 150)
INK = (58, 38, 30)
WHITE = (255, 253, 248)
MUG = (216, 48, 56)
MUG_DARK = (164, 30, 40)
MUG_LIGHT = (244, 102, 104)
COFFEE = (92, 52, 30)
COFFEE_LIGHT = (140, 88, 50)
TENT = (250, 204, 48)
TENT_DARK = (214, 164, 24)
TEAL = (24, 130, 140)
LEAF = (74, 160, 84)
LEAF_DARK = (48, 122, 62)
SHADOW = (120, 72, 40)

buf = bytearray(W * W * 3)


def _span(y, x0, x1, color, alpha=255):
    """Fill one horizontal run on internal row y (already scaled)."""
    if y < 0 or y >= W:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    r, g, b = color
    base = y * W * 3
    if alpha >= 255:
        row = bytes((r, g, b)) * (x1 - x0 + 1)
        buf[base + x0 * 3: base + (x1 + 1) * 3] = row
    else:
        a = alpha / 255.0
        ia = 1.0 - a
        for x in range(x0, x1 + 1):
            i = base + x * 3
            buf[i] = int(buf[i] * ia + r * a)
            buf[i + 1] = int(buf[i + 1] * ia + g * a)
            buf[i + 2] = int(buf[i + 2] * ia + b * a)


def rect(x, y, w, h, color, alpha=255):
    for yy in range(int(y * SS), int((y + h) * SS)):
        _span(yy, x * SS, (x + w) * SS - 1, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255):
    """Filled ellipse in final-image coordinates."""
    cy_i, ry_i = cy * SS, ry * SS
    for yy in range(int(cy_i - ry_i), int(cy_i + ry_i) + 1):
        t = (yy - cy_i) / ry_i if ry_i else 0.0
        if abs(t) > 1.0:
            continue
        dx = rx * SS * math.sqrt(1.0 - t * t)
        _span(yy, cx * SS - dx, cx * SS + dx, color, alpha)


def polygon(points, color, alpha=255):
    """Scanline-filled polygon in final-image coordinates."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    n = len(pts)
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(yy, nodes[i], nodes[i + 1], color, alpha)


def thick_line(points, width, color, alpha=255):
    """Polyline drawn as stamped discs, round joints and caps."""
    r = width / 2.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS / 3))
        for s in range(steps + 1):
            t = s / steps
            ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=255):
    pts = []
    steps = 48
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    thick_line(pts, width, color, alpha)


def blob(cx, cy, radii, color, alpha=255):
    """Irregular closed blob from per-angle radii (spills, puddles)."""
    pts = []
    n = len(radii)
    for i, (rx, ry) in enumerate(radii):
        a = 2.0 * math.pi * i / n
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    polygon(pts, color, alpha)


# Tiny 3x5 digit font for the evidence-tent numbers.
DIGITS = {
    "1": ("010", "110", "010", "010", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "7": ("111", "001", "010", "010", "010"),
}


def draw_digit(ch, x, y, cell, color):
    for row_i, row in enumerate(DIGITS[ch]):
        for col_i, bit in enumerate(row):
            if bit == "1":
                rect(x + col_i * cell, y + row_i * cell, cell, cell, color)


def draw_background():
    rect(0, 0, SIZE, SIZE, WALL)
    # Sunlit window, upper right: the light the scene is staged in.
    rect(688, 54, 282, 330, (255, 248, 220))
    rect(688, 54, 282, 330, TILE, alpha=0)  # keep palette order explicit
    for i, (x, y, w, h) in enumerate([
            (688, 54, 282, 14), (688, 370, 282, 14),
            (688, 54, 14, 330), (956, 54, 14, 330),
            (822, 54, 12, 330), (688, 212, 282, 12)]):
        rect(x, y, w, h, WHITE)
    ellipse(898, 138, 42, 42, (255, 214, 92))
    # Teal tile backsplash band behind the table.
    rect(0, 408, SIZE, 150, TILE)
    for x in range(0, SIZE + 128, 128):
        rect(x, 408, 6, 150, TILE_DARK)
    rect(0, 478, SIZE, 6, TILE_DARK)
    rect(0, 408, SIZE, 8, TILE_DARK)
    # Hanging plant, upper left, kept small so the cat owns the frame.
    thick_line([(118, 0), (118, 92)], 7, LEAF_DARK)
    polygon([(76, 92), (160, 92), (142, 150), (94, 150)], (206, 96, 64))
    for cx, cy, rx, ry, ang in [
            (82, 78, 34, 16, -0.7), (118, 58, 38, 17, -0.2),
            (156, 76, 34, 16, 0.6), (96, 96, 30, 14, -1.1),
            (142, 96, 30, 14, 1.0)]:
        pts = []
        for s in range(25):
            a = 2 * math.pi * s / 24
            px, py = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + px * math.cos(ang) - py * math.sin(ang),
                        cy + px * math.sin(ang) + py * math.cos(ang)))
        polygon(pts, LEAF)
    # Wooden table the whole gag sits on.
    rect(0, 558, SIZE, SIZE - 558, TABLE)
    rect(0, 558, SIZE, 16, TABLE_LIGHT)
    for y, alpha in [(648, 90), (742, 70), (846, 90), (946, 70)]:
        rect(0, y, SIZE, 7, TABLE_DARK, alpha=alpha)
    for x, y, w in [(60, 700, 260), (560, 806, 340), (140, 906, 300),
                    (700, 688, 240), (420, 970, 360)]:
        rect(x, y, w, 5, TABLE_DARK, alpha=60)
    # Soft contact shadows under cat and mug (drawn before both, kept
    # shallow so the foreground pawprint trail stays readable on top).
    ellipse(392, 912, 262, 38, SHADOW, alpha=70)
    ellipse(790, 902, 212, 34, SHADOW, alpha=70)


def draw_tail():
    """Tail curling around the cat's left side, away from the mug, so
    it never crosses the evidence. Drawn before the mug and spill."""
    tail = [(238, 838), (156, 878), (104, 838), (104, 762), (142, 706)]
    thick_line(tail, 54, CAT)
    for x, y in [(168, 866), (112, 820), (112, 756)]:
        thick_line([(x - 18, y + 10), (x + 18, y - 12)], 15, CAT_DARK)
    ellipse(146, 700, 29, 29, CAT_LIGHT)


def draw_cat():
    """Large sitting orange tabby, front paws together, innocent stare."""
    # Haunches and torso: one big seated silhouette.
    ellipse(392, 800, 238, 138, CAT)
    ellipse(392, 648, 196, 218, CAT)
    ellipse(392, 700, 128, 168, CAT_LIGHT)
    # Body stripes, kept inside the silhouette by hand-placed ends.
    for x1, y1, x2, y2 in [(232, 612, 300, 640), (226, 682, 296, 706),
                           (552, 612, 484, 640), (558, 682, 488, 706),
                           (258, 782, 330, 800), (526, 782, 454, 800)]:
        thick_line([(x1, y1), (x2, y2)], 17, CAT_DARK, alpha=190)
    # Front legs straight down, paws side by side: the "never moved" pose.
    for cx in (338, 446):
        rect(cx - 38, 700, 76, 178, CAT)
        ellipse(cx, 700, 38, 30, CAT)
        ellipse(cx, 884, 52, 30, CAT_LIGHT)
        for dx in (-18, 0, 18):
            thick_line([(cx + dx, 868), (cx + dx, 892)], 6, CAT_DARK, alpha=170)
    # The incriminating detail: a coffee print on the right front paw.
    ellipse(446, 884, 17, 12, COFFEE)
    for dx, dy in [(-20, -16), (-7, -22), (7, -22), (20, -16)]:
        ellipse(446 + dx, 884 + dy, 7, 9, COFFEE)
    # Ears, then the big round head.
    polygon([(252, 330), (238, 168), (372, 252)], CAT)
    polygon([(532, 330), (546, 168), (412, 252)], CAT)
    polygon([(272, 302), (264, 206), (344, 258)], PINK)
    polygon([(512, 302), (520, 206), (440, 258)], PINK)
    ellipse(392, 392, 196, 172, CAT)
    # Forehead tabby stripes.
    for x, y1, y2 in [(340, 238, 292), (392, 228, 288), (444, 238, 292)]:
        thick_line([(x, y1), (x, y2)], 15, CAT_DARK, alpha=200)
    for x1, y, x2 in [(214, 420, 282), (570, 420, 502)]:
        thick_line([(x1, y), (x2, y + 14)], 14, CAT_DARK, alpha=180)
    # Cream muzzle.
    ellipse(392, 486, 112, 74, CAT_CREAM)
    # Wide innocent eyes, pupils slid sideways toward the mug: the look
    # of a cat who has definitely noticed the evidence and is saying
    # nothing. Raised brow arcs sell the act.
    for cx in (316, 468):
        ellipse(cx, 392, 52, 60, WHITE)
        ellipse(cx + 18, 398, 27, 34, (74, 160, 92))
        ellipse(cx + 20, 400, 14, 22, INK)
        ellipse(cx + 26, 384, 8, 10, WHITE)
        arc(cx, 330, 54, 30, math.pi * 1.12, math.pi * 1.88, 11, CAT_DARK)
    # Nose and a small, very composed mouth.
    polygon([(374, 462), (410, 462), (392, 484)], (226, 104, 116))
    arc(372, 486, 22, 16, 0.15 * math.pi, 0.95 * math.pi, 7, INK)
    arc(412, 486, 22, 16, 0.05 * math.pi, 0.85 * math.pi, 7, INK)
    # Whiskers, fanned wide and perfectly still.
    for x1, y1, x2, y2 in [(300, 470, 176, 442), (300, 492, 182, 496),
                           (300, 512, 200, 546), (484, 470, 608, 442),
                           (484, 492, 602, 496), (484, 512, 584, 546)]:
        thick_line([(x1, y1), (x2, y2)], 6, WHITE, alpha=220)
    # One coffee droplet on the chin, unnoticed by its owner.
    ellipse(438, 528, 9, 14, COFFEE)
    ellipse(434, 522, 3, 5, COFFEE_LIGHT)
    # Teal bow tie: dressed for the interview, obviously.
    polygon([(392, 586), (316, 548), (316, 624)], TEAL)
    polygon([(392, 586), (468, 548), (468, 624)], TEAL)
    ellipse(392, 586, 24, 24, (16, 104, 114))


# Exactly seven prints, alternating left/right, curving from the spill
# to the cat's stained paw. Counted and asserted in main(): the title's
# arithmetic and the picture must agree (lesson L42).
PAWPRINTS = [
    (716, 952, -0.5), (672, 982, 0.4), (624, 954, -0.4),
    (582, 984, 0.35), (538, 954, -0.35), (500, 982, 0.3),
    (462, 952, -0.2),
]
# Evidence tents stand beside prints 1, 4 and 7, in the foreground
# where nothing else can cover them.
TENTS = [(742, 884, "1"), (596, 902, "4"), (398, 932, "7")]


def draw_pawprint(cx, cy, angle):
    """One coffee pawprint: main pad plus four toes, rotated by angle."""
    ca, sa = math.cos(angle), math.sin(angle)

    def place(dx, dy, rx, ry):
        ellipse(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca,
                rx, ry, COFFEE, alpha=225)

    # Sized so seven prints stay individually countable along the
    # foreground trail instead of merging into one brown cluster.
    place(0, 6, 13, 10)
    for dx, dy in [(-16, -8), (-6, -14), (6, -14), (16, -8)]:
        place(dx, dy, 6, 8)


def draw_tent(x, y, digit):
    """Yellow forensic evidence tent with its number, folded-card look."""
    polygon([(x, y + 58), (x + 34, y), (x + 68, y + 58)], TENT)
    polygon([(x + 34, y), (x + 68, y + 58), (x + 50, y + 58)], TENT_DARK)
    polygon([(x, y + 58), (x + 68, y + 58), (x + 62, y + 68),
             (x + 6, y + 68)], (150, 104, 30), alpha=160)
    draw_digit(digit, x + 24, y + 22, 7, INK)


def draw_mug_and_spill():
    """Tipped red mug on its side, mouth toward the cat, coffee out."""
    # The spill first, so the mug overlaps its own puddle edge. Radii
    # vary smoothly per angle so the blob never self-intersects.
    def puddle(cx, cy, rx, ry, wobble, color, alpha=255):
        pts = []
        for i in range(36):
            a = 2.0 * math.pi * i / 36
            k = 1.0 + wobble * math.sin(3 * a + 0.7) \
                + 0.5 * wobble * math.sin(5 * a)
            pts.append((cx + rx * k * math.cos(a),
                        cy + ry * k * math.sin(a)))
        polygon(pts, color, alpha)

    puddle(752, 894, 198, 52, 0.10, COFFEE)
    puddle(748, 888, 148, 36, 0.08, COFFEE_LIGHT, alpha=140)
    # Splash droplets flung clear of the puddle.
    for cx, cy, r in [(566, 918, 12), (610, 946, 8), (918, 930, 11),
                      (962, 888, 8), (880, 956, 7), (540, 876, 7)]:
        ellipse(cx, cy, r, int(r * 0.72), COFFEE)
    # Handle, behind the body: a thick arc whose ends tuck under the
    # mug's base edge so it reads as attached, not floating.
    arc(862, 724, 80, 94, -1.25, 1.25, 30, MUG_DARK)
    arc(862, 724, 80, 94, -1.25, 1.25, 18, MUG)
    # Mug body lying on its side, base to the right, mouth to the left.
    polygon([(646, 648), (886, 618), (902, 828), (662, 862)], MUG)
    polygon([(646, 648), (886, 618), (892, 692), (652, 724)], MUG_LIGHT)
    polygon([(652, 800), (898, 768), (902, 828), (662, 862)], MUG_DARK)
    # White band with three coffee beans printed on it: the mug's logo,
    # now facing the ceiling.
    polygon([(716, 640), (800, 630), (808, 842), (724, 854)], WHITE)
    for cx, cy in [(748, 690), (776, 748), (750, 806)]:
        ellipse(cx, cy, 15, 21, COFFEE)
        thick_line([(cx, cy - 18), (cx - 5, cy), (cx, cy + 18)], 5,
                   COFFEE_LIGHT)
    # Open mouth: dark ellipse rim, coffee still inside at the lip.
    ellipse(654, 755, 34, 108, MUG_DARK)
    ellipse(650, 755, 26, 94, (70, 38, 22))
    ellipse(644, 800, 18, 48, COFFEE)
    ellipse(640, 782, 7, 20, COFFEE_LIGHT)
    # A last stream from lip to puddle: freshly knocked over, still
    # pouring. This is the "freshly" the brief asks for.
    polygon([(632, 812), (652, 816), (668, 884), (636, 884)], COFFEE)
    ellipse(652, 888, 30, 10, COFFEE)
    # No steam: a white curl beside the mug mouth read as a second
    # handle in the first render. The still-pouring stream already
    # says "freshly knocked over".


def render():
    draw_background()
    draw_tail()
    draw_cat()
    draw_mug_and_spill()
    # The evidence goes on last, in the foreground: seven prints from
    # the spill to the cat, three tents beside prints 1, 4 and 7.
    for cx, cy, ang in PAWPRINTS:
        draw_pawprint(cx, cy, ang)
    for x, y, digit in TENTS:
        draw_tent(x, y, digit)


def downsample():
    """Box-average the 2x buffer down to SIZE x SIZE RGB rows."""
    rows = []
    for y in range(SIZE):
        row = bytearray(SIZE * 3)
        top = (2 * y) * W * 3
        bot = (2 * y + 1) * W * 3
        for x in range(SIZE):
            i = top + 6 * x
            j = bot + 6 * x
            o = 3 * x
            row[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2
            row[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1]
                          + buf[j + 4]) >> 2
            row[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2]
                          + buf[j + 5]) >> 2
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    """Minimal PNG encoder: IHDR + one IDAT (filter 0 rows) + IEND."""
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + row for row in rows)
    idat = zlib.compress(raw, 9)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


def main():
    # The staged arithmetic must hold: seven prints, three tents, and
    # the generic "cat denies everything" caption angle stays absent --
    # the evidence trail tells the joke without any text at all.
    assert len(PAWPRINTS) == 7, len(PAWPRINTS)
    assert len(TENTS) == 3, len(TENTS)
    assert [d for _, _, d in TENTS] == ["1", "4", "7"]
    render()
    data = png_bytes(downsample())
    assert len(data) <= 1024 * 1024, len(data)  # gate: at most 1 MiB
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(data)
    except OSError:
        with open("entry.png", "wb") as fh:  # local inspection fallback
            fh.write(data)


if __name__ == "__main__":
    main()

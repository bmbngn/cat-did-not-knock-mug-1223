#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug -- resubmit, new composition.

Why this picture replaces the previous entry:
- The old version ("Seven coffee pawprints, three evidence tents, one
  very calm cat") scored 0.415 at rank 2012/2678 with 10 paid places.
  Its forensic angle -- pawprint trail, numbered evidence tents, the
  scene read like a crime report -- failed: too many small props, the
  joke needed decoding, and the cat was not the biggest thing in frame.
- This version is a total composition change, not a variation. No
  pawprint trail, no evidence tents, no props to decode. One huge cat
  fills most of the square, sitting upright beside one huge tipped mug,
  and the denial is acted out in a single readable moment:
    * one front paw is still resting on the rim of the fallen mug,
    * the other paw is raised in a flat "wasn't me" stop gesture,
    * the eyes slide sideways, away from the spill, while the face
      stays perfectly calm,
    * a single coffee droplet sits on the cat's cheek.
  Cat, mug and spill read together in under two seconds with no caption.
- Presentation follows the top-games findings: subject large and
  saturated (ginger cat on a teal wall, coral table), mid-bright frame,
  almost no near-black, dense first-glance moment instead of empty room.
- Craft is deliberately flat vector-style shapes with clean silhouettes
  so the expression survives at thumbnail size in pairwise judging.

Technical constraints honoured:
- Standard library only. The grader sandbox is bare python3 with no
  Pillow (lesson L84), so this file carries its own tiny rasteriser
  (filled circles/ellipses/polygons/thick strokes on an RGB buffer,
  2x supersampled then box-downsampled for anti-aliasing) and its own
  PNG encoder built on zlib + struct. No PIL, no network, no fonts.
- Deterministic: same bytes on every run, no randomness, no clock.
- Writes a 1024x1024 PNG to OUTPUT_PATH (default /output/entry.png)
  and validates size/dimensions against the gate before finishing.
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024          # gate: exactly 1024x1024
SS = 2               # supersampling factor for anti-aliased edges
W = SIZE * SS
MAX_BYTES = 1_048_576  # gate: at most 1 MiB

# Saturated, mid-bright palette (no near-black anywhere).
TEAL = (18, 128, 138)
TEAL_DARK = (12, 102, 112)
TEAL_LIGHT = (46, 160, 166)
CREAM = (255, 238, 205)
CORAL = (238, 104, 72)
CORAL_DARK = (205, 76, 52)
GINGER = (245, 146, 44)
GINGER_DARK = (214, 105, 28)
GINGER_LIGHT = (255, 190, 110)
BELLY = (255, 226, 180)
PINK = (244, 120, 140)
GREEN = (64, 170, 84)
COFFEE = (96, 52, 30)
COFFEE_LIGHT = (140, 84, 48)
MUG_RED = (214, 40, 57)
MUG_DARK = (168, 26, 42)
WHITE = (255, 252, 245)
INK = (58, 38, 32)  # warm dark for outlines/pupils, never pure black


class Canvas:
    """Minimal RGB rasteriser: opaque shapes over a bytearray buffer."""

    def __init__(self, width, height):
        self.w = width
        self.h = height
        self.px = bytearray(width * height * 3)

    def fill(self, color):
        self.px[:] = bytes(color) * (self.w * self.h)

    def _set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(color)

    def rect(self, x0, y0, x1, y1, color):
        # Coordinates are in final-image space; scale to the buffer.
        x0, x1 = max(0, int(x0 * SS)), min(self.w, int(x1 * SS))
        y0, y1 = max(0, int(y0 * SS)), min(self.h, int(y1 * SS))
        row = bytes(color) * max(0, x1 - x0)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            x0, x1 = max(0, int(cx - half)), min(self.w, int(cx + half))
            if x1 <= x0 or not (0 <= y < self.h):
                continue
            i = (y * self.w + x0) * 3
            self.px[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, points, color):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            nodes = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for a, b in zip(nodes[0::2], nodes[1::2]):
                x0, x1 = max(0, int(a)), min(self.w, int(b))
                if x1 > x0:
                    i = (y * self.w + x0) * 3
                    self.px[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)

    def stroke(self, points, width, color):
        """Thick polyline: stamp circles along each segment."""
        r = width / 2
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
            for s in range(steps + 1):
                t = s / steps
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)

    def ring(self, cx, cy, rx, ry, width, color):
        steps = 90
        pts = [(cx + rx * math.cos(2 * math.pi * i / steps),
                cy + ry * math.sin(2 * math.pi * i / steps))
               for i in range(steps + 1)]
        self.stroke(pts, width, color)

    def downsample(self):
        """Box-downsample the supersampled buffer to SIZE x SIZE."""
        out = bytearray(SIZE * SIZE * 3)
        for y in range(SIZE):
            for x in range(SIZE):
                for c in range(3):
                    total = 0
                    for dy in range(SS):
                        base = ((y * SS + dy) * self.w + x * SS) * 3 + c
                        for dx in range(SS):
                            total += self.px[base + dx * 3]
                    out[(y * SIZE + x) * 3 + c] = total // (SS * SS)
        return bytes(out)


def draw_scene(cv):
    # --- room: teal wall, coral table, dense but uncluttered ----------
    cv.fill(TEAL)
    for i, x in enumerate(range(0, 1024, 128)):  # subtle wall panels
        cv.rect(x, 0, x + 64, 700, TEAL_LIGHT if i % 2 else TEAL)
    cv.rect(0, 690, 1024, 1024, CORAL)           # tabletop
    cv.rect(0, 690, 1024, 722, CORAL_DARK)       # table edge shadow line
    cv.ellipse(560, 905, 470, 95, (250, 132, 92))  # warm pool of light
    # hanging lamp glow, top corner, keeps frame bright and staged
    cv.circle(905, 92, 58, CREAM)
    cv.stroke([(905, 0), (905, 40)], 10, INK)
    cv.polygon([(845, 130), (965, 130), (930, 62), (880, 62)], GINGER)

    # --- coffee spill: one big readable puddle running to the viewer --
    cv.ellipse(330, 880, 300, 78, COFFEE)
    cv.ellipse(210, 925, 190, 52, COFFEE)
    cv.ellipse(520, 845, 150, 44, COFFEE_LIGHT)
    cv.ellipse(120, 845, 70, 26, COFFEE)
    for x, y, r in [(640, 905, 17), (700, 865, 11), (70, 955, 14),
                    (430, 965, 12), (610, 955, 9)]:
        cv.circle(x, y, r, COFFEE)

    # --- tipped mug, huge in the left foreground ----------------------
    # Handle first, arcing above the body where it landed; then the body
    # lying on its side, mouth facing right toward the cat. (A handle
    # drawn in the spill read as a stray red oval, so it lives up here.)
    cv.ring(185, 628, 78, 52, 28, MUG_RED)        # handle arc above mug
    cv.polygon([(105, 640), (105, 845), (360, 845), (360, 640)], MUG_RED)
    cv.ellipse(105, 742, 34, 103, MUG_DARK)       # base of the mug
    cv.ellipse(360, 742, 42, 103, CREAM)          # open mouth rim
    cv.ellipse(360, 742, 28, 82, COFFEE)          # last coffee inside
    cv.rect(140, 688, 318, 720, WHITE)            # bold stripe on mug
    cv.rect(105, 800, 360, 845, MUG_DARK)         # shaded underside
    cv.stroke([(385, 700), (455, 735), (520, 800)], 20, COFFEE)  # pour arc
    cv.stroke([(300, 600), (285, 545), (305, 500)], 13, CREAM)   # steam
    cv.stroke([(215, 605), (200, 550), (220, 505)], 13, CREAM)

    # --- the cat: enormous, centre-right, sitting calmly upright ------
    cv.ellipse(690, 800, 265, 205, GINGER)        # haunches/body
    cv.ellipse(690, 845, 150, 140, BELLY)         # belly
    cv.stroke([(905, 880), (975, 800), (960, 690)], 62, GINGER)  # tail up
    cv.stroke([(905, 880), (975, 800), (960, 690)], 62, GINGER)
    for x, y in [(955, 745), (968, 795)]:          # tail stripes
        cv.stroke([(x - 26, y), (x + 26, y - 8)], 20, GINGER_DARK)
    cv.ellipse(565, 955, 105, 48, GINGER)         # seated feet
    cv.ellipse(820, 955, 105, 48, GINGER)
    for fx in (565, 820):                          # toe beans
        for dx in (-42, 0, 42):
            cv.ellipse(fx + dx, 962, 15, 11, PINK)

    # head: big round face, the expression is the joke
    cv.polygon([(505, 300), (545, 120), (650, 235)], GINGER)   # left ear
    cv.polygon([(875, 300), (835, 120), (730, 235)], GINGER)   # right ear
    cv.polygon([(535, 275), (558, 175), (620, 240)], PINK)
    cv.polygon([(845, 275), (822, 175), (760, 240)], PINK)
    cv.circle(690, 420, 238, GINGER)
    cv.ellipse(690, 520, 150, 105, BELLY)         # muzzle patch
    for dx, tilt in [(-70, -18), (0, 0), (70, 18)]:  # forehead stripes
        cv.stroke([(690 + dx, 205), (690 + dx + tilt, 275)], 24, GINGER_DARK)
    for sx in (478, 902):                          # cheek stripes
        cv.stroke([(sx, 430), (sx + (46 if sx < 690 else -46), 445)],
                  20, GINGER_DARK)

    # wide innocent eyes, pupils slid sideways away from the mug
    for ex in (595, 785):
        cv.ellipse(ex, 410, 62, 74, WHITE)
        cv.circle(ex + 30, 398, 40, GREEN)        # iris looking right/away
        cv.ellipse(ex + 38, 398, 15, 30, INK)     # pupil
        cv.circle(ex + 26, 382, 11, WHITE)        # highlight
    # Brows raised high and nearly flat: pleading innocence, not anger.
    # (Steeply angled brows read as a scowl in the first render.)
    cv.stroke([(540, 300), (598, 282), (652, 298)], 16, GINGER_DARK)
    cv.stroke([(728, 298), (782, 282), (840, 300)], 16, GINGER_DARK)
    cv.polygon([(668, 495), (712, 495), (690, 525)], PINK)   # nose
    cv.ellipse(690, 562, 20, 26, INK)             # small round "o" mouth
    cv.ellipse(690, 572, 12, 14, PINK)
    for side in (-1, 1):                           # whiskers
        for dy, bend in [(-16, -26), (8, 0), (32, 28)]:
            cv.stroke([(690 + side * 105, 510 + dy),
                       (690 + side * 285, 500 + dy + bend)], 8, WHITE)
    # One coffee droplet low on the cheek, clear of the whiskers so it
    # reads as a drip, not as an object the cat is holding.
    cv.ellipse(562, 578, 12, 17, COFFEE)
    cv.circle(562, 602, 7, COFFEE)

    # arms: left paw still on the mug rim, right paw raised "wasn't me"
    cv.stroke([(540, 720), (455, 730), (392, 738)], 74, GINGER)
    cv.circle(378, 742, 52, GINGER)               # paw resting on mug mouth
    for dx in (-30, 0, 30):
        cv.ellipse(378 + dx, 712, 13, 17, PINK)  # toe beans on the rim
    cv.stroke([(845, 700), (920, 585), (935, 470)], 74, GINGER)
    cv.circle(938, 440, 58, GINGER)               # raised stop-gesture paw
    cv.ellipse(938, 452, 24, 19, PINK)
    for dx in (-38, -13, 13, 38):
        cv.ellipse(938 + dx, 398, 12, 16, PINK)


def encode_png(rgb):
    """Encode SIZE x SIZE RGB bytes as a PNG using only zlib/struct."""
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def validate(png):
    if len(png) > MAX_BYTES:
        raise ValueError(f"PNG {len(png)} bytes exceeds 1 MiB gate")
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    width, height = struct.unpack(">II", png[16:24])
    if (width, height) != (SIZE, SIZE):
        raise ValueError(f"PNG is {width}x{height}, gate wants {SIZE}x{SIZE}")
    return png


def main():
    canvas = Canvas(W, W)
    draw_scene(canvas)
    png = validate(encode_png(canvas.downsample()))
    output_path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    parent = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(parent, exist_ok=True)
    with open(output_path, "wb") as handle:
        handle.write(png)
    print(f"wrote {output_path}: {SIZE}x{SIZE} PNG, {len(png)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())

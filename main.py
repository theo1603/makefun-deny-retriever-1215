#!/usr/bin/env python3
"""Editorial cartoon: a golden retriever denying the exploded cushion.

Pure standard library. Draws at 2x on a small raster canvas (ellipses,
polygons, thick strokes), box-downsamples to 1024x1024, and writes a PNG
with a hand-rolled encoder -- no third-party packages needed in the sandbox.
"""
import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = H = 1024
CW = W * S

INK = (38, 42, 52)
WALL = (246, 226, 190)
WALL_D = (238, 210, 164)
FLOOR = (188, 122, 84)
FLOOR_D = (168, 104, 70)
TEAL = (31, 122, 120)
TEAL_D = (22, 94, 94)
TEAL_L = (52, 150, 146)
GOLD = (233, 168, 58)
GOLD_D = (196, 122, 37)
GOLD_L = (247, 197, 102)
CREAM = (255, 240, 205)
FLUFF = (255, 252, 245)
FLUFF_SH = (226, 222, 210)
WHITE = (255, 255, 255)
PINK = (226, 122, 122)
RED = (198, 64, 58)

canvas = bytearray(bytes(WALL) * CW * CW)


def _span(y, x0, x1, col):
    if y < 0 or y >= CW:
        return
    x0 = max(0, int(x0)); x1 = min(CW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    canvas[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, col):
    for y in range(int(y0 * S), int(y1 * S) + 1):
        _span(y, x0 * S, x1 * S, col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(y, cx - dx, cx + dx, col)


def poly(pts, col):
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(p)):
            x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, xs[i], xs[i + 1], col)


def line(x1, y1, x2, y2, w, col):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, w / 2, col)


def path(pts, w, col):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, col)


def rrect(x0, y0, x1, y1, r, col):
    rect(x0 + r, y0, x1 - r, y1, col)
    rect(x0, y0 + r, x1, y1 - r, col)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        ellipse(cx, cy, r, r, col)


def outlined_ellipse(cx, cy, rx, ry, col, w=7):
    ellipse(cx, cy, rx + w, ry + w, INK)
    ellipse(cx, cy, rx, ry, col)


def outlined_rrect(x0, y0, x1, y1, r, col, w=7):
    rrect(x0 - w, y0 - w, x1 + w, y1 + w, r + w, INK)
    rrect(x0, y0, x1, y1, r, col)


def fluff(cx, cy, r):
    """One cloud-like puff of cushion stuffing."""
    ellipse(cx, cy + r * 0.18, r, r * 0.72, FLUFF_SH)
    for dx, dy, rr in ((-0.55, 0.1, 0.55), (0, -0.25, 0.68), (0.55, 0.1, 0.55),
                       (-0.25, 0.28, 0.5), (0.3, 0.3, 0.48)):
        ellipse(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.82, FLUFF)


# 5x7 block font, only the glyphs the speech bubble needs.
FONT = {
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def text(s, cx, cy, px, col=INK):
    w = len(s) * 6 * px - px
    x = cx - w / 2
    for ch in s:
        for row, bits in enumerate(FONT[ch]):
            for c, b in enumerate(bits):
                if b == "1":
                    rect(x + c * px, cy + row * px,
                         x + (c + 1) * px - 1, cy + (row + 1) * px - 1, col)
        x += 6 * px


def draw():
    # ---- room -------------------------------------------------------------
    rect(0, 0, W, 800, WALL)
    for x in range(0, W, 128):                      # faint wallpaper stripes
        rect(x, 0, x + 44, 800, WALL_D)
    rect(0, 800, W, H, FLOOR)
    for y in (852, 916, 980):
        rect(0, y, W, y + 5, FLOOR_D)
    line(0, 800, W, 800, 8, INK)

    # crooked picture frame, knocked askew by the blast
    poly([(66, 92), (268, 62), (292, 238), (90, 268)], INK)
    poly([(84, 106), (254, 82), (274, 224), (104, 248)], CREAM)
    ellipse(182, 150, 34, 28, GOLD_D)               # paw print in the frame
    for dx, dy in ((-46, -34), (-16, -48), (16, -48), (46, -34)):
        ellipse(182 + dx, 150 + dy, 13, 17, GOLD_D)

    # ---- sofa -------------------------------------------------------------
    outlined_rrect(96, 352, 928, 716, 64, TEAL)     # back
    rrect(128, 384, 896, 560, 48, TEAL_L)
    for x in (352, 672):                            # back cushion seams
        line(x, 392, x, 556, 7, TEAL_D)
    outlined_rrect(70, 520, 226, 842, 58, TEAL)     # arms
    outlined_rrect(798, 520, 954, 842, 58, TEAL)
    ellipse(148, 548, 66, 34, TEAL_L)
    ellipse(876, 548, 66, 34, TEAL_L)
    outlined_rrect(196, 640, 828, 842, 40, TEAL_D)  # seat base
    outlined_rrect(212, 616, 408, 724, 34, TEAL_L)  # surviving cushions
    outlined_rrect(616, 616, 812, 724, 34, TEAL_L)
    rect(150, 842, 190, 892, INK)                   # feet
    rect(834, 842, 874, 892, INK)

    # torn halves of the exploded centre cushion, flung either side
    poly([(412, 620), (300, 520), (262, 660), (322, 762), (428, 736)], INK)
    poly([(404, 626), (316, 548), (286, 656), (336, 740), (416, 718)], TEAL_L)
    poly([(612, 620), (724, 520), (762, 660), (702, 762), (596, 736)], INK)
    poly([(620, 626), (708, 548), (738, 656), (688, 740), (608, 718)], TEAL_L)
    for cx, cy in ((300, 560), (282, 640), (724, 560), (742, 640)):
        fluff(cx, cy, 34)
    for x, y in ((352, 612), (372, 660), (672, 612), (652, 660)):  # stitches
        line(x - 12, y, x + 12, y + 10, 6, CREAM)

    # ---- fluff drift (behind the dog) -------------------------------------
    for cx, cy, r in ((300, 720, 86), (724, 720, 86), (512, 756, 120),
                      (210, 800, 74), (814, 800, 74), (150, 610, 40),
                      (880, 600, 44), (250, 540, 30), (782, 528, 28)):
        fluff(cx, cy, r)

    # ---- the dog, sitting proudly in the wreckage --------------------------
    # feathered tail curving out to the right, mid-wag
    path([(620, 764), (760, 780), (862, 724), (896, 640)], 76, INK)
    path([(620, 764), (760, 780), (862, 724), (896, 640)], 56, GOLD)
    path([(700, 786), (820, 748), (884, 668)], 30, GOLD_L)
    path([(742, 800), (842, 766)], 16, CREAM)

    # haunches and body: chest out, sitting square in the middle
    outlined_ellipse(392, 716, 96, 104, GOLD)
    outlined_ellipse(632, 716, 96, 104, GOLD)
    outlined_ellipse(512, 628, 168, 178, GOLD)
    ellipse(512, 640, 104, 148, CREAM)              # cream chest
    for i in range(5):                              # chest feathering
        y = 560 + i * 44
        path([(452, y), (512, y + 26), (572, y)], 7, GOLD_L)

    # front legs planted straight and innocent on the fluff
    for x in (448, 576):
        outlined_rrect(x - 34, 636, x + 34, 812, 30, GOLD)
        ellipse(x, 818, 48, 26, INK)
        ellipse(x, 814, 42, 21, GOLD_L)
        for dx in (-16, 16):
            line(x + dx, 800, x + dx, 826, 6, INK)

    # head held high
    outlined_ellipse(392, 372, 58, 118, GOLD_D)     # long retriever ears
    outlined_ellipse(632, 372, 58, 118, GOLD_D)
    path([(378, 300), (368, 420), (392, 478)], 10, GOLD)
    path([(646, 300), (656, 420), (632, 478)], 10, GOLD)
    outlined_ellipse(512, 344, 148, 138, GOLD)
    ellipse(512, 252, 96, 52, GOLD_L)               # forehead sheen
    outlined_ellipse(512, 424, 86, 62, CREAM)       # muzzle
    outlined_ellipse(512, 398, 34, 25, INK)         # nose
    ellipse(500, 390, 11, 7, WHITE)
    line(512, 422, 512, 448, 7, INK)
    path([(462, 458), (522, 452), (568, 440)], 9, INK)   # asymmetric smirk
    poly([(540, 448), (556, 446), (548, 466)], WHITE)    # one innocent fang
    # eyes slid sideways, away from the evidence; brows up in innocence
    for x in (452, 572):
        outlined_ellipse(x, 330, 30, 34, WHITE, w=5)
        ellipse(x - 16, 320, 13, 16, INK)
        ellipse(x - 17, 315, 4, 5, WHITE)
    path([(418, 266), (452, 252), (488, 260)], 11, GOLD_D)
    path([(536, 260), (572, 252), (606, 266)], 11, GOLD_D)
    ellipse(408, 404, 26, 15, PINK)                 # guilty blush
    ellipse(616, 404, 26, 15, PINK)
    fluff(512, 196, 52)                             # fluff worn as a wig
    fluff(446, 222, 30)
    fluff(578, 222, 30)

    # red collar with a tag: a dog of standing, above suspicion
    path([(420, 486), (512, 516), (604, 486)], 26, INK)
    path([(420, 486), (512, 516), (604, 486)], 16, RED)
    outlined_ellipse(512, 530, 20, 20, (244, 197, 66), w=5)

    # ---- fluff drift (in front, burying the paws) --------------------------
    for cx, cy, r in ((512, 884, 104), (320, 888, 80), (704, 888, 80),
                      (168, 884, 66), (856, 884, 66), (512, 930, 96),
                      (262, 946, 70), (762, 946, 70)):
        fluff(cx, cy, r)
    for cx, cy, r in ((120, 760, 26), (908, 752, 28), (196, 452, 22),
                      (838, 440, 24), (330, 300, 18), (700, 286, 16),
                      (96, 920, 30), (934, 928, 32), (512, 986, 40)):
        fluff(cx, cy, r)                            # stray puffs everywhere

    for x in (448, 576):                            # paws planted ON the fluff
        ellipse(x, 838, 50, 27, INK)
        ellipse(x, 834, 44, 22, GOLD_L)
        for dx in (-16, 16):
            line(x + dx, 820, x + dx, 848, 6, INK)

    # ---- speech bubble: the denial ----------------------------------------
    poly([(668, 268), (742, 196), (700, 300)], INK)  # tail (behind bubble)
    poly([(674, 262), (730, 208), (700, 292)], WHITE)
    outlined_rrect(618, 58, 988, 246, 52, WHITE, w=8)
    text("WHAT", 803, 84, 11)
    text("CUSHION?", 803, 178, 7)


def write_png(path):
    # box-downsample the 2x canvas to 1024x1024
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        for x in range(W):
            i = x * 6
            for c in range(3):
                raw.append((canvas[r0 + i + c] + canvas[r0 + i + 3 + c] +
                            canvas[r1 + i + c] + canvas[r1 + i + 3 + c]) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or (
        "/output" if os.path.isdir("/output") else "output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path)
    print(f"wrote {path}: {W}x{H} PNG, {size} bytes")


if __name__ == "__main__":
    main()

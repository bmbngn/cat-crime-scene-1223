#!/usr/bin/env python3
"""PROUD OF NOTHING - a wordless cat crime scene.

No text anywhere: an orange tabby sits chest-out and smug beside the
flowerpot it clearly knocked over, dirt pawprints trailing from the
soil spill straight to its one filthy paw.  Pure standard library: a
tiny span rasteriser drawn at 2x and box-downsampled to 1024x1024,
plus a hand-written PNG encoder (the grader sandbox has no Pillow).
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor for smooth edges
W = 1024               # final image is W x W
S = W * SS             # internal canvas side
buf = bytearray(S * S * 3)


def C(h):
    return bytes.fromhex(h)


CLIP = None            # optional (cx, cy, r) circular clip, canvas coords


def span(y, x0, x1, col):
    y = int(y)
    if y < 0 or y >= S:
        return
    x0 = max(0, int(x0))
    x1 = min(S - 1, int(x1))
    if CLIP is not None:
        ccx, ccy, cr = CLIP
        dy = (y + 0.5) / SS - ccy
        if abs(dy) >= cr:
            return
        dx = math.sqrt(cr * cr - dy * dy) * SS
        x0 = max(x0, int(ccx * SS - dx))
        x1 = min(x1, int(ccx * SS + dx))
    if x1 < x0:
        return
    i = (y * S + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = col * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    for yy in range(int(y * SS), int((y + h) * SS)):
        span(yy, x * SS, (x + w) * SS - 1, col)


def poly(pts, col):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(max(0, int(min(ys))), min(S - 1, int(max(ys))) + 1):
        yc = yy + 0.5
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i], xs[i + 1], col)


def ell(cx, cy, rx, ry, col, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            span(yy, (cx - dx) * SS, (cx + dx) * SS, col)
    else:
        pts = []
        for i in range(56):
            a = 2 * math.pi * i / 56
            x, y = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                        cy + x * math.sin(rot) + y * math.cos(rot)))
        poly(pts, col)


def circ(cx, cy, r, col):
    ell(cx, cy, r, r, col)


def line(x1, y1, x2, y2, w, col):
    d = math.hypot(x2 - x1, y2 - y1)
    n = max(2, int(d / (w * 0.35)))
    for i in range(n + 1):
        circ(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, w / 2, col)


def path(pts, w, col):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, col)


def bez(p0, p1, p2, p3, w, col, n=42):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    path(pts, w, col)


def ring(cx, cy, rx, ry, w, col):
    pts = [(cx + rx * math.cos(2 * math.pi * i / 72),
            cy + ry * math.sin(2 * math.pi * i / 72)) for i in range(72)]
    pts.append(pts[0])
    path(pts, w, col)


def arc(cx, cy, rx, ry, a0, a1, w, col):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / 40),
            cy + ry * math.sin(a0 + (a1 - a0) * i / 40)) for i in range(41)]
    path(pts, w, col)


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)]:
        circ(cx, cy, r, col)


def grad(y0, y1, c0, c1):
    a = [int(c0[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(c1[i:i + 2], 16) for i in (0, 2, 4)]
    for yy in range(int(y0 * SS), int(y1 * SS)):
        t = (yy / SS - y0) / (y1 - y0)
        span(yy, 0, S - 1,
             bytes(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))


def save(pathname):
    out = bytearray()
    for y in range(W):
        out.append(0)
        r0 = (2 * y) * S * 3
        r1 = (2 * y + 1) * S * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out += bytes((
                (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) // 4,
                (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) // 4,
                (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) // 4))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(out), 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(pathname)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(pathname, "wb") as fh:
        fh.write(png)
    print("wrote", pathname, len(png), "bytes")


# ---------------------------------------------------------------- palette
INK = C("33241a")
WALL0, WALL1 = "ffd9a0", "ffb877"
FLOOR = C("b06a2c")
FLOOR_D = C("8a4f1d")
RUG = C("0e9594")
RUG_D = C("0b7372")
CREAM = C("fff3e0")
TERRA = C("d95d39")
TERRA_D = C("b24327")
SOIL = C("5b3a22")
SOIL_D = C("402812")
LEAF = C("2fa84f")
LEAF_D = C("1e7d38")
CAT = C("f28c28")
CAT_D = C("d96f10")
PINK = C("ff8fab")
SUN = C("ffd23f")
SKY = C("8fd8e8")


def room():
    grad(0, 700, WALL0, WALL1)
    rect(0, 690, 1024, 334, FLOOR)
    for i in range(6):                      # floorboards
        y = 712 + i * 54
        rect(0, y, 1024, 7, FLOOR_D)
    for x in (140, 420, 700, 940):          # board seams
        rect(x, 690, 7, 334, FLOOR_D)
    rect(0, 672, 1024, 20, CREAM)           # skirting board
    # big round rug the crime happened on
    ell(512, 865, 470, 140, INK)
    ell(512, 858, 462, 134, RUG)
    ell(512, 858, 372, 100, RUG_D)
    ell(512, 858, 300, 78, RUG)
    for i in range(14):
        a = 2 * math.pi * i / 14
        circ(512 + 415 * math.cos(a), 858 + 112 * math.sin(a), 13, SUN)

    # window top-left with sun; a small bird outside is the only witness
    rrect(66, 56, 300, 340, 26, INK)
    rrect(82, 72, 268, 308, 18, SKY)
    circ(150, 150, 46, SUN)
    for i in range(8):
        a = 2 * math.pi * i / 8
        line(150 + 58 * math.cos(a), 150 + 58 * math.sin(a),
             150 + 80 * math.cos(a), 150 + 80 * math.sin(a), 11, SUN)
    ell(272, 140, 62, 26, CREAM)
    ell(300, 122, 42, 22, CREAM)
    rect(206, 72, 16, 308, INK)
    rect(82, 218, 268, 16, INK)
    # bird on the sill, staring in at the suspect
    ell(300, 356, 40, 30, C("3a86ff"), -0.3)
    circ(332, 330, 24, C("3a86ff"))
    ell(300, 362, 30, 20, CREAM, -0.3)
    poly([(352, 326), (380, 334), (352, 344)], SUN)
    circ(338, 326, 6, INK)
    line(292, 384, 292, 402, 6, INK)
    line(312, 384, 312, 402, 6, INK)

    # shelf top-right: the one plant that survived, looking nervous
    rect(418, 300, 300, 22, FLOOR_D)
    poly([(448, 322), (480, 322), (448, 362)], INK)
    poly([(656, 322), (688, 322), (688, 362)], INK)
    poly([(519, 300), (617, 300), (601, 232), (535, 232)], TERRA)
    rect(527, 214, 82, 24, TERRA_D)
    for dx, dy, rot in [(-38, -70, -0.7), (0, -92, 0.0), (40, -68, 0.7),
                        (-62, -34, -1.1), (64, -32, 1.1)]:
        ell(568 + dx, 214 + dy, 20, 52, LEAF, rot)
        ell(568 + dx, 214 + dy, 9, 40, LEAF_D, rot)
    # picture frame, plain shapes only (wordless!)
    rrect(700, 64, 250, 180, 14, INK)
    rrect(714, 78, 222, 152, 8, C("ffe8c8"))
    circ(790, 140, 38, SUN)
    poly([(714, 230), (820, 140), (900, 230)], LEAF_D)
    poly([(800, 230), (880, 162), (936, 230)], LEAF)


def pawprint(cx, cy, s, rot, col):
    """One dirt pawprint: main pad plus four toes, rotated as a group."""
    def R(x, y):
        return (cx + (x * math.cos(rot) - y * math.sin(rot)) * s,
                cy + (x * math.sin(rot) + y * math.cos(rot)) * s)
    px, py = R(0, 8)
    ell(px, py, 17 * s, 14 * s, col, rot)
    for dx, dy in [(-19, -10), (-7, -18), (7, -18), (19, -10)]:
        tx, ty = R(dx, dy)
        ell(tx, ty, 7.5 * s, 10 * s, col, rot)


def crime_scene():
    # soil spill fanning out of the pot mouth across the rug
    ell(330, 845, 235, 78, SOIL_D)
    ell(345, 832, 215, 68, SOIL)
    for cx, cy, r in [(205, 800, 26), (300, 782, 20), (420, 800, 24),
                      (500, 838, 18), (250, 872, 22), (455, 878, 20),
                      (160, 845, 17), (545, 812, 13)]:
        circ(cx, cy, r, SOIL_D)
        circ(cx - r * 0.3, cy - r * 0.3, r * 0.4, C("7a5230"))
    # scattered crumbs
    seed = 987654
    for _ in range(46):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = 120 + seed % 520
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = 760 + seed % 170
        circ(x, y, 3 + seed % 6, SOIL_D)

    # the victim: big terracotta pot on its side, mouth toward the cat
    # body trapezoid rotated so the rim faces right and slightly down
    poly([(150, 640), (300, 585), (420, 760), (265, 835)], INK)
    poly([(162, 648), (298, 596), (408, 754), (268, 822)], TERRA)
    poly([(162, 648), (230, 622), (335, 790), (268, 822)], TERRA_D)
    # rim ellipse at the mouth
    ell(360, 676, 58, 96, INK, -0.62)
    ell(360, 676, 48, 86, TERRA_D, -0.62)
    ell(366, 680, 36, 72, SOIL_D, -0.62)
    # base ring at the far end
    ell(205, 742, 30, 62, TERRA_D, -0.62)
    # crack lines on the pot
    path([(250, 650), (285, 700), (262, 745), (300, 790)], 7, INK)
    path([(285, 700), (330, 712)], 6, INK)
    # broken shard beside it
    poly([(470, 905), (545, 880), (560, 930), (495, 945)], INK)
    poly([(478, 903), (540, 884), (550, 924), (498, 936)], TERRA)

    # the plant itself, sprawled out of the pot, leaves everywhere
    bez((370, 700), (470, 640), (540, 660), (600, 600), 15, LEAF_D)
    bez((365, 730), (455, 745), (520, 720), (575, 765), 13, LEAF_D)
    bez((355, 665), (420, 575), (470, 560), (520, 500), 13, LEAF_D)
    for cx, cy, rot in [(600, 595, 0.7), (548, 632, 1.2), (578, 768, -0.5),
                        (522, 728, -1.0), (522, 495, 0.2), (472, 548, -0.6),
                        (455, 655, 0.9), (492, 690, 1.5)]:
        ell(cx, cy, 24, 58, LEAF, rot)
        ell(cx, cy, 10, 44, LEAF_D, rot)
    # one leaf landed on the rug far from the pot
    ell(640, 905, 22, 52, LEAF, 1.25)
    ell(640, 905, 9, 40, LEAF_D, 1.25)

    # (the pawprint trail is stamped last, over rug and paws alike)


def cat():
    """The suspect: huge, chest out, chin up, eyes shut in pure smugness.
    One front paw is caked in soil; a dirt smudge sits on its cheek."""
    cx = 770
    # tail wrapping around the base, striped, tip flicking up
    bez((cx + 150, 880), (cx + 235, 850), (cx + 230, 760), (cx + 175, 715),
        60, INK)
    bez((cx + 150, 880), (cx + 235, 850), (cx + 230, 760), (cx + 175, 715),
        48, CAT)
    for t in (0.25, 0.5, 0.75):
        # stripe bands across the tail
        bx = cx + 150 + 85 * math.sin(t * 2.4)
        by = 880 - 165 * t
        line(bx - 22, by + 8, bx + 24, by - 10, 17, CAT_D)
    circ(cx + 172, 708, 30, CREAM)

    # sitting body: wide haunches tapering to a proud chest
    ell(cx, 720, 185, 215, INK)
    ell(cx, 720, 175, 205, CAT)
    ell(cx - 118, 800, 78, 105, CAT_D)          # haunch shading
    ell(cx + 118, 800, 78, 105, CAT_D)
    ell(cx, 745, 118, 165, CREAM)               # chest bib
    # shoulder stripes tucked at the body's edge
    for sx in (-1, 1):
        for i in range(3):
            line(cx + sx * 158, 600 + i * 46, cx + sx * 128, 618 + i * 46,
                 15, CAT_D)

    # front legs straight down, paws together like a statue
    for sx, dirty in [(-1, True), (1, False)]:
        line(cx + sx * 58, 760, cx + sx * 62, 905, 64, CAT)
        ell(cx + sx * 62, 918, 46, 30, CREAM)
        for dx in (-18, 0, 18):                 # toe lines
            line(cx + sx * 62 + dx, 900, cx + sx * 62 + dx, 928, 6, INK)
        if dirty:
            # the guilty paw: caked in soil, matching the prints
            ell(cx + sx * 62, 912, 44, 27, SOIL)
            circ(cx + sx * 62 - 20, 895, 15, SOIL_D)
            circ(cx + sx * 62 + 16, 902, 12, SOIL_D)
            circ(cx + sx * 62 - 4, 925, 13, SOIL_D)
            # dirt splashed up the leg
            circ(cx + sx * 58 - 14, 845, 11, SOIL)
            circ(cx + sx * 58 + 12, 812, 8, SOIL)
            for dx in (-18, 0, 18):
                line(cx + sx * 62 + dx, 898, cx + sx * 62 + dx, 926, 6, INK)
    # hind paws splayed at the base
    for sx in (-1, 1):
        ell(cx + sx * 168, 905, 58, 34, CAT, sx * 0.35)
        ell(cx + sx * 182, 912, 34, 22, CREAM, sx * 0.35)

    # head held high
    hy = 430
    for sx in (-1, 1):                          # ears
        poly([(cx + sx * 70, hy - 95), (cx + sx * 150, hy - 215),
              (cx + sx * 168, hy - 55)], INK)
        poly([(cx + sx * 78, hy - 92), (cx + sx * 143, hy - 200),
              (cx + sx * 158, hy - 62)], CAT)
        poly([(cx + sx * 96, hy - 95), (cx + sx * 136, hy - 172),
              (cx + sx * 144, hy - 80)], PINK)
    circ(cx, hy, 152, INK)
    circ(cx, hy, 143, CAT)
    # forehead stripes
    for dx in (-52, 0, 52):
        line(cx + dx, hy - 138, cx + dx, hy - 92, 15, CAT_D)
    # cream muzzle, chin up
    ell(cx, hy + 72, 88, 62, CREAM)
    # dirt smudge on the left cheek - more evidence it ignores
    ell(cx - 105, hy + 38, 34, 22, SOIL, -0.5)
    circ(cx - 128, hy + 18, 12, SOIL_D)
    circ(cx - 84, hy + 58, 10, SOIL_D)
    # closed smug eyes: happy downward arcs, brows raised
    for sx in (-1, 1):
        arc(cx + sx * 62, hy - 18, 34, 26, 0.15 * math.pi, 0.85 * math.pi,
            13, INK)
        arc(cx + sx * 62, hy - 62, 36, 22, 1.15 * math.pi, 1.85 * math.pi,
            10, CAT_D)
        # whiskers fanned wide
        for i, dy in enumerate((-6, 16, 38)):
            bez((cx + sx * 78, hy + 52 + dy // 2),
                (cx + sx * 150, hy + 40 + dy),
                (cx + sx * 205, hy + 44 + dy),
                (cx + sx * 238, hy + 58 + dy), 6, CREAM)
    # tiny nose + the smallest possible self-satisfied smile
    poly([(cx - 17, hy + 42), (cx + 17, hy + 42), (cx, hy + 62)], PINK)
    arc(cx - 20, hy + 58, 22, 16, 0.1 * math.pi, 0.95 * math.pi, 8, INK)
    arc(cx + 20, hy + 58, 22, 16, 0.05 * math.pi, 0.9 * math.pi, 8, INK)
    # blush of pure innocence
    ell(cx - 108, hy + 78, 30, 19, PINK)
    ell(cx + 108, hy + 78, 30, 19, PINK)


def scene():
    room()
    crime_scene()
    cat()
    # THE evidence: dirt pawprints trailing from the spill, across the
    # open rug, straight to the cat's filthy front paw
    pawprint(392, 938, 1.05, 1.3, SOIL_D)
    pawprint(478, 962, 1.1, 1.0, SOIL_D)
    pawprint(562, 932, 1.12, 1.4, SOIL_D)
    pawprint(640, 962, 1.15, 1.05, SOIL_D)


if __name__ == "__main__":
    scene()
    save(os.environ.get("ENTRY_OUT", "/output/entry.png"))

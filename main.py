#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Pure standard library: the scene is rasterised by hand (scanline shapes,
2x supersampling) and written as a square 1024x1024 PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (fallback /output). One comic beat, readable
at thumbnail size: a wide-eyed orange cat caught sitting on the keyboard,
one paw still planted on the keys, the other raised in a "wasn't me"
shrug, while the glowing monitor behind it fills with gibberish that
guiltily ends in "...meow".
"""
import math, os, struct, sys, zlib

S = 2
W = H = 1024 * S

def C(h):
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

INK = C("2b1d33")          # warm near-black outline
FUR = C("f59b3c")          # orange tabby
FUR_D = C("d97a26")
CREAM = C("fff1dc")
PINK = C("f49ac1")

class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)
    def span(self, y, x0, x1, col, a=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(round(x0))); x1 = min(W - 1, int(round(x1)))
        if x1 < x0:
            return
        row = y * W * 3
        if a >= 1.0:
            self.px[row+x0*3:row+(x1+1)*3] = bytes(col) * (x1 - x0 + 1)
        else:
            ia = 1.0 - a
            for x in range(x0, x1 + 1):
                i = row + x * 3
                self.px[i] = int(self.px[i]*ia + col[0]*a)
                self.px[i+1] = int(self.px[i+1]*ia + col[1]*a)
                self.px[i+2] = int(self.px[i+2]*ia + col[2]*a)
    def rect(self, x, y, w, h, col, a=1.0):
        for yy in range(int(y*S), int((y+h)*S)):
            self.span(yy, x*S, (x+w)*S - 1, col, a)
    def vgrad(self, x, y, w, h, top, bot):
        for i in range(int(h*S)):
            t = i / max(1, h*S - 1)
            col = tuple(int(top[k] + (bot[k]-top[k])*t) for k in range(3))
            self.span(int(y*S)+i, x*S, (x+w)*S - 1, col)
    def ellipse(self, cx, cy, rx, ry, col, a=1.0):
        for yy in range(int((cy-ry)*S), int((cy+ry)*S)+1):
            t = (yy/S - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t*t)
            self.span(yy, (cx-dx)*S, (cx+dx)*S, col, a)
    def rrect(self, x, y, w, h, r, col, a=1.0):
        r = min(r, w/2, h/2)
        for yy in range(int(y*S), int((y+h)*S)):
            py = yy / S
            if py < y + r:
                dy = (y + r) - py; inset = r - math.sqrt(max(0.0, r*r - dy*dy))
            elif py > y + h - r:
                dy = py - (y + h - r); inset = r - math.sqrt(max(0.0, r*r - dy*dy))
            else:
                inset = 0
            self.span(yy, (x+inset)*S, (x+w-inset)*S, col, a)
    def poly(self, pts, col, a=1.0):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)*S), int(max(ys)*S)+1):
            py = yy / S; xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]; x2, y2 = pts[(i+1) % len(pts)]
                if (y1 <= py < y2) or (y2 <= py < y1):
                    xs.append(x1 + (py - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs)-1, 2):
                self.span(yy, xs[i]*S, xs[i+1]*S, col, a)
    def line(self, x1, y1, x2, y2, w, col, a=1.0):
        n = max(2, int(math.hypot(x2-x1, y2-y1) * 2))
        for i in range(n + 1):
            t = i / n
            self.ellipse(x1+(x2-x1)*t, y1+(y2-y1)*t, w/2, w/2, col, a)
    def curve(self, pts, w, col, a=1.0):
        for i in range(len(pts)-1):
            self.line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], w, col, a)
    def ring(self, cx, cy, rx, ry, w, col, a=1.0, a0=0.0, a1=2*math.pi):
        n = max(24, int(rx * 2))
        prev = None
        for i in range(n + 1):
            t = a0 + (a1 - a0) * i / n
            p = (cx + rx*math.cos(t), cy + ry*math.sin(t))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], w, col, a)
            prev = p

# --- tiny 5x7 bitmap font, just enough for keyboard gibberish -------------
FONT = {
 "a": [".###.","#...#","#...#","#####","#...#","#...#","#...#"],
 "s": [".####","#....","#....",".###.","....#","....#","####."],
 "d": ["####.","#...#","#...#","#...#","#...#","#...#","####."],
 "f": ["#####","#....","#....","####.","#....","#....","#...."],
 "j": ["..###","...#.","...#.","...#.","...#.","#..#.",".##.."],
 "k": ["#...#","#..#.","#.#..","##...","#.#..","#..#.","#...#"],
 "l": ["#....","#....","#....","#....","#....","#....","#####"],
 ";": [".....","..#..","..#..",".....","..#..","..#..",".#..."],
 "q": [".###.","#...#","#...#","#...#","#.#.#","#..#.",".##.#"],
 "w": ["#...#","#...#","#...#","#.#.#","#.#.#","##.##","#...#"],
 "e": ["#####","#....","#....","####.","#....","#....","#####"],
 "r": ["####.","#...#","#...#","####.","#.#..","#..#.","#...#"],
 "t": ["#####","..#..","..#..","..#..","..#..","..#..","..#.."],
 "y": ["#...#","#...#",".#.#.","..#..","..#..","..#..","..#.."],
 "u": ["#...#","#...#","#...#","#...#","#...#","#...#",".###."],
 "i": [".###.","..#..","..#..","..#..","..#..","..#..",".###."],
 "o": [".###.","#...#","#...#","#...#","#...#","#...#",".###."],
 "p": ["####.","#...#","#...#","####.","#....","#....","#...."],
 "z": ["#####","....#","...#.","..#..",".#...","#....","#####"],
 "x": ["#...#",".#.#.","..#..","..#..","..#..",".#.#.","#...#"],
 "c": [".###.","#...#","#....","#....","#....","#...#",".###."],
 "v": ["#...#","#...#","#...#","#...#","#...#",".#.#.","..#.."],
 "b": ["####.","#...#","#...#","####.","#...#","#...#","####."],
 "n": ["#...#","##..#","##..#","#.#.#","#..##","#..##","#...#"],
 "m": ["#...#","##.##","#.#.#","#.#.#","#...#","#...#","#...#"],
 ",": [".....",".....",".....",".....","..#..","..#..",".#..."],
 ".": [".....",".....",".....",".....",".....","..##.","..##."],
 " ": ["....."]*7,
}
def text(cv, x, y, s, scale, col, a=1.0):
    for ch in s:
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    cv.rect(x + gx*scale, y + gy*scale, scale, scale, col, a)
        x += 6 * scale
    return x

def paw(cv, cx, cy, rx, ry, beans=True, toe=None):
    """A big cartoon paw: dark outline, orange pad, toes, pink beans."""
    cv.ellipse(cx, cy, rx+9, ry+9, INK)
    cv.ellipse(cx, cy, rx, ry, FUR)
    for dx, dy, tr in [(-0.62,-0.55,0.30), (-0.22,-0.78,0.34),
                       (0.22,-0.78,0.34), (0.62,-0.55,0.30)]:
        cv.ellipse(cx+dx*rx, cy+dy*ry, tr*rx+5, tr*ry+5, INK)
        cv.ellipse(cx+dx*rx, cy+dy*ry, tr*rx, tr*ry, toe or CREAM)
    if beans:
        cv.ellipse(cx, cy+ry*0.28, rx*0.34, ry*0.30, PINK)
        for dx in (-0.58, -0.20, 0.20, 0.58):
            cv.ellipse(cx+dx*rx, cy-ry*0.28, rx*0.13, ry*0.15, PINK)

def draw():
    cv = Canvas()
    # --- cosy night room -------------------------------------------------
    cv.vgrad(0, 0, 1024, 1024, C("3a2b57"), C("241a3d"))
    cv.ellipse(512, 330, 560, 420, C("5b4a8a"), 0.35)          # monitor halo
    for sx, sy, sr in [(70,90,5),(950,70,6),(120,300,4),(905,330,5),
                       (60,560,4),(965,560,4),(180,140,3),(855,160,3)]:
        cv.ellipse(sx, sy, sr, sr, C("ffe9a8"), 0.8)            # wall sparkles

    # --- glowing monitor behind the cat ----------------------------------
    cv.rrect(96, 58, 832, 512, 34, INK)
    cv.rrect(112, 74, 800, 480, 26, C("173f4d"))
    cv.vgrad(112, 74, 800, 480, C("1d5a6b"), C("123240"))
    cv.ellipse(512, 300, 430, 300, C("7fe7f2"), 0.16)           # screen glow
    # gibberish the cat "typed" — big, sparse, ends in a guilty meow
    text(cv, 140, 104, "asdfjkl;;;;", 6, C("aef3ff"))
    text(cv, 572, 98, "meow", 8, C("ffd94d"))                   # the tell
    cv.rect(772, 98, 11, 56, C("ffd94d"))                       # blinking cursor
    text(cv, 140, 182, "zxcvbnm,,,", 6, C("8fe0f2"), 0.9)
    text(cv, 640, 182, "poiuy", 6, C("8fe0f2"), 0.8)
    text(cv, 140, 260, "lkjhgfdsa", 6, C("aef3ff"), 0.75)
    text(cv, 700, 260, ";;;;", 6, C("aef3ff"), 0.75)
    cv.poly([(470, 570), (554, 570), (580, 640), (444, 640)], INK)   # stand
    cv.rrect(372, 632, 280, 26, 12, INK)

    # --- desk -------------------------------------------------------------
    cv.vgrad(0, 742, 1024, 282, C("8a5a3b"), C("5f3c24"))
    cv.rect(0, 742, 1024, 14, C("b07a4e"))
    for gy in (830, 920, 990):
        cv.rect(0, gy, 1024, 4, C("4c2f1c"), 0.6)

    # knocked-over mug + spill (right), mouse dangling by its cord (left)
    cv.ellipse(902, 766, 100, 20, C("6b4226"), 0.55)
    cv.rrect(838, 700, 104, 66, 16, INK)
    cv.rrect(845, 707, 90, 52, 12, C("e2725b"))
    cv.ellipse(845, 733, 12, 24, C("7a4a21"))
    cv.ring(948, 732, 24, 26, 12, C("e2725b"))
    cv.ellipse(824, 772, 58, 13, C("7a4a21"), 0.9)
    cv.ellipse(766, 786, 30, 8, C("7a4a21"), 0.8)
    cv.curve([(150, 742), (96, 800), (84, 862)], 6, INK)
    cv.ellipse(84, 902, 34, 46, INK)
    cv.ellipse(84, 902, 27, 39, C("cfd6e4"))
    cv.line(84, 866, 84, 896, 5, C("8b95ab"))

    # --- tail curling round the left side --------------------------------
    tail = [(320, 782), (232, 800), (164, 766), (138, 696), (162, 626),
            (216, 592)]
    cv.curve(tail, 66, INK)
    cv.curve(tail, 50, FUR)
    for tx, ty in [(212, 792), (146, 720), (172, 640)]:
        cv.ellipse(tx, ty, 26, 15, FUR_D)
    cv.ellipse(222, 590, 30, 26, CREAM)

    # --- body -------------------------------------------------------------
    cv.ellipse(512, 690, 272, 238, INK)
    cv.ellipse(512, 690, 258, 224, FUR)
    cv.ellipse(512, 730, 150, 160, CREAM)                       # belly
    for bx, by in [(300, 640), (724, 640), (286, 730), (738, 730)]:
        cv.ellipse(bx, by, 34, 16, FUR_D)                       # side stripes

    # --- raised "wasn't me" arm + paw (viewer right) ----------------------
    cv.curve([(690, 640), (796, 580), (842, 492)], 104, INK)
    cv.curve([(690, 640), (796, 580), (842, 492)], 86, FUR)
    cv.ellipse(788, 556, 30, 16, FUR_D)
    paw(cv, 852, 448, 66, 62)
    for mx, my, ang in [(770, 372, -0.7), (852, 340, 0.0), (934, 372, 0.7)]:
        cv.line(mx, my, mx + 34*math.sin(ang), my - 34*math.cos(ang), 10,
                C("ffd94d"))                                    # shrug sparkle

    # --- head -------------------------------------------------------------
    # ears, explicit triangles peeking over the monitor glow
    cv.poly([(288, 352), (338, 122), (478, 272)], INK)
    cv.poly([(306, 338), (346, 148), (452, 272)], FUR)
    cv.poly([(334, 316), (356, 196), (418, 282)], PINK)
    cv.poly([(736, 352), (686, 122), (546, 272)], INK)
    cv.poly([(718, 338), (678, 148), (572, 272)], FUR)
    cv.poly([(690, 316), (668, 196), (606, 282)], PINK)
    cv.ellipse(512, 428, 262, 224, INK)
    cv.ellipse(512, 428, 248, 210, FUR)
    for sx in (420, 512, 604):                                  # forehead stripes
        cv.rrect(sx-15, 232, 30, 74, 15, FUR_D)
    cv.ellipse(512, 528, 148, 104, CREAM)                       # muzzle
    cv.ellipse(348, 508, 52, 34, PINK, 0.55)                    # blush
    cv.ellipse(676, 508, 52, 34, PINK, 0.55)

    # huge innocent eyes, locked on the viewer
    for ex in (408, 616):
        cv.ellipse(ex, 424, 74, 86, INK)
        cv.ellipse(ex, 424, 66, 78, C("ffffff"))
        cv.ellipse(ex, 432, 44, 58, C("37b24d"))                # iris
        cv.ellipse(ex, 432, 24, 40, INK)                        # pupil
        cv.ellipse(ex-16, 402, 15, 19, C("ffffff"))             # highlights
        cv.ellipse(ex+14, 452, 8, 10, C("ffffff"), 0.9)
    # raised, pleading brows
    cv.curve([(338, 332), (408, 302), (476, 288)], 15, INK)
    cv.curve([(686, 332), (616, 302), (548, 288)], 15, INK)
    # tiny nose + shocked little "o" mouth
    cv.poly([(486, 512), (538, 512), (512, 540)], C("e56b8c"))
    cv.ellipse(512, 578, 26, 32, INK)
    cv.ellipse(512, 578, 18, 24, C("7a2e3f"))
    cv.ellipse(512, 592, 11, 9, PINK)
    # whiskers
    for wy, tilt in [(516, -16), (546, 2), (576, 20)]:
        cv.line(372, wy, 216, wy + tilt, 7, C("ffffff"), 0.9)
        cv.line(652, wy, 808, wy + tilt, 7, C("ffffff"), 0.9)

    # --- keyboard in the foreground ---------------------------------------
    cv.poly([(150, 796), (874, 796), (964, 1006), (60, 1006)], INK)
    cv.poly([(166, 810), (858, 810), (940, 992), (84, 992)], C("33415c"))
    rows = [(828, 196, 34), (878, 176, 36), (930, 156, 38)]      # y, inset, key h
    for ri, (ky, inset, kh) in enumerate(rows):
        n = 11
        span_w = 1024 - 2*inset
        kw = span_w / n
        for i in range(n):
            kx = inset + i*kw
            pressed = (ri == 1 and 2 <= i <= 4)                 # under the paw
            col = C("ffd94d") if pressed else C("e8edf7")
            cv.rrect(kx+4, ky, kw-8, kh, 8, col)
            if not pressed:
                cv.rrect(kx+12, ky+7, kw-24, 8, 4, C("9aa7c2"))
    cv.rrect(352, 972, 320, 20, 9, C("e8edf7"))                 # space bar

    # --- planted paw, caught red-handed on the keys -----------------------
    cv.curve([(404, 738), (380, 820), (370, 876)], 128, INK)
    cv.curve([(404, 738), (380, 820), (370, 876)], 108, FUR)
    cv.ellipse(386, 806, 34, 16, FUR_D)
    paw(cv, 368, 910, 96, 72, beans=False, toe=FUR)
    for dx in (-52, -18, 18, 52):                               # toe separations
        cv.line(368+dx, 852, 368+dx, 884, 7, INK, 0.55)
    # little "click" bursts where the toes press
    for bx, by in [(252, 852), (368, 820), (484, 852)]:
        for ang in (-0.9, -0.3, 0.3, 0.9):
            cv.line(bx, by, bx + 30*math.sin(ang), by - 30*math.cos(ang),
                    8, C("ffd94d"))
    # sweat drop of pure innocence
    cv.poly([(806, 252), (776, 318), (836, 318)], C("7fe7f2"))
    cv.ellipse(806, 318, 30, 28, C("7fe7f2"))
    cv.ellipse(795, 312, 8, 12, C("ffffff"), 0.85)
    return cv

def downsample(cv):
    w = h = 1024
    out = bytearray(w * h * 3)
    src = cv.px
    for y in range(h):
        r0 = (2*y) * W * 3; r1 = (2*y+1) * W * 3; orow = y * w * 3
        for x in range(w):
            i0 = r0 + 6*x; i1 = r1 + 6*x; o = orow + 3*x
            out[o] = (src[i0]+src[i0+3]+src[i1]+src[i1+3]) >> 2
            out[o+1] = (src[i0+1]+src[i0+4]+src[i1+1]+src[i1+4]) >> 2
            out[o+2] = (src[i0+2]+src[i0+5]+src[i1+2]+src[i1+5]) >> 2
    return w, h, out

def write_png(path, w, h, rgb):
    raw = bytearray(); stride = w * 3
    for y in range(h):
        raw.append(0); raw += rgb[y*stride:(y+1)*stride]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    w, h, rgb = downsample(draw())
    assert (w, h) == (1024, 1024)
    n = write_png(os.path.join(out_dir, "entry.png"), w, h, rgb)
    print(f"wrote {os.path.join(out_dir, 'entry.png')} {w}x{h} {n} bytes")
    return 0

if __name__ == "__main__":
    sys.exit(main())

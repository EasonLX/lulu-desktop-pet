"""原创水豚「栗栗」 · 以脚下的地面为原点，跟随播放器时钟。"""
from math import cos, pi, sin, tau

import cairo


INK = "532F34"
FUR = ("FFE09E", "D98A4E")
COCOA = ("A25B43", "733D36")
VIOLET = ("D9C3FF", "8864D9")


def rgba(color):
    return tuple(bytes.fromhex(color)[i] / 255 for i in range(3))


class Brush:
    def __init__(self, context):
        self.c = context
        context.set_line_cap(cairo.LINE_CAP_ROUND)
        context.set_line_join(cairo.LINE_JOIN_ROUND)

    def finish(self, color, border=0):
        c = self.c
        if isinstance(color, tuple):
            _, top, _, bottom = c.path_extents()
            g = cairo.LinearGradient(0, top, 0, bottom)
            for stop, shade in enumerate(color):
                g.add_color_stop_rgb(stop, *rgba(shade))
            c.set_source(g)
        else:
            c.set_source_rgb(*rgba(color))
        c.fill_preserve()
        if border:
            c.set_source_rgb(*rgba(INK))
            c.set_line_width(border)
            c.stroke()
        c.new_path()

    def oval(self, x, y, rx, ry, color, border=0, angle=0):
        c = self.c
        c.save()
        c.translate(x, y)
        c.rotate(angle)
        c.scale(rx, ry)
        c.arc(0, 0, 1, 0, tau)
        c.restore()
        self.finish(color, border)

    def line(self, p, q, color, weight, bend=None):
        c = self.c
        c.move_to(*p)
        if bend:
            c.curve_to(*bend, *bend, *q)
        else:
            c.line_to(*q)
        c.set_source_rgb(*rgba(color))
        c.set_line_width(weight)
        c.stroke()

    def star(self, x, y, r, color, points=4, border=1.8):
        for i in range(2 * points):
            a = i * pi / points - pi / 2
            size = r * (1 if i % 2 == 0 else .47)
            self.c.line_to(x + size * cos(a), y + size * sin(a))
        self.c.close_path()
        self.finish(color, border)

    def face(self, blink, joy, tilt):
        c = self.c
        oval, line = self.oval, self.line
        c.save()
        c.translate(0, -89)
        c.rotate(tilt)
        # Ear pads are behind the jaw. The arch sits over the crown.
        for side in (-1, 1):
            oval(48 * side, 0, 15, 23, VIOLET, 4)
        c.move_to(-49, -1)
        c.curve_to(-49, -40, -27, -47, -3, -47)
        c.curve_to(26, -48, 47, -30, 47, -5)
        c.curve_to(55, 23, 42, 37, 0, 37)
        c.curve_to(-40, 37, -53, 24, -49, -1)
        self.finish(FUR, 4)
        for side in (-1, 1):
            x = side * 35
            oval(x, -35, 11, 13, FUR, 3.7, side * .45)
            oval(x, -34, 5.6, 7, "A45641", 0, side * .45)
        for color, width in ((INK, 12), ("9B7CE4", 6.2), ("DAC6FF", 2.8)):
            c.move_to(-52, -9)
            c.curve_to(-49, -64, 45, -69, 51, -10)
            c.set_source_rgb(*rgba(color))
            c.set_line_width(width)
            c.stroke()
        # A wisp of hair peeks out under the band.
        c.move_to(-14, -32)
        c.curve_to(-9, -36, -1, -43, 4, -40)
        c.line_to(1, -35)
        c.curve_to(7, -37, 12, -37, 16, -34)
        self.finish("F0B369")
        for side in (-1, 1):
            x = 51 * side
            oval(x, 0, 10, 19, VIOLET, 3.5)
            oval(x, 0, 6, 13, "A787F0")
            self.star(x, -1, 6, "FFEFA0", 4, 0)
            x = 29 * side
            oval(x, 10, 9, 5, "F28E79")
            line((x - 3, 11), (x - 1, 8), "FFC0A2", 1.7)
            line((x + 1, 11), (x + 3, 8), "FFC0A2", 1.7)
            x = 23 * side
            if blink or joy:
                line((x - 5, -3), (x + 5, -3), INK, 3.6, (x, -10 if joy else -1))
            else:
                oval(x, -5, 5.2, 7, "402832")
                oval(x - 1.6, -7.4, 1.8, 2.1, "FFFFF8")
            line((x - 3, -18), (x + 2, -19), "9C5E43", 2.7)
        oval(0, 12, 23, 18.5, ("C17D52", "A26247"))
        oval(0, 5, 10, 6, INK)
        oval(-3, 3.2, 3, 1.3, "AA7668", angle=-.1)
        line((0, 8), (0, 14), INK, 2.7)
        if joy:
            oval(0, 17, 6, 5.5, INK)
            oval(0, 19, 4, 2.4, "FF9A95")
        for side in (-1, 1):
            line((0, 13), (7 * side, 15), INK, 2.4, (side * 2, 19))
        c.restore()

    def paw(self, side, lift, reach, turn):
        x, y = side * 28, -53
        end = (side * (34 + reach) + turn, -34 - lift)
        elbow = (side * (45 + reach * .55), -40 - lift * .55)
        self.line((x, y), end, INK, 20, elbow)
        self.line((x, y), end, "EFAA63", 13, elbow)
        self.oval(*end, 9.6, 10.5, COCOA, 3)
        if lift > 20:
            self.oval(*end, 4.6, 4.2, "E99A83")

    def draw(self, seconds, playing, bpm):
        c = self.c
        oval, line = self.oval, self.line
        # In the reference track, the strongest kick is just ahead of each beat.
        beat = (seconds + .05) * bpm / 60
        phase = pi * beat
        sway = sin(phase) if playing else sin(seconds * 1.6)
        pulse = (.5 - .5 * cos(phase * 2)) if playing else 0
        step = int(beat / 4) % 4
        jump = pulse * (10 if step == 3 else 5) if playing else 0
        breath = 1.5 * sin(seconds * 2.6)
        blink = seconds % 4.8 < .12 or 0 < (seconds - 2.85) % 7.4 < .13
        joy = playing and (step == 3 or (step == 1 and pulse > .58))
        c.save()
        c.translate(90, 178)
        c.set_source_rgba(.21, .09, .16, .17)
        c.save()
        c.scale(46 - jump, 6)
        c.arc(0, 0, 1, 0, tau)
        c.restore()
        c.fill()
        if playing:
            for j in range(3):
                t = (beat / 2 + j / 3) % 1
                x = (1 if j == 0 else -1) * (69 + 5 * sin(4 * t + j))
                y = -74 - 76 * t
                size = 9 * sin(pi * t)
                if size > 1.5:
                    self.star(x, y, size, ("FFD864", "A1F1D8", "FF9A94")[j])
        dx = 7 * sway if playing else 0
        for side in (-1, 1):
            kick = max(0, sway * side) if playing else 0
            x = side * (17 + 11 * kick)
            y = -7 - 11 * kick - jump
            line((dx + side * 15, -24 - jump), (x, y), INK, 20)
            line((dx + side * 15, -24 - jump), (x, y), "DC894D", 13)
            oval(x, y, 12, 8.5, COCOA, 3.7, side * kick * -.43)
            line((x - 4, y + 2), (x - 4, y + 5), INK, 1.7)
            line((x + 1, y + 2), (x + 1, y + 5), INK, 1.7)
        c.translate(dx, -jump + (0 if playing else breath))
        c.rotate((-.065 if playing else -.018) * sway)
        oval(0, -42, 35, 33, FUR, 4)
        oval(0, -37, 24, 23, ("FFF1C4", "FFDDA0"))
        # Mint neckerchief and brass tag.
        c.move_to(-30, -60)
        c.line_to(0, -34)
        c.line_to(30, -60)
        c.close_path()
        self.finish(("76D3BC", "4EB6AB"), 3)
        oval(0, -40, 7.6, 7.6, ("FFEE8A", "FFAF39"), 2.6)
        line((-2, -39), (2, -39), INK, 2)
        self.face(blink, joy, (-.105 if playing else .045) * sway)
        for side in (-1, 1):
            pose = (4 + breath, -10, 0)
            if playing:
                poses = (
                    (20 + 18 * side * sway, 6 + 7 * side * sway, 0),  # punch
                    (4 + 9 * pulse, -13 - 11 * pulse, 3 * sway),       # clap
                    (11 + 8 * pulse, -1 + side * 14 * sway, 0),        # sweep
                    (28 + 17 * pulse, 15, 0),                           # hands up
                )
                # Ease the shoulders into each new figure over a fraction of a beat.
                prior = pose if beat < 4 else poses[step - 1]
                mix = .5 - .5 * cos(pi * min(1, beat % 4 / .42))
                pose = tuple(a + (b-a) * mix for a, b in zip(prior, poses[step]))
            self.paw(side, *pose)
        c.restore()


def paint(c, width, height, seconds, playing=False, bpm=128):
    c.save()
    c.scale(width / 180, height / 192)
    Brush(c).draw(seconds, playing, bpm)
    c.restore()


if __name__ == '__main__':
    import sys
    icon = cairo.ImageSurface(cairo.FORMAT_ARGB32, 360, 384)
    paint(cairo.Context(icon), 360, 384, 1.)
    icon.write_to_png(sys.argv[1])

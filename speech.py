"""Speech balloons for the pet, rendered as plain text on an alpha surface."""
import math

import cairo
import gi
gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Pango, PangoCairo

from mascot import rgba

PAD, MARGIN, TAIL = 21, 7, 13
TEXT_WIDTH = 396


def _layout(c, text, size, weight, width):
    layout = PangoCairo.create_layout(c)
    font = Pango.FontDescription.from_string('Noto Sans CJK SC ' + weight)
    font.set_absolute_size(size * Pango.SCALE)
    layout.set_font_description(font)
    layout.set_width(width * Pango.SCALE)
    layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    layout.set_spacing(2 * Pango.SCALE)
    # GNOME has already produced the visible text. Never parse it as markup.
    layout.set_text(text, -1)
    return layout


def _ink(c, layout, x, y, color):
    c.move_to(x, y)
    c.set_source_rgb(*rgba(color))
    PangoCairo.show_layout(c, layout)


def _outline(c, w, h, tip, tail):
    # The path includes the tail, so there is no seam at its base.
    r = 19
    c.save()
    if tail == 'top':
        c.translate(0, h + TAIL)
        c.scale(1, -1)
    elif tail in ('left', 'right'):
        if tail == 'right':
            c.translate(0, h)
            c.rotate(-math.pi/2)
        else:
            c.translate(w + TAIL, 0)
            c.rotate(math.pi/2)
        w,h,tip = h,w,h/2
    c.new_path()
    c.arc(r, r, r, math.pi, math.pi*1.5)
    c.arc(w-r, r, r, -math.pi/2, 0)
    c.arc(w-r, h-r, r, 0, math.pi/2)
    c.line_to(tip+11, h)
    c.curve_to(tip+6, h+2, tip+4, h+10, tip+1, h+TAIL-1)
    c.curve_to(tip, h+TAIL, tip-1, h+TAIL, tip-2, h+TAIL-1)
    c.curve_to(tip-5, h+9, tip-6, h+3, tip-12, h)
    c.arc(r, h-r, r, math.pi/2, math.pi)
    c.close_path()
    c.restore()


def _orange(c, x, y):
    c.save()
    c.translate(x,y)
    c.set_source_rgb(*rgba('65924D'))
    c.move_to(-2,-6)
    c.curve_to(-1,-11,4,-11,6,-10)
    c.curve_to(5,-6,1,-5,-2,-6)
    c.fill()
    c.scale(1,.91)
    c.arc(0,1,7.1,0,math.tau)
    c.set_source_rgb(*rgba('F79524'))
    c.fill()
    c.arc(-3,-1,1.45,0,math.tau)
    c.set_source_rgb(*rgba('FFDA7C'))
    c.fill()
    c.restore()


class Speech:
    def __init__(self, source, title, body):
        self.content = source, title, body
        c = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
        self.title = _layout(c, title, 18, 'Bold', TEXT_WIDTH-26)
        self.body = _layout(c, body, 16, 'Regular', TEXT_WIDTH)
        self.scroll = 0
        self.tail = 'bottom'

    def place(self, area, pet_x, pet_y, pet_width, pet_height):
        limit = min(TEXT_WIDTH, area.width - 2*(PAD+MARGIN) - TAIL)
        self.title.set_width((limit-26)*Pango.SCALE)
        self.body.set_width(limit*Pango.SCALE)
        tw, th = self.title.get_pixel_size()
        bw, bh = self.body.get_pixel_size()
        self.w = max(min(286, limit), tw+26, bw) + 2*PAD
        self.body_y = 16 + th + 7
        full_height = self.body_y + bh + 18
        self.h = min(full_height, int(area.height*.70))
        self.overflow = full_height - self.h
        self.scroll = min(self.scroll, self.overflow)
        width, height = self.w + 2*MARGIN, self.h + 2*MARGIN + TAIL
        center = pet_x + pet_width//2
        above = pet_y + round(pet_height*.14) - height
        below = pet_y + pet_height - 5
        x = center-width//2
        # A very large pet leaves room beside its head even on short screens.
        use_side = pet_height >= area.height*.85 and area.width-pet_width >= 2*(width+TAIL)
        if not use_side and above >= area.y:
            self.tail, y = 'bottom', above
        elif not use_side and below + height <= area.y+area.height:
            self.tail, y = 'top', below
        else:
            # At large scales, use the free side instead of covering the face.
            width, height = width + TAIL, height - TAIL
            y = pet_y + round(pet_height*.39) - height//2
            if center > area.x + area.width//2:
                self.tail, x = 'right', pet_x+round(.20*pet_width)-width
            else:
                self.tail, x = 'left', pet_x+round(.80*pet_width)
        self.size = width, height
        x = max(area.x, min(x, area.x+area.width-width))
        y = max(area.y, min(y, area.y+area.height-height))
        self.tip = min(self.w-33, max(33, center-x-MARGIN))
        self.xy = x, y
        return self.xy

    def advance(self, fraction):
        # Only unusually tall notifications scroll. Pause at both ends.
        offset = round(self.overflow * min(1, max(0, (fraction-.10)/.80)))
        if offset == self.scroll:
            return False
        self.scroll = offset
        return True

    def draw(self, c):
        c.save()
        c.translate(MARGIN, MARGIN)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.save()
        c.translate(0, 2)
        _outline(c, self.w, self.h, self.tip, self.tail)
        for size, opacity in ((10,.025), (6,.046), (3,.075)):
            c.set_line_width(size)
            c.set_source_rgba(.21,.11,.04,opacity)
            c.stroke_preserve()
        c.new_path()
        c.restore()
        _outline(c, self.w, self.h, self.tip, self.tail)
        fill = cairo.LinearGradient(0, 0, 0, self.h)
        fill.add_color_stop_rgb(0, *rgba('FFFEF9'))
        fill.add_color_stop_rgb(1, *rgba('FFF4DE'))
        c.set_source(fill)
        c.fill_preserve()
        c.set_line_width(1.6)
        c.set_source_rgb(*rgba('EBA858'))
        c.stroke()
        if self.tail == 'top':
            c.translate(0,TAIL)
        if self.tail == 'left':
            c.translate(TAIL,0)
        c.rectangle(0, 12, self.w, self.h-24)
        c.clip()
        c.translate(0, -self.scroll)
        _orange(c, PAD+8, 30)
        _ink(c, self.title, PAD+26, 16, '422813')
        _ink(c, self.body, PAD, self.body_y, '614334')
        c.restore()

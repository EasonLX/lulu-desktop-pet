"""Focus-free surfaces for the pet, speech balloon and optional custom video."""
import math
import time

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gdk, GdkPixbuf, Gtk, GLib, Pango, PangoCairo
from mascot import paint, rgba
from player import MOVIES, NAMES
from events import AG, CODEX
from speech import Speech

SIZE = (120, 128)
FILM = (344, 232)
PREVIEW = '预览'
TIP = '双击播放或跳过 · 拖动换位置 · 右键调大小'


def max_scale(area):
    # Keep the whole dance canvas on the pet's own monitor.
    return min(area.width * 50 // SIZE[0], area.height * 100 // SIZE[1])


def half_height(area):
    # The visible character is about 500 pixels high on a 608-pixel wide canvas.
    return min(max_scale(area), round(area.height * 50 * 608 / (SIZE[0] * 500)))


def dimensions(percent):
    return tuple(round(v * percent / 100) for v in SIZE)


def label(c, text, x, y, size, color, width=240):
    layout = PangoCairo.create_layout(c)
    font = Pango.FontDescription.from_string('Noto Sans CJK SC Bold')
    font.set_absolute_size(size * Pango.SCALE)
    layout.set_font_description(font)
    layout.set_ellipsize(Pango.EllipsizeMode.END)
    layout.set_width(width * Pango.SCALE)
    layout.set_text(text, -1)
    c.set_source_rgb(*rgba(color))
    c.move_to(x, y - layout.get_pixel_size()[1]/2)
    PangoCairo.show_layout(c, layout)


def clear(c):
    c.set_operator(cairo.OPERATOR_CLEAR)
    c.paint()
    c.set_operator(cairo.OPERATOR_OVER)


def window(title, dimensions, draw):
    obj = Gtk.Window()
    obj.set_title(title)
    obj.set_visual(obj.get_screen().get_rgba_visual())
    obj.set_app_paintable(True)
    obj.set_decorated(False)
    obj.set_resizable(False)
    obj.set_accept_focus(False)
    obj.set_focus_on_map(False)
    obj.set_keep_above(True)
    obj.set_skip_taskbar_hint(True)
    obj.set_skip_pager_hint(True)
    obj.set_type_hint(Gdk.WindowTypeHint.UTILITY)
    obj.stick()
    obj.set_size_request(*dimensions)
    obj.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                   Gdk.EventMask.BUTTON1_MOTION_MASK)
    obj.connect('draw', draw)
    return obj


class Windows:
    def setup(self):
        self.drag = self.menu = None
        self.size = SIZE
        self.percent = 100
        self.last_sprite = self.sprite_surface = None
        self.displayed = 0
        self.pet = window('完成提醒', SIZE, self.draw_pet)
        self.film = window('本地视频', FILM, self.draw_film)
        self.speech = None
        self.align_timer = None
        self.bubble = window('任务气泡', (1,1), self.draw_bubble)
        self.load_idle()
        self.bubble.connect('realize', lambda w: w.get_window().set_pass_through(True))
        self.pet.set_tooltip_text(TIP)
        self.film.set_tooltip_text('单击跳过 · 右键设置')
        self.pet.connect('delete-event', lambda *_: self.close())
        self.film.connect('delete-event', lambda *_: self.skip())
        self.pet.connect('button-press-event', self.press)
        self.pet.connect('motion-notify-event', self.motion)
        self.pet.connect('button-release-event', self.release)
        self.film.connect('button-press-event', self.press)
        self.desktop = Gdk.Display.get_default()
        self.desktop.connect('monitor-removed', lambda *_: GLib.idle_add(self.position))
        self.position()
        self.pet.show_all()
        self.reset_shape()

    def _align_after_move(self):
        # Mutter may still clamp moves against the old footprint *after* GTK
        # allocates the new size. Coalesce slider/drag events, then check both.
        if self.align_timer:
            GLib.source_remove(self.align_timer)
        self.align_until = time.monotonic() + 1.5
        self.align_timer = GLib.timeout_add(65, self._align)

    def _align(self):
        targets = [(self.pet, self.size, self.xy)]
        if self.speech:
            targets.append((self.bubble, self.speech.size, self.speech.xy))
        pending = False
        for win, size, point in targets:
            if not win.get_mapped() or tuple(win.get_size()) != size:
                pending = True
            elif tuple(win.get_position()) != tuple(point):
                win.move(*point)
                pending = True
        if pending and time.monotonic() < self.align_until:
            return True
        self.align_timer = None
        return False

    def load_idle(self):
        name = NAMES.get(self.character, '栗栗')
        self.pet.set_title(f'{name} · 完成提醒')
        self.bubble.set_title(f'{name} · 任务气泡')
        self.idle = []
        if self.character:
            root = MOVIES[self.character].parent
            self.idle = [GdkPixbuf.Pixbuf.new_from_file(str(root / f'idle-{i}.png'))
                         for i in range(4)]

    def reset_shape(self):
        self.last_sprite = None
        if not self.character:
            region = cairo.Region()
            for rect in [(32, 23, 56, 12), (18, 35, 84, 44), (28, 79, 64, 42)]:
                region.union(cairo.RectangleInt(*(round(n*self.percent/100) for n in rect)))
            self.pet.input_shape_combine_region(region)
        self.pet.queue_draw()

    def draw_dancer(self, c):
        # The frame comes directly from the time-synchronised RGBA video sink.
        frame = self.player.frame
        if frame is None:
            phase = int((time.monotonic() % 5.6) / .095)
            frame = self.idle[(0,1,2,3,2,1)[phase] if phase < 6 and not self.player.pipeline else 0]
        if frame != self.last_sprite:
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, *self.size)
            ctx = cairo.Context(surface)
            w,h = self.size
            scale = min(w/frame.get_width(), h/frame.get_height())
            ctx.translate((w-frame.get_width()*scale)/2, h-frame.get_height()*scale)
            ctx.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(ctx, frame, 0, 0)
            ctx.get_source().set_filter(cairo.FILTER_BEST if scale < .6 else cairo.FILTER_BILINEAR)
            ctx.paint()
            # Let clicks in the transparent area reach the window behind the pet.
            self.pet.input_shape_combine_region(Gdk.cairo_region_create_from_surface(surface))
            self.last_sprite, self.sprite_surface = frame, surface
            if self.player.frame is not None:
                self.displayed += 1
        c.set_source_surface(self.sprite_surface, 0, 0)
        c.paint()

    def position(self):
        primary = self.desktop.get_primary_monitor() or self.desktop.get_monitor(0)
        a = primary.get_workarea()
        if self.cfg['position']:
            x,y = self.cfg['position']
            a = self.desktop.get_monitor_at_point(x,y).get_workarea()
        else:
            w,h = dimensions(min(self.cfg['scale'], max_scale(a)))
            x,y = a.x+a.width-w-20, a.y+a.height-h-20
        self.place(x, y, a)
        return False

    def rescale(self, percent, anchor=None):
        area = self.area
        scale = max(50, min(round(percent), max_scale(area)))
        w, h = dimensions(scale)
        if anchor is None:
            anchor = self.relative_position()
        self.cfg['scale'] = scale
        self.place(area.x+round(anchor[0]*(area.width-w)),
                   area.y+round(anchor[1]*(area.height-h)), area)
        self.cfg['position'] = self.xy

    def relative_position(self):
        a = self.area
        return tuple((pos-start)/span if span else 1 for pos,start,span in (
            (self.xy[0], a.x, a.width-self.size[0]), (self.xy[1], a.y, a.height-self.size[1])))

    def place(self, x, y, area=None):
        if area is None:
            area = self.desktop.get_monitor_at_point(x+self.size[0]//2, y+self.size[1]//2).get_workarea()
        scale = max(50, min(self.cfg['scale'], max_scale(area)))
        if scale != self.percent:
            self.percent = scale
            self.size = dimensions(scale)
            self.pet.set_size_request(*self.size)
            self.pet.resize(*self.size)
            self.reset_shape()
        w,h = self.size
        x = max(area.x, min(x, area.x + area.width - w))
        y = max(area.y, min(y, area.y + area.height - h))
        self.pet.move(x, y)
        fw, fh = FILM
        fx = x-fw if x-area.x >= fw else x+w
        fy = max(area.y, min(y+h-fh, area.y+area.height-fh))
        self.film.move(max(area.x, min(fx, area.x+area.width-fw)), fy)
        self.xy = [x, y]
        self.area = area
        self.position_bubble()
        self._align_after_move()

    def position_bubble(self):
        if self.speech:
            point = self.speech.place(self.area, *self.xy, *self.size)
            self.bubble.set_size_request(*self.speech.size)
            self.bubble.resize(*self.speech.size)
            self.bubble.move(*point)
            self.bubble.queue_draw()

    def show_bubble(self):
        notice = self.player.notice
        # A Codex dispatch may precede the actual banner. Only display the
        # original labels, never a provisional database name or status.
        if (not self.cfg['bubble'] or not notice or not notice.body
                or notice.source not in (CODEX, AG)):
            self.hide_bubble()
            return
        content = (notice.source, notice.title, notice.body)
        if self.speech and self.speech.content == content:
            if self.speech.overflow:
                elapsed = self.player.elapsed - self.bubble_start
                remaining = self.player.duration - self.bubble_start
                if remaining > 0 and self.speech.advance(elapsed/remaining):
                    self.bubble.queue_draw()
            return
        self.speech = Speech(*content)
        self.bubble_start = self.player.elapsed
        self.position_bubble()
        self.bubble.show_all()
        self._align_after_move()

    def hide_bubble(self):
        if self.speech:
            self.bubble.hide()
            self.speech = None

    def draw_bubble(self, widget, c):
        clear(c)
        if self.speech:
            self.speech.draw(c)
        return True

    def draw_pet(self, widget, c):
        clear(c)
        play = self.player.pipeline is not None
        if self.character:
            self.draw_dancer(c)
        else:
            paint(c, *self.size, self.player.elapsed if play else time.monotonic(), play)
        if self.player.error:
            c.rectangle(0, 0, 120, 24)
            c.set_source_rgb(*rgba('522E38'))
            c.fill()
            label(c, '右键检查视频', 20, 12, 13, 'FFEDA2', 96)
        return True

    def draw_film(self, widget, c):
        clear(c)
        p = self.player
        frame = p.frame
        if not frame:
            return True
        # Controls are outside the video. No cropping, editing or overlays.
        for i, (x, y) in enumerate(((327, 17), (327, 215), (17, 215), (17, 17))):
            c.arc(x, y, 16, (i-1)*math.pi/2, i*math.pi/2)
        c.close_path()
        c.set_source_rgb(*rgba('332632'))
        c.fill_preserve()
        c.set_source_rgba(1, .94, .86, .85)
        c.set_line_width(2)
        c.stroke()
        w, h = frame.get_width(), frame.get_height()
        scale = min(320 / w, 180 / h)
        c.save()
        c.translate(172 - w * scale/2, 101 - h * scale/2)
        c.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(c, frame, 0, 0)
        c.get_source().set_filter(cairo.FILTER_BILINEAR)
        c.paint()
        c.restore()
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_width(3)
        ratio = min(1, p.elapsed/(p.duration or 1))
        for length, col in ((318, '655361'), (318*ratio, 'FFCA79')):
            c.set_source_rgb(*rgba(col))
            c.move_to(13, 196)
            c.rel_line_to(length, 0)
            c.stroke()
        c.set_source_rgb(*rgba('94E8C7'))
        c.arc(21, 213, 4, 0, math.tau)
        c.fill()
        desc = '播放预览' if p.source == PREVIEW else p.source + ' 已完成'
        label(c, desc, 33, 212, 13, 'FFF5E0', 174)
        left = max(0, math.ceil(p.duration - p.elapsed))
        suffix = '静音  ' if self.cfg['muted'] else ''
        label(c, f'{suffix}{left//60:02d}:{left%60:02d}', 225, 212, 12, 'DAC9DB', 74)
        c.set_source_rgb(*rgba('FFF5E0'))
        c.set_line_width(2)
        for k in (-1, 1):
            c.move_to(315, 213+k*4)
            c.line_to(323, 213-k*4)
            c.stroke()
        return True

    def press(self, widget, e):
        if e.button == 3:
            self.show_menu(e)
        elif e.button == 1:
            if widget == self.film:
                self.skip()
            elif e.type == Gdk.EventType._2BUTTON_PRESS:
                self.drag = None
                if self.player.pipeline:
                    self.skip()
                else:
                    self.event(PREVIEW)
            else:
                self.drag = (e.x_root, e.y_root, *self.xy)
        return True

    def motion(self, widget, e):
        if self.drag and e.state & Gdk.ModifierType.BUTTON1_MASK:
            x, y, ox, oy = self.drag
            self.place(int(ox + e.x_root - x), int(oy + e.y_root - y))

    def release(self, widget, e):
        if self.drag:
            self.drag = None
            self.change('position', self.xy)

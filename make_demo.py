"""Render a silent README animation from both MOVs and the real speech widget."""
from contextlib import ExitStack
from pathlib import Path
import subprocess
from types import SimpleNamespace

from windows import Gdk, GdkPixbuf, GLib, Pango, PangoCairo, cairo, rgba, Speech
from player import MOVIES, NAMES

W, H = 896, 456
SW, SH = 272, 258
FRAMES = 100
EXAMPLES = [('Codex', '优化图片加载', '已完成，12 项检查全部通过。'),
            ('Antigravity', 'Antigravity', 'Agent finished: 首页移动端适配')]


def background(c):
    gradient = cairo.LinearGradient(0, 0, W, H)
    for stop, color in [(0, 'FFF2D4'), (.49, 'FFEBDE'), (1, 'E1E4FF')]:
        gradient.add_color_stop_rgb(stop, *rgba(color))
    c.set_source(gradient)
    c.paint()
    c.set_source_rgba(1, 1, 1, .48)
    c.move_to(0, 340)
    c.curve_to(300, 260, 620, 425, W, 310)
    c.line_to(W, H)
    c.line_to(0, H)
    c.fill()
    c.set_source_rgba(1, 1, 1, .72)
    c.set_line_width(2)
    c.set_dash([3, 7])
    c.move_to(W/2, 36)
    c.line_to(W/2, H-36)
    c.stroke()
    for i, name in enumerate(NAMES.values()):
        center = W//4 + i*W//2
        c.save()
        c.translate(center, 380)
        c.scale(108, 11)
        shade = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
        shade.add_color_stop_rgba(0, .37, .18, .16, .17)
        shade.add_color_stop_rgba(1, .37, .18, .16, 0)
        c.set_source(shade)
        c.paint()
        c.restore()
        label = PangoCairo.create_layout(c)
        font = Pango.FontDescription.from_string('Noto Sans CJK SC Bold')
        font.set_absolute_size(17 * Pango.SCALE)
        label.set_font_description(font)
        label.set_text(name + '   ·   ' + EXAMPLES[i][0], -1)
        c.set_source_rgb(*rgba('654432' if i == 0 else '60425D'))
        c.move_to(center - label.get_pixel_size()[0]/2, 401)
        PangoCairo.show_layout(c, label)


def render():
    base = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    background(cairo.Context(base))
    folder = Path('docs')
    folder.mkdir(exist_ok=True)
    with ExitStack() as stack:
        movies = []
        bubbles = []
        for idx, movie in enumerate(MOVIES.values()):
            args = ['ffmpeg', '-v', 'error', '-i', str(movie), '-an', '-vf',
                    f'trim=start_frame=56:end_frame={56+FRAMES*2},select=not(mod(n\\,2)),'
                    f'scale={SW}:{SH}:flags=lanczos', '-vsync', '0', '-pix_fmt', 'rgba',
                    '-f', 'rawvideo', 'pipe:1']
            movies.append(stack.enter_context(subprocess.Popen(args, stdout=subprocess.PIPE)))
            balloon = Speech(*EXAMPLES[idx])
            area = SimpleNamespace(x=idx*W//2, y=0, width=W//2, height=H)
            balloon.place(area, area.x+(W//2-SW)//2, 107, SW, 286)
            bubbles.append(balloon)
        target = folder / 'demo.gif'
        cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra',
               '-s', f'{W}x{H}', '-framerate', '25/2', '-i', 'pipe:0', '-filter_complex',
               'split[a][b];[a]palettegen=stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=3',
               '-loop', '0', str(target)]
        encoder = stack.enter_context(subprocess.Popen(cmd, stdin=subprocess.PIPE))
        for frame in range(FRAMES):
            page = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
            c = cairo.Context(page)
            c.set_source_surface(base, 0, 0)
            c.paint()
            for idx, movie in enumerate(movies):
                raw = movie.stdout.read(SW*SH*4)
                if len(raw) != SW*SH*4:
                    raise RuntimeError('Missing animation frame')
                sprite = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(raw), GdkPixbuf.Colorspace.RGB,
                                                        True, 8, SW, SH, SW*4)
                x = W//4+idx*W//2
                Gdk.cairo_set_source_pixbuf(c, sprite, x-SW//2, 135)
                c.paint()
                balloon = bubbles[idx]
                c.save()
                c.translate(*balloon.xy)
                balloon.draw(c)
                c.restore()
            encoder.stdin.write(page.get_data())
        encoder.stdin.close()
        if any(p.wait() for p in [*movies, encoder]):
            raise RuntimeError('FFmpeg failed')
        print(target, target.stat().st_size, 'bytes')


if __name__ == '__main__':
    render()

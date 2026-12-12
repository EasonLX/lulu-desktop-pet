#!/usr/bin/python3
"""Lulu and Lumei · personal completion alerts for the Ubuntu desktop."""
import json
import os
from pathlib import Path
import shutil
import signal
import sys

from windows import Windows, PREVIEW, TIP, Gtk, GLib, max_scale, half_height
from gi.repository import Gio
from events import DesktopEvents, Notice
from player import LEGACY_DEFAULT, MOVIES, NAMES, Player, check_file

CONFIG = Path.home() / '.config/finish-pet/settings.json'
LAUNCHER = Path.home() / '.local/share/applications/finish-pet.desktop'
AUTOSTART = Path.home() / '.config/autostart/finish-pet.desktop'
APP_ID = 'io.github.EasonLX.LuluDesktopPet'


def settings():
    result = dict(volume=15, muted=False, film=False, codex=True, antigravity=True, bubble=True,
                  file='lulu', position=None, scale=100)
    try:
        result.update(json.loads(CONFIG.read_text()))
    except (OSError, ValueError, TypeError):
        pass
    if result['file'] == str(LEGACY_DEFAULT):
        result['file'] = 'lulu'
    for key, path in MOVIES.items():
        if result['file'] == str(path):
            result['file'] = key
    return result


class Companion(Windows):
    def __init__(self, quit_app):
        self.quit_app = quit_app
        self.cfg = settings()
        self.player = Player(self._finished)
        self.setup()
        self.events = DesktopEvents(self.event, self.cancel)
        self.timer = GLib.timeout_add(110, self.tick)

    def volume(self):
        return 0. if self.cfg['muted'] else self.cfg['volume'] / 100

    @property
    def character(self):
        key = self.cfg['file']
        return key if key in MOVIES else None

    def tick(self):
        p = self.player
        if p.pipeline:
            p.update()
            self.show_bubble()
            if p.frame and not self.character and self.cfg['film']:
                if not self.film.get_visible():
                    self.film.show_all()
                self.film.queue_draw()
        self.pet.queue_draw()
        return True

    def event(self, notice):
        if isinstance(notice, str):
            notice = Notice(notice)
        source = notice.source
        if source != PREVIEW and (not self.cfg[source.lower()] or self.events.quiet()):
            return
        p = self.player
        if not p.pipeline:
            self.displayed = 0
            GLib.source_remove(self.timer)
            self.timer = GLib.timeout_add(20, self.tick)
            self.pet.set_tooltip_text(TIP)
        movie = MOVIES[self.character] if self.character else Path(self.cfg['file'])
        p.start(movie, notice, self.volume())
        self.show_bubble()

    def _finished(self):
        self.hide_bubble()
        self.film.hide()
        if self.player.error:
            self.pet.set_tooltip_text(self.player.error)
        GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(110, self.tick)
        self.pet.queue_draw()
        if self.player.pending:
            GLib.idle_add(self._next)

    def _next(self):
        if self.player.pending and not self.player.pipeline:
            self.event(self.player.pending.popleft())
        return False

    def skip(self):
        self.player.stop(skip=True)
        return True

    def cancel(self):
        self.player.stop(skip=True, clear=True)

    def change(self, key, value):
        self.cfg[key] = value
        if key == 'scale':
            self.rescale(value)
        if key == 'volume':
            self.cfg['muted'] = False
        if key == 'file':
            self.cancel()
            self.player.error = ''
            self.pet.set_tooltip_text(TIP)
            self.load_idle()
            self.reset_shape()
        if key == 'film' and not value:
            self.film.hide()
        if key == 'bubble':
            self.show_bubble()
        if key in ('codex', 'antigravity') and not value:
            self.player.pending = type(self.player.pending)(
                n for n in self.player.pending if n.source.lower() != key)
        self.player.volume(self.volume())
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        temp = CONFIG.with_suffix('.tmp')
        temp.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2) + '\n')
        temp.replace(CONFIG)

    def choose(self):
        dialog = Gtk.FileChooserDialog(title='选择带声音的本地舞蹈视频',
                                       action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons('取消', Gtk.ResponseType.CANCEL, '使用此视频', Gtk.ResponseType.OK)
        dialog.set_local_only(True)
        filt = Gtk.FileFilter()
        filt.set_name('MP4 · MOV · MKV · WebM')
        for fmt in ('mp4', 'webm', 'mov', 'm4v', 'mkv'):
            for pattern in (fmt, fmt.upper()):
                filt.add_pattern('*.' + pattern)
        dialog.add_filter(filt)
        if dialog.run() == Gtk.ResponseType.OK:
            file = Path(dialog.get_filename())
            try:
                check_file(file)
            except (GLib.Error, ValueError, OSError) as err:
                msg = Gtk.MessageDialog(transient_for=dialog, buttons=Gtk.ButtonsType.OK,
                                        text='无法使用这个视频', secondary_text=str(err))
                msg.run()
                msg.destroy()
            else:
                self.change('file', str(file))
                self.event(PREVIEW)
        dialog.destroy()

    def login(self, enabled):
        if enabled:
            AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(LAUNCHER, AUTOSTART)
        else:
            AUTOSTART.unlink(missing_ok=True)

    def size_dialog(self):
        dialog = Gtk.Dialog(title='桌宠大小', transient_for=self.pet, modal=True)
        dialog.set_keep_above(True)
        dialog.set_resizable(False)
        dialog.add_buttons('取消', Gtk.ResponseType.CANCEL, '确定', Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        box = dialog.get_content_area()
        box.set_border_width(18)
        box.set_spacing(12)
        row = Gtk.Box(spacing=6)
        row.pack_start(Gtk.Label(label='拖动预览或输入比例', xalign=0), True, True, 0)
        adjust = Gtk.Adjustment(value=self.percent, lower=50, upper=max_scale(self.area),
                                step_increment=1, page_increment=25)
        spin = Gtk.SpinButton(adjustment=adjust, digits=0, numeric=True)
        spin.set_activates_default(True)
        row.pack_start(spin, False, False, 0)
        row.pack_start(Gtk.Label(label='%'), False, False, 0)
        slider = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adjust)
        slider.set_draw_value(False)
        slider.set_size_request(310, -1)
        box.pack_start(row, False, False, 0)
        box.pack_start(slider, False, False, 0)
        original, anchor = self.percent, self.relative_position()
        adjust.connect('value-changed', lambda a: self.rescale(a.get_value(), anchor))
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            spin.update()
            self.change('scale', round(adjust.get_value()))
        else:
            self.rescale(original, anchor)
        dialog.destroy()

    def build_menu(self):
        menu = self.menu = Gtk.Menu()
        def add(title, fn=None, checked=None, parent=menu):
            if checked is None:
                item = Gtk.MenuItem(label=title)
                if fn:
                    item.connect('activate', lambda *_: fn())
            else:
                item = Gtk.CheckMenuItem(label=title)
                item.set_active(checked)
                item.connect('toggled', lambda it: fn(it.get_active()))
            parent.append(item)
            return item
        def toggle(title, key):
            add(title, lambda v: self.change(key, v), self.cfg[key])
        if self.player.pipeline:
            add('跳过这一遍', self.skip)
            if self.player.pending:
                add('停止并清空队列', self.cancel)
        else:
            add('播放一次', lambda: self.event(PREVIEW))
        characters = Gtk.Menu()
        add(f'桌宠角色 · {NAMES.get(self.character, "栗栗")}').set_submenu(characters)
        for key, label in NAMES.items():
            item = add(label, lambda k=key: self.change('file', k), parent=characters)
            item.set_sensitive(self.character != key)
        if not self.character:
            toggle('显示自选视频小窗', 'film')
        toggle('静音', 'muted')
        sizes = Gtk.Menu()
        add(f'桌宠大小 · {self.percent}%').set_submenu(sizes)
        add('自定义比例…', self.size_dialog, parent=sizes)
        sizes.append(Gtk.SeparatorMenuItem())
        maximum = max_scale(self.area)
        for pct in (50,75,100,125,150,200,300,400):
            if pct < maximum:
                name = '原大小 · 100%' if pct == 100 else f'{pct}%'
                add(name, lambda n=pct: self.change('scale', n), parent=sizes)
        sizes.append(Gtk.SeparatorMenuItem())
        half = half_height(self.area)
        add(f'半屏高 · {half}%', lambda: self.change('scale', half), parent=sizes)
        add(f'当前屏幕最大 · {maximum}%', lambda: self.change('scale', maximum), parent=sizes)
        volume = Gtk.Menu()
        add(f"音量 · {self.cfg['volume']}%").set_submenu(volume)
        for amount in [5, 15, 30, 50, 75, 100]:
            add(f'{amount}%', lambda n=amount: self.change('volume', n), parent=volume)
        menu.append(Gtk.SeparatorMenuItem())
        toggle('显示任务气泡', 'bubble')
        toggle('Codex 完成提醒', 'codex')
        toggle('Antigravity 完成提醒', 'antigravity')
        add('登录时启动', self.login, AUTOSTART.exists())
        menu.append(Gtk.SeparatorMenuItem())
        add('选择本地视频…', self.choose)
        add('回到主屏右下角', self.home)
        add('退出桌宠', self.close)
        return menu

    def show_menu(self, e):
        menu = self.build_menu()
        menu.show_all()
        menu.popup_at_pointer(e)

    def home(self):
        self.change('position', None)
        self.position()

    def close(self):
        self.cancel()
        self.quit_app()
        return True

    def status(self):
        p = self.player
        return json.dumps(dict(pid=os.getpid(), state='playing' if p.pipeline else 'idle',
            pet=self.pet.get_visible(), position=self.xy, pip=self.film.get_visible(),
            scale=self.percent, size=self.size, max_scale=max_scale(self.area),
            bubble=self.bubble.get_mapped(), has_task=bool(p.notice and p.notice.has_task),
            has_result=bool(p.notice and p.notice.has_result),
            mascot=NAMES.get(self.character, '栗栗'), displayed=self.displayed,
            alpha=bool(self.character and self.last_sprite and self.last_sprite.get_has_alpha()),
            source=p.source, plays=p.plays, ended=p.ended, skipped=p.skipped,
            elapsed=round(p.elapsed, 3), duration=round(p.duration, 3), frames=p.frames,
            queued=len(p.pending), volume=self.volume(), error=p.error,
            notifications=bool(self.events.registered and self.events.shell),
            quiet=self.events.quiet(), codex_logs=len(self.events.codex.files)), ensure_ascii=False)


def main():
    GLib.set_prgname('finish-pet')
    GLib.set_application_name('噜噜与噜妹 · 完成提醒')
    app = Gio.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    companion = None
    def command(application, cmd):
        nonlocal companion
        args = cmd.get_arguments()[1:]
        action = args[0] if args else '--show'
        if action not in ('--show', '--preview', '--stop', '--quit', '--status', '--home',
                          '--lulu', '--lumei'):
            return 2
        if not companion:
            if action in ('--stop', '--quit', '--status'):
                print('{"state":"offline"}', flush=True)
                return 1
            application.hold()
            companion = Companion(application.quit)
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, companion.close)
        if action == '--status':
            cmd.do_print_literal(cmd, companion.status() + '\n')
        elif action == '--preview':
            companion.event(PREVIEW)
        elif action == '--quit':
            companion.close()
        elif action == '--stop':
            companion.cancel()
        elif action == '--home':
            companion.home()
        elif action in ('--lulu', '--lumei'):
            if action[2:] != companion.character:
                companion.change('file', action[2:])
        elif cmd.get_is_remote():
            companion.pet.get_window().raise_()
        return 0
    app.connect('command-line', command)
    return app.run(sys.argv)


if __name__ == '__main__':
    sys.exit(main())

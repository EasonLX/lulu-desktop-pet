"""Run with /usr/bin/python3 -m unittest -v after installing the local movie."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from events import (AG, CODEX, CodexBanners, CodexTail, Notice, antigravity, antigravity_notice,
                    codex_task)
from player import LEGACY_DEFAULT, MOVIES, check_file

DISPATCH = (b'2026-12-12T01:00:00.000Z info [desktop-notifications] show notification '
            b'actionCount=0 kind=turn-complete notificationId=turn-["test","one"]\n')


class Events(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        today = self.root / datetime.now(timezone.utc).strftime('%Y/%m/%d')
        today.mkdir(parents=True)
        self.path = today / 'codex-desktop-test.log'
        self.path.write_bytes(DISPATCH)
        self.reader = CodexTail(self.root)

    def append(self, data):
        with self.path.open('ab') as f:
            f.write(data)

    def test_no_history_permission_or_forward(self):
        self.assertEqual(self.reader.read(), 0)
        for other in [b'permission', b'question', b'agent-message']:
            self.append(DISPATCH.replace(b'turn-complete', other))
        self.append(DISPATCH.replace(b'actionCount=0', b'conversationId=test'))
        self.append(DISPATCH.replace(b'show notification', b'forward show'))
        self.assertEqual(self.reader.read(), 0)

    def test_partial_and_repeat(self):
        self.append(DISPATCH[:100])
        self.assertEqual(self.reader.read(), 0)
        self.append(DISPATCH[100:])
        self.assertEqual(self.reader.read(), 1)
        self.append(DISPATCH)
        self.assertEqual(self.reader.read(), 0)

    def test_rotation_and_truncation(self):
        self.append(DISPATCH)
        self.assertEqual(self.reader.read(), 1)
        self.path.rename(self.path.with_name('codex-desktop-old.log'))
        self.path.write_bytes(DISPATCH.replace(b'one', b'two'))
        self.assertEqual(self.reader.read(), 1)
        self.path.write_bytes(b'')
        self.assertEqual(self.reader.read(), 0)
        self.append(DISPATCH.replace(b'one', b'three'))
        self.assertEqual(self.reader.read(), 1)

    def test_antigravity(self):
        for title in (AG, 'dev: Antigravity'):
            self.assertTrue(antigravity([title, 'Agent finished']))
            self.assertTrue(antigravity([title, 'Agent finished: 任务名']))
        for labels in ([], [AG], ['Other', 'Agent finished'], [AG, 'Agent finished?'],
                       [AG, 'Requesting your permission in Terminal:'],
                       [AG, 'Please check Agent finished'], [AG, 'Agent needs input']):
            self.assertFalse(antigravity(labels))
            self.assertIsNone(antigravity_notice(labels))
        for title, body in [(AG, 'Agent finished'),
                            ('dev: Antigravity', 'Agent finished：**任务名**\n已生成 [报告](file:///a)'),
                            (AG, 'Agent finished:  缩放   设置  ')]:
            self.assertEqual(antigravity_notice([title,body]), Notice(AG, title, body))

    def test_codex_task_name(self):
        path = self.root / 'state.sqlite'
        dispatch = b'turn-["account","user","local","thread","turn"]'
        self.assertEqual(codex_task(dispatch, path), '')
        self.assertFalse(path.exists())
        db = sqlite3.connect(path)
        with db:
            db.execute('CREATE TABLE threads(id TEXT PRIMARY KEY, name TEXT, title TEXT)')
            db.execute("INSERT INTO threads VALUES ('thread','气泡测试','不应读取的第一条消息')")
            db.execute("INSERT INTO threads VALUES ('blank',NULL,'不应回退到长标题')")
        db.close()
        self.assertEqual(codex_task(dispatch, path), '气泡测试')
        for data in (dispatch.replace(b'local', b'remote'), dispatch.replace(b'thread', b'blank'),
                     dispatch.replace(b'thread', b'other'), b'turn-[]', b'not-json'):
            self.assertEqual(codex_task(data, path), '')

    def test_codex_banner_match(self):
        queue = CodexBanners()
        first, second = Notice(CODEX, '测试'), Notice(CODEX, '测试')
        queue.expect(first)
        for title, body in [('不同任务','摘要'), ('测试','Requesting your permission'),
                            ('测试','Your assistant has a question'), ('测试','')]:
            self.assertFalse(queue.match(title,body))
        self.assertFalse(first.body)
        self.assertTrue(queue.match('测试', '**尚未完成**\n还差 2 项。'))
        self.assertEqual(first.body, '**尚未完成**\n还差 2 项。')
        queue.expect(second)
        self.assertFalse(queue.match('测试','重名不应配对'))
        self.assertFalse(second.body)
        with patch('events.time.monotonic', return_value=time.monotonic()+13):
            self.assertFalse(queue.match('测试', '超时'))
        self.assertFalse(queue.waiting)

    def test_exact_banner_capture(self):
        from speech import Speech
        title = '测试  原文'
        for body in ['ChatGPT finished a turn.', 'Turn complete', title,
                     ' **未完成**  A   B\n\x60状态\x60\t[详情](file:///a) <b>原文</b>\n' + '全文'*600 + '。']:
            queue = CodexBanners()
            notice = Notice(CODEX, '测试 原文')
            queue.expect(notice)
            self.assertTrue(queue.match(title, body))
            self.assertEqual((notice.title, notice.body), (title, body))
            ag_body = 'Agent finished: ' + body
            balloon = Speech(AG, AG, ag_body)
            self.assertEqual(balloon.title.get_text(), AG)
            self.assertEqual(balloon.body.get_text(), ag_body)
            self.assertFalse(balloon.title.is_ellipsized())
            self.assertFalse(balloon.body.is_ellipsized())

    def test_codex_summary(self):
        from types import SimpleNamespace
        from speech import Speech
        area = SimpleNamespace(x=0, y=0, width=1850, height=1080)
        examples = [
            ('已完成。', '已完成。'),
            ('**完成** [报告](file:///a) 已保存。', '完成 报告 已保存。'),
            ('接口改动完成。'+'已完成样式调整。'*30+'发布失败，需要你重新登录。', '发布失败，需要你重新登录。'),
            ('Build complete. '+'Tests passed. '*24+'Deployment blocked. Please log in.', 'Please log in.'),
            ('实现了角色切换。全部 12 项测试通过。'+'后续详情。'*50, '全部 12 项测试通过。'),
            ('信息'*500, '…'),
        ]
        for raw, expected in examples:
            with self.subTest(expected=expected):
                balloon = Speech(CODEX, '任务'*90, raw)
                balloon.place(area, 1200,840,120,128)
                self.assertIn(expected, balloon.body.get_text())
                self.assertLessEqual(balloon.title.get_line_count(), 2)
                self.assertLessEqual(balloon.body.get_line_count(), 3)
                self.assertLessEqual(len(balloon.body.get_text()), 116)
                self.assertEqual(balloon.overflow, 0)
                self.assertEqual(balloon.content[2], raw)

    def test_speech_edges(self):
        from speech import Speech
        from types import SimpleNamespace
        area = SimpleNamespace(x=1920, y=27, width=1850, height=1053)
        for task, detail in [(AG, 'Agent finished'), ('界' * 500, '检查' * 250)]:
            balloon = Speech(AG, task, detail)
            self.assertFalse(balloon.title.is_ellipsized())
            self.assertFalse(balloon.body.is_ellipsized())
            self.assertEqual(balloon.title.get_text(), task)
            self.assertEqual(balloon.body.get_text(), detail)
            for rect, tail in [((1920,27,60,64), 'top'), ((3650,952,120,128), 'bottom'),
                               ((1920,27,925,986), 'left'), ((2845,27,925,986), 'right')]:
                x,y = balloon.place(area, *rect)
                self.assertEqual(balloon.tail, tail)
                self.assertGreaterEqual(x, area.x)
                self.assertGreaterEqual(y, area.y)
                self.assertLessEqual(x+balloon.size[0], area.x+area.width)
                self.assertLessEqual(y+balloon.size[1], area.y+area.height)
            self.assertGreater(balloon.w, 306)
            if task != AG:
                self.assertGreater(balloon.title.get_line_count(), 2)
                self.assertGreater(balloon.body.get_line_count(), 3)
                self.assertGreater(balloon.overflow, 0)
                self.assertFalse(balloon.advance(0))
                self.assertTrue(balloon.advance(.5))
                self.assertGreater(balloon.scroll, 0)
                self.assertTrue(balloon.advance(1))
                self.assertEqual(balloon.scroll, balloon.overflow)
                self.assertLessEqual(balloon.body_y + balloon.body.get_pixel_size()[1] -
                                     balloon.scroll, balloon.h - 12)
            else:
                self.assertFalse(balloon.advance(.5))

    def test_unusable_media(self):
        with self.assertRaises(ValueError):
            check_file(self.path)

    def test_session(self):
        # A real GTK + GStreamer instance. The event source and settings are
        # isolated, so we never write to Codex or the installed preferences.
        import app
        from gi.repository import GLib
        with patch.object(app, 'CONFIG', self.root / 'settings.json'), \
             patch.object(app, 'AUTOSTART', self.root / 'login.desktop'):
            c = app.Companion(lambda: None)
            c.pet.props.opacity = c.bubble.props.opacity = 0
            c.pet.get_window().set_pass_through(True)
            self.addCleanup(c.cancel)
            c.events.codex = self.reader
            c.cfg['muted'] = True
            self.assertTrue(c.pet.get_visible())
            self.assertFalse(c.events.quiet(), '需要未锁定且允许横幅的 GNOME 会话')
            self.assertEqual(c.character, 'lulu')
            self.assertAlmostEqual(check_file(MOVIES['lulu']), 17.042, places=2)
            # Exercise custom video mode using a local alias for the bundled movie.
            other = self.root / 'custom.mov'
            other.symlink_to(MOVIES['lulu'])
            c.change('file', str(other))
            c.change('film', True)
            c.film.props.opacity = 0  # keep the temporary test playback off the user's screen
            with patch('events.codex_task', return_value='气泡测试'):
                self.append(DISPATCH + DISPATCH)
                self.until(lambda: c.film.get_mapped() and c.player.frames > 4)
            self.assertFalse(c.bubble.get_mapped())
            self.assertIsNone(c.speech)
            body = '这次通知里的  **原文**\n' + '保留摘要。'*28
            self.assertTrue(c.events.codex_banners.match('气泡测试', body))
            self.until(lambda: c.bubble.get_mapped())
            self.assertEqual(c.speech.content, (CODEX, '气泡测试', body))
            self.assertEqual(c.speech.body.get_text(), '这次通知里的 原文 保留摘要。')
            self.assertLessEqual(c.speech.body.get_line_count(), 3)
            self.assertFalse(c.bubble.get_accept_focus())
            self.assertTrue(c.bubble.get_window().get_pass_through())
            self.assertNotIn('气泡测试', c.status())
            self.assertNotIn('摘要', c.status())
            self.assertEqual(c.player.source, CODEX)
            self.assertEqual(c.player.plays, 1)
            self.assertFalse(c.player.pending)
            self.assertEqual(c.player.pipeline.get_property('volume'), 0)
            self.assertTrue(c.pet.get_mapped())
            self.assertFalse(c.pet.get_accept_focus())
            self.assertFalse(c.film.get_accept_focus())
            self.assertGreater(c.film.get_size()[0], 320)
            self.assertLess(c.film.get_position()[0], c.pet.get_position()[0])
            self.assertTrue(c.player.frame.get_width() > 300)
            c.event(antigravity_notice([AG, 'Agent finished: 排队的另一项任务']))
            self.assertEqual(list(c.player.pending), [Notice(AG, AG, 'Agent finished: 排队的另一项任务')])
            self.assertEqual(c.speech.content[1], '气泡测试')
            self.assertEqual(c.player.plays, 1)
            c.skip()
            self.until(lambda: c.film.get_mapped() and c.player.frames > 4)
            self.assertEqual(c.player.source, AG)
            self.assertEqual(c.speech.content, (AG, AG, 'Agent finished: 排队的另一项任务'))
            self.assertEqual(c.player.plays, 2)
            self.assertEqual(c.player.skipped, 1)
            choices = {i.get_label(): i for i in c.build_menu().get_children()}
            choices['显示任务气泡'].activate()
            self.assertFalse(c.bubble.get_visible())
            choices['显示任务气泡'].activate()
            self.assertTrue(c.bubble.get_visible())
            self.assertNotIn('排队的另一项任务', app.CONFIG.read_text())
            choices['显示自选视频小窗'].activate()
            self.assertFalse(c.film.get_visible())
            self.assertTrue(c.player.pipeline)
            choices['登录时启动'].activate()
            self.assertEqual(app.AUTOSTART.read_bytes(), app.LAUNCHER.read_bytes())
            choices['登录时启动'].activate()
            self.assertFalse(app.AUTOSTART.exists())
            c.event(CODEX)
            c.events._screen(None, None, 'ActiveChanged', GLib.Variant('(b)', (True,)))
            self.assertFalse(c.player.pipeline)
            self.assertFalse(c.player.pending)
            self.assertFalse(c.bubble.get_visible())
            self.assertIsNone(c.speech)
            c.event(AG)
            self.assertFalse(c.player.pipeline)
            c.events._screen(None, None, 'ActiveChanged', GLib.Variant('(b)', (False,)))
            c.change('codex', False)
            c.event(CODEX)
            self.assertEqual(c.player.plays, 2)
            # Returning to LULU must never map the film, even on an old config.
            mapped = []
            c.film.connect('map', lambda *_: mapped.append(True))
            c.change('codex', True)
            c.change('film', True)
            self.pick_character(c, '噜噜')
            self.assertEqual(c.character, 'lulu')
            self.until(lambda: c.last_sprite in c.idle)
            self.assertTrue(c.last_sprite.get_has_alpha())
            with patch('events.codex_task', return_value='缩放测试'):
                self.append(DISPATCH.replace(b'one', b'lulu'))
                self.until(lambda: c.displayed >= 5)
            self.assertFalse(c.bubble.get_visible())
            self.assertTrue(c.events.codex_banners.match('缩放测试', 'Turn complete'))
            self.until(lambda: c.bubble.get_mapped())
            self.assertEqual(c.speech.body.get_text(), 'Turn complete')
            self.assertEqual(c.player.source, CODEX)
            self.assertEqual(c.player.plays, 3)
            self.assertTrue(c.player.frame.get_has_alpha())
            self.assertEqual(c.player.frame.get_width(), 608)
            self.assertEqual(c.player.frame.get_pixels()[3], 0)
            self.assertNotIn(c.last_sprite, c.idle)
            initial = bytes(c.sprite_surface.get_data())
            self.until(lambda: c.displayed >= 12)
            self.assertNotEqual(initial, bytes(c.sprite_surface.get_data()))
            self.assertEqual(initial[3], 0)
            self.assertGreater(initial[3::4].count(255), 2000)
            self.exercise_sizes(c)
            c.skip()
            self.until(lambda: c.last_sprite in c.idle)
            self.assertFalse(c.film.get_visible())
            self.assertFalse(c.bubble.get_visible())
            c.event(app.PREVIEW)
            self.until(lambda: c.player.frames > 1)
            self.assertFalse(c.bubble.get_visible())
            c.skip()
            previous = c.idle[0].get_pixels()
            position = c.xy.copy()
            self.pick_character(c, '噜妹')
            self.until(lambda: c.last_sprite in c.idle)
            self.assertNotEqual(previous, c.idle[0].get_pixels())
            self.assertEqual(c.character, 'lumei')
            self.assertEqual(app.settings()['file'], 'lumei')
            self.assertEqual(c.xy, position)
            self.assertAlmostEqual(check_file(MOVIES['lumei']), 17.042, places=2)
            c.event(antigravity_notice([AG, 'Agent finished: 透明舞蹈']))
            self.until(lambda: c.displayed >= 5)
            self.assertEqual(c.player.pipeline.get_property('current-uri'), MOVIES['lumei'].as_uri())
            self.assertTrue(c.player.frame.get_has_alpha())
            self.assertEqual(c.player.frame.get_pixels()[3], 0)
            self.assertEqual(c.speech.body.get_text(), 'Agent finished: 透明舞蹈')
            self.assertTrue(c.bubble.get_mapped())
            self.pick_character(c, '噜噜')
            self.assertFalse(c.player.pipeline)
            self.assertFalse(c.bubble.get_visible())
            self.assertEqual(c.idle[0].get_pixels(), previous)
            self.assertEqual(mapped, [])
            c.place(-100, -200)
            self.assertGreaterEqual(min(c.xy), 0)
            c.change('position', c.xy)
            self.assertEqual(c.xy, app.settings()['position'])
            c.pet.destroy()
            c.film.destroy()
            c.bubble.destroy()

    def pick_character(self, c, name):
        menu = next(i for i in c.build_menu().get_children()
                    if i.get_label().startswith('桌宠角色')).get_submenu()
        item = next(i for i in menu.get_children() if i.get_label() == name)
        self.assertTrue(item.get_sensitive())
        item.activate()

    def test_settings_upgrade(self):
        import app, json
        with patch.object(app, 'CONFIG', self.root / 'settings.json'):
            app.CONFIG.write_text(json.dumps(dict(file=str(LEGACY_DEFAULT), volume=5, scale=175)))
            restored = app.settings()
            self.assertEqual(restored['file'], 'lulu')
            self.assertEqual(restored['scale'], 175)
            self.assertEqual(restored['volume'], 5)

    def exercise_sizes(self, c):
        import app
        from types import SimpleNamespace
        from windows import dimensions, max_scale, half_height
        from gi.repository import Gdk, Gtk, GLib

        def menu_item(prefix):
            menu = next(i for i in c.build_menu().get_children()
                        if i.get_label().startswith('桌宠大小')).get_submenu()
            return next(i for i in menu.get_children() if (i.get_label() or '').startswith(prefix))

        def check(pct):
            self.assertEqual(c.percent, pct)
            self.assertEqual(c.size, dimensions(pct))
            self.assertEqual(app.settings()['scale'], pct)
            self.assertEqual(app.settings()['position'], c.xy)
            self.until(lambda: not c.align_timer and tuple(c.pet.get_size()) == c.size and
                       tuple(c.pet.get_position()) == tuple(c.xy) and
                       tuple(c.bubble.get_position()) == c.speech.xy and
                       tuple(c.bubble.get_size()) == c.speech.size)
            for win in (c.pet, c.bubble):
                self.assertTrue(win.get_mapped())
                x, y = win.get_position()
                w, h = win.get_size()
                self.assertGreaterEqual(x, c.area.x)
                self.assertGreaterEqual(y, c.area.y)
                self.assertLessEqual(x+w, c.area.x+c.area.width)
                self.assertLessEqual(y+h, c.area.y+c.area.height)
            self.assertFalse(c.film.get_visible())

        for i in range(c.desktop.get_n_monitors()):
            area = c.desktop.get_monitor(i).get_workarea()
            start = SimpleNamespace(button=1, type=Gdk.EventType.BUTTON_PRESS,
                                    x_root=c.xy[0]+60, y_root=c.xy[1]+64)
            target = SimpleNamespace(x_root=area.x+area.width-60, y_root=area.y+area.height-64,
                                     state=Gdk.ModifierType.BUTTON1_MASK)
            c.press(c.pet, start)
            c.motion(c.pet, target)
            c.release(c.pet, target)
            self.assertEqual(c.area.x, area.x)
            self.assertEqual(c.xy, [area.x+area.width-120, area.y+area.height-128])
            for item, pct in [('50%', 50), ('150%', 150), ('半屏高', half_height(area)),
                              ('当前屏幕最大', max_scale(area)), ('原大小', 100)]:
                with self.subTest(monitor=i, scale=item):
                    menu_item(item).activate()
                    check(pct)
                    if item == '半屏高':
                        self.assertAlmostEqual(c.size[0]*500/608, area.height/2, delta=2)

        for response, target, expected in ((Gtk.ResponseType.OK, 163, 163),
                                            (Gtk.ResponseType.CANCEL, 72, 163)):
            observed = []
            def adjust():
                dialog = next(w for w in Gtk.Window.list_toplevels()
                              if isinstance(w, Gtk.Dialog) and w.get_title() == '桌宠大小')
                try:
                    box = dialog.get_content_area()
                    spin = next(s for s in box.get_children()[0].get_children()
                                if isinstance(s, Gtk.SpinButton))
                    slider = next(s for s in box.get_children() if isinstance(s, Gtk.Scale))
                    slider.set_value(215)
                    observed.append(c.percent)
                    spin.set_value(target)
                    observed.append(c.percent)
                finally:
                    dialog.response(response)
                return False
            GLib.idle_add(adjust)
            menu_item('自定义比例').activate()
            self.assertEqual(observed, [215, target])
            check(expected)
        saved = app.settings()
        c.home()
        c.cfg = saved
        c.position()
        self.assertEqual(c.xy, saved['position'])
        c.change('position', c.xy)
        check(163)
        menu_item('原大小').activate()
        check(100)

    def until(self, condition):
        from gi.repository import GLib
        context = GLib.MainContext.default()
        deadline = time.monotonic() + 5
        while not condition() and time.monotonic() < deadline:
            context.iteration(False)
            time.sleep(.002)
        self.assertTrue(condition())


if __name__ == '__main__':
    unittest.main()

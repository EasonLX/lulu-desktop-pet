"""Only local desktop events. No network service or changes to either app."""
import hashlib
import json
import re
import sqlite3
import time
import weakref
from collections import deque
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path

import gi
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi, GLib, Gio


LOGS = Path.home() / '.local/state/codex/logs'
STATE = Path.home() / '.codex/state_5.sqlite'
CODEX = 'Codex'
AG = 'Antigravity'
# A turn can also log "received", "forward show", renderer "show" and clicks.
# Only the main process dispatch has actionCount and the concrete notification ID.
DISPATCH = re.compile(
    rb'^\S+ info \[desktop-notifications\] show notification actionCount=\d+ '
    rb'kind=turn-complete notificationId=(turn-[^\r\n]+)$'
)


@dataclass
class Notice:
    source: str
    title: str = ''
    body: str = ''

    @property
    def has_task(self):
        if self.source == AG:
            return bool(re.match(r'^Agent finished[:：]\s*\S', self.body.strip()))
        return bool(self.title and self.body)

    @property
    def has_result(self):
        if self.source == AG:
            return bool(self.body.partition('\n')[2].strip())
        return bool(self.body)


def codex_task(dispatch, database=STATE):
    # The local desktop app sends turn-[account,user,host,thread,turn].
    # "title" can contain the user's full first message. Only read the short name.
    try:
        parts = json.loads(dispatch.removeprefix(b'turn-'))
        if (not isinstance(parts, list) or len(parts) != 5 or parts[2] != 'local'
                or not isinstance(parts[3], str) or not parts[3]):
            return ''
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=.04)) as db:
            row = db.execute('SELECT name FROM threads WHERE id=?', (parts[3],)).fetchone()
        return row[0] if row and isinstance(row[0], str) else ''
    except (ValueError, sqlite3.Error, RecursionError):
        return ''


class CodexBanners:
    """Attach a result only to a recent, uniquely matching desktop dispatch."""
    def __init__(self):
        self.waiting = deque(maxlen=16)

    def expect(self, notice):
        if notice.title:
            self.waiting.append((time.monotonic(), weakref.ref(notice)))

    def match(self, title, body):
        now = time.monotonic()
        while self.waiting and now - self.waiting[0][0] > 12:
            self.waiting.popleft()
        # Only compare normalized keys. Display both GNOME labels verbatim.
        key = ' '.join(title.split())
        matched = [n for _, ref in self.waiting if (n := ref()) and ' '.join(n.title.split()) == key]
        if not key or len(matched) != 1 or matched[0].body:
            return False
        if not body.strip() or body.lstrip().startswith(('Your assistant has a question',
                                                     'Requesting your permission', 'Approval required')):
            return False
        matched[0].title, matched[0].body = title, body
        return True


def antigravity(labels):
    if len(labels) < 2:
        return False
    title, body = (s.strip() for s in labels[:2])
    # Remote windows may prefix the original title with a host label.
    return (title.rsplit(': ', 1)[-1] == AG and
            re.match(r'^Agent finished(?:$|[:：])', body) is not None)


def antigravity_notice(labels):
    if not antigravity(labels):
        return None
    return Notice(AG, labels[0], labels[1])


class CodexTail:
    """Follow new dispatches only, including file rotation and the UTC day change."""
    def __init__(self, root=LOGS):
        self.root = root
        self.files = {}
        self.seen = deque(maxlen=256)
        self.read(initial=True)

    def read(self, initial=False, on_dispatch=None):
        now = datetime.now(timezone.utc)
        active = {}
        signals = 0
        for day in [now - timedelta(days=1), now]:
            for path in (self.root / day.strftime('%Y/%m/%d')).glob('codex-desktop-*.log'):
                try:
                    stat = path.stat()
                    key = stat.st_dev, stat.st_ino
                    pos, partial = self.files.get(key, (0, b''))
                    if initial or stat.st_size == pos:
                        active[key] = (stat.st_size, partial)
                        continue
                    if stat.st_size < pos:
                        pos, partial = 0, b''
                    with path.open('rb') as src:
                        src.seek(max(pos, stat.st_size - 262144))
                        lines = (partial + src.read(262144)).split(b'\n')
                        active[key] = (src.tell(), lines.pop()[-4096:])
                except OSError:
                    continue
                for line in lines:
                    match = DISPATCH.match(line)
                    if match:
                        fingerprint = hashlib.sha256(match[1]).digest()
                        if fingerprint not in self.seen:
                            self.seen.append(fingerprint)
                            signals += 1
                            if on_dispatch:
                                on_dispatch(match[1])
        self.files = active
        return signals


class DesktopEvents:
    def __init__(self, on_event, on_quiet):
        self.on_event = on_event
        self.on_quiet = on_quiet
        self.codex = CodexTail()
        self.codex_banners = CodexBanners()
        self.banners = Gio.Settings.new('org.gnome.desktop.notifications')
        self.banners.connect('changed::show-banners', self._check_quiet)
        self.lock = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
            'org.gnome.ScreenSaver', '/org/gnome/ScreenSaver', 'org.gnome.ScreenSaver', None)
        self.locked = False
        self.lock.connect('g-signal', self._screen)
        if self.lock.get_name_owner():
            try:
                self.locked = self.lock.call_sync('GetActive', None, 0, 1000, None).unpack()[0]
            except GLib.Error:
                self.locked = True
        self.shell = None
        self.paths = deque(maxlen=64)
        self.listener = Atspi.EventListener.new(self._showing, None)
        self.registered = self.listener.register('object:state-changed:showing')
        self._bind_shell()
        GLib.timeout_add_seconds(20, self._bind_shell)
        GLib.timeout_add(600, self._scan)

    def _check_quiet(self, *_):
        if self.quiet():
            self.codex_banners.waiting.clear()
            self.on_quiet()

    def _screen(self, proxy, sender, name, params):
        if name == 'ActiveChanged':
            self.locked = params.unpack()[0]
            self._check_quiet()

    def quiet(self):
        return self.locked or not self.banners.get_boolean('show-banners')

    def _scan(self):
        self.codex.read(on_dispatch=None if self.quiet() else self._dispatch)
        return True

    def _dispatch(self, dispatch):
        apps = self.banners.get_strv('application-children')
        source = next((a for a in ('chatgpt', 'codex') if a in apps), None)
        if source:
            settings = Gio.Settings.new_with_path(
                'org.gnome.desktop.notifications.application',
                f'/org/gnome/desktop/notifications/application/{source}/')
            if not settings.get_boolean('enable') or not settings.get_boolean('show-banners'):
                return
        notice = Notice(CODEX, codex_task(dispatch))
        self.codex_banners.expect(notice)
        self.on_event(notice)

    def _bind_shell(self):
        try:
            if self.shell and not self.shell.get_state_set().contains(Atspi.StateType.DEFUNCT):
                return True
            desktop = Atspi.get_desktop(0)
            for index in range(desktop.get_child_count()):
                app = desktop.get_child_at_index(index)
                if app and app.get_name() == 'gnome-shell':
                    self.shell = app
                    break
        except GLib.Error:
            self.shell = None
        return True

    def _showing(self, event, _data):
        # Filter on the Shell connection before looking at roles or label text.
        if not self.shell or not event.detail1 or self.quiet():
            return
        obj = event.source
        try:
            if obj.app.bus_name != self.shell.app.bus_name:
                return
            if obj.get_role() != Atspi.Role.NOTIFICATION or obj.path in self.paths:
                return
            self.paths.append(obj.path)
            GLib.timeout_add(130, self._banner, obj)
        except (GLib.Error, AttributeError):
            return  # short-lived Shell actors can disappear during a transition

    def _banner(self, obj, retry=True):
        try:
            if self.quiet() or not obj.get_state_set().contains(Atspi.StateType.SHOWING):
                return False
            # On Shell 42 the live banner is alone in the notification container.
            # Calendar history is a separate list, never replay its rows.
            parent = obj.get_parent()
            if (parent.get_child_count() != 1 or
                    parent.get_parent().get_child_count() != 1 or
                    parent.get_parent().get_parent().get_parent().get_role() != Atspi.Role.WINDOW):
                return False
            labels = []
            def walk(node, depth):
                if not node or depth > 8 or len(labels) >= 2:
                    return
                if node.get_role() == Atspi.Role.LABEL:
                    labels.append(node.get_name() or '')
                    return
                for i in range(min(8, node.get_child_count())):
                    walk(node.get_child_at_index(i), depth + 1)
            walk(obj, 0)
            notice = antigravity_notice(labels)
            if notice:
                if retry:
                    self.on_event(notice)
            elif len(labels) >= 2:
                # The banner can arrive before the next log poll. Retry with
                # the same visible actor, never cache arbitrary notification text.
                self._scan()
                if not self.codex_banners.match(*labels[:2]) and retry:
                    GLib.timeout_add(650, self._banner, obj, False)
        except (GLib.Error, AttributeError):
            pass
        return False

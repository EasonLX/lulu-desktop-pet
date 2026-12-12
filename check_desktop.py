"""Exercise the installed desktop player via temporary GNOME notification banners."""
import argparse
import dbus
import json
import subprocess
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--no-film', action='store_true', help='确认只显示桌宠，不弹原片小窗')
parser.add_argument('--custom', action='store_true', help='验证自选影片与原有桌宠')
args = parser.parse_args()
expect_film = args.custom and not args.no_film
cmd = str(Path.home() / '.local/bin/finish-pet')
notices = dbus.Interface(dbus.SessionBus().get_object(
    'org.freedesktop.Notifications', '/org/freedesktop/Notifications'),
    'org.freedesktop.Notifications')


def status():
    data = json.loads(subprocess.check_output([cmd, '--status']))
    print(data, flush=True)
    return data


def banner(title, body):
    nid = notices.Notify('Antigravity', 0, '', title, body, [],
                         {'transient': dbus.Boolean(True)}, 1500)
    try:
        time.sleep(1.35)
    finally:
        notices.CloseNotification(nid)
    time.sleep(.55)


start = status()
assert start['state'] == 'idle' and start['notifications'] and not start['quiet']
assert not start['bubble'] and not start['has_task']
banner('Antigravity', 'Requesting your permission in Terminal: 桌宠过滤测试')
assert status()['plays'] == start['plays']
t = time.monotonic()
banner('Antigravity', 'Agent finished: 噜噜联动测试')
first = status()
assert first['state'] == 'playing' and first['source'] == 'Antigravity'
assert first['bubble'] and first['has_task'] and not first['has_result']
assert first['pip'] == expect_film and first['frames'] > 0 and first['volume'] > 0
assert first['pet'] and first['position'] == start['position']
assert first['plays'] == start['plays'] + 1 and first['queued'] == 0
if not args.custom:
    assert first['mascot'] in ('噜噜','噜妹') and first['mascot'] == start['mascot']
    assert first['alpha'] and first['displayed'] > 0
time.sleep(7)
mid = status()
assert mid['bubble'] and mid['has_task'] and mid['scale'] == start['scale']
assert mid['pet'] and mid['pip'] == expect_film and mid['position'] == start['position']
assert mid['elapsed'] > first['elapsed'] + 5 and mid['frames'] > first['frames']
if not args.custom:
    assert mid['alpha'] and mid['displayed'] > first['displayed'] + 90
time.sleep(max(.1, first['duration'] + 1.5 - (time.monotonic() - t)))
end = status()
assert end['pid'] == start['pid'] and end['plays'] == first['plays']
assert end['ended'] == start['ended'] + 1 and not end['error']
assert end['state'] == 'idle' and not end['pip'] and end['pet'] and not end['queued']
assert not end['bubble'] and not end['has_task'] and not end['has_result']
assert abs(end['elapsed'] - first['duration']) < .3
if not args.custom:
    assert end['alpha'] and end['position'] == start['position']
    assert end['displayed'] > mid['displayed']
print('PASS: permission ignored, one notification, one EOS, back to idle. Video window:', expect_film)

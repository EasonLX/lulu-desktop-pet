#!/usr/bin/python3
"""Install only for the current desktop user. The user's media stays local."""
import argparse
import shutil
import subprocess
from pathlib import Path

from app import AUTOSTART, LAUNCHER
from player import MOVIES, check_file

root = Path(__file__).resolve().parent
dest = Path.home() / '.local/share/finish-pet'
parser = argparse.ArgumentParser()
parser.add_argument('--login', action='store_true', help='Enable login startup')
args = parser.parse_args()
launcher = Path.home() / '.local/bin/finish-pet'
if launcher.exists() and 'finish-pet/app.py' not in launcher.read_text():
    raise SystemExit(f'{launcher} 已存在，请检查。')
files = ['app.py', 'player.py', 'events.py', 'windows.py', 'speech.py', 'mascot.py',
         'LICENSE', 'MEDIA.md']
for character, movie in MOVIES.items():
    duration = check_file(movie)
    if abs(duration - 17.042) > .01:
        raise SystemExit(f'{movie.name} 时长异常，请检查素材。')
    print(f'{movie.name}: {duration:.3f}s')
    files.extend([f'{character}/{movie.name}', *(f'{character}/idle-{i}.png' for i in range(4))])
for name in files:
    if not (root / name).is_file():
        raise SystemExit(f'缺少文件 {name}')
for name in files:
    (dest / name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copyfile(root / name, dest / name)
launcher.parent.mkdir(parents=True, exist_ok=True)
launcher.write_text('#!/bin/sh\nexec /usr/bin/python3 "$HOME/.local/share/finish-pet/app.py" "$@"\n')
launcher.chmod(0o755)
LAUNCHER.parent.mkdir(parents=True, exist_ok=True)
LAUNCHER.write_text(f"""[Desktop Entry]
Type=Application
Name=噜噜与噜妹 · 完成提醒
Comment=Codex 和 Antigravity 完成时在桌面跳一遍 Take Me
Keywords=桌宠;水豚;噜噜;噜妹;栗栗;Take Me;Codex;Antigravity;finish-pet;
Icon={dest}/lulu/idle-0.png
Terminal=false
Exec="{launcher}"
Categories=Utility;
StartupNotify=false
Actions=Preview;Lulu;Lumei;Home;Stop;

[Desktop Action Preview]
Name=播放一次
Exec="{launcher}" --preview

[Desktop Action Lulu]
Name=切换到噜噜
Exec="{launcher}" --lulu

[Desktop Action Lumei]
Name=切换到噜妹
Exec="{launcher}" --lumei

[Desktop Action Home]
Name=回到主屏右下角
Exec="{launcher}" --home

[Desktop Action Stop]
Name=停止播放
Exec="{launcher}" --stop
""")
subprocess.run(['/usr/bin/desktop-file-validate', str(LAUNCHER)], check=True)
if args.login or AUTOSTART.exists():
    AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(LAUNCHER, AUTOSTART)
print(LAUNCHER)

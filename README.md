<div align="center">

# 噜噜与噜妹 · Lulu Desktop Pet

**Codex 或 Antigravity 发来完成通知时，让桌宠带着原声跳一遍《Take Me》。**

[快速安装](#快速安装) · [切换角色](#切换角色) · [通知与隐私](#通知与隐私) · [开发与验收](#开发与验收) · [素材说明](MEDIA.md)

![噜噜与噜妹并排演示，分别显示 Codex 和 Antigravity 的示例完成气泡](docs/demo.gif)

<sub>上图为 8 秒无声节选。左右两边分别演示两种选择。运行时只显示一只，任一角色都支持两款应用。</sub>

</div>

## 两种角色

|  | 噜噜 · Lulu | 噜妹 · Lumei |
| --- | --- | --- |
| 造型 | 头顶小橘子，背着小包 | 头戴嫩芽帽，穿粉色连体衣 |
| 完整动作 | [透明 WebP 预览](lulu/preview.webp) | [透明 WebP 预览](lumei/preview.webp) |
| 带原声音轨的素材 | [lulu.mov](lulu/lulu.mov) | [lumei.mov](lumei/lumei.mov) |

平时桌宠安静托腮、偶尔眨眼。完成通知到达时，它直接在桌面上跳舞，气泡显示 **Codex 摘要**或 **Antigravity 原文**。约 17 秒后自动回到待机。透明区域和气泡可点击穿透，不抢键盘焦点。两条任务先后完成时会排队播放。

## 快速安装

已在 **Ubuntu 22.04 · GNOME Shell 42 · X11** 上验证，支持双屏。窗口定位和通知识别依赖这个桌面环境。其他 GNOME 版本、Wayland、Windows 和 macOS 尚未验证。

仓库内含两个角色的透明动画、待机帧和音轨。安装时无需原片、GPU、模型或 API Key。

### 1. 安装系统依赖

```bash
sudo apt install git python3-gi python3-gi-cairo python3-cairo \
  gir1.2-gtk-3.0 gir1.2-atspi-2.0 gir1.2-gstreamer-1.0 \
  gir1.2-gst-plugins-base-1.0 gstreamer1.0-plugins-base \
  gstreamer1.0-plugins-good gstreamer1.0-libav gstreamer1.0-pulseaudio \
  desktop-file-utils fonts-noto-cjk
```

### 2. 安装到当前用户

```bash
git clone --depth 1 https://github.com/EasonLX/lulu-desktop-pet.git
cd lulu-desktop-pet
/usr/bin/python3 install.py
```

### 3. 启动并预览

从应用列表打开「噜噜与噜妹 · 完成提醒」，也可以在终端启动。首次默认为噜噜，初始播放器音量为 15%。

```bash
~/.local/bin/finish-pet
```

默认出现在主屏右下角。**双击角色**可确认透明舞蹈和声音是否正常。手动预览不会生成任务气泡。想在下次登录时自动启动，可右键勾选「登录时启动」，或安装时加 `--login`。

## 切换角色

**右键桌宠 → 桌宠角色 → 噜噜 / 噜妹**。切换后立即显示对应的待机表情，位置、大小和音量保持不变。切换会停止当前播放并清空待播队列。下次打开时记住上次选择。

也可以用命令行切换或直接启动指定角色。已在运行时，命令会发给当前实例。

```bash
~/.local/bin/finish-pet --lumei
~/.local/bin/finish-pet --lulu
```

| 操作 | 效果 |
| --- | --- |
| 拖动 | 跨屏移动，松开后记住位置 |
| 双击 | 播放一次，再双击跳过当前这一遍 |
| 右键 → 桌宠大小 | 选择预设、输入百分比或拖动滑块。最小 50%，原大小 100%，可一键选「半屏高」或当前屏幕上限 |
| 右键 → 显示任务气泡 | 开关横幅文字，关闭后仍可跳舞 |
| 右键 → 音量 / 静音 | 只影响桌宠的播放音量 |
| 右键 → 两款应用的完成提醒 | 分别开启或暂停对应来源 |
| 右键 → 选择本地视频 | 用其他视频时切换为原创水豚栗栗，可选显示视频小窗。切回内置角色后恢复透明舞蹈 |

```bash
~/.local/bin/finish-pet --preview  # 手动预览
~/.local/bin/finish-pet --stop     # 停止播放并清空队列
~/.local/bin/finish-pet --home     # 回到主屏右下角
~/.local/bin/finish-pet --status   # 查看本机状态
~/.local/bin/finish-pet --quit     # 退出
```

## 通知与隐私

请在系统和应用中开启桌面通知。部分客户端只在窗口失焦时发送完成提醒。锁屏或打开系统勿扰后，桌宠会停止播放并清空队列。审批、提问和打开通知历史不会主动触发舞蹈。

- **Codex** 仅跟随 `~/.local/state/codex/logs/YYYY/MM/DD/codex-desktop-*.log` 新增的 `turn-complete` 通知派发记录。按通知 ID 去重，启动时跳过历史。仅终端输出不会触发。对本地会话，按 ID 只读查询 `~/.codex/state_5.sqlite` 里的 `threads.name`，用于匹配 12 秒内的同名横幅。若无法唯一匹配，仍跳舞，气泡不出现。标题匹配无法独立核验同名横幅的发送者。
- **Antigravity** 通过 AT-SPI 读取 GNOME Shell 显示的通知标签。横幅标题需为 Antigravity 或带主机前缀的对应标题，正文以 `Agent finished` 开头。横幅排队期间会等到实际显示才触发。
- **Codex 气泡** 标题最多两行，正文最多三行。短消息保留主要文字，长消息在本机按句摘录，优先挑选含有失败、阻塞或需要操作等关键词的句子。未命中关键词时选前一两句。摘要可能省略细节，完整内容请看原通知或会话。
- **Antigravity 气泡** 保留系统提供的标题和正文，包括 `Agent finished:` 前缀、空格和标点。长文自动换行，超高时滚动。两个来源都只使用系统横幅实际提供的文字，不改动系统横幅。
- 桌宠在本机运行，不启动网络服务，不上传通知或会话内容。通知文字仅用于内存中的匹配、排队和展示，不写入设置或状态输出。共享屏幕时可关闭气泡。

### 没有反应时

先双击测试播放，再执行 `--status`。正常待机时 `state` 为 `idle`，内置角色应显示 `alpha: true`、`pip: false`。若 `quiet` 为真，请检查锁屏或勿扰。若 `notifications` 为假，请检查 GNOME 辅助功能接口。若 `codex_logs` 为 0，请检查桌面端是否生成上述日志。客户端升级可能改变通知格式。

### 更新与停用

更新前先退出桌宠，在本仓库内执行 `git pull --ff-only` 和 `/usr/bin/python3 install.py`，然后重新启动。安装器会保留个人配置与已开启的登录自启。要停用，取消「登录时启动」后点「退出桌宠」。

| 文件 | 用途 |
| --- | --- |
| `~/.local/share/finish-pet/` | 运行代码和角色素材 |
| `~/.config/finish-pet/settings.json` | 当前角色、位置、比例、音量、开关及自选视频路径 |
| `~/.local/bin/finish-pet` | 命令行入口 |
| `~/.local/share/applications/finish-pet.desktop` | 应用菜单入口 |
| `~/.config/autostart/finish-pet.desktop` | 可选的登录启动项 |

## 开发与验收

`events.py` 负责通知识别，`player.py` 使用 GStreamer 同步音画，`windows.py` 绘制透明角色与点击区域，`speech.py` 排版气泡，`app.py` 管理菜单、偏好和单实例控制。

安装后，在已解锁、开启横幅的 GNOME 会话中运行以下命令。

```bash
sudo apt install ffmpeg python3-numpy python3-dbus
/usr/bin/python3 -m unittest -v
/usr/bin/python3 verify_video.py
/usr/bin/python3 make_demo.py
```

测试使用临时设置和隔离的派发样例。素材检查覆盖两个角色各 426 帧的透明边缘、帧率及 AAC 音轨哈希。`make_demo.py` 使用真实气泡组件和示例文案生成 `docs/demo.gif`。

可选的 `/usr/bin/python3 check_desktop.py --no-film` 会发送两条本地 GNOME 测试横幅，并**播放一遍带声音的舞蹈**。请先让已安装桌宠处于待机状态，开启声音、Antigravity 提醒和气泡。验收时审批提示应被忽略，完成提示只播放一遍并自动收起。

<details>
<summary>从相同片源重建透明素材</summary>

日常使用无需重建。工具按指定 1024 × 576、25 fps 双人舞视频的校验值和首帧坐标工作。原始双人视频、模型及跟踪缓存不在仓库中。需自行准备对应片源与 [SAM 2.1 Hiera Small 权重](https://huggingface.co/facebook/sam2.1-hiera-small)。

跟踪使用 NVIDIA CUDA，已用 Python 3.10、PyTorch 2.12.0、torchvision 0.27.0、Transformers 5.1.0、safetensors 0.7.0 验证。边缘处理需要 OpenCV、NumPy 和 FFmpeg。将 `config.json` 与 `model.safetensors` 放在 `build/sam2/`。下面会重新生成两个角色的 MOV 和待机帧。

```bash
sudo apt install python3-opencv
for role in lulu lumei; do
  python track.py source.mp4 --character "$role" --weights build/sam2
  /usr/bin/python3 matte.py source.mp4 --character "$role"
done
/usr/bin/python3 verify_video.py source.mp4
```

</details>

## 许可与致谢

源码和自写文档采用 [MIT 许可](LICENSE)。角色与音轨来自 [@小C 分享的《Take Me》双人舞](https://v.douyin.com/TDUfXVbTOmQ/)。第三方角色、音乐、舞蹈及其衍生展示素材单独说明，详见 [MEDIA.md](MEDIA.md)。

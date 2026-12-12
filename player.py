"""One local file, one GStreamer clock and one EOS per play."""
from collections import deque
from time import monotonic
from pathlib import Path

import gi
gi.require_version('Gst', '1.0')
gi.require_version('GstPbutils', '1.0')
from gi.repository import GLib, Gst, GstPbutils

Gst.init(None)
LEGACY_DEFAULT = Path.home() / '.local/share/finish-pet/media/Take Me.mp4'
NAMES = {'lulu': '噜噜', 'lumei': '噜妹'}
MOVIES = {key: Path(__file__).resolve().parent / key / f'{key}.mov' for key in NAMES}


def check_file(path):
    if not path.is_file() or path.suffix.lower() not in ('.mp4', '.webm', '.mov', '.mkv', '.m4v'):
        raise ValueError('请选择本机的 MP4、MOV、MKV 或 WebM 视频。')
    info = GstPbutils.Discoverer.new(4 * Gst.SECOND).discover_uri(path.resolve().as_uri())
    if not info.get_video_streams() or not info.get_audio_streams():
        raise ValueError('请选择包含声音和画面的视频。')
    if not 0 < info.get_duration() < Gst.CLOCK_TIME_NONE:
        raise ValueError('无法读取视频长度。')
    return info.get_duration() / Gst.SECOND


class Player:
    def __init__(self, finished):
        self.finished = finished
        self.pipeline = None
        self.frame = None
        self.elapsed = self.duration = 0
        self.frames = 0
        self.pending = deque()
        self.source = ''
        self.notice = None
        self.plays = self.ended = self.skipped = 0
        self.error = ''

    def start(self, path, notice, volume):
        if self.pipeline:
            if notice.source != '预览':
                self.pending.append(notice)
            return
        self.error = ''
        self.elapsed = self.duration = self.frames = 0
        self.source = notice.source
        self.notice = notice
        self.started = monotonic()
        if not path.is_file():
            self.error = '找不到原片，请右键重新选择视频'
            self.notice = None
            self.finished()
            return
        pipeline = self.pipeline = Gst.ElementFactory.make('playbin')
        sink = Gst.ElementFactory.make('gdkpixbufsink')
        sink.set_property('post-messages', False)
        sink.set_property('sync', True)
        self.sink = sink
        pipeline.set_property('uri', path.resolve().as_uri())
        pipeline.set_property('video-sink', sink)
        pipeline.set_property('audio-sink', Gst.ElementFactory.make('pulsesink'))
        pipeline.set_property('volume', volume)
        # Disable subtitle and visualization streams. Leave A/V sync to playbin.
        pipeline.set_property('flags', 3)
        bus = pipeline.get_bus()
        bus.add_signal_watch()
        self.watch = bus.connect('message', self._message)
        self.plays += 1
        if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self.error = '无法播放，请检查音频输出和视频文件'
            self.stop()

    def _message(self, bus, message):
        if message.type == Gst.MessageType.EOS:
            self.ended += 1
            self.stop()
        elif message.type == Gst.MessageType.ERROR:
            error, _ = message.parse_error()
            self.error = error.message
            self.stop()

    def update(self):
        if not self.pipeline:
            return
        ok, value = self.pipeline.query_position(Gst.Format.TIME)
        if ok:
            self.elapsed = value / Gst.SECOND
        if not self.duration:
            ok, length = self.pipeline.query_duration(Gst.Format.TIME)
            if ok and length > 0:
                self.duration = length / Gst.SECOND
        frame = self.sink.get_property('last-pixbuf')
        if frame and frame != self.frame:
            self.frame = frame
            self.frames += 1
        if monotonic() - self.started > (self.duration or self.elapsed) + 10:
            self.error = '媒体播放超时'
            self.stop()

    def volume(self, value):
        if self.pipeline:
            self.pipeline.set_property('volume', value)

    def stop(self, skip=False, clear=False):
        if clear or self.error:
            self.pending.clear()
        if self.pipeline:
            if skip:
                self.skipped += 1
            bus = self.pipeline.get_bus()
            bus.disconnect(self.watch)
            bus.remove_signal_watch()
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = self.sink = self.frame = None
            self.notice = None
            self.finished()

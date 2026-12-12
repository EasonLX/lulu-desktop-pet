"""Refine tracked video boundaries, retain source timing, and mux untouched AAC."""
import argparse
import hashlib
from pathlib import Path
import subprocess

import cv2 as cv
import numpy as np

WIDTH, HEIGHT = 608, 576
NFRAMES = 426


def matte(bgr, track, character):
    # A constant canvas preserves the dancer's lateral steps and jump height.
    offset = 32 if character == 'lumei' else 0
    logits = cv.resize(track.astype(np.float32), (640, HEIGHT), interpolation=cv.INTER_CUBIC)
    logits = logits[:, offset:offset+WIDTH]
    mask = np.uint8(logits > 0)
    count, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    if count < 2:
        raise ValueError('Lost subject')
    index = 1 + stats[1:, cv.CC_STAT_AREA].argmax()
    x, y, w, h, area = stats[index]
    min_area = 90000 if character == 'lumei' else 92000
    if not (min_area < area < 115000 and x > 10 and x+w < WIDTH-8 and 30 < y < 78 and 538 < y+h < 556):
        raise ValueError(f'Check subject extents {stats[index]}')
    mask = np.uint8(labels == index)
    if character == 'lumei':
        # Remove isolated pinholes around the eye and collar without filling
        # the open spaces between arms, legs or the sprout.
        _, holes, info, _ = cv.connectedComponentsWithStats(1-mask)
        tiny = info[:, cv.CC_STAT_AREA] <= 150
        tiny[0] = False
        mask[tiny[holes]] = 1
    # Gently inset the soft boundary so neither the bright wall nor the floor
    # remains as a line on a dark desktop. Keep the tiny tangerine stem.
    distance = cv.distanceTransform(mask, cv.DIST_L2, 5)
    coverage = cv.GaussianBlur(mask.astype(np.float32), (7, 7), 1.15)
    coverage = np.clip((coverage - .32) / .66, 0, 1)
    coverage = coverage * coverage * (3 - 2 * coverage)
    alpha = np.uint8(coverage * 255 + .5)
    # Estimate the edge colour from the nearby opaque interior. This removes
    # reflected cream in the fur without changing highlights on the face or bag.
    active = (alpha > 0) & (distance < 4)
    inner = np.float32(distance >= 4)
    weight = cv.GaussianBlur(inner, (15,15), 3)[active, None]
    colors = cv.GaussianBlur(bgr * inner[:,:,None], (15,15), 3)[active]
    spill = np.clip((4.0-distance[active,None]) / 3, 0, 1) * np.minimum(1, weight*10)
    bgr[active] = np.uint8(np.clip(bgr[active]*(1-spill) + colors/np.maximum(weight,.00001)*spill,0,255))
    bgr[alpha == 0] = 0
    return cv.merge((*cv.split(bgr), alpha))


def build(movie, track, output, character):
    if hashlib.sha256(movie.read_bytes()).hexdigest() != 'dc6c31f525d3eb0613d79c642a63f00922f5ae7720e16e1420f4c4296850fa76':
        raise ValueError('Unexpected source video')
    cv.setNumThreads(3)
    masks = np.load(track, mmap_mode='r')
    assert masks.shape == (NFRAMES, 256, 256)
    source = cv.VideoCapture(str(movie))
    assert source.get(cv.CAP_PROP_FPS) == 25
    output.mkdir(exist_ok=True, parents=True)
    target = output / f'{character}.mov'
    left = 416 if character == 'lumei' else 0
    temp = output / 'rendering.mov'
    command = ['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','bgra',
               '-s:v',f'{WIDTH}x{HEIGHT}', '-framerate','25','-i','pipe:0','-i',str(movie),
               '-map','0:v','-map','1:a:0','-c:v','png','-threads:v','5','-pix_fmt','rgba',
               '-compression_level:v','4','-pred:v','mixed','-c:a','copy','-movflags','+faststart',str(temp)]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as enc:
        for n, mask in enumerate(masks):
            ok, frame = source.read()
            if not ok:
                raise ValueError(f'Missing frame {n}')
            try:
                rgba = matte(frame[:, left:left+WIDTH].copy(), mask, character)
            except ValueError as exc:
                raise ValueError(f'Frame {n}: {exc}') from exc
            enc.stdin.write(rgba.tobytes())
        enc.stdin.close()
        assert not source.read()[0]
        source.release()
        if enc.wait():
            raise RuntimeError('Video mux failed')
    temp.replace(target)
    # Idle pose and blinks are frames of the same video. They remain silent.
    subprocess.run(['ffmpeg','-loglevel','error','-y','-i',str(target),
                    '-vf',"select='between(n,362,365)'",'-vsync','0','-frames:v','4',
                    '-start_number','0',str(output / 'idle-%d.png')],check=True)
    print('Created',target,target.stat().st_size,'bytes,',NFRAMES,'frames')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('--character',choices=['lulu','lumei'], default='lulu')
    parser.add_argument('--track',type=Path)
    parser.add_argument('--out',type=Path)
    args = parser.parse_args()
    build(args.source, args.track or Path('build') / f'{args.character}.npy',
          args.out or Path(args.character), args.character)

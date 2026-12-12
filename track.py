"""Track either dancer of the 25 fps reference clip. Offline, build time only."""
import argparse
import hashlib
from pathlib import Path
import subprocess

import numpy as np
import torch
from transformers import (Sam2ImageProcessorFast, Sam2VideoModel, Sam2VideoProcessor,
                          Sam2VideoVideoProcessor)


@torch.inference_mode()
def track(movie, weights, output, character):
    model = Sam2VideoModel.from_pretrained(weights, local_files_only=True,
                                          use_safetensors=True).eval().to('cuda')
    processor = Sam2VideoProcessor(Sam2ImageProcessorFast(), Sam2VideoVideoProcessor())
    session = processor.init_video_session(inference_device='cuda', video_storage_device='cpu')
    if character == 'lumei':
        # Include both leaves, bonnet, ribbon, tail, hands and feet.
        left = 384
        box = [462, 31, 798, 556]
        positive = [[571,52], [607,52], [594,74], [601,97], [496,224],
                    [661,122], [506,298], [608,229], [602,416], [489,430],
                    [575,518], [658,520], [774,272], [648,342]]
        negative = [[428,264], [454,282], [805,252], [741,410]]
        points = [[x-left,y] for x,y in positive+negative]
        box[0] -= left
        box[2] -= left
    else:
        left = 0
        box = [107,37,456,555]
        positive = [[237,53], [242,82], [222,180], [257,355], [273,429],
                    [211,518], [297,507], [421,287], [137,424]]
        negative = [[510,183], [527,425]]
        points = positive + negative
    processor.add_inputs_to_inference_session(
        session, frame_idx=0, obj_ids=1, original_size=(576,640),
        input_boxes=[[box]], input_points=[[points]],
        input_labels=[[[1]*len(positive)+[0]*len(negative)]])
    cmd = ['ffmpeg', '-loglevel', 'error', '-i', str(movie), '-an', '-vf',
           f'crop=640:576:{left}:0', '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1']
    mean = torch.tensor([.485,.456,.406],device='cuda')[:,None,None]
    std = torch.tensor([.229,.224,.225],device='cuda')[:,None,None]
    masks = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as decode:
        for k in range(426):
            data = decode.stdout.read(640*576*3)
            video = torch.from_numpy(np.frombuffer(data,np.uint8).copy().reshape(576,640,3))
            video = video.to('cuda').permute(2,0,1).float().div_(255)[None]
            video = torch.nn.functional.interpolate(video, (1024,1024), mode='bilinear', align_corners=False)
            pred = model(inference_session=session, frame_idx=k, frame=(video-mean)/std)
            logits = pred.pred_masks.squeeze().float().cpu().numpy()
            masks.append(logits.astype('float16'))
            # Only the memory features, not the original video, are used going forward.
            del session.processed_frames[k]
            if k%50==0:
                print(k, logits.shape, round(float((logits>0).mean()),3),flush=True)
        if decode.stdout.read(1) or decode.wait():
            raise RuntimeError('Unexpected video length or decoder failure')
    np.save(output,np.stack(masks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('movie',type=Path)
    parser.add_argument('--weights',type=Path,default=Path('build/sam2'))
    parser.add_argument('--character',choices=['lulu','lumei'], default='lulu')
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    if hashlib.sha256(args.movie.read_bytes()).hexdigest() != 'dc6c31f525d3eb0613d79c642a63f00922f5ae7720e16e1420f4c4296850fa76':
        parser.error('The mask prompts are specific to the uploaded video')
    torch.set_float32_matmul_precision('high')
    output = args.output or Path('build') / f'{args.character}.npy'
    output.parent.mkdir(parents=True,exist_ok=True)
    track(args.movie, args.weights, output, args.character)

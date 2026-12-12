"""Check all frames of the packaged dancers, optionally against the source clip."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np


def probe(path):
    args = ['ffprobe','-v','error','-show_streams','-of','json',str(path)]
    return {s['codec_type']: s for s in json.loads(subprocess.check_output(args))['streams']}


def audio(path):
    return subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-map','0:a:0',
                                    '-c:a','copy','-f','hash','-hash','sha256','-'])


def verify(source, output):
    print('Checking', output)
    edited = probe(output)
    if source:
        original = probe(source)
        for track in ['video','audio']:
            for field in ['duration','start_time','nb_frames']:
                assert original[track][field] == edited[track][field], (track,field)
        assert original['video']['avg_frame_rate']=='25/1'
        assert audio(source) == audio(output)
    assert (edited['video']['width'],edited['video']['height'])==(608,576)
    assert edited['video']['pix_fmt']=='rgba'
    assert edited['video']['avg_frame_rate']=='25/1'
    assert edited['video']['nb_frames']=='426' and edited['audio']['codec_name']=='aac'
    digest = audio(output).decode().strip()
    assert digest == 'SHA256=77476ba9c18503987dd1178fd36b0cf6c4a29fdba3f9b6494569fb345b225435'
    print('Audio identical:', digest)
    measurements=[]
    args=['ffmpeg','-v','error','-i',str(output),'-vf','alphaextract','-f','rawvideo',
          '-pix_fmt','gray','pipe:1']
    with subprocess.Popen(args,stdout=subprocess.PIPE) as decode:
        for idx in range(426):
            alpha=np.frombuffer(decode.stdout.read(608*576),np.uint8).reshape(576,608)
            y=np.nonzero(np.any(alpha,axis=1))[0]
            x=np.nonzero(np.any(alpha,axis=0))[0]
            opaque=np.count_nonzero(alpha==255)
            edge=np.count_nonzero((alpha>0)&(alpha<255))
            assert x[0]>8 and x[-1]<600 and y[0]>24 and y[-1]<561, idx
            assert 86000<opaque<116000 and 800<edge<11000, (idx,opaque,edge)
            measurements.append([x[0],y[0],x[-1],y[-1],opaque,edge])
        assert not decode.stdout.read(1) and decode.wait()==0
    print('426 frames, bounds/full alpha/soft alpha min and max:')
    print(np.min(measurements,axis=0),np.max(measurements,axis=0))


if __name__ == '__main__':
    source = Path(sys.argv[1]) if len(sys.argv)>1 else None
    targets = sys.argv[2:] or ['lulu/lulu.mov', 'lumei/lumei.mov']
    for path in targets:
        verify(source, Path(path))

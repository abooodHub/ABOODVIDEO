"""On-demand, sampled local rendition comparison using luminance SSIM."""
import base64
import math
import struct
import subprocess
import zlib

from app.services.media_backup import generation_file
from app.services.visual_fingerprints import local_playlist
from app.services.quality_settings import QUALITY_ORDER

W, H = 320, 180


def png(rgb):
    def chunk(kind, data):
        return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)
    scan = b''.join(b'\0' + rgb[y*W*3:(y+1)*W*3] for y in range(H))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', W, H, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(scan)) + chunk(b'IEND', b'')


def similarity(a, b):
    # Global luminance SSIM is a screening estimate, not a perceptual quality score.
    def luma(raw):
        return [0.2126*raw[i] + 0.7152*raw[i+1] + 0.0722*raw[i+2] for i in range(0, len(raw), 3)]
    x, y = luma(a), luma(b)
    mx, my = sum(x)/len(x), sum(y)/len(y)
    vx = sum((v-mx)**2 for v in x)/len(x); vy = sum((v-my)**2 for v in y)/len(y)
    cov = sum((u-mx)*(v-my) for u,v in zip(x,y))/len(x)
    c1, c2 = (0.01*255)**2, (0.03*255)**2
    return round(max(-1, min(1, (2*mx*my+c1)*(2*cov+c2)/((mx*mx+my*my+c1)*(vx+vy+c2)))), 4)


def compare(video, left, right):
    duration = video.source_duration_seconds
    if left == right or left not in QUALITY_ORDER or right not in QUALITY_ORDER or not duration or not math.isfinite(duration):
        raise ValueError('اختر جودتين مختلفتين وفيديو معلوم المدة')
    paths = [generation_file(video, q + '/index.m3u8') for q in (left, right)]
    if not all(paths): raise ValueError('ملفات الجودة غير متاحة محليًا')
    paths = [local_playlist(p) for p in paths]
    samples = []
    for fraction in (.25, .65):
        frames = []
        for path in paths:
            result = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-protocol_whitelist', 'file,pipe',
                '-threads', '1', '-ss', f'{duration*fraction:.3f}', '-i', str(path), '-map', '0:v:0',
                '-frames:v', '1', '-vf', f'scale={W}:{H}:flags=area,format=rgb24', '-threads', '1',
                '-f', 'rawvideo', 'pipe:1'], capture_output=True, check=True, timeout=45)
            if len(result.stdout) != W*H*3: raise ValueError('تعذر استخراج إطار المقارنة')
            frames.append(result.stdout)
        samples.append({'seconds': round(duration*fraction, 2), 'ssim': similarity(*frames),
                        'images': [base64.b64encode(png(f)).decode('ascii') for f in frames]})
    return {'qualities': [left, right], 'samples': samples}

"""Download the official MediaPipe Pose Landmarker Lite model on explicit setup."""
from pathlib import Path
import urllib.request
import os
url='https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task'
dst=Path(__file__).resolve().parent/'pose_landmarker_lite.task'
tmp=dst.with_suffix('.download')
try:
    urllib.request.urlretrieve(url,tmp)
    if tmp.stat().st_size<100_000:
        raise RuntimeError('Unexpectedly small model download.')
    os.replace(tmp,dst)
finally:
    tmp.unlink(missing_ok=True)

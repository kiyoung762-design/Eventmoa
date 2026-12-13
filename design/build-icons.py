#!/usr/bin/env python3
"""「산타박스」 앱 아이콘 생성 (2026-12-13)

원본: work_santabox/icons/candidate-b.png (1254x1254, 크림 배경에 빨간 선물상자 3D)
하는 일
  1) 배경(크림색)과 다른 부분의 경계 상자를 찾아 선물상자(+그림자)만 잘라 낸다
  2) any용: 상자를 캔버스의 80%로 놓아 가운데 정렬
  3) maskable용: 68%로 줄여 안전 영역(가운데 원 지름 80%) 안에 들어가게 한다
  4) 192/512/마스커블/apple-touch-icon/favicon 크기로 내보낸다

사용:
  python3 work_santabox/icons/build-santabox-icons.py            # out/ 에 생성
  REPO=/workspace/eventmoa python3 .../build-santabox-icons.py   # 저장소 루트에도 복사
"""
import os
import shutil

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'candidate-b.png')
OUT = os.path.join(HERE, 'out')
REPO = os.environ.get('REPO')

CANVAS = 1250
BG = (253, 246, 232)          # 크림색 배경(원본 네 모서리에서 잰 값)


def object_bbox(im, thresh=14, pad=6):
    a = np.array(im.convert('RGB')).astype(np.int16)
    diff = np.abs(a - np.array(BG, dtype=np.int16)).max(axis=2)
    ys, xs = np.where(diff > thresh)
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, a.shape[0])
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, a.shape[1])
    return x0, y0, x1, y1


def compose(obj, ratio):
    """obj를 캔버스의 ratio(가로 기준)만큼 키워 가운데 놓는다."""
    side = int(round(CANVAS * ratio))
    w, h = obj.size
    scale = side / max(w, h)
    small = obj.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
    canvas = Image.new('RGB', (CANVAS, CANVAS), BG)
    canvas.paste(small, ((CANVAS - small.width) // 2, (CANVAS - small.height) // 2))
    return canvas


def save(im, size, path, sharpen=False):
    x = im.resize((size, size), Image.LANCZOS)
    if sharpen:
        x = x.filter(ImageFilter.UnsharpMask(radius=1.1, percent=55, threshold=1))
    x.save(path, optimize=True)
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    src = Image.open(SRC).convert('RGB')
    obj = src.crop(object_bbox(src))
    obj.save(os.path.join(OUT, 'object-crop.png'))

    master = compose(obj, 0.80)        # any
    mask = compose(obj, 0.68)          # maskable (안전 영역)
    master.save(os.path.join(OUT, 'master-icon-1250.png'))
    mask.save(os.path.join(OUT, 'master-icon-maskable-1250.png'))
    src.save(os.path.join(OUT, 'source-1254.png'))

    files = {
        'icon-512.png': (master, 512, False),
        'icon-192.png': (master, 192, True),
        'icon-maskable-512.png': (mask, 512, False),
        'icon-maskable-192.png': (mask, 192, True),
        'apple-touch-icon.png': (master, 180, False),
        'favicon-32.png': (master, 32, True),
        'favicon-16.png': (master, 16, True),
    }
    for name, (im, size, sh) in files.items():
        save(im, size, os.path.join(OUT, name), sh)
    Image.open(os.path.join(OUT, 'favicon-32.png')).save(
        os.path.join(OUT, 'favicon.ico'), sizes=[(16, 16), (32, 32)])

    # 미리보기: 실제 표시 크기(48/72/96/192)와 원형 마스크
    from PIL import ImageDraw
    prev = Image.new('RGB', (620, 250), (255, 255, 255))
    x = 20
    for size in (48, 72, 96, 192):
        prev.paste(master.resize((size, size), Image.LANCZOS), (x, 20))
        x += size + 20
    circle = Image.new('L', (210, 210), 0)
    ImageDraw.Draw(circle).ellipse((0, 0, 209, 209), fill=255)
    tile = mask.resize((210, 210), Image.LANCZOS).crop((0, 0, 210, 210))
    prev.paste(tile, (420, 20), circle)
    prev.save(os.path.join(OUT, 'preview-sizes.png'))

    if REPO:
        for name in files:
            shutil.copy(os.path.join(OUT, name), os.path.join(REPO, name))
        shutil.copy(os.path.join(OUT, 'favicon.ico'), os.path.join(REPO, 'favicon.ico'))
        print('저장소에 복사:', REPO)
    print('완료:', OUT)


if __name__ == '__main__':
    main()

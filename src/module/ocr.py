"""图片 OCR（module 层公共依赖，不是基础函数）：识别图片里的文字 + 位置。

引擎：百度飞桨 PP-OCR 模型的 ONNX 版 `rapidocr_onnxruntime`（自带检测/识别模型，不需要装 paddlepaddle）。
实现直接从「头歌闯关王」（educoder-quest-king）的 `atoms/ocr` 搬过来的。

    from module.ocr import ocr
    r = ocr('D:/Desktop/a.png')            # {'code':0,'msg':...,'result':{'text':..., 'items':[...]}}
    r = ocr('data:image/png;base64,iVBOR...')
    r = ocr('https://img.pddpic.com/xxx.jpeg')

返回统一格式 {'code','msg','result'}：
    成功 {'code': 0, 'msg': '识别成功（N 行）',
          'result': {'text': '按行拼接的全文',
                     'items': [{'text': '你好，世界', 'score': 0.851,
                                'box': [[20, 27], [328, 27], [328, 58], [20, 58]]}, ...]}}
    失败 {'code': 1, 'msg': '原因', 'result': {}}

批量：
    ocrMany([url1, url2, ...], workers=4)  → 与输入同序的 ocr() 结果列表（多线程并发）
    共用同一个 RapidOCR 引擎（onnxruntime 推理是线程安全的）；workers 默认 4
"""
import base64
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from module.logger import getLogger
from module.response import fail, ok

__all__ = ['ocr', 'ocrMany', 'dedupeLines']
log = getLogger('module.ocr')

_ENGINE = None
_LOCK = threading.Lock()
_DATAURL_RE = re.compile(r'^data:image/[\w.+-]+;base64,(.*)$', re.I | re.S)


def _engine():
    """懒加载 RapidOCR 引擎（首次调用才初始化，模型自带）。"""
    global _ENGINE
    with _LOCK:
        if _ENGINE is None:
            from rapidocr_onnxruntime import RapidOCR
            _ENGINE = RapidOCR()
        return _ENGINE


def _toInput(image):
    """把 路径 / dataURL / http(s) URL / bytes 统一成 RapidOCR 能吃的输入。

    返回 (path_or_bytes, error)。
    """
    if isinstance(image, (bytes, bytearray)):
        return bytes(image), ''
    if isinstance(image, str):
        s = image.strip()
        if not s:
            return None, '缺少图片（路径 / dataURL / URL）'
        m = _DATAURL_RE.match(s)
        if m:
            try:
                return base64.b64decode(m.group(1)), ''
            except Exception as e:
                return None, f'dataURL 解码失败：{e}'
        if s.lower().startswith(('http://', 'https://')):
            try:
                import requests
                resp = requests.get(s, timeout=20, headers={'User-Agent': 'Mozilla/5.0'})
                if resp.status_code != 200 or not resp.content:
                    return None, f'图片下载失败（HTTP {resp.status_code}）'
                return resp.content, ''
            except Exception as e:
                return None, f'图片下载失败：{e}'
        if os.path.isfile(s):
            return s, ''
        return None, f'图片文件不存在：{s}'
    return None, '不支持的图片输入类型'


def ocr(image):
    """识别图片里的文字 + 位置（OCR，百度飞桨 PP-OCR 模型 / rapidocr onnx 版）。

    image  图片：本地文件路径 / dataURL(base64) / http(s) URL

    返回统一格式 {'code','msg','result'}（成功 result 里是 text + items）。
    """
    t = time.perf_counter()

    src, err = _toInput(image)
    if err:
        return fail(err)

    try:
        if isinstance(src, (bytes, bytearray)):
            import cv2
            import numpy as np
            img = cv2.imdecode(np.frombuffer(src, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                return fail('图片解码失败（不是有效图片）')
        else:
            img = src
        result, _elapse = _engine()(img)
    except Exception as e:
        log.error('OCR 失败：%s', e)
        return fail(f'OCR 失败：{e}')

    items, lines = [], []
    for row in (result or []):
        try:
            box, text, score = row[0], row[1], row[2]
        except Exception:
            continue
        items.append({
            'text': str(text),
            'score': round(float(score), 4),
            'box': [[int(round(float(x))), int(round(float(y)))] for x, y in box],
        })
        lines.append(str(text))

    log.info('识别 %d 行：%.2fs', len(items), time.perf_counter() - t)
    return ok(f'识别成功（{len(items)} 行）', {'text': '\n'.join(lines), 'items': items})


def ocrMany(images, workers=4):
    """多线程并发 OCR 多张图片，返回与 images 同序的 ocr() 结果列表。

    images   图片输入列表（路径 / dataURL / http(s) URL）
    workers  并发线程数，默认 4（超过图片数就按图片数）
    """
    images = list(images or [])
    if not images:
        return []
    workers = max(1, min(int(workers or 4), len(images)))
    if workers == 1:
        return [ocr(i) for i in images]
    t = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        out = list(ex.map(ocr, images))
    log.info('并发 OCR %d 张（%d 线程）：%.2fs', len(images), workers, time.perf_counter() - t)
    return out


def dedupeLines(text):
    """按行去重（删重复行、空行，保持首次出现的顺序；每行 strip 后比较）。"""
    seen = set()
    out = []
    for line in str(text or '').splitlines():
        s = line.strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s)
    return '\n'.join(out)

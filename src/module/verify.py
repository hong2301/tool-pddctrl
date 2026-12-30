"""安全校验自动求助（module 公共依赖）：页面跳到 psnl_verification 时，把二维码发微信给联系人 + 简短文字。

被 queryGoods / getGoodsDetail 的每次加载操作后调用：

    r = handleVerify(tab, '搜索页')      # 不是校验页 → None；是 → 已发微信，返回 fail(...) 统一格式
    if r: return r

二维码来源：页面上大尺寸的 data:image img 或 canvas（兜底：大图 url 下载）。
微信发送：wechat_ctrl.exe send --contact <wechatContact> --file <qr.png> + --text <短文字>。
联系人与 exe 路径读项目根 config.json（wechatContact / wechatCtrl）。
"""
import base64
import os
import subprocess
import tempfile
import time

from module.config import loadConfig
from module.logger import getLogger
from module.response import fail

__all__ = ['isVerifyUrl', 'inVerify', 'notifyVerify', 'handleVerify']
log = getLogger('module.verify')


def isVerifyUrl(url):
    """URL 是不是安全校验页。"""
    url = str(url or '')
    return 'psnl_verification' in url or 'VerifyAuthToken' in url


def inVerify(tab):
    """当前标签页是不是安全校验页。"""
    try:
        return isVerifyUrl(tab.url)
    except Exception:                           # noqa: BLE001
        return False


def _upscalePng(png, min_side=520):
    """小图最近邻放大（清晰不模糊），放大失败返回原图。"""
    try:
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return png
        h, w = img.shape[:2]
        if min(h, w) >= min_side:
            return png
        scale = int(min_side / max(1, min(h, w))) + 1
        big = cv2.resize(img, (w * scale, h * scale), interpolation=cv2.INTER_NEAREST)
        ok, buf = cv2.imencode('.png', big)
        return buf.tobytes() if ok else png
    except Exception as e:                      # noqa: BLE001
        log.warning('二维码放大失败：%s', e)
        return png


def _qrFromSvg(tab):
    """SVG 二维码（原尺寸截图 → 最近邻放大）；没有返回 b''。"""
    try:
        hit = tab.run_js(r"""
          var svgs = [...document.querySelectorAll('svg')].map(function(e){ return {e:e, r:e.getBoundingClientRect()}; })
                          .filter(function(x){ return x.r.width >= 80 && x.r.height >= 80; });
          if (!svgs.length) return '';
          svgs.sort(function(a,b){ return b.r.width*b.r.height - a.r.width*a.r.height; });
          svgs[0].e.setAttribute('data-pdd-qr', '1');
          return 'ok';
        """) or ''
        if hit == 'ok':
            el = tab.ele('css:svg[data-pdd-qr="1"]', timeout=2)
            png = el.get_screenshot(as_bytes=True) if el else b''
            try:
                tab.run_js("var s=document.querySelector('svg[data-pdd-qr=\"1\"]');"
                           "if(s){s.removeAttribute('data-pdd-qr');}")
            except Exception:                   # noqa: BLE001
                pass
            if png:
                return _upscalePng(png)
    except Exception as e:                      # noqa: BLE001
        log.warning('SVG 二维码截图失败：%s', e)
    return b''


def _qrFromImg(tab):
    """img(data:image) / canvas / 大图 URL 二维码；没有返回 b''。"""
    try:
        src = tab.run_js(r"""
          var cands = [];
          for (var e of document.querySelectorAll('img, canvas')) {
            var r = e.getBoundingClientRect();
            if (r.width >= 100 && r.height >= 100) cands.push(e);
          }
          var img = cands.find(function(e){ return e.tagName === 'IMG' && (e.src || '').indexOf('data:image') === 0; });
          if (img) return img.src;
          var cv = cands.find(function(e){ return e.tagName === 'CANVAS'; });
          if (cv) { try { return cv.toDataURL('image/png'); } catch (e) {} }
          var anyImg = cands.find(function(e){ return e.tagName === 'IMG' && e.src; });
          return anyImg ? anyImg.src : '';
        """) or ''
    except Exception as e:                      # noqa: BLE001
        log.warning('取二维码失败：%s', e)
        return b''
    if not src:
        return b''
    if src.startswith('data:image'):
        try:
            return base64.b64decode(src.split(',', 1)[1])
        except Exception as e:                  # noqa: BLE001
            log.warning('二维码 base64 解码失败：%s', e)
            return b''
    try:
        import requests
        r = requests.get(src, timeout=15, headers={'User-Agent': 'Mozilla/5.0'})
        return r.content if r.status_code == 200 else b''
    except Exception as e:                      # noqa: BLE001
        log.warning('二维码下载失败：%s', e)
        return b''


def _qrPng(tab, wait=6.0):
    """从页面拿二维码 → png bytes（拿不到返回 b''）。

    实测 psnl_verification 扫码页的二维码是 **SVG 画的**（viewBox 53x53，249/300px），
    不在 img/canvas 里：原尺寸截图（改尺寸会被父容器裁剪 → 只剩上部分！）后再用最近邻放大。
    页面加载是异步的，**轮询最多 wait 秒**等二维码渲染出来。
    实在没有再找 data:image / canvas / 大图 URL。
    """
    deadline = time.time() + wait
    while time.time() < deadline:
        png = _qrFromSvg(tab)
        if png:
            return png
        time.sleep(0.5)
    return _qrFromImg(tab)


def _wechatSend(args):
    """调 wechat_ctrl.exe，返回 (ok, 输出)。"""
    cfg = loadConfig()
    exe = str(cfg.get('wechatCtrl') or '')
    if not exe or not os.path.isfile(exe):
        return False, f'找不到微信控制程序：{exe}'
    try:
        p = subprocess.run([exe] + args, capture_output=True, timeout=60)
        out = (p.stdout or b'').decode('utf-8', 'ignore').strip()
        err = (p.stderr or b'').decode('utf-8', 'ignore').strip()
        return p.returncode == 0 and 'OK' in out, (out or err)[:200]
    except Exception as e:                      # noqa: BLE001
        return False, str(e)


def notifyVerify(tab, scene=''):
    """把当前安全校验页的二维码发微信给联系人 + 一段简短文字。

    返回 {'notified': bool, 'qr': 二维码文件路径或'', 'contact': 联系人, 'detail': str}
    """
    cfg = loadConfig()
    contact = str(cfg.get('wechatContact') or '泰运')

    png = _qrPng(tab)
    qr_path = ''
    if png:
        fd, qr_path = tempfile.mkstemp(prefix='pdd_verify_', suffix='.png')
        os.close(fd)
        with open(qr_path, 'wb') as f:
            f.write(png)

    info = {'notified': False, 'qr': qr_path, 'contact': contact, 'detail': ''}
    if not qr_path:
        info['detail'] = '页面上没找到二维码'
        log.warning('安全校验：没找到二维码（url=%s）', (tab.url or '')[:120])
        return info

    ok_file, out1 = _wechatSend(['send', '--contact', contact, '--file', qr_path])
    text = ('拼多多安全校验（%s）：请用拼多多 App 扫一下上面二维码' % scene
            if scene else '拼多多安全校验：请用拼多多 App 扫一下上面二维码')
    ok_text, out2 = _wechatSend(['send', '--contact', contact, '--text', text])
    info['notified'] = bool(ok_file)
    info['detail'] = (out1 or out2)[:160]
    log.info('安全校验二维码已发微信给「%s」：file=%s text=%s', contact, ok_file, ok_text)
    return info


def handleVerify(tab, scene=''):
    """页面是安全校验页 → 发微信通知 + 返回 fail(...)；不是 → None。"""
    if not inVerify(tab):
        return None
    info = notifyVerify(tab, scene)
    msg = (f'出现安全校验：二维码已发微信给「{info["contact"]}」，扫码后重试'
           if info.get('notified') else '出现安全校验（二维码没发出去）')
    return fail(msg, info)

"""检测是否出现安全校验（基础函数）：读当前标签页 URL + 页面文本，判断拼多多是否弹出安全校验。

实测：搜索/浏览过频时会跳转到
    https://mobile.yangkeduo.com/psnl_verification.html?VerifyAuthToken=xxx&from=...
页面上是扫码 / 滑块等验证（需手机扫码，脚本无法自动完成）。

    checkVerify()                 # 默认端口读 config.json 的 port
"""
from module.browser import connect, resolvePort
from module.logger import getLogger, logCall
from module.response import fail, ok

__all__ = ['checkVerify']
log = getLogger('atoms.checkVerify')

# URL 特征
_URL_KEYS = ('psnl_verification', 'VerifyAuthToken')
# 页面文本兜底（验证页文案/弹窗关键词）
_TEXT_RE = r'安全验证|安全校验|请完成验证|完成验证后|扫码验证|滑动验证|验证后继续'


@logCall
def checkVerify(port=None):
    """检测指定端口浏览器当前是否出现安全校验（需要人工扫码/验证）。

    port  调试端口；不传读 config.json 的 port（默认 11000）

    返回统一格式：
        result = {verify: bool, kind: 'url'|'text'|'', url}
    """
    p = resolvePort(port)
    try:
        tab = connect(p)
    except Exception as e:                      # noqa: BLE001
        return fail(str(e))

    url = tab.url or ''
    if any(k in url for k in _URL_KEYS):
        log.warning('出现安全校验（URL）：%s', url[:160])
        return ok('出现安全校验：跳转到了验证页', {'verify': True, 'kind': 'url', 'url': url})

    try:
        hit = tab.run_js(
            "const t = (document.body && document.body.innerText) || '';"
            f"return new RegExp({_TEXT_RE!r}).test(t);"
        )
    except Exception as e:                      # noqa: BLE001
        log.warning('读页面文本失败：%s', e)
        hit = False

    if hit:
        log.warning('出现安全校验（页面文本）：%s', url[:160])
        return ok('出现安全校验：页面提示需要验证', {'verify': True, 'kind': 'text', 'url': url})

    log.info('未出现安全校验：%s', url[:160])
    return ok('未出现安全校验', {'verify': False, 'kind': '', 'url': url})

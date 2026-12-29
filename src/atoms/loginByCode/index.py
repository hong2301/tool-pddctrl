"""验证码登录（基础函数）：在拼多多登录页填手机号 + 验证码 → 同意协议 → 点「登录」→ 轮询 isLogin。

    loginByCode()                                 # phone 取默认 15016325502，code 必填
    loginByCode(phone='15016325502', code='123456')

端口 / profile / 登录页地址读项目根 config.json（port / profile / url）。
流程：
    1 标签页不在 login.html → 加载登录页
    2 手机号框值不等于 phone → 改成 phone
    3 填 code 到 input#input-code
    4 同意图标 i.agreement-icon 没勾选 → 点它
    5 点 button#submit-button（登录）
    6 轮询 isLogin，最多 LOOP_TIMES(3) 次，每次隔 LOOP_INTERVAL(1) 秒
"""
import time
from urllib.parse import urlparse

from atoms.isLogin.index import isLogin
from module.browser import connect, resolvePort
from module.config import HOME_URL, loadConfig
from module.logger import getLogger, logCall
from module.response import fail, ok

__all__ = ['loginByCode']
log = getLogger('atoms.loginByCode')

# 点登录后轮询 isLogin 的次数 / 间隔（秒）
LOOP_TIMES = 3
LOOP_INTERVAL = 1.0


def _isAgreementChecked(tab):
    """同意图标是否已勾选（i.agreement-icon 带 checked class）。"""
    return bool(tab.run_js(
        "const i = document.querySelector('i.agreement-icon');"
        "return !!(i && i.classList.contains('checked'));"
    ))


@logCall
def loginByCode(phone='15016325502', code=''):
    """填入手机号 + 验证码，点「登录」，轮询 isLogin 确认登录成功。

    phone  手机号，默认 15016325502
    code   短信验证码（必填）

    返回统一格式 {'code','msg','result'}：
        成功 result = {logged_in, user_id, tries, isLogin}
        失败 result = {logged_in, tries, isLogin}（登录没成功）/ {}
    """
    cfg = loadConfig()
    p = resolvePort()
    url = str(cfg.get('url') or '').strip() or HOME_URL
    phone = str(phone or '').strip() or str(cfg.get('phone') or '').strip()
    code = str(code or '').strip()
    log.info('开始：port=%s phone=%s code=%s', p, phone, ('*' * len(code)) if code else '')
    if not phone:
        return fail('请传手机号 phone')
    if not code:
        return fail('请传验证码 code')

    try:
        tab = connect(p)

        # 1. 页面不在登录页 → 加载登录页
        login_path = urlparse(url).path
        cur_path = urlparse(tab.url).path
        if cur_path != login_path:
            log.info('1 当前页不是登录页（%s），加载 %s', tab.url, url)
            tab.get(url)
            tab.wait.doc_loaded()
        else:
            log.info('1 已在登录页：%s', tab.url)

        # 2. 手机号框保持与 phone 一致
        inp = tab.ele('css:input#user-mobile', timeout=5)
        current = (inp.value or '').strip()
        if current != phone:
            log.info('2 手机号框为「%s」，改成 %s', current, phone)
            inp.clear()
            inp.input(phone)
        else:
            log.info('2 手机号框已是 %s', phone)

        # 3. 填验证码
        code_inp = tab.ele('css:input#input-code', timeout=5)
        code_inp.clear()
        code_inp.input(code)
        log.info('3 已填验证码')

        # 4. 同意协议没勾就勾上（点的是 i.agreement-icon，不是 label）
        if _isAgreementChecked(tab):
            log.info('4 同意协议已勾选')
        else:
            tab.ele('css:i.agreement-icon', timeout=5).click()
            tab.wait(0.2)
            log.info('4 已点击同意协议（勾选=%s）', _isAgreementChecked(tab))

        # 5. 点登录
        btn = tab.ele('css:button#submit-button', timeout=5)
        btn.wait.enabled(timeout=3)
        btn.click()
        log.info('5 已点击登录按钮')
    except Exception as e:                      # noqa: BLE001  DrissionPage 各种异常统一兜底
        log.error('页面操作失败：%s', e)
        return fail(f'页面操作失败：{e}')

    # 6. 轮询 isLogin
    last = {}
    for i in range(1, LOOP_TIMES + 1):
        r = isLogin(p)
        last = r.get('result') or {}
        if r.get('code') == 0 and last.get('logged_in'):
            log.info('6 第 %d 次检查：已登录 user_id=%s', i, last.get('user_id', ''))
            return ok(f"登录成功：user_id {last.get('user_id', '')}",
                      {'logged_in': True, 'user_id': last.get('user_id', ''),
                       'tries': i, 'isLogin': last})
        log.info('6 第 %d 次检查：还没登录上', i)
        if i < LOOP_TIMES:
            time.sleep(LOOP_INTERVAL)

    log.warning('登录失败：%d 次检查都没检测到登录态', LOOP_TIMES)
    return fail(f'登录失败：{LOOP_TIMES} 次检查都没检测到登录态（每次间隔 {LOOP_INTERVAL:g}s）',
                {'logged_in': False, 'tries': LOOP_TIMES, 'isLogin': last})

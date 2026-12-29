"""发送验证码（基础函数）：打开拼多多登录页，走「手机登录 → 同意协议 → 填手机号 → 发送验证码」。

    sendCode()                       # 端口/profile/登录页/手机号全取项目根 config.json
    sendCode(phone='15016325502')    # 指定手机号

端口 / profile / 登录页地址读项目根 config.json（port=11000, profile=port-11000, url=登录页）；
profile 目录：<项目根>/data/profiles/<profile>；端口分配表：<项目根>/data/ports.json

页面元素（实测 login.html）：
    div.phone-login            手机登录
    i.agreement-icon           同意（协议）——点这个 i，不是 label.agreement-label（点 label 不生效）
    input#user-mobile          手机号码（输入后 #code-button 才从 disabled 变可用）
    button#code-button         发送验证码
"""
import json
import os
import shutil
import subprocess
import time

from module.browser import connect, isAlive, resolvePort
from module.config import DATA_DIR, HOME_URL, PORTS_PATH, PROFILES_DIR, loadConfig
from module.logger import getLogger, logCall
from module.response import fail, ok

__all__ = ['sendCode']
log = getLogger('atoms.sendCode')

# 等调试端口就绪的秒数（内部常量，不作为参数）
WAIT_SECONDS = 10.0
# 手机页面窗口尺寸（桌面 Chrome 里看着合适）
WINDOW_SIZE = '430,932'


def _loadPorts():
    """读 data/ports.json → {端口字符串: {...}}；文件不存在或坏掉返回 {}。"""
    try:
        with open(PORTS_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if isinstance(data, dict) and isinstance(data.get('ports'), dict):
        data = data['ports']
    if not isinstance(data, dict):
        return {}
    return {str(k): (v if isinstance(v, dict) else {})
            for k, v in data.items() if str(k).isdigit()}


def _savePorts(ports):
    """写回 data/ports.json（先写临时文件再 replace，避免写一半坏掉）。"""
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = PORTS_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(ports, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PORTS_PATH)


def _chromePath():
    """找本机谷歌 Chrome 的 chrome.exe。"""
    candidates = [
        os.path.join(os.environ.get('ProgramFiles', ''), 'Google', 'Chrome',
                     'Application', 'chrome.exe'),
        os.path.join(os.environ.get('ProgramFiles(x86)', ''), 'Google', 'Chrome',
                     'Application', 'chrome.exe'),
        os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Google', 'Chrome',
                     'Application', 'chrome.exe'),
    ]
    try:
        import winreg
        for root, key in (
                (winreg.HKEY_LOCAL_MACHINE,
                 r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe'),
                (winreg.HKEY_CURRENT_USER,
                 r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe')):
            try:
                with winreg.OpenKey(root, key) as k:
                    val = winreg.QueryValue(k, None)
                    if val:
                        candidates.append(val.strip('"'))
            except OSError:
                pass
    except ImportError:
        pass
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return shutil.which('chrome') or shutil.which('chrome.exe') or ''


def _startChrome(port, profile_dir):
    """启动 Chrome 调试浏览器，返回 (ok, pid_or_msg)。"""
    chrome = _chromePath()
    if not chrome:
        log.error('没找到谷歌 Chrome（chrome.exe）')
        return False, '没找到谷歌 Chrome（chrome.exe）'

    args = [chrome,
            f'--remote-debugging-port={port}',
            f'--user-data-dir={profile_dir}',
            f'--window-size={WINDOW_SIZE}',
            '--no-first-run',
            '--no-default-browser-check',
            '--disable-popup-blocking']

    popen_kwargs = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    if os.name == 'nt':
        popen_kwargs['creationflags'] = (
            getattr(subprocess, 'DETACHED_PROCESS', 0)
            | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
    try:
        t0 = time.time()
        proc = subprocess.Popen(args, **popen_kwargs)
        log.info('已发出启动命令：pid=%s 端口=%s profile_dir=%s', proc.pid, port, profile_dir)
    except OSError as e:
        log.error('启动 Chrome 失败：%s', e)
        return False, f'启动 Chrome 失败：{e}'

    # 等调试端口就绪
    deadline = time.time() + WAIT_SECONDS
    ready = False
    while time.time() < deadline:
        if isAlive(port):
            ready = True
            break
        if proc.poll() is not None:      # 进程已经退出（profile 冲突 / 参数问题等）
            break
        time.sleep(0.25)
    log.info('等端口 %s 就绪：%.2fs ready=%s', port, time.time() - t0, ready)
    if not ready:
        log.warning('浏览器没起来：端口 %s（%g 秒内未就绪，pid=%s）', port, WAIT_SECONDS, proc.pid)
        return False, f'浏览器没起来：端口 {port} 在 {WAIT_SECONDS:g} 秒内未就绪'
    return True, proc.pid


def _ensureBrowser(p, profile_name):
    """保证端口 p 上有浏览器在跑（没有就启动），失败返回 (False, msg)。"""
    if isAlive(p):
        log.info('端口 %s 已有浏览器在运行，直接复用', p)
        return True, ''
    ports = _loadPorts()
    # 同一个 profile 不允许被两个存活的浏览器共用（Chrome 会把新窗口并进旧实例，新端口不生效）
    for key, rec in ports.items():
        if rec.get('profile') == profile_name and isAlive(int(key)):
            log.warning('profile %s 已被端口 %s 的浏览器占用', profile_name, key)
            return False, f'profile「{profile_name}」已被端口 {key} 的浏览器占用'
    profile_dir = (profile_name if os.path.isabs(profile_name)
                   else os.path.join(PROFILES_DIR, profile_name))
    os.makedirs(profile_dir, exist_ok=True)
    good, info = _startChrome(p, profile_dir)
    if not good:
        return False, info
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    ports[str(p)] = {'port': p, 'profile': profile_name, 'profile_dir': profile_dir,
                     'pid': info, 'started_at': now, 'last_used_at': now}
    _savePorts(ports)
    return True, ''


@logCall
def sendCode(phone='15016325502'):
    """打开拼多多登录页 → 手机登录 → 同意协议 → 填手机号 phone → 点「发送验证码」。

    phone  手机号，默认 15016325502；为空则取 config.json 的 phone，再空则 fail

    端口 / profile / 登录页地址读项目根 config.json。
    返回统一格式 {'code','msg','result'}：
        成功 result = {port, profile, phone, url, current_url, title, button_text}
        失败 result = {}
    """
    cfg = loadConfig()
    p = resolvePort()
    profile_name = str(cfg.get('profile') or '').strip() or f'port-{p}'
    url = str(cfg.get('url') or '').strip() or HOME_URL
    phone = str(phone or '').strip() or str(cfg.get('phone') or '').strip()
    log.info('开始：port=%s profile=%s phone=%s url=%s', p, profile_name, phone, url)

    if not phone:
        return fail('请传手机号 phone')

    # 1. 浏览器（没有就启动）
    good, msg = _ensureBrowser(p, profile_name)
    if not good:
        return fail(msg)
    log.info('1 浏览器就绪：端口 %s profile=%s', p, profile_name)

    # 2. 载入登录页 + 页面操作
    try:
        t0 = time.time()
        tab = connect(p)
        tab.get(url)
        tab.wait.doc_loaded()
        log.info('2 登录页加载：%.2fs %s', time.time() - t0, tab.url)

        # 2.1 切到「手机登录」
        tab.ele('css:.phone-login', timeout=5).click()
        tab.wait(0.3)

        # 2.2 同意协议（真正的点击元素是 i.agreement-icon，不是旁边的 label）
        tab.ele('css:i.agreement-icon', timeout=5).click()
        tab.wait(0.2)

        # 2.3 填手机号（清空后输入，输入后 #code-button 才从 disabled 变可用）
        inp = tab.ele('css:input#user-mobile', timeout=5)
        inp.clear()
        inp.input(phone)
        log.info('3 已填手机号：%s', phone)

        # 2.4 点「发送验证码」
        btn = tab.ele('css:button#code-button', timeout=5)
        btn.wait.enabled(timeout=3)
        btn.click()
        tab.wait(1)
        button_text = btn.text if btn else ''
        log.info('4 已点击发送验证码：按钮文案=%s', button_text)
    except Exception as e:                      # noqa: BLE001  DrissionPage 各种异常统一兜底
        log.error('页面操作失败：%s', e)
        return fail(f'页面操作失败：{e}')

    result = {
        'port': p,
        'profile': profile_name,
        'phone': phone,
        'url': url,
        'current_url': tab.url,
        'title': tab.title,
        'button_text': button_text,
    }
    log.info('成功：已为 %s 点击发送验证码（端口 %s）', phone, p)
    return ok('发送成功，收到验证码后请使用loginByCode完成登录', result)

"""配置常量（module 层公共依赖）：项目根、默认端口、拼多多移动端登录页、data/ 路径。

项目根 = 向上第一个含 `AGENTS.md` 或 `.git` 的目录，所以从任何子目录跑都能定位。
默认地址 HOME_URL = 拼多多移动端登录页 https://mobile.yangkeduo.com/login.html。
全局配置在项目根 config.json（port / profile / url / phone），用 loadConfig() 读。
运行时数据都在项目 data/ 下（已 gitignore）：ports.json（端口/profile 分配表）、profiles/（浏览器 profile）。
"""
import json
import os

_HOME_URL = 'https://mobile.yangkeduo.com/login.html'


def projectRoot(start=None):
    """向上查找含 AGENTS.md 或 .git 的目录（找不到就返回起点）。"""
    cur = os.path.abspath(start or os.path.dirname(os.path.abspath(__file__)))
    while True:
        if (os.path.exists(os.path.join(cur, 'AGENTS.md'))
                or os.path.exists(os.path.join(cur, '.git'))):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return cur
        cur = parent


PROJECT_ROOT = projectRoot()
HOME_URL = _HOME_URL
DATA_DIR = os.path.join(PROJECT_ROOT, 'data')
LOG_DIR = os.path.join(DATA_DIR, 'logs')

# 运行时数据都在项目 data/ 下（已 gitignore）：端口分配表 + 浏览器 profile
PORTS_PATH = os.path.join(DATA_DIR, 'ports.json')
PROFILES_DIR = os.path.join(DATA_DIR, 'profiles')
DEFAULT_PORT = 11000

# 项目根目录的全局配置文件（端口 / profile / 登录页 / 默认手机号）
CONFIG_PATH = os.path.join(PROJECT_ROOT, 'config.json')
_DEFAULTS = {
    'port': DEFAULT_PORT,
    'profile': '',                # 空 = port-<端口>
    'url': HOME_URL,
    'phone': '15016325502',
    'wechatContact': '泰运',        # 碰到安全校验时把二维码发微信给谁
    'wechatCtrl': os.path.join(os.path.expanduser('~'), '.pi', 'agent', 'skills',
                               'wechat-ctrl', 'wechat_ctrl.exe'),
}


def loadConfig():
    """读项目根 config.json（不存在/坏掉→全用默认），与默认值合并后返回 dict。

    空字符串 / null 的项走默认值。
    返回 {port, profile, url, phone, wechatContact, wechatCtrl}
    """
    cfg = dict(_DEFAULTS)
    try:
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return cfg
    if isinstance(data, dict):
        for k, v in data.items():
            if not isinstance(k, str):
                continue
            if v is None or (isinstance(v, str) and not v.strip()):
                continue
            cfg[k] = v
    return cfg


__all__ = ['projectRoot', 'PROJECT_ROOT', 'HOME_URL', 'DATA_DIR', 'LOG_DIR',
           'PORTS_PATH', 'PROFILES_DIR', 'DEFAULT_PORT', 'CONFIG_PATH', 'loadConfig']

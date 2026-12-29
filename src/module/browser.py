"""浏览器连接（module 层公共依赖，不是基础函数）：端口解析 / 探测 / 连接 DrissionPage、读 cookie 与 localStorage。

只连接「已经启动的」调试浏览器（端口不在就报错），不会自己另起一个无 profile 的 Chrome。
"""
import json
import socket

from module.config import DEFAULT_PORT, loadConfig

__all__ = ['resolvePort', 'isAlive', 'connect', 'cookiesDict', 'localStorage']


def resolvePort(port=None):
    """端口为空（None / '' / 0）→ 读 config.json 的 port（没配就是 11000），否则转 int。"""
    text = str(port or '').strip()
    if text:
        return int(text)
    return int(loadConfig().get('port') or DEFAULT_PORT)


def isAlive(port, timeout=0.8):
    """端口是否在监听（Chrome 调试端口是否在跑）。"""
    try:
        with socket.create_connection(('127.0.0.1', int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def connect(port=None):
    """连接指定端口的 Chrome，返回最新标签页 tab；端口没浏览器在跑时抛 RuntimeError。"""
    from DrissionPage import Chromium, ChromiumOptions
    p = resolvePort(port)
    if not isAlive(p):
        raise RuntimeError(f'端口 {p} 没有浏览器在运行（先调用 sendCode 打开）')
    browser = Chromium(ChromiumOptions().set_local_port(p))
    tab = browser.latest_tab
    tab.set.timeouts(base=10, page_load=30)
    return tab


def cookiesDict(tab):
    """tab 的全部 cookie → {name: value}。"""
    return {c.get('name', ''): c.get('value', '') for c in tab.cookies(all_domains=True)}


def localStorage(tab):
    """当前页面 localStorage → dict（读不到 / 解析失败返回 {}）。"""
    raw = tab.run_js('return JSON.stringify(Object.assign({}, localStorage))') or '{}'
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}

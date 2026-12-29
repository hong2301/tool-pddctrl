"""判断拼多多是否已登录（基础函数）：只读指定端口浏览器的 cookie + localStorage，不碰页面。

    isLogin()              # 默认端口 11000
    isLogin(port=11002)

判定依据（实测登录前后对比）：
    登录成功后新增 cookie：
        PDDAccessToken   登录令牌（关键）
        pdd_user_id      用户 id（数字）
        pdd_user_uin     用户 uin（下划线分隔串，与 localStorage 的 830d7c3797f9909d 同值）
    → logged_in = PDDAccessToken 非空 且 pdd_user_id 非空
"""
from module.browser import connect, cookiesDict, localStorage, resolvePort
from module.config import DEFAULT_PORT
from module.logger import getLogger, logCall
from module.response import fail, ok

__all__ = ['isLogin']
log = getLogger('atoms.isLogin')

# localStorage 里与 pdd_user_uin 同值的 key（实测，hash 名；只作为交叉校验的附加信息）
_LOCAL_UIN_KEY = '830d7c3797f9909d'


@logCall
def isLogin(port=DEFAULT_PORT):
    """判断指定端口的浏览器当前是否已登录拼多多。

    port  调试端口，默认 11000（传 None / '' 也走默认）

    返回统一格式 {'code','msg','result'}：
        成功 result = {logged_in, user_id, user_uin, has_token, local_uin_match, url}
        失败 result = {}（端口没浏览器在跑等）
    """
    p = resolvePort(port)
    log.info('开始：port=%s', p)
    try:
        tab = connect(p)
    except Exception as e:                      # noqa: BLE001 端口不活 / 连接失败
        log.error('连接端口 %s 失败：%s', p, e)
        return fail(str(e))

    cookies = cookiesDict(tab)
    token = cookies.get('PDDAccessToken', '')
    user_id = cookies.get('pdd_user_id', '')
    user_uin = cookies.get('pdd_user_uin', '')
    logged_in = bool(token) and bool(user_id)

    ls = localStorage(tab)
    local_uin = str(ls.get(_LOCAL_UIN_KEY, '') or '')
    local_uin_match = bool(user_uin) and local_uin == user_uin

    result = {
        'logged_in': logged_in,
        'user_id': user_id,
        'user_uin': user_uin,
        'has_token': bool(token),
        'local_uin_match': local_uin_match,
        'url': tab.url,
    }
    log.info('判定：logged_in=%s user_id=%s has_token=%s local_uin_match=%s url=%s',
             logged_in, user_id, bool(token), local_uin_match, tab.url)
    return ok(f"已登录：user_id {user_id}" if logged_in else '未登录', result)

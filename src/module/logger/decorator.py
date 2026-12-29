"""日志模块 · 函数调用装饰器。

给对外函数加一行 `@logCall`，就能自动记录：

    进入      函数名 + 入参（长文本/大对象会压缩成一行摘要）
    返回      耗时 + 返回值摘要（识别统一返回格式 {code, msg, result}）
    异常      完整 traceback（然后原样抛出，不影响原有错误处理）

参数与返回值都做了截断，避免把整段内容写进日志。
"""
import functools
import inspect
import time

from .core import getLogger

TEXT_LIMIT = 160

# 参数名里出现这些词的，日志里一律打码（密码、token、密钥）
_SENSITIVE = ('password', 'passwd', 'pwd', 'token', 'secret', 'api_key', 'apikey', 'key')


def _mask(fn, args, kwargs):
    """按参数名给敏感入参打码，避免密码 / token 落到日志里。"""
    try:
        names = list(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        names = []

    def bad(name):
        return any(w in str(name).lower() for w in _SENSITIVE)

    safe_args = tuple('***' if (i < len(names) and bad(names[i])) else v
                      for i, v in enumerate(args))
    safe_kwargs = {k: ('***' if bad(k) else v) for k, v in kwargs.items()}
    return safe_args, safe_kwargs


def _brief(value, limit=TEXT_LIMIT):
    """把参数/返回值转成简短一行。"""
    if isinstance(value, str):
        text = value.replace('\n', '\\n')
        return text if len(text) <= limit else f'{text[:limit]}…(+{len(text) - limit}字)'
    if isinstance(value, (int, float, bool)) or value is None:
        return repr(value)
    if isinstance(value, (list, tuple, set)):
        simple = all(isinstance(v, (str, int, float, bool, type(None))) for v in value)
        if simple and len(value) <= 4:
            text = repr(value)
            return text if len(text) <= limit else text[:limit] + '…'
        return f'{type(value).__name__}({len(value)})'
    if isinstance(value, dict):
        if not value:
            return '{}'
        keys = list(value)[:6]
        more = '…' if len(value) > 6 else ''
        return f'dict(keys={keys}{more})'
    return f'<{type(value).__name__}>'


def summarize(result):
    """对统一返回格式 {code, msg, result} 做摘要；其它类型只报类型。"""
    if isinstance(result, dict) and ('code' in result or 'status' in result):
        data = result.get('result') if 'result' in result else result.get('data')
        if isinstance(data, list):
            data_desc = f'list({len(data)})'
            if data and isinstance(data[0], dict) and 'name' in data[0]:
                data_desc += f" 首项={data[0].get('name')!r}"
        elif isinstance(data, dict):
            data_desc = f'dict({list(data)[:6]})'
        else:
            data_desc = _brief(data)
        status = result.get('code') if 'code' in result else result.get('status')
        message = result.get('msg') if 'msg' in result else result.get('message')
        return f'{status} | {message} | result={data_desc}'
    return _brief(result)


def logCall(func=None, *, show_args=True, show_result=True, level=None):
    """记录函数调用（入参 / 返回值摘要 / 耗时 / 异常）。

    用法::

        @logCall
        def login(...): ...

        @logCall(show_args=False)         # 不记录入参（比如参数里有密钥）
        def chat(...): ...
    """
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            logger = getLogger(getattr(fn, '__module__', ''))
            name = fn.__name__
            if show_args:
                safe_args, safe_kwargs = _mask(fn, args, kwargs)
                logger.info('%s → args=%s kwargs=%s', name, _brief(safe_args), _brief(safe_kwargs))
            else:
                logger.info('%s →（入参略）', name)

            started = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:
                logger.exception('%s ✗ 异常 %.2fs: %s', name, time.perf_counter() - started, exc)
                raise
            cost = time.perf_counter() - started
            if show_result:
                logger.log(level or 20, '%s ← %.2fs | %s', name, cost, summarize(result))
            else:
                logger.log(level or 20, '%s ← %.2fs', name, cost)
            return result

        return wrapper

    return decorator if func is None else decorator(func)

"""统一返回格式（module 层公共依赖，不是基础函数）。

全项目对外函数统一返回：

    {'code': 0, 'msg': '说明', 'result': {...}}      # 成功：code == 0
    {'code': 非0, 'msg': '失败原因', 'result': {...}}  # 失败：code != 0

数据一律放 result；没有数据时 result = {}。
调用方统一判断 code == 0 即成功。

用法
    from module.response import ok, fail

    return ok('登录成功', {'port': 10000})
    return fail('没找到浏览器')
"""


def ok(msg='ok', result=None):
    """成功返回统一格式：{'code': 0, 'msg': msg, 'result': result}。

    数据一律放 result；没有数据时 result 为 {}。
    """
    return {
        'code': 0,
        'msg': msg,
        'result': result if result is not None else {},
    }


def fail(msg='失败', result=None, code=1):
    """失败返回统一格式：{'code': code, 'msg': msg, 'result': result}。

    code 默认 1（非 0 即失败，需要细分时由调用方传）；数据放 result，没有时 {}。
    """
    return {
        'code': code if code else 1,
        'msg': msg,
        'result': result if result is not None else {},
    }


__all__ = ['ok', 'fail']

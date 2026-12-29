# checkVerify

> 模块：**atoms**（基础函数）
> 源码文件：`atoms/checkVerify/index.py`

## 一句话

检测指定端口的浏览器当前是否出现拼多多安全校验（跳验证页 / 页面提示验证）。

## 函数签名

```python
def checkVerify(port=None)
```

## 开发细节

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `port` | `None` | 调试端口；不传读 `config.json` 的 `port`（11000） |

### 判定依据（实测）

1. **URL**（主）：含 `psnl_verification` 或 `VerifyAuthToken`
   —— 触发安全校验时跳到 `https://mobile.yangkeduo.com/psnl_verification.html?VerifyAuthToken=…&from=…`
   （页面上是二维码 / 滑块等验证 JS：`qrcode_verify` `slider_verify` `gesture_verify` 等，需要手机扫码，脚本做不了）
2. **页面文本**（兜底）：正则 `安全验证|安全校验|请完成验证|完成验证后|扫码验证|滑动验证|验证后继续`

### 返回

```python
# 正常
{'code': 0, 'msg': '未出现安全校验',
 'result': {'verify': False, 'kind': '', 'url': 'https://mobile.yangkeduo.com/search_result.html?...'}}
# 出现安全校验
{'code': 0, 'msg': '出现安全校验：跳转到了验证页',
 'result': {'verify': True, 'kind': 'url', 'url': 'https://mobile.yangkeduo.com/psnl_verification.html?...'}}
```

注意：`code=0` 只表示检测成功执行，**有没有校验看 `result.verify`**。

### 相关

- 触发时机：搜索 / 浏览过频时（`/proxy/api/search` 可能返回空或跳转验证页）
- 页面出现「系统繁忙，请稍后再试」是另一种频控，不是校验页（`verify=False`）

## 代码

- `index.py` —— 本函数实现

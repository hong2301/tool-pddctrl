# sendCode

> 模块：**atoms**（基础函数）
> 源码文件：`atoms/sendCode/index.py`（原 `login` 改名过来的）

## 一句话

打开拼多多登录页，切「手机登录」→ 勾「同意」（点 `i.agreement-icon`）→ 填手机号 → 点「发送验证码」。

## 函数签名

```python
def sendCode(phone='15016325502')
```

## 开发细节

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `phone` | `'15016325502'` | 手机号（为空则取 `config.json` 的 `phone`，再空则 `fail('请传手机号 phone')`） |

端口 / profile / 登录页地址不传参，读项目根 `config.json`（`port` / `profile` / `url`）。

### 流程

1. 保证 `config.json` 里的端口有浏览器：端口已在跑 → 复用；否则启动 Chrome 调试浏览器
   （`--remote-debugging-port --user-data-dir data/profiles/<profile> --window-size=430,932 --no-first-run --no-default-browser-check --disable-popup-blocking`），
   轮询端口就绪（最多 10s），写 `data/ports.json`；同一 profile 被别的端口占用则 `fail`
2. `tab.get(登录页)` + `wait.doc_loaded()`
3. 点 `div.phone-login`（手机登录）→ 等 0.3s
4. 点 `i.agreement-icon`（同意）→ 等 0.2s（注意：点旁边 `label.agreement-label` **不生效**，必顶点图标）
5. `input#user-mobile`：`clear()` 后 `input(phone)`
6. `button#code-button`：`wait.enabled(timeout=3)`（输入手机号后 disabled 属性才消失）→ `click()` → 等 1s
7. 读按钮文案（发送后可能变「重新发送 / 60s」）返回

### 实测页面元素（login.html）

| 元素 | 说明 |
|---|---|
| `div.phone-login`（text 手机登录，`data-active="yellow"`） | 切到手机登录 |
| `i.agreement-icon` | 点它 = 同意协议（无真实 checkbox input）；`label.agreement-label` 点不动，不要用 |
| `input#user-mobile`（type=tel） | 手机号输入框 |
| `button#code-button`（text 发送验证码，初始带 `disabled`） | 输入手机号后变可用 |

### 返回

```python
{
  'code': 0,
  'msg': '发送成功，收到验证码后请使用loginByCode完成登录',
  'result': {
    'port': 11000,
    'profile': 'port-11000',
    'phone': '15016325502',
    'url': 'https://mobile.yangkeduo.com/login.html',
    'current_url': 'https://mobile.yangkeduo.com/login.html',
    'title': '登录',
    'button_text': '发送验证码',
  },
}
# 失败：{'code': 1, 'msg': '页面操作失败：…', 'result': {}}
```

### 数据位置（都在项目 data/ 下，已 gitignore）

```
data/ports.json              端口分配表
data/profiles/port-<端口>/   浏览器 profile（--user-data-dir）
data/logs/run.log            运行日志
```

### 备注

- 只负责点到「发送验证码」这一步；填验证码登录用 `loginByCode(phone, code)`
- 不会关闭浏览器
- 登录态判断用 `isLogin(port)`

## 代码

- `index.py` —— 本函数实现

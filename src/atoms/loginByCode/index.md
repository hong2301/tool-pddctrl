# loginByCode

> 模块：**atoms**（基础函数）
> 源码文件：`atoms/loginByCode/index.py`

## 一句话

在拼多多登录页填手机号 + 验证码 → 同意协议 → 点「登录」→ 轮询 `isLogin` 确认登录成功。

## 函数签名

```python
def loginByCode(phone='15016325502', code='')
```

## 开发细节

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `phone` | `'15016325502'` | 手机号（为空则取 `config.json` 的 `phone`） |
| `code` | `''` | 短信验证码，**必填**（为空直接 `fail('请传验证码 code')`） |

端口 / profile / 登录页地址不传参，读项目根 `config.json`（`port` / `profile` / `url`）。

### 流程

1. 连接端口浏览器；当前标签页 path 不是 `/login.html` → `tab.get(登录页)` + `doc_loaded()`
2. `input#user-mobile` 的值 ≠ `phone` → `clear()` + `input(phone)`（不一致就改成 phone）
3. `input#input-code`：`clear()` + `input(code)`
4. 同意协议：`i.agreement-icon` 的 class 里没有 `checked` → 点 `i.agreement-icon`（不是 `label.agreement-label`）
5. `button#submit-button`：`wait.enabled(timeout=3)` → `click()`
6. 轮询 `isLogin(port)`：最多 `LOOP_TIMES = 3` 次，每次间隔 `LOOP_INTERVAL = 1s`（内部常量）
   - `result.logged_in == True` → 返回成功（带 `user_id` / 第几次成功）
   - 3 次都没登录上 → `fail`

### 页面元素（login.html）

| 元素 | 用途 |
|---|---|
| `input#user-mobile` | 手机号 |
| `input#input-code` | 验证码 |
| `i.agreement-icon` | 同意协议（勾选后 class 带 `checked`） |
| `button#submit-button` | 登录 |

### 返回

```python
{
  'code': 0,
  'msg': '登录成功：user_id 1480138690952',
  'result': {
    'logged_in': True,
    'user_id': '1480138690952',
    'tries': 1,
    'isLogin': {'logged_in': True, 'user_id': '1480138690952', 'user_uin': '...',
                'has_token': True, 'local_uin_match': True, 'url': '...'},
  },
}
# 3 次都没登录上：
{'code': 1, 'msg': '登录失败：3 次检查都没检测到登录态（每次间隔 1s）',
 'result': {'logged_in': False, 'tries': 3, 'isLogin': {...}}}
```

### 备注

- 登录成功后页面会跳到 `index.html`；`isLogin` 只看 cookie（`PDDAccessToken` + `pdd_user_id`）
- 不校验验证码错没错（登录失败由第 6 步轮询判定）

## 代码

- `index.py` —— 本函数实现

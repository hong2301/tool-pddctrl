# isLogin

> 模块：**atoms**（基础函数）
> 源码文件：`atoms/isLogin/index.py`

## 一句话

判断指定端口的 Chrome 浏览器当前是否已登录拼多多（读 cookie + localStorage，不操作页面）。

## 函数签名

```python
def isLogin(port=11000)
```

## 开发细节

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `port` | `11000` | Chrome 调试端口；传 `None` / `''` 也走默认。端口没浏览器在跑直接 `fail`，不会自己起浏览器 |

### 流程

1. 连接端口已有浏览器（`module.browser.connect`，端口不活 → `fail('端口 xxx 没有浏览器在运行…')`）
2. 读全部 cookie → `{name: value}`
3. 读当前页 localStorage
4. 判定：
   - `logged_in = bool(PDDAccessToken) and bool(pdd_user_id)`
   - `local_uin_match = localStorage['830d7c3797f9909d'] == cookie.pdd_user_uin`（附加交叉校验，不决定 logged_in）

### 实测对比（登录前 → 登录后，端口 11000）

| 来源 | 登录前 | 登录后新增 |
|---|---|---|
| cookie | `njrpl` `_nano_fp` `language` `region` `currency` `webp` `jrpl` `api_uid` `dilx` `pdd_vds` | `PDDAccessToken`、`pdd_user_id`、`pdd_user_uin` |
| localStorage | `btp_report_time` `pdd_monitor_build_version` `h_wjrpl` `h_dkrjl` `_nano_fp` | `830d7c3797f9909d`（= `pdd_user_uin`）、`0e4f9612e0fbe579`、`anti_pre_sig`、`LastPersonalMsg`、`pdd_layer_ack_map` |

### 返回

```python
{
  'code': 0,
  'msg': '已登录：user_id 1480138690952',
  'result': {
    'logged_in': True,
    'user_id': '1480138690952',
    'user_uin': 'IL67G62E3UWVQKM7ILXUEPZ7WY_GEXDA',
    'has_token': True,
    'local_uin_match': True,
    'url': 'https://mobile.yangkeduo.com/index.html?...',
  },
}
# 未登录：
{'code': 0, 'msg': '未登录', 'result': {..., 'logged_in': False, 'has_token': False, ...}}
# 端口没浏览器：
{'code': 1, 'msg': '端口 11000 没有浏览器在运行（先调用 login 打开）', 'result': {}}
```

### 备注

- 只看本地登录痕迹（token 是否在），**不校验 token 是否过期**；需要严格校验时后续加接口请求验证
- `830d7c3797f9909d` 这个 localStorage key 是 hash 名，若拼多多改版可能失效；`logged_in` 不依赖它

## 代码

- `index.py` —— 本函数实现

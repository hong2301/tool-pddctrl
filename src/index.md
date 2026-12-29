# src —— 拼多多控制器（pddctrl）源码

| 目录 | 是什么 | 说明 |
|---|---|---|
| `atoms/` | **基础函数** | 6 个：`sendCode`（发验证码）、`loginByCode`（填手机号+验证码登录）、`isLogin`（读 cookie 判断是否已登录）、`checkVerify`（检测安全校验）、`queryGoods`（搜索商品：关键词/排序/滚动加载）、`getGoodsDetail`（商品链接 → 标题/价格/参数/图片 OCR） |
| `features/` | **执行函数（组合函数）** | 0 个（待补） |
| `module/` | **公共依赖** | `response.py`（统一返回 ok/fail）、`config.py`（常量 + `loadConfig()` 读项目根 `config.json`）、`browser.py`（端口解析/连接/读 cookie 与 localStorage）、`logger/`（统一日志） |
| `console/` | **Web 测试控制台** | 自动扫描 atoms/features 函数文件夹生成页面，点按钮动态调用 |
| `tmp/` | 临时代码 | 已 gitignore，只留 `.gitkeep` |

每个函数一个文件夹，文件夹里：

- `index.md` —— 用途 / 签名 / 参数 / 返回 / 备注（控制台从 `## 一句话` 和 `## 函数签名` 读取）
- `index.py` —— 该函数的代码

模块入口：`atoms/index.md`、`features/index.md`、`module/index.md`、`console/index.md`。

全局配置在项目根 `config.json`：`port` / `profile` / `url`（登录页）/ `phone`。

运行时数据（在 `../data/`，已 gitignore）：`ports.json`（端口/profile 分配表）、
`profiles/`（浏览器 profile）、`logs/run.log`（运行日志）。

统一返回格式：`{'code': 0|非0, 'msg': '说明', 'result': 数据}`（`code=0` 成功；数据放 `result`，没有就 `{}`），用 `module.response` 的 `ok()` / `fail()`。

统一日志：`data/logs/run.log`（+ 终端），用 `module.logger` 的 `getLogger` / `@logCall`（敏感入参自动打码）。

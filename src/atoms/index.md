# atoms —— 基础函数

基础函数（单一动作、不认识拼多多的业务概念）。
组合函数（features）用它们拼业务；函数之间互相不依赖业务状态。

**返回约定（全项目统一）**：`{'code': 0|非0, 'msg': '说明', 'result': 数据}` ——
`code=0` 成功；数据一律放 `result`，没有数据时 `result={}`。
`ok()` / `fail()` 与配置常量不在这里（不是基础函数），在 `src/module/`：
`from module.response import ok, fail`、`from module.config import ...`。

共 6 个函数文件夹（每个函数一个文件夹：`index.md` + `index.py`）。

端口 / profile / 登录页地址 / 默认手机号读项目根 `config.json`（见 `module/config.py` 的 `loadConfig()`）。

| 函数 | 一句话 |
|---|---|
| [sendCode](sendCode/index.md) | 打开拼多多登录页，手机登录 → 同意协议 → 填手机号 → 点「发送验证码」。 |
| [loginByCode](loginByCode/index.md) | 登录页填手机号 + 验证码 → 同意协议 → 点「登录」→ 轮询 `isLogin` 确认登录成功。 |
| [isLogin](isLogin/index.md) | 判断指定端口的浏览器当前是否已登录拼多多（读 cookie 的 `PDDAccessToken` + `pdd_user_id`，不碰页面）。 |
| [checkVerify](checkVerify/index.md) | 检测当前是否出现拼多多安全校验（跳 `psnl_verification.html` 或页面提示验证）。 |
| [queryGoods](queryGoods/index.md) | 搜索商品：关键词查询 + 排序（综合/销量/价格升降序）+ 滚动加载多页，解析 `/proxy/api/search` 返回商品列表。 |
| [getGoodsDetail](getGoodsDetail/index.md) | 输入商品链接 → 从详情页 React fiber 取标题/价格/详情参数/商品图/详情图，图片统一 OCR 成文字。 |

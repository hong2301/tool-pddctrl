# 拼多多控制器（pddctrl）· AGENTS

## 1. 简介

控制拼多多（mobile.yangkeduo.com 移动端，默认登录页）的工具集，代码分两层：**基础函数 `src/atoms/`** + **执行函数 `src/features/`**，每个函数一个文件夹（`index.md` 记录细节用法 + `index.py` 实现）。

```
pddctrl/
├── src/
│   ├── atoms/        基础函数（单一动作，不认识业务）
│   ├── features/     执行函数（组合函数，把 atoms 串成业务）
│   ├── module/       公共依赖：
│   │                 ├── logger/     统一日志（getLogger / logCall → data/logs/run.log + 终端）
│   │                 ├── response.py 统一返回 ok() / fail()
│   │                 ├── config.py  常量 + loadConfig() 读项目根 config.json
│   │                 ├── browser.py 浏览器连接：resolvePort / isAlive / connect / cookiesDict / localStorage
│   │                 ├── ocr.py     图片 OCR：ocr(image) / ocrMany(images, workers=4) / dedupeLines(text)
│   │                 └── verify.py  安全校验自动求助：inVerify / handleVerify（二维码发微信给泰运）
│   ├── console/      Web 测试控制台（自动扫描 atoms/features，生成页面点按钮调用）
│   └── tmp/          临时代码（已 gitignore，仅留 .gitkeep）
├── dist/             打包产物
├── doc/              项目文档
├── config.json       全局配置：port / profile / url / phone / wechatContact(泰运) / wechatCtrl(wechat_ctrl.exe 路径)
├── data/             运行时数据（已 gitignore）：ports.json / profiles/ / logs/run.log
└── AGENTS.md         本文件
```

通用约定：
- 统一返回：`{'code': 0|非0, 'msg': '说明', 'result': 数据}`；`code=0` 成功，数据一律放 `result`，没有就 `{}`（`from module.response import ok, fail`）
- 统一日志：`from module.logger import getLogger, logCall`，写 `data/logs/run.log` + 终端；函数内每步用 `log.info` 打点带耗时
- 浏览器：Chrome 调试浏览器，端口 + profile 一一对应；profile 目录在 `data/profiles/<profile>`，端口分配表 `data/ports.json`（默认端口 11000，profile 默认 `port-<端口>`）
- 测试控制台：`python src/console/console.py`（默认 `0.0.0.0:8789`，8788 被头歌控制器占用），自动列出全部函数并生成表单；只改代码不用重启（按 mtime 自动 reload）
- 临时代码不要放项目根，统一放 `src/tmp/`
- 文档同步：新增/改动函数要同步 `<函数>/index.md`、`src/atoms/index.md`（或 features）、`src/index.md`、本文件
- 安全校验：`queryGoods` / `getGoodsDetail` 每次加载后都用 `module.verify.handleVerify(tab, scene)` 检查；碰到 `psnl_verification.html` 自动把二维码图片（SVG 原尺寸截图→最近邻放大）发微信给 `config.json` 的 `wechatContact`（泰运）（**只发图不发文字**），然后返回 `fail('出现安全校验：二维码已发微信给「泰运」，扫码后重试')`；发送失败/没找到二维码也 `fail`（直接停止，必须过验证）
- 风控：拼多多频控很严，短时间多次自动搜索/点排序会进「系统繁忙，请稍后再试」（几分钟恢复）；更重的风控会把 `/proxy/api/search` 响应加密成 `{"rc-res-data": ...}`（页面自身能解密，脚本拿不到 items；重新登录换 session 可恢复）。**不要循环刷**
- 搜索页必须走真实链路（首页→搜索框→中间页→搜索），直接 `tab.get(search_result.html?search_key=...)` 会被风控；排序按钮用 JS click（坐标点击会被下拉遮罩挡住）；「综合」是下拉（要点菜单项「综合排序」）
- 页面数据：商品搜索靠监听 `/proxy/api/search`；商品详情/搜索页有时也能从 React fiber（`__reactContainer$` → `memoizedProps.goods`）拿
- OCR：一律用 `module.ocr`（`ocrMany` 多线程并发，相同图去重；`dedupeLines` 按行去重）
- 验证码/登录要点：手机验证码登录常被拦（提示要求 App 扫码登录）→ 只能扫码；扫码后可能弹「安全验证」（选历史收货人姓名/收货地址）；通过后可能跳回 login 要重扫
- `run_js` 坑：`tab.run_js('return ' + js)` 时 js 字符串**开头不能有换行**（ASI 会把 `return` 断掉）

## 3. 环境依赖

- Python 3.14（本机）
- `DrissionPage` 4.1.1.4（Chrome CDP 接管，不下载浏览器；本机 Chrome）
- `rapidocr_onnxruntime` + `opencv-python` + `numpy`（OCR）
- `requests`（下载图片）
- 微信通知：`wechat_ctrl.exe`（本机 wechat-ctrl skill，路径配在 `config.json` 的 `wechatCtrl`）

## 4. 常用命令

```bash
# 测试控制台（默认 0.0.0.0:8789 → http://127.0.0.1:8789）
python src/console/console.py

# 命令行直接调（项目根，注意 PYTHONPATH=src）
PYTHONPATH=src python -c "from atoms.queryGoods.index import queryGoods; print(queryGoods())"
PYTHONPATH=src python -c "from atoms.getGoodsDetail.index import getGoodsDetail; print(getGoodsDetail())"
```

- 日志：`data/logs/run.log`（+ 终端）
- 运行数据：`data/ports.json`（端口→profile/pid）、`data/profiles/<profile>/`（Chrome user-data-dir）、`data/logs/`
- 临时文件：系统 `%TEMP%`（用完清掉）；项目内临时脚本放 `src/tmp/`

## 2. 函数列表

### 基础函数（`src/atoms/`，6 个）

> 全局配置放项目根 `config.json`：`port`(11000) / `profile`(port-11000) / `url`(登录页) / `phone`(15016325502)，用 `module.config.loadConfig()` 读；sendCode / loginByCode 不再收 port/profile 参数。

| 函数 | 签名 | 一句话 |
|---|---|---|
| [sendCode](src/atoms/sendCode/index.md) | `sendCode(phone='15016325502')` | 打开登录页，手机登录 → 同意协议 → 填手机号 → 点「发送验证码」 |
| [loginByCode](src/atoms/loginByCode/index.md) | `loginByCode(phone='15016325502', code='')` | 填手机号 + 验证码 → 同意协议 → 点「登录」→ 轮询 `isLogin`（3 次 × 1s） |
| [isLogin](src/atoms/isLogin/index.md) | `isLogin(port=11000)` | 判断指定端口的浏览器当前是否已登录拼多多（读 cookie `PDDAccessToken` + `pdd_user_id`） |
| [checkVerify](src/atoms/checkVerify/index.md) | `checkVerify(port=None)` | 检测当前是否出现安全校验（跳 `psnl_verification.html` / 页面提示验证） |
| [queryGoods](src/atoms/queryGoods/index.md) | `queryGoods(keyword='手机壳', sort='default', pages=1)` | 搜索商品：关键词 + 排序（default/_sales/price/_price）+ 滚动加载，监听 `/proxy/api/search` → 商品 `{name, price, image_ocr, link}`（图片 4 线程 OCR + 按行去重） |
| [getGoodsDetail](src/atoms/getGoodsDetail/index.md) | `getGoodsDetail(link='https://mobile.yangkeduo.com/goods.html?goods_id=914457413016')` | 商品链接 → React fiber 取标题/价格(一个规格一个值)/详情参数/商品图/详情图，图片并发 OCR + 按行去重 |

### 执行函数（`src/features/`，0 个）

（暂无）

# console —— 测试控制台

本地 HTTP 控制台（**局域网 / 组网可访问**），方便点按钮测试函数。
**不手写函数清单**：自动扫描 `src/atoms/` 与 `src/features/` 下每个函数文件夹
（读 `index.md` 的「一句话」和「函数签名」），自动生成页面表单，调用时按需动态 import。
页面顶部是下划线式标签页：**基础**（atoms）/ **组合**（features），只有两个标签，不显示数量。

## 启动

```bash
python src/console/console.py                  # 默认 0.0.0.0:8789（局域网可访问；8788 被头歌控制器占用）
python src/console/console.py --port 8790
python src/console/console.py --host 127.0.0.1  # 只本机
```

启动后终端会打印地址：本机 / **组网（Tailscale 100.x，手机外部访问用这个）** / 局域网；
默认监听 `0.0.0.0`（所有网卡，含组网）。页面上方是标签页（基础 / 组合）；标题行靠右有一个搜索按钮，点它才会在下面展开搜索框（按名字 / 说明 / 模块过滤，只在当前 tab 内生效）。

## 手机通过组网访问

- 直连：`http://100.127.42.20:8788`（需 Windows 防火墙放行入站 8788/TCP；
  管理员 PowerShell：`netsh advfirewall firewall add rule name="pdd-console 8788" dir=in action=allow protocol=TCP localport=8788`）
- 不过防火墙：`tailscale serve --bg 8788`
  → 手机（同一 tailnet）打开 `https://<机器名>.<tailnet>.ts.net/`（已配：`https://sun-window.tail66034f.ts.net/`）
  停掉：`tailscale serve --https=443 off`；tailscale serve 指向本机 127.0.0.1:8788，所以控制台服务要保持着运行。

## 页面 / 接口

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/` | 控制台页面（每个函数一张卡片：说明 + 参数输入 + 调用按钮） |
| GET | `/api/ping` | 探活 `{'code': 0, 'msg': 'ok', 'result': {'service': 'pdd-console'}}` |
| GET | `/api/functions` | 自动扫描到的函数（`result` 里：`name` / `module` / `desc` / `params`） |
| POST | `/api/call` | `{'name': 'login', 'kwargs': {...}}` → **直接返回函数自己的 `{'code', 'msg', 'result'}`**（不再多包一层；调用本身失败时 traceback 在 `result` 里） |

接口本身（`/api/ping`、`/api/functions`）也用同一格式 `{'code': 0|非0, 'msg': '说明', 'result': 数据}`（`code=0` 成功）。

## 自动扫描规则

- 遍历 `src/atoms/<函数名>/` 与 `src/features/<函数名>/`
- 从 `index.md` 取：
  - `## 一句话` → 卡片说明
  - `## 函数签名` 里的 `def xxx(...)` → 函数名 + 参数（名字 / 默认值 / 类型）
  - 没有 `def` 签名的文件夹跳过
- 实现文件：`index.py`（每个函数文件夹 = `index.md` + `index.py`）
- 调用：把文件路径转成模块名（如 `atoms.launchBrowser.launchBrowser`）动态 import，
  取签名里的函数名执行；import 或执行失败会把 traceback 返回给页面

## 参数控件

| 默认值类型 | 控件 |
|---|---|
| 字面量 int / float | 数字输入（`int` / `float`） |
| 字面量 str | 文本输入，预填默认值（若签名代码块上方写了 `# 选项 参数名: a \| b \| c`，则渲染为单选 chips） |
| 字面量 bool | 一行 chips：`false` / `true`（默认值高亮，直接发送布尔值，没有「默认」这个选项） |
| 字面量 list（多选） | 一行 chips：「全部」+ 各选项（超出宽度横向滚动）；选中的高亮；点「全部」会把其它选项自动取消，点具体选项会取消「全部」；选项从 `# 选项 参数名: a \| b \| c` 取，默认值高亮 |
| `None` 或无默认 | 文本输入（留空 = 不传该参数） |
| 常量/表达式（如 `TAB_PORT`） | 文本输入，placeholder 显示默认表达式（留空 = 不传） |

## 页面布局

整页固定一屏（`body` 为 `100dvh` 纵向 flex），**没有单独的顶部 header**，从上到下就两块：

1. `#funcs`（`flex:1`，**内部滚动**）：当前 tab 的函数卡片（卡片圆角 16px）
2. `#output`（**底部输出抽屉**，紧贴屏幕底部、顶边两个圆角 `14px 14px 0 0`，默认收起仅 48px 高）：
   - 它的顶栏（`.out-head`）同时就是页面顶栏：标题「拼多多控制器」+ 基础/组合标签页 + 搜索按钮 + 复制按钮 + 展开/收起箭头
   - 点箭头 → 升起（展开 height `min(42dvh, 380px)`，手机 `min(50dvh, 460px)`）；再点收起
   - 高度变化有 `transition: height .22s ease`，升/降平滑；箭头同步旋转 180°
   - 点任意函数的调用按钮也会自动升起，调用结果直接看，不用往下滑
   - 卡片上的调用按钮是 **矩形圆角 6px** 的 ▶ 图标（30×28），**跟在函数标题同一行、靠右**；不带文字，title/aria-label = 调用 `<函数名>`

## 竖屏 / iOS（添加到主屏幕）

按 sun_space 资料库的《iOS-Web-开发细节》做的适配：

- `<head>`：`viewport-fit=cover`、`apple-mobile-web-app-capable=yes`（主屏幕打开不显示 Safari 工具栏）、
  `apple-mobile-web-app-status-bar-style=black`、`apple-mobile-web-app-title`、`theme-color`
- 图标（`src/console/assets/`，由 `console.py` 路由直接提供）：
  `/icon-16.png` `/icon-32.png`（标签页）、`/apple-touch-icon.png`（=icon-180.png，**180×180 不透明** PNG）、
  `/favicon.ico` `/icon.ico`（16/32/48/64 多尺寸 ICO）
- 竖屏 CSS（`@media (max-width: 640px), (orientation: portrait) and (max-width: 820px)`）：
  单列卡片、输入框/下拉 100% 宽、`font-size: 16px` 防 iOS 自动缩放、调用按钮整行宽、选项卡横向滚动
- 安全区：`env(safe-area-inset-top/left/right/bottom)` 补到 `header` / `main` 的 padding（先普通值再 env 兑底）
- 其它 iOS 细节：`-webkit-text-size-adjust: 100%`、`-webkit-tap-highlight-color: transparent`、
  `touch-action: manipulation`、`overscroll-behavior: none`、`height: 100dvh`
- 缓存：响应头 `Cache-Control: no-store`（报文 + API）；带查询串的路径用 `urlparse().path` 匹配

> 改了 meta / 图标后，iOS 主屏幕图标是**快照**，要删掉重添一次才会更新。

## 文件

- `console.py` —— 控制台服务（标准库 `ThreadingHTTPServer`，无额外依赖）
- `assets/` —— 控制台图标：`icon-{16,32,48,64,180}.png` + `favicon.ico`（Pillow 生成，180 不透明）
- `index.md` —— 本说明

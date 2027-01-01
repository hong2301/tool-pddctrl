# module —— 公共依赖

被两个及以上 atoms/features 引用的东西才放这里（不是基础函数、不进控制台）。

| 文件 | 作用 |
|---|---|
| `response.py` | 统一返回 `ok()` / `fail()` → `{'code','msg','result'}` |
| `config.py` | 配置常量（`PROJECT_ROOT` / `HOME_URL` / `DATA_DIR` / `LOG_DIR` / `PORTS_PATH` / `PROFILES_DIR` / `DEFAULT_PORT` / `CONFIG_PATH`）+ `loadConfig()` 读项目根 `config.json` |
| `logger/` | 统一日志：`getLogger` / `logCall` → `data/logs/run.log` + 终端（敏感入参自动打码） |
| `browser.py` | 浏览器连接：`resolvePort`（空→11000）、`isAlive`、`connect`（DrissionPage 接管 tab）、`cookiesDict`、`localStorage` |
| `verify.py` | 安全校验自动求助：`inVerify(tab)` 判断是否在 `psnl_verification`；`handleVerify(tab, scene)` → 只把二维码图片（SVG 原尺寸截图 + 最近邻放大）发微信给 `wechatContact`（泰运），**不发文字**；发送失败或没找到二维码也返回 `fail(...)`（调用方直接停止，必须过验证） |
| `ocr.py` | 图片 OCR（从「头歌闯关王」搬过来，并加了并发/去重）：`ocr(image)` 单张（本地路径 / dataURL / http(s) URL）→ `{code,msg,result:{text, items}}`；`ocrMany(images, workers=4)` 多线程并发（共用引擎）；`dedupeLines(text)` 按行去重（保持首次出现顺序） |

用法：

```python
from module.response import ok, fail
from module.logger import getLogger, logCall
from module.config import HOME_URL, DEFAULT_PORT, PORTS_PATH, PROFILES_DIR
```

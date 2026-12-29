#!/usr/bin/env python
"""控制台（测试用，局域网 / 组网可访问）：自动读取 src/atoms 与 src/features 下的函数文件夹，
自动生成页面与接口 —— 每个函数文件夹 = 一张卡片（说明 + 签名参数输入框 + 调用按钮）。

    python src/console/console.py                 # http://0.0.0.0:8789（局域网可访问）
    python src/console/console.py --port 8790
    python src/console/console.py --host 127.0.0.1

接口：
    GET  /                   控制台页面
    GET  /api/ping           探活
    GET  /api/functions      自动扫描到的函数（name / module / desc / params）
    POST /api/call           {'name': 'launchBrowser', 'kwargs': {...}} → {'code','msg','result'}

接口返回也是统一格式：{'code': 0|非0, 'msg': '说明', 'result': 数据}（code=0 成功）。

扫描规则（一个函数一个文件夹，**不在控制台里手写函数清单**）：
    src/atoms/<函数名>/index.md   「## 一句话」= 说明，「## 函数签名」= def 签名（参数来源）
    src/atoms/<函数名>/index.py   实现文件（调用时按「模块.文件夹.index」动态 import）
    src/features/<函数名>/...     同上
function 文件夹没有 def 签名（如常量 config）会被跳过。
"""
import argparse
import ast
import importlib
import json
import os
import re
import socket
import sys
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 把 src 加进 sys.path，这样能 import atoms / features
_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

# 控制台图标在 assets/（/icon-16.png 等路由提供）

DEFAULT_PORT = 8789                  # 8788 已被头歌控制器占用，拼多多控制器用 8789
MODULES = ('atoms', 'features')


# ------------------------------------------------------------------ 自动扫描
def _readText(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()
    except OSError:
        return ''


def _mdParts(md_text):
    """从函数文件夹的 index.md 取 (一句话说明, 函数签名代码)。"""
    desc = ''
    m = re.search(r'^##\s*一句话\s*\n+(.+?)(?=\n##\s|\Z)', md_text, re.S | re.M)
    if m:
        desc = ' '.join(line.strip() for line in m.group(1).splitlines() if line.strip())
    sig = ''
    m = re.search(r'^##\s*函数签名\s*\n+```[a-zA-Z]*\s*\n(.+?)```', md_text, re.S | re.M)
    if m:
        sig = m.group(1).strip()
    return desc, sig


def _paramInfo(name, default_node):
    """把 AST 默认值节点转成前端能用的 {name, kind, default, hint}。"""
    if default_node is None:
        return {'name': name, 'kind': 'none', 'default': '', 'hint': '必填'}
    if isinstance(default_node, (ast.List, ast.Tuple)):
        try:
            vals = [str(ast.literal_eval(e)) for e in default_node.elts]
        except Exception:
            vals = []
        return {'name': name, 'kind': 'multi', 'default': vals, 'options': [], 'hint': ''}
    if isinstance(default_node, ast.Constant):
        v = default_node.value
        if isinstance(v, bool):
            return {'name': name, 'kind': 'bool', 'default': v, 'hint': ''}
        if isinstance(v, (int, float)):
            return {'name': name, 'kind': 'float' if isinstance(v, float) else 'int',
                    'default': v, 'hint': ''}
        if isinstance(v, str):
            return {'name': name, 'kind': 'str', 'default': v, 'hint': ''}
        if v is None:
            return {'name': name, 'kind': 'none', 'default': '', 'hint': 'None'}
    try:
        expr = ast.unparse(default_node)
    except Exception:
        expr = ''
    return {'name': name, 'kind': 'expr', 'default': '', 'hint': '默认: ' + expr}


def _parseSignature(sig_text):
    """解析 index.md 里的 `def xxx(...)` → (函数名, 参数列表)。不是 def 返回 (None, [])。

    多选参数（默认值是 list）：在签名代码块里用注释行声明可选项，例：
        # 选项 status: 进行中 | 已结束 | all
    """
    if not sig_text:
        return None, []
    text = sig_text.strip()
    options = {}
    for m in re.finditer(r'^#\s*选项\s+(\w+)\s*[:：]\s*(.+)$', text, re.M):
        options[m.group(1)] = [o.strip() for o in re.split(r'[|｜]', m.group(2)) if o.strip()]
    text = re.sub(r'^#.*$', '', text, flags=re.M).strip()
    if not text.startswith('def '):
        return None, []
    if not text.rstrip().endswith(':'):
        text = text.rstrip() + ':'
    try:
        node = ast.parse(text + '\n    pass').body[0]
    except SyntaxError:
        return None, []
    if not isinstance(node, ast.FunctionDef):
        return None, []
    args = node.args
    pos = list(args.posonlyargs) + list(args.args)
    defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
    params = [_paramInfo(a.arg, d) for a, d in zip(pos, defaults)]
    params += [_paramInfo(a.arg, d) for a, d in zip(args.kwonlyargs, args.kw_defaults)]
    for p in params:
        opts = options.get(p['name']) or []
        if p.get('kind') == 'multi':
            p['options'] = opts or list(p.get('default') or [])
        elif opts:
            p['options'] = opts        # 任一参数写了「# 选项 xxx: a | b」→ 前端渲染成单选 chips
    return node.name, params


def _pickFuncFile(folder_dir, func_name):
    """文件夹里的实现文件：index.py 优先，其次 <函数名>.py / <文件夹名>.py，否则第一个 .py。"""
    files = [f for f in sorted(os.listdir(folder_dir)) if f.endswith('.py')]
    if not files:
        return '', ''
    if 'index.py' in files:
        pick = 'index.py'
    else:
        folder = os.path.basename(folder_dir)
        preferred = [f for f in files if os.path.splitext(f)[0] in (func_name, folder)]
        pick = (preferred or files)[0]
    return pick, os.path.join(folder_dir, pick)


def _astFuncName(py_path, wanted):
    """实现文件里的函数名（优先 wanted，否则第一个顶层 def）。"""
    text = _readText(py_path)
    if not text:
        return ''
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return ''
    defs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
    if wanted and wanted in defs:
        return wanted
    return defs[0] if defs else ''


def scanFunctions():
    """扫描 src/atoms 和 src/features 下的函数文件夹 → 函数清单（给接口和页面用）。"""
    out = []
    seen = set()
    for module in MODULES:
        base = os.path.join(_SRC, module)
        if not os.path.isdir(base):
            continue
        for folder in sorted(os.listdir(base)):
            d = os.path.join(base, folder)
            if not os.path.isdir(d) or folder.startswith('_'):
                continue
            md = _readText(os.path.join(d, 'index.md'))
            desc, sig = _mdParts(md)
            func_name, params = _parseSignature(sig)
            if not func_name:
                continue                     # 没有 def 签名（如常量 config）→ 跳过
            py_name, py_path = _pickFuncFile(d, func_name)
            if not py_name:
                continue
            ast_name = _astFuncName(py_path, func_name)
            if ast_name:
                func_name = ast_name
            key = folder if folder not in seen else f'{module}.{folder}'
            seen.add(key)
            out.append({
                'name': key,
                'module': module,
                'desc': desc,
                'params': params,
                'func': func_name,
                'file': py_path,
            })
    return out


def _findFunction(name):
    for f in scanFunctions():
        if f['name'] == name:
            return f
    return None


_MOD_MTIMES = {}


def _reloadChangedModules():
    """源码文件改过就自动重载（不然控制台一直跑启动时 import 的旧代码，得重启才生效）。"""
    cands = []
    for name, mod in list(sys.modules.items()):
        if not name.startswith(('module.', 'atoms.', 'features.')):
            continue
        f = getattr(mod, '__file__', None)
        if not f:
            continue
        try:
            mt = os.path.getmtime(f)
        except OSError:
            continue
        old = _MOD_MTIMES.get(name)
        if old is None:
            _MOD_MTIMES[name] = mt
        elif mt != old:
            cands.append((name, mt))
    order = {'module': 0, 'atoms': 1, 'features': 2}
    cands.sort(key=lambda x: (order.get(x[0].split('.')[0], 9), x[0].count('.')))
    for name, mt in cands:
        try:
            importlib.reload(sys.modules[name])
            _MOD_MTIMES[name] = mt
        except Exception as e:  # noqa: BLE001
            print(f'[console] 重载 {name} 失败：{e}', file=sys.stderr)


def callFunction(name, kwargs):
    """按函数名动态 import 并调用；直接透出函数自己的返回值（已是 {'code','msg','result'}，不再多包一层）。
    调用本身失败（未知函数 / import 失败 / 抛异常）按同一格式返回，traceback 放 result。
    """
    info = _findFunction(name)
    if not info:
        return {'code': 1, 'msg': f'未知函数：{name}', 'result': {}}
    rel = os.path.relpath(info['file'], _SRC)
    mod_name = os.path.splitext(rel.replace(os.sep, '.'))[0]
    try:
        importlib.invalidate_caches()
        _reloadChangedModules()
        mod = importlib.import_module(mod_name)
    except Exception as e:  # noqa: BLE001
        return {'code': 1, 'msg': f'导入 {mod_name} 失败：{e}',
                'result': {'traceback': traceback.format_exc()}}
    func = getattr(mod, info['func'], None)
    if not callable(func):
        return {'code': 1, 'msg': f'{mod_name} 里没有函数 {info["func"]}', 'result': {}}
    try:
        return func(**(kwargs or {}))
    except Exception as e:  # noqa: BLE001
        return {'code': 1, 'msg': str(e), 'result': {'traceback': traceback.format_exc()}}


def _isMeshIp(ip):
    """是否组网地址（Tailscale 100.64.0.0/10）。"""
    parts = str(ip or '').split('.')
    if len(parts) != 4:
        return False
    try:
        a, b = int(parts[0]), int(parts[1])
    except ValueError:
        return False
    return a == 100 and 64 <= b <= 127


def meshIp():
    """组网地址（Tailscale 100.64.0.0/10）；没有组网返回空串。"""
    import subprocess
    try:
        out = subprocess.run(['tailscale', 'ip', '-4'], capture_output=True,
                             text=True, timeout=3).stdout or ''
        for ip in re.findall(r'\b\d{1,3}(?:\.\d{1,3}){3}\b', out):
            if _isMeshIp(ip):
                return ip
    except Exception:
        pass
    try:
        cmd = ['ipconfig'] if os.name == 'nt' else ['sh', '-c', 'ifconfig 2>/dev/null || ip -4 addr']
        out = subprocess.run(cmd, capture_output=True, text=True, errors='ignore',
                             timeout=5).stdout or ''
        for ip in re.findall(r'\b\d{1,3}(?:\.\d{1,3}){3}\b', out):
            if _isMeshIp(ip):
                return ip
    except Exception:
        pass
    return ''


def lanIp():
    """局域网 IP（默认路由出口地址）；拿不到返回空串。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return ''


# ------------------------------------------------------------------ 页面
_PAGE = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black">
<meta name="apple-mobile-web-app-title" content="拼多多控制器">
<meta name="theme-color" content="#000000">
<title>拼多多控制器</title>
<link rel="icon" type="image/png" sizes="16x16" href="/icon-16.png">
<link rel="icon" type="image/png" sizes="32x32" href="/icon-32.png">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  html { height: 100%; overflow: hidden; -webkit-text-size-adjust: 100%; }
  /* 整页固定一屏：header + 上面的函数列表（内部滚动）+ 下面的固定输出窗；
     严格深色：纯黑底 + 灰色层次，不用彩色按钮 */
  body { margin: 0; height: 100vh; height: 100dvh; overflow: hidden;
         display: flex; flex-direction: column;
         background: #000; color: #e6e6e6;
         -webkit-tap-highlight-color: transparent;
         -webkit-touch-callout: none;
         touch-action: manipulation;
         overscroll-behavior: none;
         font: 14px/1.6 -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; }
  /* 页头全部并到底部抽屉的顶栏里（不再单独占一条 header） */
  .out-head h1 { font-size: 17px; margin: 0; font-weight: 800; white-space: nowrap; letter-spacing: .5px; }
  .out-head .search-btn { margin-left: auto; width: 28px; height: 28px; padding: 0; border-radius: 6px;
                          display: inline-flex; align-items: center; justify-content: center; }
  .out-head .search-btn svg { width: 17px; height: 17px; }
  #output #filter { display: none; width: 100%; max-width: 960px; margin: 8px auto 0; padding: 8px 10px;
                    background: #0a0a0a; border: 1px solid #303030; border-radius: 6px;
                    color: #e6e6e6; outline: none; font-size: 14px; }
  #output #filter.show { display: block; }
  #output #filter:focus { border-color: #6a6a6a; }
  /* 标签页（下划线式）：基础 / 组合 */
  nav.tabs { display: flex; gap: 14px; }
  nav.tabs .tab { background: transparent; color: #8a8a8a; padding: 6px 2px; border-radius: 0;
                  font-size: 14px; border-bottom: 2px solid transparent; }
  nav.tabs .tab:hover { background: transparent; color: #d0d0d0; }
  nav.tabs .tab.active { background: transparent; color: #fff; border-bottom-color: #fff; }
  main { flex: 1 1 auto; min-height: 0; width: 100%;
         max-width: 1000px; margin: 0 auto; padding: 20px;
         padding-top: calc(20px + env(safe-area-inset-top));
         padding-bottom: 12px;
         padding-left: calc(20px + env(safe-area-inset-left));
         padding-right: calc(20px + env(safe-area-inset-right));
         display: flex; flex-direction: column; }
  /* 上半：函数卡片（自己内部滚动） */
  #funcs { flex: 1 1 auto; min-height: 0; overflow-y: auto; position: relative;
           -webkit-overflow-scrolling: touch; overscroll-behavior: contain;
           padding-right: 4px; }
  /* 底部输出抽屉（直接贴屏幕底部，顶部两个圆角）：默认收起一条顶栏，点它或调用时平滑升起 */
  #output { flex: 0 0 auto; display: flex; flex-direction: column;
            height: calc(48px + env(safe-area-inset-bottom));
            background: #000; border-top: 1px solid rgba(255, 255, 255, .28);
            border-radius: 14px 14px 0 0;
            padding: 6px 20px env(safe-area-inset-bottom);
            padding-left: calc(20px + env(safe-area-inset-left));
            padding-right: calc(20px + env(safe-area-inset-right));
            overflow: hidden; transition: height .22s ease; }
  #output.searching { height: calc(96px + env(safe-area-inset-bottom)); }
  #output.open { height: calc(min(42dvh, 380px) + env(safe-area-inset-bottom)); }
  #output .out-head, #output #out { width: 100%; max-width: 960px;
                                    margin-left: auto; margin-right: auto; }
  .card { background: #121212; border: 1px solid #262626; border-radius: 16px;
          padding: 16px 18px; margin-bottom: 16px; }
  .card-head { display: flex; align-items: flex-start; gap: 8px; margin-bottom: 4px; }
  .card h3 { margin: 0; font-size: 15px; color: #e8e8e8; display: flex; align-items: center;
             gap: 8px; flex: 1 1 auto; }
  /* 调用按钮：跟在函数标题同一行、靠右；最小尺寸的矩形圆角按钮 */
  .card-head .run-btn { flex: 0 0 auto; width: 22px; height: 22px; min-width: 0; padding: 0;
                        border-radius: 4px; display: inline-flex; align-items: center;
                        justify-content: center; }
  .card-head .run-btn svg { width: 11px; height: 11px; }
  .tag { font-size: 11px; padding: 1px 7px; border-radius: 10px; background: #1f1f1f;
         color: #9a9a9a; font-weight: 400; }
  .card .desc { margin: 0 0 12px; color: #a8a8a8; font-size: 13px; }
  label { display: inline-flex; align-items: center; gap: 6px; margin: 0 14px 10px 0; }
  label span { color: #8a8a8a; font-size: 12px; min-width: 54px; }
  /* 多选筛选：选项一行铺开，超出宽度横向滚动；第一项是「全部」（点它就取消其它选项） */
  .multi { margin: 0 0 10px; }
  .multi > span { display: block; color: #8a8a8a; font-size: 12px; margin-bottom: 4px; }
  .chips { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px;
           -webkit-overflow-scrolling: touch; scrollbar-width: thin; }
  .chips .chip { flex: 0 0 auto; white-space: nowrap; background: #1c1c1c; color: #9a9a9a;
                 border: 1px solid #303030; border-radius: 999px; padding: 5px 12px;
                 font-size: 12px; cursor: pointer; }
  .chips .chip:hover { background: #262626; }
  .chips .chip.active { background: #3a3a3a; border-color: #555; color: #fff; }
  input, select { background: #0a0a0a; border: 1px solid #303030; border-radius: 6px;
          color: #e6e6e6; padding: 6px 8px; width: 150px; outline: none; }
  input:focus, select:focus { border-color: #6a6a6a; }
  button { background: #2a2a2a; color: #e6e6e6; border: 0; border-radius: 6px;
           padding: 7px 14px; cursor: pointer; font-size: 13px; }
  button:hover { background: #3a3a3a; }
  button:disabled { opacity: .5; cursor: default; }
  h2 { font-size: 14px; color: #8a8a8a; margin: 22px 0 8px; }
  .out-head { flex: 0 0 auto; display: flex; align-items: center; gap: 8px;
              width: 100%; max-width: 960px; margin: 0 auto; }
  .out-head h2 { margin: 0; cursor: pointer; }
  .out-head button { background: #222; font-size: 12px; padding: 4px 10px; }
  .out-head button:hover { background: #333; }
  .out-head .chev { margin-left: 0; width: 28px; height: 28px; padding: 0;
                    display: inline-flex; align-items: center; justify-content: center; }
  .out-head .chev svg { transition: transform .18s ease; }
  #output.open .out-head .chev svg { transform: rotate(180deg); }
  pre { background: #0a0a0a; border: 1px solid #262626; border-radius: 10px;
        padding: 14px; overflow: auto; margin: 0;
        font: 12px/1.5 Consolas, Menlo, monospace; white-space: pre-wrap; word-break: break-all; }
  #out { flex: 1 1 auto; min-height: 0; display: none; width: 100%; }
  #output.open #out { display: block; }
  #output #out { background: #000; border: 0; padding: 8px 0 0; }
  /* 复制按钮移到第二行（输出区上方、靠右），不占顶栏位置 */
  #out-tools { display: none; width: 100%; max-width: 960px; margin: 4px auto 6px;
               justify-content: flex-end; }
  #output.open #out-tools { display: flex; }
  .empty { color: #808080; }
  ::-webkit-scrollbar { width: 8px; height: 8px; }
  ::-webkit-scrollbar-thumb { background: #333; border-radius: 4px; }
  ::-webkit-scrollbar-track { background: transparent; }

  /* ---------- 竖屏 / 手机（iOS Web 开发细节：单列、安全区、16px 输入框防缩放） ---------- */
  @media (max-width: 640px), (orientation: portrait) and (max-width: 820px) {
    .out-head h1 { font-size: 15px; font-weight: 800; }
    #output #filter { font-size: 16px; }
    nav.tabs { overflow-x: auto; -webkit-overflow-scrolling: touch; gap: 10px; }
    nav.tabs .tab { white-space: nowrap; padding: 7px 2px; font-size: 13px; }
    main { padding: 12px;
           padding-top: calc(12px + env(safe-area-inset-top));
           padding-bottom: 8px; }
    .card { padding: 12px 14px; margin-bottom: 12px; }
    .card h3 { font-size: 14px; flex-wrap: wrap; word-break: break-all; }
    .card-head .run-btn { width: 24px; height: 24px; padding: 0; }
    .card-head .run-btn svg { width: 12px; height: 12px; }
    label { display: flex; width: 100%; margin: 0 0 10px; }
    label span { min-width: 84px; }
    label input, label select { flex: 1; min-width: 0; width: auto; font-size: 16px; }
    .multi { display: block; }
    .multi > span { display: block; min-width: 0; margin-bottom: 4px; }
    .chips .chip { padding: 7px 14px; font-size: 13px; }
    #output { height: calc(50px + env(safe-area-inset-bottom)); padding: 6px 12px env(safe-area-inset-bottom); }
    #output.open { height: calc(min(50dvh, 460px) + env(safe-area-inset-bottom)); }
    #out { padding: 10px; font-size: 11px; }
    .out-head button { padding: 6px 12px; }
    .out-head .chev { padding: 0; }
  }
</style>
</head>
<body>
<main>
  <div id="funcs" class="empty">加载函数列表…</div>
</main>
<section id="output">
  <div class="out-head">
    <button id="output-toggle" class="chev" type="button" aria-label="展开/收起调用结果" title="展开/收起">
      <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 15l6-6 6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </button>
    <h1>拼多多控制器</h1>
    <nav class="tabs" id="tabs"></nav>
    <button id="search-toggle" class="search-btn" type="button" aria-label="搜索函数" title="搜索函数">
      <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M16.5 16.5L21 21" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
    </button>
  </div>
  <input id="filter" placeholder="过滤函数（名字 / 说明 / 模块）">
  <div id="out-tools"><button id="copy-out" type="button">复制结果</button></div>
  <pre id="out">（还没有调用）</pre>
</section>
<script>
const cards = [];
const MODULE_LABELS = [['atoms', '基础'], ['features', '组合']];
let curTab = 'atoms';

function setOutputOpen(open) {
  document.getElementById('output').classList.toggle('open', !!open);
}
document.getElementById('output-toggle').addEventListener('click', () => {
  setOutputOpen(!document.getElementById('output').classList.contains('open'));
});
document.getElementById('search-toggle').addEventListener('click', () => {
  const inp = document.getElementById('filter');
  const shown = inp.classList.toggle('show');
  document.getElementById('output').classList.toggle('searching', shown);
  if (shown) inp.focus();
});

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}

async function invoke(name, kwargs) {
  const out = document.getElementById('out');
  setOutputOpen(true);
  out.textContent = '调用中…';
  try {
    const r = await fetch('/api/call', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, kwargs }),
    });
    out.textContent = JSON.stringify(await r.json(), null, 2);
  } catch (e) {
    out.textContent = String(e);
  }
}

function buildCard(f) {
  const card = el('div', 'card');
  const head = el('div', 'card-head');
  const h = el('h3');
  h.appendChild(document.createTextNode(f.name));
  head.appendChild(h);
  card.appendChild(head);
  card.appendChild(el('p', 'desc', f.desc || '（index.md 里没有「一句话」）'));

  const inputs = {};
  for (const p of (f.params || [])) {
    if (p.kind === 'multi') {
      const row = el('div', 'multi');
      row.appendChild(el('span', '', p.name));
      const chips = el('div', 'chips');
      const rawDefault = Array.isArray(p.default) ? p.default : [];
      const opts = [...new Set([
        ...((p.options && p.options.length) ? p.options : []),
        ...rawDefault,
      ])].filter(o => o !== 'all');
      const sel = new Set(rawDefault.filter(o => o !== 'all'));
      if (!sel.size) sel.add('all');
      const render = () => {
        chips.innerHTML = '';
        const mk = (label, value, active) => {
          const b = el('button', 'chip' + (active ? ' active' : ''), label);
          b.type = 'button';
          b.onclick = () => {
            if (value === 'all') {         // 点「全部」→ 其它选项全取消
              sel.clear(); sel.add('all');
            } else {
              sel.delete('all');
              if (sel.has(value)) sel.delete(value); else sel.add(value);
              if (!sel.size) sel.add('all');
            }
            render();
          };
          chips.appendChild(b);
        };
        mk('全部', 'all', sel.has('all'));
        for (const opt of opts) mk(opt, opt, sel.has(opt));
      };
      render();
      row.appendChild(chips);
      card.appendChild(row);
      inputs[p.name] = { kind: 'multi', getValue: () => Array.from(sel) };
      continue;
    }
    if (p.kind === 'str' && p.options && p.options.length) {
      const row = el('div', 'multi');
      row.appendChild(el('span', '', p.name));
      const chips = el('div', 'chips');
      let value = (p.default !== '' && p.default !== undefined && p.default !== null) ? p.default : p.options[0];
      const render = () => {
        chips.innerHTML = '';
        for (const opt of p.options) {
          const b = el('button', 'chip' + (value === opt ? ' active' : ''), opt);
          b.type = 'button';
          b.onclick = () => { value = opt; render(); };
          chips.appendChild(b);
        }
      };
      render();
      row.appendChild(chips);
      card.appendChild(row);
      inputs[p.name] = { kind: 'single', getValue: () => value };
      continue;
    }
    if (p.kind === 'bool') {
      const row = el('div', 'multi');
      row.appendChild(el('span', '', p.name));
      const chips = el('div', 'chips');
      let value = (p.default === true);
      const render = () => {
        chips.innerHTML = '';
        for (const v of [false, true]) {
          const b = el('button', 'chip' + (value === v ? ' active' : ''), String(v));
          b.type = 'button';
          b.onclick = () => { value = v; render(); };
          chips.appendChild(b);
        }
      };
      render();
      row.appendChild(chips);
      card.appendChild(row);
      inputs[p.name] = { kind: 'bool', getValue: () => value };
      continue;
    }
    const row = el('label');
    row.appendChild(el('span', '', p.name));
    const inp = el('input');
    inp.type = (p.kind === 'int' || p.kind === 'float') ? 'number' : 'text';
    if (p.kind === 'float') inp.step = 'any';
    if (p.default !== '' && p.default !== undefined && p.default !== null) inp.value = p.default;
    inp.placeholder = p.hint || '';
    row.appendChild(inp);
    card.appendChild(row);
    inputs[p.name] = { el: inp, kind: p.kind };
  }

  const btn = el('button', 'run-btn');
  btn.type = 'button';
  btn.title = '调用 ' + f.name;
  btn.setAttribute('aria-label', '调用 ' + f.name);
  btn.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M7 5l12 7-12 7z" fill="currentColor"/></svg>';
  btn.onclick = () => {
    const kwargs = {};
    for (const key of Object.keys(inputs)) {
      const kind = inputs[key].kind;
      if (kind === 'multi') {
        kwargs[key] = inputs[key].getValue();
        continue;
      }
      if (kind === 'bool') {
        kwargs[key] = inputs[key].getValue();
        continue;
      }
      if (kind === 'single') {
        kwargs[key] = inputs[key].getValue();
        continue;
      }
      const raw = inputs[key].el.value;
      if (raw === '' || raw === null || raw === undefined) continue;
      if (kind === 'int') kwargs[key] = parseInt(raw, 10);
      else if (kind === 'float') kwargs[key] = parseFloat(raw);
      else kwargs[key] = raw;
    }
    btn.disabled = true;
    invoke(f.name, kwargs).finally(() => { btn.disabled = false; });
  };
  head.appendChild(btn);
  const text = (f.name + ' ' + (f.module || '') + ' ' + (f.desc || '')).toLowerCase();
  return { el: card, text, module: f.module || '' };
}

async function load() {
  const box = document.getElementById('funcs');
  let list = [];
  try {
    const r = await fetch('/api/functions');
    list = (await r.json()).result || [];
  } catch (e) {
    box.textContent = '加载失败：' + e;
    return;
  }
  box.innerHTML = '';
  box.className = '';
  if (!list.length) {
    box.textContent = '没有扫描到函数';
    return;
  }
  for (const f of list) {
    const c = buildCard(f);
    cards.push(c);
    box.appendChild(c.el);
  }
  renderTabs(list);
  applyFilter();
}

function renderTabs(list) {
  const nav = document.getElementById('tabs');
  nav.innerHTML = '';
  for (const [m, label] of MODULE_LABELS) {
    const b = el('button', 'tab' + (m === curTab ? ' active' : ''), label);
    b.type = 'button';
    b.onclick = () => { curTab = m; renderTabs(list); applyFilter(); };
    nav.appendChild(b);
  }
}

function applyFilter() {
  const q = document.getElementById('filter').value.trim().toLowerCase();
  for (const c of cards) {
    const shown = c.module === curTab && (!q || c.text.includes(q));
    c.el.style.display = shown ? '' : 'none';
  }
}

document.getElementById('filter').addEventListener('input', applyFilter);

document.getElementById('copy-out').addEventListener('click', async (e) => {
  const btn = e.target;
  const text = (document.getElementById('out').textContent || '').trim();
  let ok = false;
  try {
    await navigator.clipboard.writeText(text);
    ok = true;
  } catch (_) {
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      ok = document.execCommand('copy');
      document.body.removeChild(ta);
    } catch (__) { ok = false; }
  }
  btn.textContent = ok ? '已复制' : '复制失败';
  setTimeout(() => { btn.textContent = '复制结果'; }, 1200);
});

load();
</script>
</body>
</html>
'''


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = 'pdd-console/1.0'

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else str(body).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str))

    def _sendAsset(self, name, ctype):
        """回 src/console/assets/ 下的图标文件（favicon / apple-touch-icon）。"""
        fp = os.path.join(_HERE, 'assets', name)
        if not os.path.isfile(fp):
            return self._json({'code': 1, 'msg': 'not found', 'result': {}}, 404)
        with open(fp, 'rb') as f:
            self._send(200, f.read(), ctype)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ('/', '/index.html'):
            self._send(200, _PAGE, 'text/html; charset=utf-8')
        elif path in ('/favicon.ico', '/icon.ico'):
            self._sendAsset('favicon.ico', 'image/x-icon')
        elif path == '/icon-16.png':
            self._sendAsset('icon-16.png', 'image/png')
        elif path == '/icon-32.png':
            self._sendAsset('icon-32.png', 'image/png')
        elif path in ('/icon-180.png', '/apple-touch-icon.png', '/apple-touch-icon-precomposed.png'):
            self._sendAsset('icon-180.png', 'image/png')
        elif path == '/api/ping':
            self._json({'code': 0, 'msg': 'ok', 'result': {'service': 'pdd-console'}})
        elif path == '/api/functions':
            data = [{'name': f['name'], 'module': f['module'], 'desc': f['desc'],
                     'params': f['params']} for f in scanFunctions()]
            self._json({'code': 0, 'msg': 'ok', 'result': data})
        else:
            self._json({'code': 1, 'msg': 'not found', 'result': {}}, 404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path != '/api/call':
            return self._json({'code': 1, 'msg': 'not found', 'result': {}}, 404)
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length) if length else b'{}'
        try:
            payload = json.loads(raw or b'{}')
        except ValueError:
            return self._json({'code': 1, 'msg': '请求体不是合法 JSON', 'result': {}}, 400)
        name = payload.get('name', '')
        kwargs = payload.get('kwargs') or {}
        if not isinstance(kwargs, dict):
            return self._json({'code': 1, 'msg': 'kwargs 必须是对象', 'result': {}}, 400)
        self._json(callFunction(name, kwargs))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers()

    def log_message(self, fmt, *args):  # 一条一行
        sys.stdout.write('[console] %s - %s\n' % (self.address_string(), fmt % args))


def main(argv=None):
    ap = argparse.ArgumentParser(description='拼多多控制器（测试用，局域网可访问；自动扫描 atoms/features 函数）')
    ap.add_argument('--host', default='0.0.0.0', help='监听地址（默认 0.0.0.0，局域网可访问）')
    ap.add_argument('--port', type=int, default=DEFAULT_PORT, help='端口（默认 8788）')
    args = ap.parse_args(argv)

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print('本机：    http://127.0.0.1:%d' % args.port, flush=True)
    mesh = meshIp()
    if mesh:
        print('组网：    http://%s:%d   （手机 / 外部组网访问）' % (mesh, args.port), flush=True)
    lan = lanIp()
    if lan and lan != mesh:
        print('局域网：  http://%s:%d' % (lan, args.port), flush=True)
    print('Ctrl+C 停止', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n已停止')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()

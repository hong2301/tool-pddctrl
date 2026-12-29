"""查询商品（基础函数）：打开搜索页 → 点排序触发接口 → 解析 /proxy/api/search 返回商品列表 → 可滚动加载多页。

    queryGoods()                                        # 关键词 手机壳 / 综合排序 / 1 页
    queryGoods(keyword='手机壳', sort='_sales')          # 销量排序
    queryGoods(keyword='手机壳', sort='_price', pages=2) # 价格降序 + 滚动加载第 2 页

实测接口（同一接口，POST）：
    https://mobile.yangkeduo.com/proxy/api/search?pdduid=<用户id>
    body: {q, page, size:50, sort, filter, list_id, is_new_query, flip, anti_content, ...}
    sort 取值：default(综合) / _hotcomment(好评) / _sales(销量) / price(价格升序) / _price(价格降序)
    响应: {items: [{item_type, item_data:{goods_model:{goods_id, goods_name, price, sales, ...}}}], total, flip, ...}

注意：
- 不能直接 tab.get(search_result.html?search_key=...)：会被风控「系统繁忙」；必须走真实链路
  首页 → 点搜索框 → 搜索中间页（relative_goods.html）→ 输入关键词 → 点「搜索」
- 页面加载首屏发的第 1 页请求抓不到（DrissionPage listen 在导航期间不生效），所以用「点排序」再触发一次 page=1 请求来抓
- 排序按钮用 JS click（坐标点击会被下拉遮罩挡住）；「综合」不直接请求，要点下拉里的「综合排序」
- 滚动加载：scroll.to_bottom() → 页面自己带 flip 发 page=2、3…
- 安全校验（psnl_verification.html）或「系统繁忙」→ fail
"""
import json
import time

from module.browser import connect, resolvePort
from module.logger import getLogger, logCall
from module.ocr import dedupeLines, ocrMany
from module.response import fail, ok
from module.verify import handleVerify

__all__ = ['queryGoods']
log = getLogger('atoms.queryGoods')

HOME_URL = 'https://mobile.yangkeduo.com/'
# 进搜索结果页必须走真实链路（首页搜索框 → 搜索中间页 → 搜索），直接 tab.get(search_result.html) 会被风控（系统繁忙）
SEARCH_BOX_SEL = 'css:div._2fnObgNt'       # 首页搜索框（点它 → relative_goods.html 搜索中间页）
MID_INPUT_SEL = 'css:input[type=search]'   # 中间页搜索输入框
MID_SUBMIT_SEL = 'css:div.RuSDrtii'        # 中间页「搜索」按钮（hash class）
API_TARGET = '/proxy/api/search'
# sort 参数 → 排序栏按钮文本（好评没在当前排序栏里，暂不支持）
SORT_BUTTON = {'default': '综合', '_sales': '销量', 'price': '价格', '_price': '价格'}
WAIT_PKT = 12.0          # 等接口响应秒数
OCR_WORKERS = 4          # 图片 OCR 并发线程数
# 排序栏出现后再等几秒才点击：页面刚渲染就立刻自动点排序会被风控当成机器人（直接「系统繁忙」）
SETTLE_SECONDS = 3.0


def _openSearchPage(tab, keyword):
    """走真实路径进搜索结果页：首页 → 点搜索框 → 搜索中间页 → 输入关键词 → 点搜索。

    直接 tab.get('search_result.html?search_key=...') 会被风控直接「系统繁忙」；
    走这条链路（带 refer_page_* 等参数）才正常。
    """
    tab.get(HOME_URL)
    tab.wait.doc_loaded()
    box = tab.ele(SEARCH_BOX_SEL, timeout=10)
    if not box:
        raise RuntimeError('首页没找到搜索框（页面结构可能变了）')
    box.click()

    inp = tab.ele(MID_INPUT_SEL, timeout=10)
    if not inp:
        raise RuntimeError('没进到搜索中间页（找不到搜索输入框）')
    inp.clear()
    inp.input(keyword)
    time.sleep(0.3)
    btn = tab.ele(MID_SUBMIT_SEL, timeout=5)
    if not btn:
        raise RuntimeError('搜索中间页没找到「搜索」按钮')
    try:
        btn.click()
    except Exception:                           # noqa: BLE001
        btn.click(by_js=True)

    deadline = time.time() + 15
    while time.time() < deadline:
        if 'search_result' in (tab.url or ''):
            break
        time.sleep(0.3)
    tab.wait.doc_loaded()


def _click(tab, label):
    """JS 点击排序栏里文本以 label 开头的按钮（坐标点击会被下拉遮罩挡住不生效）。"""
    label_json = json.dumps(label, ensure_ascii=False)
    res = tab.run_js(f"""
      const bar = document.querySelector('div._1xKtLcOh');
      if (!bar) return 'no bar';
      const hit = [...bar.children].find(e => (e.textContent || '').trim().startsWith({label_json}));
      if (!hit) return 'no button';
      hit.click();
      return 'clicked';
    """)
    if res != 'clicked':
        raise RuntimeError(f'点击排序按钮失败：{label}（{res}）')


def _clickMenuItem(tab, text):
    """点「综合」下拉菜单里的选项（综合排序 / 好评排序）。"""
    text_json = json.dumps(text, ensure_ascii=False)
    res = tab.run_js(f"""
      const li = [...document.querySelectorAll('li')].find(e => (e.textContent || '').trim() === {text_json});
      if (!li) return 'no item';
      li.click();
      return 'clicked';
    """)
    if res != 'clicked':
        raise RuntimeError(f'找不到下拉菜单项：{text}（{res}）')


def _waitPkt(tab, timeout=WAIT_PKT):
    """等一个 /proxy/api/search 包，超时返回 None。"""
    try:
        pkt = tab.listen.wait(timeout=timeout, raise_err=False)
    except Exception as e:                      # noqa: BLE001
        log.warning('listen 出错：%s', e)
        return None
    return pkt or None


def _sortAndGrab(tab, label, expect_sort, menu_item=None, need_body=True):
    """点排序（或 点下拉→点菜单项）→ 等包 → 校验，返回 (postData, body)。

    DrissionPage 偶尔拿不到响应体（body 空），或者点完 sort 没切到期望值（价格是升/降切换）
    → 重试（最多 3 次，每次重新点/选，自然会把 sort 切到期望值）。

    need_body=False：中间步骤（只为切状态），不要求响应体有效、只试一次，失败返回 (post, None)。
    """
    last_err = ''
    attempts = 3 if need_body else 1
    for attempt in range(1, attempts + 1):
        _click(tab, label)
        if menu_item:
            time.sleep(0.3)
            _clickMenuItem(tab, menu_item)
        pkt = _waitPkt(tab)
        if not pkt:
            last_err = f'第 {attempt} 次没等到 /proxy/api/search 响应'
            log.warning(last_err)
            continue
        post = pkt.request.postData or {}
        body = pkt.response.body
        log.info('    接口包：sort=%s page=%s bodyKeys=%s', post.get('sort'), post.get('page'),
                 list(body)[:5] if isinstance(body, dict) else type(body).__name__)
        if isinstance(body, dict) and 'rc-res-data' in body and 'items' not in body:
            raise RuntimeError('搜索接口响应被风控加密（rc-res-data），请过一会儿再试')
        items = body.get('items') if isinstance(body, dict) else None
        if need_body and not isinstance(items, list):
            last_err = f'第 {attempt} 次响应体无效（可能没取到 body）'
            log.warning('%s：type=%s rawLen=%s body=%r', last_err, type(body).__name__,
                        len(pkt.response.raw_body or ''), str(body)[:160])
            continue
        if expect_sort and post.get('sort') != expect_sort:
            last_err = f"第 {attempt} 次 sort={post.get('sort')}，期望 {expect_sort}"
            log.warning(last_err)
            continue
        return post, body
    if not need_body:
        return {}, None
    raise RuntimeError(last_err or '拿不到有效的搜索接口响应（可能被频控）')


BASE_URL = 'https://mobile.yangkeduo.com/'


def _parseGoods(body):
    """从 search 响应提取商品：商品名 / 价格 / 商品图片 / 链接（内部中间结构，OCR 后再精简）。"""
    out = []
    if not isinstance(body, dict):
        return out
    for it in body.get('items') or []:
        gm = (it.get('item_data') or {}).get('goods_model') or {}
        gid = gm.get('goods_id')
        if not gid:
            continue
        link = (gm.get('link_url') or f'goods.html?goods_id={gid}').lstrip('/')
        if not link.lower().startswith('http'):
            link = BASE_URL + link
        out.append({
            'name': gm.get('goods_name') or '',
            'price': gm.get('price_info') or gm.get('display_price') or '',
            'image': gm.get('thumb_url') or gm.get('hd_url') or '',
            'link': link,
        })
    return out


@logCall
def queryGoods(keyword='手机壳', sort='default', pages=1):
    """搜索商品并返回商品列表（可滚动加载多页；商品图片会 OCR）。

    keyword  搜索关键词，默认 '手机壳'
    sort     排序：default(综合) / _sales(销量) / price(价格升序) / _price(价格降序)
    pages    滚动加载到第几页（每页 20 条，默认 1 页；>1 会向下滚动触发加载）

    返回统一格式 {'code','msg','result'}：
        成功 result = {keyword, sort, pages, total, count, goods:[...], url}
        失败 result = {} 或 {url}（安全校验 / 系统繁忙等）

    goods 每项：{name: 商品名, price: 价格(元字符串), image_ocr: 商品图片 OCR 文本, link: 商品链接}
    """
    kw = str(keyword or '').strip()
    if not kw:
        return fail('请传关键词 keyword')
    sort = str(sort or '').strip() or 'default'
    if sort not in SORT_BUTTON:
        return fail(f'不支持的排序：{sort}（可用：default / _sales / price / _price）')
    try:
        pages = max(1, int(pages))
    except (TypeError, ValueError):
        pages = 1

    p = resolvePort()
    try:
        tab = connect(p)
    except Exception as e:                      # noqa: BLE001
        return fail(str(e))

    log.info('1 进搜索页（首页→搜索框→中间页→搜索）：keyword=%s sort=%s pages=%d', kw, sort, pages)
    try:
        _openSearchPage(tab, kw)
    except Exception as e:                      # noqa: BLE001
        log.error('进搜索页失败：%s', e)
        r = handleVerify(tab, 'queryGoods 进搜索页')
        if r:
            return r
        return fail(f'进搜索页失败：{e}', {'url': tab.url})
    r = handleVerify(tab, 'queryGoods 进搜索页')
    if r:
        return r

    def pageText():
        try:
            return tab.run_js(
                "return ((document.body && document.body.innerText) || '')"
                ".replace(/[\\u200b-\\u200d\\ufeff]/g,'').slice(0, 200)") or ''
        except Exception:                       # noqa: BLE001
            return ''

    # 等页面渲染出排序栏 / 或拦截提示（最多 10 秒）
    state = 'timeout'
    deadline = time.time() + 10
    while time.time() < deadline:
        if 'psnl_verification' in (tab.url or ''):
            state = 'verify'
            break
        try:
            ready = tab.run_js("return !!document.querySelector('div._1xKtLcOh')")
        except Exception:                       # noqa: BLE001
            ready = False
        if ready:
            state = 'ok'
            break
        if '系统繁忙' in pageText():
            state = 'busy'
            break
        time.sleep(0.3)
    if state == 'verify':
        r = handleVerify(tab, 'queryGoods 搜索结果页')
        if r:
            return r
        return fail('出现安全校验，需要人工扫码验证', {'url': tab.url})
    if state == 'busy':
        log.warning('1 被频控：页面显示系统繁忙')
        return fail('页面提示「系统繁忙，请稍后再试」（频控）', {'url': tab.url})
    if state != 'ok':
        return fail('搜索页没加载出排序栏', {'url': tab.url, 'text': pageText()[:120]})

    # 页面渲染出排序栏后先等一会儿再操作（太快会被风控）
    log.info('1 页面就绪，等 %.1fs 再点排序', SETTLE_SECONDS)
    time.sleep(SETTLE_SECONDS)
    if '系统繁忙' in pageText() or 'psnl_verification' in (tab.url or ''):
        return fail('页面提示「系统繁忙，请稍后再试」（频控）', {'url': tab.url})

    tab.listen.start(API_TARGET, res_type=True)
    time.sleep(0.5)
    all_goods, total, got_pages = [], None, 0
    try:
        # 2. 点排序触发 page=1 请求并抓包
        log.info('2 触发排序：销量 → 目标 %s', sort)
        if sort == '_sales':
            post, body = _sortAndGrab(tab, '销量', '_sales')
        elif sort == 'default':
            # 先切到销量（中间步骤，只求状态切换，不要求包 body 有效）
            _sortAndGrab(tab, '销量', '_sales', need_body=False)
            # 「综合」点下去是展开下拉（不请求），还要点下拉里的「综合排序」
            post, body = _sortAndGrab(tab, '综合', 'default', menu_item='综合排序')
        else:                                            # price / _price：价格按钮是升↔降切换
            _sortAndGrab(tab, '销量', '_sales', need_body=False)
            post, body = _sortAndGrab(tab, '价格', sort)
        all_goods = _parseGoods(body)
        total = body.get('total')
        got_pages = 1
        log.info('2 第 1 页：sort=%s items=%d total=%s', post.get('sort'), len(all_goods), total)
        if not all_goods:
            return fail('搜索接口返回 0 个商品（可能被频控）', {'url': tab.url, 'post': post})

        # 3. 滚动加载后续页
        for i in range(2, pages + 1):
            r = handleVerify(tab, 'queryGoods 滚动加载')
            if r:
                return r
            tab.scroll.to_bottom()
            pkt = _waitPkt(tab)
            if not pkt:
                log.warning('3 第 %d 页：滚动后没等到响应，停止', i)
                break
            post_i = pkt.request.postData or {}
            body_i = pkt.response.body
            items = body_i.get('items') if isinstance(body_i, dict) else None
            log.info('3 第 %d 页：page=%s items=%s', i, post_i.get('page'),
                     len(items) if isinstance(items, list) else '?')
            if not items:
                break
            all_goods.extend(_parseGoods(body_i))
            got_pages = i
    except Exception as e:                      # noqa: BLE001
        log.error('查询失败：%s', e)
        r = handleVerify(tab, 'queryGoods 排序/加载')
        if r:
            return r
        if '系统繁忙' in pageText():
            return fail('页面提示「系统繁忙，请稍后再试」（频控）', {'url': tab.url})
        return fail(f'查询失败：{e}', {'url': tab.url})
    finally:
        try:
            tab.listen.stop()
        except Exception:                       # noqa: BLE001
            pass

    # 4. 商品图片 OCR（相同图片只识别一次，多线程并发），整理成精简结果：商品名 / 价格 / image_ocr / 链接
    uniq_imgs = []
    for g in all_goods:
        img = g.get('image') or ''
        if img and img not in uniq_imgs:
            uniq_imgs.append(img)
    t_ocr = time.time()
    results = ocrMany(uniq_imgs, workers=OCR_WORKERS) if uniq_imgs else []
    ocr_cache = {'': ''}
    for u, r in zip(uniq_imgs, results):
        ocr_cache[u] = dedupeLines((r.get('result') or {}).get('text', '')) if r.get('code') == 0 else ''
    goods = [{
        'name': g['name'],
        'price': g['price'],
        'image_ocr': ocr_cache.get(g.get('image') or '', ''),
        'link': g['link'],
    } for g in all_goods]
    log.info('4 图片 OCR：%d 张（去重后 %d，%d 线程）%.1fs',
             len(all_goods), len(uniq_imgs), OCR_WORKERS, time.time() - t_ocr)

    result = {
        'keyword': kw,
        'sort': sort,
        'pages': got_pages,
        'total': total,
        'count': len(goods),
        'goods': goods,
        'url': tab.url,
    }
    log.info('完成：%s / %s / %d 页 → %d 个商品', kw, sort, got_pages, len(goods))
    return ok(f'查询到 {len(goods)} 个商品（{kw} / {sort}）', result)

"""商品详情（基础函数）：输入商品链接 → 打开详情页 → 取标题 / 价格 / 参数 / 商品图 / 详情图，图片统一 OCR 成文字。

    getGoodsDetail()                       # 用默认测试链接
    getGoodsDetail('https://mobile.yangkeduo.com/goods.html?goods_id=914457413016')

数据来源：详情页 React fiber 里的 `goods` 对象（比请求接口稳：不受 /proxy/api 加密影响）
    goodsName / goodsID / minGroupPrice / minNormalPrice / linePrice
    topGallery[{url}]（商品轮播图）、detailGallery[{url,width,height}]（详情图）
    goodsProperty[{key, values}]（品牌/发货地/适用型号/材质/款式… 商品详情参数）
    skus[{skuId, specs, groupPrice, normalPrice, quantity, isOnsale, thumbUrl}]

图片 OCR：`module.ocr.ocr`（rapidocr onnx），按 URL 去参数后的 base 去重，详情图/主图共用同一张的只识别一次。
"""
import json
import time

from module.browser import connect, resolvePort
from module.logger import getLogger, logCall
from module.ocr import dedupeLines, ocrMany
from module.response import fail, ok
from module.verify import handleVerify

__all__ = ['getGoodsDetail']
log = getLogger('atoms.getGoodsDetail')

BASE_URL = 'https://mobile.yangkeduo.com/'
DEFAULT_LINK = 'https://mobile.yangkeduo.com/goods.html?goods_id=914457413016'
WAIT_DATA = 15.0            # 等 goods 数据渲染出来的秒数
OCR_WORKERS = 4             # OCR 并发线程数

# 从 React fiber 里找挂有 goods 数据的 props（goodsName + goodsID 都在）
_FIBER_JS = r"""(function(){
  try {
    var els = document.querySelectorAll('*');
    var container = null;
    for (var i = 0; i < els.length; i++) {
      if (Object.keys(els[i]).some(function(k){ return k.indexOf('__reactContainer$') === 0; })) { container = els[i]; break; }
    }
    if (!container) return '';
    var ck = Object.keys(container).filter(function(k){ return k.indexOf('__reactContainer$') === 0; })[0];
    var root = container[ck];
    var start = (root && root.stateNode && root.stateNode.current) ? root.stateNode.current : root;
    var seen = new Set(), stack = [start], n = 0, goods = null;
    while (stack.length && n < 20000) {
      var f = stack.pop(); n++;
      if (!f || seen.has(f)) continue;
      seen.add(f);
      var p = f.memoizedProps;
      if (p && p.goods && typeof p.goods === 'object' && p.goods.goodsName && p.goods.goodsID) { goods = p.goods; break; }
      if (f.child) stack.push(f.child);
      if (f.sibling) stack.push(f.sibling);
    }
    if (!goods) return '';
    var pick = {
      goodsID: goods.goodsID,
      goodsName: goods.goodsName,
      goodsDesc: goods.goodsDesc,
      minGroupPrice: goods.minGroupPrice,
      maxGroupPrice: goods.maxGroupPrice,
      minNormalPrice: goods.minNormalPrice,
      maxNormalPrice: goods.maxNormalPrice,
      linePrice: goods.linePrice,
      sideSalesTip: goods.sideSalesTip,
      quantity: goods.quantity,
      topGallery: (goods.topGallery || []).map(function(x){ return x.url || x; }),
      detailGallery: (goods.detailGallery || []).map(function(x){ return x.url || x; }),
      goodsProperty: goods.goodsProperty || [],
      skus: (goods.skus || []).map(function(s){
        return {
          skuId: s.skuId,
          specs: (s.specs || []).map(function(x){ return x.spec_key + ':' + x.spec_value; }),
          groupPrice: s.groupPrice, normalPrice: s.normalPrice,
          quantity: s.quantity, isOnsale: s.isOnsale, thumbUrl: s.thumbUrl
        };
      })
    };
    return JSON.stringify(pick);
  } catch (e) { return ''; }
})()
"""


def _baseOf(url):
    """OCR 去重键：去掉 query 的图片地址。"""
    return (url or '').split('?')[0]


@logCall
def getGoodsDetail(link=DEFAULT_LINK):
    """输入商品链接，返回商品标题 / 价格 / 详情参数 / 商品图片 / 详情图片（都带 OCR 文本）。

    link  商品链接（https://mobile.yangkeduo.com/goods.html?goods_id=...）；为空用默认测试链接

    返回统一格式 {'code','msg','result'}：
        成功 result = {
            goods_id, title,
            price: [{spec, group, normal, sku_id, on_sale, quantity}],  # 一个规格一个价（来自 skus）
            params: [{key, values}],           # 商品详情参数（品牌/材质/款式…）
            images: [{url, ocr}],              # 商品轮播图
            detail_images: [{url, ocr}],       # 详情图
            ocr_text: '全部图片 OCR 合并文本（按行去重）',
            skus: [{skuId, specs, groupPrice, normalPrice, quantity, isOnsale, thumbUrl}],
            url: 当前页面地址,
        }
        失败 result = {url?}（安全校验 / 没渲染出数据…）
    """
    link = str(link or '').strip() or DEFAULT_LINK
    if link.startswith('/'):
        link = BASE_URL + link.lstrip('/')
    elif not link.lower().startswith('http'):
        link = BASE_URL + link

    p = resolvePort()
    try:
        tab = connect(p)
    except Exception as e:                      # noqa: BLE001
        return fail(str(e))

    log.info('1 打开商品页：%s', link[:120])
    tab.get(link)
    tab.wait.doc_loaded()
    r = handleVerify(tab, 'getGoodsDetail 打开商品页')
    if r:
        return r

    # 2. 等 goods 数据（React fiber）
    data, raw = None, ''
    deadline = time.time() + WAIT_DATA
    while time.time() < deadline:
        r = handleVerify(tab, 'getGoodsDetail 等商品数据')
        if r:
            return r
        try:
            raw = tab.run_js('return ' + _FIBER_JS)
        except Exception:                       # noqa: BLE001
            raw = ''
        if raw:
            try:
                data = json.loads(raw)
            except ValueError:
                data = None
            if data:
                break
        time.sleep(0.5)
    if not data:
        return fail('没拿到商品数据（页面没渲染出来 / 不是商品页）',
                    {'url': tab.url, 'text': (tab.title or '')})
    log.info('2 商品数据：%s | 图 %d + 详情图 %d | 参数 %d | sku %d',
             data.get('goodsName', '')[:30], len(data.get('topGallery') or []),
             len(data.get('detailGallery') or []), len(data.get('goodsProperty') or []),
             len(data.get('skus') or []))

    # 3. 图片 OCR（主图 + 详情图，按 base URL 去重，多线程并发）
    top = data.get('topGallery') or []
    detail = data.get('detailGallery') or []
    first = {}
    for u in list(top) + list(detail):
        k = _baseOf(u)
        if k not in first:
            first[k] = u
    keys = list(first)
    cache = {}
    t_ocr = time.time()
    results = ocrMany([first[k] for k in keys], workers=OCR_WORKERS) if keys else []
    for k, r in zip(keys, results):
        cache[k] = ((r.get('result') or {}).get('text') or '') if r.get('code') == 0 else ''
    images = [{'url': u, 'ocr': cache.get(_baseOf(u), '')} for u in top]
    detail_images = [{'url': u, 'ocr': cache.get(_baseOf(u), '')} for u in detail]
    ocr_text = dedupeLines('\n'.join((it.get('ocr') or '') for it in images + detail_images))
    log.info('3 OCR：%d 张图（去重 %d，%d 线程）%.1fs → 去重后 %d 字',
             len(images) + len(detail_images), len(keys), OCR_WORKERS,
             time.time() - t_ocr, len(ocr_text))

    skus = data.get('skus') or []
    result = {
        'goods_id': data.get('goodsID'),
        'title': data.get('goodsName') or '',
        # 价格是「一个规格一个值」：每个 SKU 一行（拼团价/单买价）
        'price': [{
            'spec': ' / '.join(s.get('specs') or []),
            'group': s.get('groupPrice'),
            'normal': s.get('normalPrice'),
            'sku_id': s.get('skuId'),
            'on_sale': bool(s.get('isOnsale')),
            'quantity': s.get('quantity'),
        } for s in skus],
        'sales_tip': data.get('sideSalesTip') or '',
        'params': [{'key': x.get('key'), 'values': x.get('values') or []}
                   for x in (data.get('goodsProperty') or [])],
        'images': images,
        'detail_images': detail_images,
        'ocr_text': ocr_text,
        'skus': skus,
        'url': tab.url,
    }
    log.info('成功：%s | 图 %d + 详情 %d | OCR %d 字',
             result['title'][:30], len(images), len(detail_images), len(ocr_text))
    return ok(f"已获取商品详情：{result['title'][:30]}", result)

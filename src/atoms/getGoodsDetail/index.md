# getGoodsDetail

> 模块：**atoms**（基础函数）
> 源码文件：`atoms/getGoodsDetail/index.py`

## 一句话

输入商品链接 → 打开详情页 → 取商品标题 / 价格（一个规格一个价）/ 详情参数 / 商品图 / 详情图，图片统一 OCR 成文字。

## 函数签名

```python
def getGoodsDetail(link='https://mobile.yangkeduo.com/goods.html?goods_id=914457413016')
```

## 开发细节

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `link` | 上面那个测试链接 | 商品链接（`https://mobile.yangkeduo.com/goods.html?...`，相对路径也可）；为空用默认 |

端口读 `config.json` 的 `port`（默认 11000）。

### 数据来源：React fiber 的 `goods` 对象

打开 `goods.html?goods_id=xxx` 后，页面数据在 React fiber 的 `props.goods` 里（**不是**接口返回——不受 `/proxy/api` 加密影响）：

- `goodsName` / `goodsID` / `goodsDesc`
- `minGroupPrice` / `maxGroupPrice` / `minNormalPrice` / `maxNormalPrice` / `linePrice`（都是元字符串）
- `sideSalesTip`（如「热卖1952件」）
- `topGallery`：`[{url, id, aspectRatio}]` 商品轮播图（10 张，带 `?imageMogr2/...` 缩放参数）
- `detailGallery`：`[{url, width, height}]` 详情图（800x800）
- `goodsProperty`：`[{key, values}]` 商品详情参数（品牌 / 发货地 / 适用品牌 / 适用型号 / 保护套质地 / 款式 / 流行元素 / 风格）
- `skus`：`[{skuId, specs:[{spec_key,spec_value}], groupPrice, normalPrice, quantity, isOnsale, thumbUrl}]`

查找方式：遍历 DOM 找带 `__reactContainer$` 的元素 → 从 fiber root 广度遍历 `memoizedProps`，找到 `props.goods.goodsName && props.goods.goodsID` 的对象（实测 59 个节点内命中）。

### 流程

1. `tab.get(link)` + `doc_loaded()`
2. 轮询（0.5s 间隔，最多 15s）：页面跳 `psnl_verification` → `module.verify.handleVerify`（只把二维码图片发微信给泰运，不发文字）后 `fail`；否则跑 fiber 脚本直到拿到 goods 数据
3. OCR：`module.ocr.ocrMany` **多线程并发**（`OCR_WORKERS=4`）识别 `topGallery` + `detailGallery` 的图片，**按 URL 去 query 后的 base 去重**（主图和详情图同一张只识别一次；默认链接合计 10 张）
4. 汇总 `ocr_text`：全部图片 OCR 文本拼起来，用 `module.ocr.dedupeLines` **按行去重**（删重复行/空行，保持首次出现顺序）

### 返回

```python
{
  'code': 0,
  'msg': '已获取商品详情：油画猫咪苹果17手机壳16可爱15/14Plus新款13/1',
  'result': {
    'goods_id': 914457413016,
    'title': '油画猫咪苹果17手机壳16可爱15/14Plus新款13/12全包11Pro软XR/XS',
    'price': [
      {'spec': '款式:慵懒猫咪A【磨砂天使眼古董白】 / 型号:苹果17',
       'group': '3.98', 'normal': '8.9', 'sku_id': 1865696855497, 'on_sale': True, 'quantity': 1000},
      ...  # 每个 SKU 一行（与 skus 逐个对应）
    ],
    'sales_tip': '热卖1952件',
    'params': [{'key': '品牌', 'values': ['浅北']}, {'key': '发货地', 'values': ['广东省']}, ...],
    'images': [{'url': 'https://img.pddpic.com/...png?imageMogr2/...', 'ocr': 'Duo camara\nA Professional mobile phone case shop'}, ...],
    'detail_images': [{'url': 'https://img.pddpic.com/...png', 'ocr': '...'}, ...],
    'ocr_text': 'Duo camara\nA Professional mobile phone case shop\nVogue\n亲肤液态直边壳\n...',
    'skus': [{'skuId': 1865696855497, 'specs': ['款式:慵懒猫咪A【磨砂天使眼古董白】', '型号:苹果17'],
              'groupPrice': '3.98', 'normalPrice': '8.9', 'quantity': 1000, 'isOnsale': 1, 'thumbUrl': '...'}, ...],
    'url': 'https://mobile.yangkeduo.com/goods.html?goods_id=914457413016&uin=...',
  },
}
# 失败：
{'code': 1, 'msg': '没拿到商品数据（页面没渲染出来 / 不是商品页）', 'result': {'url': '...'}}
{'code': 1, 'msg': '出现安全校验，需要人工扫码验证', 'result': {'url': '...'}}
```

### 备注 / 坑

- 短链 `goods.html?goods_id=914457413016` 可以打开（会自动补 `&uin=`），带 `_oak_*`/`refer_*` 参数的长链也能用
- **`run_js` 拼接 JS 时字符串开头不能有换行**：`'return ' + '\n(function(){...'` 会被 JS 的自动分号插入（ASI）吃掉 → 返回 undefined（踩过）；`_FIBER_JS` 现在首字符就是 `(`
- OCR 耗时：默认测试链接（10 张图去重后）1线程 24.5s → 4 线程 **18.4s**（含页面加载/渲染 + OCR，其中 OCR 并发约 5s）；`ocr_text` 去重后 53 行 / 731 字
- 价格是 **一个规格一个值**：`price` 是列表，每项 `{spec, group, normal, sku_id, on_sale, quantity}`，来自 `skus`（同一商品不同型号/款式价格不同）
- `skus` 数量可能很大（该商品 246 个规格组合）
- 详情页也可能遇到安全校验（`psnl_verification`）→ 自动二维码发微信给泰运 + `fail`（同 queryGoods，用 `module.verify.handleVerify`）

## 代码

- `index.py` —— 本函数实现

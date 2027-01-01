# queryGoods

> 模块：**atoms**（基础函数）
> 源码文件：`atoms/queryGoods/index.py`

## 一句话

搜拼多多商品：按关键词查询并返回商品列表（支持排序、滚动加载多页）。

## 函数签名

```python
# 选项 sort: default | _sales | price | _price
def queryGoods(keyword='手机壳', sort='default', pages=1)
```

## 开发细节

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `keyword` | `'手机壳'` | 搜索关键词（必填） |
| `sort` | `'default'` | 排序：`default` 综合 ｜ `_sales` 销量 ｜ `price` 价格升序 ｜ `_price` 价格降序（`_hotcomment` 好评在下拉菜单里，暂未接入） |
| `pages` | `1` | 滚动加载到第几页（每页 20 条；>1 会向下滚动触发 page=2、3…） |

端口读 `config.json` 的 `port`（默认 11000）。

### 接口（实测）

```
POST https://mobile.yangkeduo.com/proxy/api/search?pdduid=<用户id>
Content-Type: application/json

{
  "q": "手机壳", "page": 1, "size": 50, "sort": "default",
  "filter": "", "list_id": "xxxx", "is_new_query": 0,
  "item_ver": "lzqq", "support_enhance_type": 1, "coupon_price_flag": 1,
  "source": "index", "search_met": "manual",
  "track_data": "refer_page_id,xxxx", "flip": "0;0;0;0;uuid;/20;0;0;hash",
  "anti_content": "0at...（反爬签名，页面 JS 生成）"
}
```

- `sort`：`default` 综合 ｜ `_hotcomment` 好评 ｜ `_sales` 销量 ｜ `price` 价格升序 ｜ `_price` 价格降序
- 滚动加载：`page` 递增（1→2→3…）、`is_new_query=0`、带 `flip` 游标（来自响应里的 `flip` 字段，由页面自己维护）
- 响应：`{items: [...], total, flip, pn, rn, p_search: {...}, ...}`
  - `items[i] = {item_type: 0|1, item_data: {goods_model: {...}}}`（item_type=1 一般是广告位，`adid` 非 0）
  - `goods_model`：`goods_id` `goods_name` `price`(分) `price_info`/`display_price`(元字符串) `normal_price` `market_price` `sales` `sales_tip` `thumb_url` `hd_url` `link_url` `mall_id` `adid` `merchant_type` `tag_list`

### 流程

1. **进搜索页：必须走真实链路**（实测：直接 `tab.get('search_result.html?search_key=...')` 会被风控直接「系统繁忙」）：
   - `tab.get('https://mobile.yangkeduo.com/')` 首页 → 点搜索框 `div._2fnObgNt`
   - 进搜索中间页 `relative_goods.html` → `input[type=search]` 输入关键词 → 点「搜索」按钮 `div.RuSDrtii`
   - 页面跳转 `search_result.html?search_key=...&refer_page_*...`（带 refer 参数）
2. 等排序栏 `div._1xKtLcOh` 出现（最多 10s）；期间遇到 `psnl_verification`（安全校验）→ `module.verify.handleVerify`（只把二维码图片发微信给泰运，不发文字）后 `fail`；「系统繁忙」→ `fail`
   （进搜索页后、点排序后、滚动加载前都做同样的安全校验检查）
3. 排序栏出现后再等 `SETTLE_SECONDS=3s` 才操作（页面刚渲染就立刻点会被风控）
4. `tab.listen.start('/proxy/api/search')`
5. **用 JS click 点排序按钮触发 page=1 请求**（坐标点击会被下拉遮罩挡住不生效；页面加载首屏的 page=1 抓不到，因为 listen 在导航期间不生效）：
   - 先点「销量」→ 抓到一包（sort=_sales）
   - 目标 `default`：点「综合」（会展开下拉，不请求）→ 点下拉里的 li「综合排序」→ sort=default page=1
   - 目标 `price`：点一次「价格」；目标 `_price`：点两次「价格」（升序→降序）
   - 目标 `_sales`：直接用第一包
6. 解析 `items` → 商品列表（商品名 / 价格 / 图片 / 链接）
7. `pages > 1`：循环 `tab.scroll.to_bottom()` → 等一包 → 追加商品；空 items 就停
8. 每个商品的图片（thumb_url）用 `module.ocr.ocrMany` **多线程并发**（`OCR_WORKERS=4`，相同图只识别一次）做 OCR，再用 `dedupeLines` 按行去重 → 得到 `image_ocr`
9. `tab.listen.stop()`，返回精简商品列表

排序栏元素（hash class，构建版本变就可能要改）：
```
div._1xKtLcOh
  ├ div.eGtKhQfp   「综合」→ 下拉 li：综合排序 / 好评排序
  ├ div._1oxOLFFZ.eGtKhQfp   「销量」
  ├ div.eGtKhQfp   「价格」+ 两个箭头 i
  ├ div._1oxOLFFZ.eGtKhQfp   「品牌」
  └ span.eGtKhQfp「筛选」
```

> 风控提醒：短时间多次调用（疯狂刷新/点排序）会被拼多多频控，页面变「系统繁忙，请稍后再试」，要等几分钟才恢复。不要循环刷。

### 返回

```python
{
  'code': 0,
  'msg': '查询到 20 个商品（手机壳 / default）',
  'result': {
    'keyword': '手机壳', 'sort': 'default', 'pages': 1, 'total': 300, 'count': 20,
    'goods': [
      {'name': 'UAG至尊凯夫拉商务磁吸iPhone18promax手机壳防摔加厚15pro硬壳',
       'price': '33.28',
       'image_ocr': '（商品图 OCR 文本，没有字就是空串）',
       'link': 'https://mobile.yangkeduo.com/goods.html?goods_id=1035503687438&_oak_rcto=...'},
      ...
    ],
    'url': 'https://mobile.yangkeduo.com/search_result.html?...'
  }
}
# 失败：
{'code': 1, 'msg': '出现安全校验：二维码已发微信给「泰运」，扫码后重试',
 'result': {'notified': True, 'qr': 'C:\\...\\pdd_verify_xxx.png', 'contact': '泰运', 'detail': '...'}}
{'code': 1, 'msg': '页面提示「系统繁忙，请稍后再试」（频控）', 'result': {...}}
```

### 备注 / 坑

- 商品列表已精简为 4 个字段：`name` 商品名 / `price` 价格（元字符串）/ `image_ocr` 商品图 OCR 文本（4 线程并发、相同图去重、按行去重，OCR 失败给空串）/ `link` 商品链接
- 耗时：20 张图 OCR 从串行 43.7s 降到并发 34.5s（含页面流程/搜索请求）
- 接口偶尔会返回加密体 `{"rc-res-data": "..."}`（风控降级）→ 直接 `fail('搜索接口响应被风控加密（rc-res-data），请过一会儿再试')`，不要马上重试
- DrissionPage 偶发拿不到响应体（body 空）→ `_sortAndGrab` 会重试（最多 3 次）

- 频繁查询会触发频控：换页/切排序本身不带 anti_content 我们发不了请求，只能靠页面发（所以必须先 get 搜索页再点排序）
- `sort='price'|'_price'` 依赖「价格」按钮的点击次数（第 1 次升序、第 2 次降序），页面初始状态必须是综合（每次调用都会重新 `tab.get`，所以成立）
- 安全校验自动求助逻辑在 `module.verify`（`inVerify` / `notifyVerify` / `handleVerify`），联系人与 wechat_ctrl.exe 路径在 `config.json`（`wechatContact` / `wechatCtrl`）
- 类名是 hash 的（`_1xKtLcOh` 等），拼多多前端改版后可能要更新

## 代码

- `index.py` —— 本函数实现

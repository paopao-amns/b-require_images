# 51job 图片爬虫教程

## 一、目标说明

本教程以 [job51_image_crawler.py](job51_image_crawler.py) 为例，逐行讲解如何用 **requests + 正则表达式** 爬取前程无忧首页（https://www.51job.com/）的所有图片。

```
目标网站：https://www.51job.com/
爬取内容：首页所有图片（广告图、Logo、Icon、二维码等）
核心技术：requests 发请求 + re 正则提取 + URL 补全 + 二进制下载
```

---

## 二、网站分析

在写爬虫之前，先打开目标网站，按 `F12` 看页面源码：

### 2.1 图片在 HTML 里的样子

51job 首页的图片主要出现在以下几种形式：

**形式 1：`<img>` 标签**

```html
<img src="https://fecdn.51jobcdn.com/fe/static/51job/header/logo@3x.png" alt="logo">
<img data-src="https://tacdn.51jobcdn.com/banner.jpg" class="lazy">
```

**形式 2：CSS 背景图**

```html
<div style="background-image: url(https://fecdn.51jobcdn.com/bg.png)"></div>
```

**形式 3：`<link>` 图标**

```html
<link rel="icon" href="https://fecdn.51jobcdn.com/fe/public/icons/favicon51.ico">
```

**形式 4：裸 JSON 中的图片链接**

```html
<script>
  window.__DATA__ = {"banner": "https://imgjl.51jobcdn.com/banner.jpg"}
</script>
```

### 2.2 图片域名特征

51job 的图片分布在几个 CDN 域名下：

| 域名 | 用途 |
|------|------|
| `fecdn.51jobcdn.com` | 前端静态资源（Logo、Icon、按钮） |
| `tacdn.51jobcdn.com` | 广告/营销素材（首页大图） |
| `imgjl.51jobcdn.com` | 平台业务图片（二维码、功能入口） |
| `img04.51jobcdn.com` | 旧版资源 |

---

## 三、环境准备

```bash
pip install requests
```

只需要 `requests` 一个第三方库，`re` 和 `os` 都是 Python 内置的。

---

## 四、代码逐段讲解

### 4.1 导入与配置

```python
import requests
import re
import os

URL = 'https://www.51job.com/'
OUTPUT_DIR = 'job51_images'

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ...',
}
```

**为什么必须加 `User-Agent`？**

51job 有基础的反爬机制。如果不带请求头，服务器会返回 403 禁止访问。`User-Agent` 告诉服务器"我是 Chrome 浏览器"，而不是一段脚本。

---

### 4.2 获取 HTML

```python
res = requests.get(URL, headers=HEADERS, timeout=15)
res.encoding = 'utf-8'
html = res.text
```

| 参数 | 作用 |
|------|------|
| `headers=HEADERS` | 伪装成浏览器 |
| `timeout=15` | 最多等 15 秒，避免卡死 |
| `res.encoding = 'utf-8'` | 指定编码，防止中文乱码 |
| `res.text` | 拿到 HTML 源码字符串 |

此时 `html` 就是首页的完整源码，可以开始用正则从里面"捞"图片地址了。

---

### 4.3 正则提取图片 URL（核心）

提取图片分四轮进行，每轮针对不同的 HTML 写法。用一个 `set()` 存结果，自动去重。

#### 第一轮：`<img>` 标签

```python
# raw 字符串 r'''...''' 让反斜杠不需要转义
# 正则拆解：
#   <img[^>]+?         → <img 开头，后面跟任意属性直到 >
#   (?:src|data-src|data-original) → 三种可能的属性名
#   \s*=\s*["']        → = 号 + 引号（单引号或双引号都可以）
#   ([^"']+)           → 捕获组：引号内的 URL（一个或多个非引号字符）
for m in re.finditer(
    r'''<img[^>]+?(?:src|data-src|data-original)\s*=\s*["']([^"']+)["']''',
    html, re.I
):
    image_urls.add(m.group(1))
```

**为什么同时匹配三种属性？**

早期网页直接用 `src`，后来为了性能出现了懒加载：图片先不加载，快滚到屏幕内时才加载。懒加载用 `data-src` 或 `data-original` 存真实地址，`src` 存一张占位图。

**`re.I` 是什么？** 忽略大小写（Ignore case），这样 `SRC`、`Src`、`src` 都能匹配到。

#### 第二轮：CSS 背景图

```python
for m in re.finditer(
    r'''background(?:-image)?\s*:\s*url\(["']?([^)"']+)["']?\)''',
    html, re.I
):
    image_urls.add(m.group(1))
```

匹配两种写法：

```css
background: url(https://cdn.example.com/bg.png)
background-image: url("https://cdn.example.com/bg.png")
```

`["']?` 表示引号可有可无。

#### 第三轮：`<link>` / `<meta>` 中的图片

```python
for m in re.finditer(
    r'''<(?:link|meta)[^>]+?(?:href|content)\s*=\s*["']([^"']+\.(?:jpg|jpeg|png|gif|webp|svg|ico)[^"']*)["']''',
    html, re.I
):
    image_urls.add(m.group(1))
```

这一轮抓取：

```html
<link rel="icon" href="/favicon.ico">
<meta property="og:image" content="https://cdn.example.com/preview.jpg">
```

关键在于 `\.(?:jpg|jpeg|png|gif|webp|svg|ico)` — 限定常见图片扩展名，避免把 CSS、JS 文件也当成图片。

#### 第四轮：裸图片链接

```python
for m in re.finditer(
    r'''https?://[^"'\s<>]+?\.(?:jpg|jpeg|png|gif|webp|svg)["'\s<>]''',
    html, re.I
):
    image_urls.add(m.group(0).rstrip('"\' <>'))
```

有些图片地址嵌在 `<script>` 标签或 JSON 数据里，没有 HTML 属性包裹。这一轮直接从全部源码里搜 `http(s)://...jpg` 格式的字符串。

---

### 4.4 URL 补全

正则提取出来的地址格式不一，必须统一转成完整 URL 才能下载：

```python
def normalize(src):
    if src.startswith('//'):           # //cdn.example.com/img.jpg
        return 'https:' + src          # → https://cdn.example.com/img.jpg
    elif src.startswith('/'):          # /images/photo.png
        return URL.rstrip('/') + src   # → https://www.51job.com/images/photo.png
    elif not src.startswith('http'):   # images/photo.png (相对路径)
        return URL.rstrip('/') + '/' + src
    return src                         # 已经是完整 URL，直接返回
```

四种情况对照：

| 原始地址 | 情况 | 补全后 |
|---------|------|--------|
| `//cdn.example.com/a.jpg` | 协议相对 | `https://cdn.example.com/a.jpg` |
| `/static/img/a.jpg` | 根路径 | `https://www.51job.com/static/img/a.jpg` |
| `img/a.jpg` | 相对路径 | `https://www.51job.com/img/a.jpg` |
| `https://.../a.jpg` | 完整 URL | 不变 |

---

### 4.5 下载保存

```python
os.makedirs(OUTPUT_DIR, exist_ok=True)  # 创建目录，exist_ok 表示已存在也不报错

for i, img_url in enumerate(full_urls, 1):
    try:
        r = requests.get(img_url, headers=HEADERS, timeout=10)
        r.raise_for_status()   # 状态码非 200 就抛出异常

        # 根据 Content-Type 决定文件扩展名
        content_type = r.headers.get('Content-Type', '')
        ext_map = {
            'image/jpeg': '.jpg', 'image/png': '.png',
            'image/gif': '.gif', 'image/webp': '.webp',
            'image/svg+xml': '.svg', 'image/x-icon': '.ico',
        }
        ext = ext_map.get(content_type.split(';')[0], '.png')
        filename = f'{i:03d}{ext}'

        # wb = 二进制写入（图片不是文本，必须用 wb）
        with open(os.path.join(OUTPUT_DIR, filename), 'wb') as f:
            f.write(r.content)

        print(f'[{i}] OK ({len(r.content)//1024}KB)')
    except Exception as e:
        print(f'[{i}] FAIL ({e})')  # 一个失败不影响下一个
```

**关键细节：**

- `r.content` 而不是 `r.text` — 图片是二进制数据
- `'wb'` 而不是 `'w'` — 二进制写入模式
- `try/except` 包裹每个下载 — 某个图片链接失效不会影响其他
- 文件扩展名看 `Content-Type` 响应头，不依赖 URL 后缀

---

## 五、完整运行效果

在本机运行 `python job51_image_crawler.py`：

```
Fetching https://www.51job.com/ ...
Got 143598 chars of HTML

Found 55 unique image URLs
[ 1/55] https://tacdn.51jobcdn.com/...banner.jpg OK (126KB)
[ 2/55] https://fecdn.51jobcdn.com/.../logo@3x.png OK (6KB)
[ 3/55] https://imgjl.51jobcdn.com/.../wxmp.png OK (30KB)
...
[55/55] https://fecdn.51jobcdn.com/.../favicon51.ico OK (15KB)

=== Done. Downloaded 55/55 to job51_images/ ===
```

抓到了 55 张图片，包括：首页广告大图、Logo、功能图标、二维码、favicon 等。

---

## 六、正则表达式速查

本爬虫用到的正则语法回顾：

| 符号 | 含义 | 在代码里的用法 |
|------|------|---------------|
| `[^"']+` | 非引号字符（1 次以上） | 提取引号内的 URL |
| `[^>]+?` | 非 `>` 字符（非贪婪） | 匹配 `<img ... >` 标签内部 |
| `(?:...)` | 非捕获分组 | `(?:src\|data-src)` 匹配多种属性名 |
| `(...)` | 捕获分组 | 提取括号内的 URL |
| `["']?` | 引号可有可无 | CSS `url()` 里引号可能省略 |
| `re.I` | 忽略大小写 | `src` / `SRC` / `Src` 都匹配 |
| `\s*` | 0 或多个空白 | `=` 号两边可能有空格 |

---

## 七、常见问题排查

### Q1：正则什么都匹配不到

```python
# 打印 HTML 前 500 字符，确认拿到了正确的页面
print(res.text[:500])
# 检查是否被重定向到登录页或验证页
print(res.url)
print(res.status_code)
```

### Q2：403 Forbidden

补全请求头，至少加上 `User-Agent` 和 `Referer`：

```python
HEADERS = {
    'User-Agent': 'Mozilla/5.0 ...',
    'Referer': 'https://www.51job.com/',
}
```

### Q3：部分图片下载失败

51job 有些图片是 webp 格式，URL 不带后缀。正则第四轮（裸链接匹配）可能漏掉这些。

解决方案：在 `<img>` 标签正则里放宽限制，不要求必须以图片扩展名结尾；下载时根据 `Content-Type` 响应头决定格式（本代码已实现）。

### Q4：下载速度慢

可以加上 `requests.Session()` 复用 TCP 连接：

```python
session = requests.Session()
# 所有请求都用 session.get() 代替 requests.get()
```

---

## 八、与 pc.py 的对比

| 项目 | pc.py（案例 3） | job51_image_crawler.py |
|------|----------------|----------------------|
| 目标网站 | sc.edu.cn | 51job.com |
| 正则数量 | 1 种模式 | 4 种模式 |
| 覆盖范围 | `<img src>` 仅 jpg/png | `<img>` + CSS背景 + meta + 裸链接 |
| 文件扩展名 | 从 URL 后缀取 | 从 Content-Type 响应头取 |
| 输出目录 | `images/` | `job51_images/` |
| 难度 | 入门 | 入门+ |

**核心差异：** pc.py 是"能用就行"的最简版本（20 行），job51 爬虫是面向商业网站的增强版，用多轮正则覆盖了更多图片来源。

---

## 九、进阶思路

掌握了本教程后，可以尝试：

1. **翻页爬取**：51job 的职位列表有多页，URL 里带 `?page=2` 参数，可以循环翻页
2. **异步下载**：用 `concurrent.futures` 线程池并行下载，55 张图从串行 30 秒变成 3 秒
3. **图片分类**：按域名来源分目录存放（fecdn → `ui/`，tacdn → `banner/`）
4. **增量下载**：用 hash 检查图片是否已存在，只下载新的

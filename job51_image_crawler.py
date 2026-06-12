#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""教育用途 / Educational Use Only — 仅用于学习爬虫技术。"""

import requests
import re
import os

URL = 'https://www.51job.com/'
OUTPUT_DIR = 'job51_images'

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
}

# ---- 获取 HTML ----
print(f'Fetching {URL} ...')
res = requests.get(URL, headers=HEADERS, timeout=15)
res.encoding = 'utf-8'
html = res.text
print(f'Got {len(html)} chars of HTML')

# ---- 正则提取图片 URL ----
image_urls = set()

# 1. <img> 标签 src / data-src / data-original
for m in re.finditer(
    r'''<img[^>]+?(?:src|data-src|data-original)\s*=\s*["']([^"']+)["']''',
    html, re.I
):
    image_urls.add(m.group(1))

# 2. CSS background-image: url(...)
for m in re.finditer(
    r'''background(?:-image)?\s*:\s*url\(["']?([^)"']+)["']?\)''',
    html, re.I
):
    image_urls.add(m.group(1))

# 3. <link> / <meta> 中的图片引用
for m in re.finditer(
    r'''<(?:link|meta)[^>]+?(?:href|content)\s*=\s*["']([^"']+\.(?:jpg|jpeg|png|gif|webp|svg|ico)[^"']*)["']''',
    html, re.I
):
    image_urls.add(m.group(1))

# 4. 裸 http/https 图片链接
for m in re.finditer(
    r'''https?://[^"'\s<>]+?\.(?:jpg|jpeg|png|gif|webp|svg)["'\s<>]''',
    html, re.I
):
    image_urls.add(m.group(0).rstrip('"\' <>'))

print(f'\nFound {len(image_urls)} unique image URLs')

# ---- 补全 URL ----
def normalize(src):
    if src.startswith('//'):
        return 'https:' + src
    elif src.startswith('/'):
        return URL.rstrip('/') + src
    elif not src.startswith('http'):
        return URL.rstrip('/') + '/' + src
    return src

full_urls = [normalize(u) for u in image_urls]

# ---- 下载 ----
os.makedirs(OUTPUT_DIR, exist_ok=True)

success = 0
for i, img_url in enumerate(full_urls, 1):
    print(f'[{i}/{len(full_urls)}] {img_url[:80]}', end=' ', flush=True)
    try:
        r = requests.get(img_url, headers=HEADERS, timeout=10)
        r.raise_for_status()
        content_type = r.headers.get('Content-Type', '')
        if 'image' not in content_type and len(r.content) < 500:
            print('SKIP (not image)')
            continue
        ext_map = {
            'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif',
            'image/webp': '.webp', 'image/svg+xml': '.svg', 'image/x-icon': '.ico',
        }
        ext = ext_map.get(content_type.split(';')[0], '.png')
        filename = f'{i:03d}{ext}'
        filepath = os.path.join(OUTPUT_DIR, filename)
        with open(filepath, 'wb') as f:
            f.write(r.content)
        print(f'OK ({len(r.content)//1024}KB)')
        success += 1
    except Exception as e:
        print(f'FAIL ({e})')

print(f'\n=== Done. Downloaded {success}/{len(full_urls)} to {OUTPUT_DIR}/ ===')

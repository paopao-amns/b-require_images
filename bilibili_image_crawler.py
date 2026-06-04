#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bilibili Image Crawler — 教育用途 / Educational Use Only
=========================================================
仅用于学习 Python 爬虫技术，请勿用于商业用途或大规模抓取。
抓取的图片版权归哔哩哔哩及原作者所有，请及时删除，勿再分发。

Intended solely for learning web scraping techniques.
Do not use for commercial purposes or large-scale crawling.
All downloaded images belong to Bilibili and the original creators.
Please delete promptly; do not redistribute.

遵守 robots.txt: https://www.bilibili.com/robots.txt
"""

import os
import re
import time
import json
import hashlib
import requests
from selenium import webdriver
from selenium.webdriver.edge.service import Service
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.microsoft import EdgeChromiumDriverManager

URL = 'https://www.bilibili.com/'
OUTPUT_DIR = 'bilibili_images'

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://www.bilibili.com/',
}

# ==== 浏览器相关 ====

def create_driver():
    options = Options()
    options.add_argument('--headless')
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_experimental_option('excludeSwitches', ['enable-automation'])
    options.add_experimental_option('useAutomationExtension', False)
    options.add_argument(f'user-agent={HEADERS["User-Agent"]}')
    options.add_argument('--window-size=1920,1080')
    service = Service(EdgeChromiumDriverManager().install())
    driver = webdriver.Edge(service=service, options=options)
    driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
        'source': 'Object.defineProperty(navigator, "webdriver", {get: () => undefined})'
    })
    return driver

def normalize_url(src):
    if src.startswith('//'):
        return 'https:' + src
    elif src.startswith('/'):
        return 'https://www.bilibili.com' + src
    elif src.startswith('http'):
        return src
    else:
        return 'https://www.bilibili.com/' + src

def clean_url(src):
    """去掉 @参数（分辨率裁剪、压缩标记等），还原纯净 URL"""
    # 去掉 @xxx 到下一个 . 或行尾 之间的内容
    # xxx.jpg@672w_378h_1c → xxx.jpg
    # xxx.png@1c.webp → xxx.png （注意：@1c 后的 .webp 也去掉，server 会按 Accept 返回格式）
    src = re.sub(r'@[^?]+', '', src)
    return src.split('?')[0]

def scroll_page(driver, times=10, pause=1.0):
    for i in range(times):
        driver.execute_script(f'window.scrollTo(0, document.body.scrollHeight * {i+1}/{times})')
        time.sleep(pause)
    driver.execute_script('window.scrollTo(0, 0)')
    time.sleep(0.5)

# ==== 从 DOM 收集 ====

def collect_from_dom(driver):
    found = set()

    # 1. <img> 标签
    imgs = driver.find_elements(By.TAG_NAME, 'img')
    for img in imgs:
        for attr in ('src', 'data-src', 'data-original'):
            src = img.get_attribute(attr)
            if src:
                found.add(clean_url(normalize_url(src)))

    # 2. background-image
    all_els = driver.find_elements(By.CSS_SELECTOR, '[style*="background-image"]')
    for el in all_els:
        style = el.get_attribute('style')
        urls = re.findall(r'url\([\'"]?([^\'"()]+)[\'"]?\)', style)
        for u in urls:
            found.add(clean_url(normalize_url(u)))

    # 3. <source> 标签（video 封面）
    sources = driver.find_elements(By.TAG_NAME, 'source')
    for s in sources:
        src = s.get_attribute('src') or s.get_attribute('data-src')
        if src:
            found.add(clean_url(normalize_url(src)))

    # 4. <link> / <meta og:image>
    metas = driver.find_elements(By.CSS_SELECTOR, 'link[as="image"], meta[property="og:image"]')
    for m in metas:
        href = m.get_attribute('href') or m.get_attribute('content')
        if href:
            found.add(clean_url(normalize_url(href)))

    return found

def collect_from_page_source(driver):
    """从 __INITIAL_STATE__ 和页面源码中提取图片"""
    found = set()
    html = driver.page_source

    # B 站 SSR 初始状态中包含了大量视频封面
    for m in re.finditer(r'__INITIAL_STATE__\s*=\s*(\{.+?\});\s*\(function', html, re.DOTALL):
        try:
            data = json.loads(m.group(1))
            _extract_images_from_json(data, found)
        except:
            pass

    # 从 <script> 含 pic/cover/image 字段的 JSON 中提取
    for m in re.finditer(r'<script[^>]*>([^<]{500,}?)</script>', html, re.DOTALL):
        script = m.group(1)
        # 找所有 http/https 图片链接
        for img_m in re.finditer(r'https?://[^"\\\s]+?\.(?:jpg|jpeg|png|gif|webp)[^"\\\s]*', script, re.I):
            found.add(clean_url(img_m.group(0)))

    # 直接从 HTML 属性中找（兜底）
    for m in re.finditer(r'''(?:src|href|content|data-src|data-original)=["']([^"']+\.(?:jpg|jpeg|png|gif|webp|svg)[^"']*)["']''', html, re.I):
        found.add(clean_url(normalize_url(m.group(1))))
    for m in re.finditer(r'''url\(["']?([^)"']+\.(?:jpg|jpeg|png|gif|webp|svg)[^)"']*)["']?\)''', html, re.I):
        found.add(clean_url(normalize_url(m.group(1))))

    return found

def _extract_images_from_json(obj, found):
    """递归从 JSON 对象中提取所有图片 URL"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ('pic', 'cover', 'face', 'image', 'img', 'thumb', 'thumbnail', 'avatar', 'litpic'):
                if isinstance(v, str) and 'http' in v:
                    found.add(clean_url(v))
            _extract_images_from_json(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _extract_images_from_json(item, found)

# ==== 从 API 收集 ====

def collect_from_popular_api(session):
    """热门视频 API（无需登录）"""
    found = set()
    for pn in range(1, 6):  # 5页 x 50 = 250个视频
        try:
            resp = session.get(
                'https://api.bilibili.com/x/web-interface/popular',
                params={'pn': pn, 'ps': 50},
                headers=HEADERS, timeout=10
            )
            data = resp.json()
            for video in data.get('data', {}).get('list', []):
                pic = video.get('pic', '')
                if pic:
                    found.add(clean_url(pic))
                owner_face = video.get('owner', {}).get('face', '')
                if owner_face:
                    found.add(clean_url(owner_face))
            print(f'  Popular API page {pn}: got {len(data.get("data", {}).get("list", []))} videos')
        except Exception as e:
            print(f'  Popular API page {pn} failed: {e}')
            break
    return found

def collect_from_banner_api(session):
    """首页轮播图 API"""
    found = set()
    try:
        resp = session.get(
            'https://api.bilibili.com/x/web-show/res/loc',
            params={'pf': '7', 'id': '1695'},
            headers=HEADERS, timeout=10
        )
        data = resp.json()
        items = data.get('data', [])
        if isinstance(items, list):
            for item in items:
                pic = item.get('pic', '')
                if pic:
                    found.add(clean_url(pic))
            print(f'  Banner API: got {len(items)} banners')
        else:
            print(f'  Banner API: unexpected data format')
    except Exception as e:
        print(f'  Banner API failed: {e}')
    return found

def collect_from_dynamic_api(session):
    """首页动态/推荐流 API"""
    found = set()
    try:
        resp = session.get(
            'https://api.bilibili.com/x/web-interface/dynamic/region',
            params={'ps': 50, 'rid': 0},
            headers=HEADERS, timeout=10
        )
        data = resp.json()
        archives = data.get('data', {}).get('archives') or []
        for item in archives:
            pic = item.get('pic', '')
            if pic:
                found.add(clean_url(pic))
            owner_face = item.get('owner', {}).get('face', '')
            if owner_face:
                found.add(clean_url(owner_face))
        print(f'  Dynamic API: got {len(archives)} videos')
    except Exception as e:
        print(f'  Dynamic API failed: {e}')
    return found

# ==== 下载 ====

def download_image(session, url, idx, total):
    try:
        resp = session.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        content_type = resp.headers.get('Content-Type', '')
        if 'image' not in content_type and len(resp.content) < 1000:
            return None
        ext_map = {
            'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif',
            'image/webp': '.webp', 'image/bmp': '.bmp', 'image/svg+xml': '.svg',
        }
        ext = ext_map.get(content_type.split(';')[0], '.png')
        name = f'{idx:03d}_{hashlib.md5(url.encode()).hexdigest()[:8]}{ext}'
        filepath = os.path.join(OUTPUT_DIR, name)
        with open(filepath, 'wb') as f:
            f.write(resp.content)
        return filepath, len(resp.content)
    except:
        return None

def is_image_url(u):
    return bool(re.search(r'\.(jpg|jpeg|png|gif|webp|svg)(\?|$)', u, re.I))

def is_ui_component(url):
    """过滤 UI 组件图片：图标、按钮、装饰素材等"""
    # B站 CDN 路径特征 — 这些目录下全是 UI 素材
    if '/bfs/vc/' in url:
        return True
    if '/bfs/static/' in url:
        return True
    if '/bfs/sycp/' in url:
        return True
    # 明显的小图标命名
    if re.search(r'/(icon|btn|logo|bg|sprite|dot|arrow|loading)\.', url, re.I):
        return True
    # 原始 URL 中的裸 @1c. 标记（clean_url 会洗掉，但洗之前的 URL 也可能进入收集流程）
    if re.search(r'@1c\.', url):
        return True
    return False

def filter_images(urls):
    """返回 (保留, 剔除) 两个列表"""
    keep, skip = [], []
    for u in sorted(set(urls)):
        if is_image_url(u) and not is_ui_component(u):
            keep.append(u)
        else:
            skip.append(u)
    return keep, skip

# ==== 主流程 ====

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    session = requests.Session()
    all_urls = set()

    # ----- 方式 1: 热门视频 API -----
    print('=== Fetching popular video covers from API ===')
    all_urls |= collect_from_popular_api(session)
    print(f'  Total so far: {len(all_urls)}')

    # ----- 方式 2: 轮播图 API -----
    print('=== Fetching banner images from API ===')
    all_urls |= collect_from_banner_api(session)
    print(f'  Total so far: {len(all_urls)}')

    # ----- 方式 3: 动态区 API -----
    print('=== Fetching dynamic region covers from API ===')
    all_urls |= collect_from_dynamic_api(session)
    print(f'  Total so far: {len(all_urls)}')

    # ----- 方式 4: 无头浏览器 -----
    print('=== Starting browser for DOM & SSR images ===')
    driver = create_driver()
    try:
        print(f'Loading {URL} ...')
        driver.get(URL)
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.TAG_NAME, 'img'))
        )
        time.sleep(3)

        print('Scrolling to trigger lazy loading...')
        scroll_page(driver, times=10, pause=1.0)
        time.sleep(2)

        print('Collecting from DOM...')
        all_urls |= collect_from_dom(driver)

        print('Collecting from __INITIAL_STATE__ & page source...')
        all_urls |= collect_from_page_source(driver)
    finally:
        driver.quit()

    print(f'\n=== Total unique image URLs: {len(all_urls)} ===')

    keep, skip = filter_images(all_urls)
    print(f'Content images: {len(keep)} | UI components skipped: {len(skip)}')

    if skip:
        print(f'Skipped component images:')
        for u in skip:
            print(f'  SKIP: {u[:90]}')

    # ---- 下载 ----
    total = len(keep)
    success = 0
    total_size = 0
    for i, url in enumerate(keep):
        print(f'[{i+1}/{total}] {url[:100]}', end=' ', flush=True)
        result = download_image(session, url, i, total)
        if result:
            path, size = result
            total_size += size
            print(f'OK ({size//1024}KB) -> {path}')
            success += 1
        else:
            print('FAIL')

    print(f'\n=== Done. Downloaded {success}/{total} ({total_size//1024}KB total) to {OUTPUT_DIR}/ ===')

if __name__ == '__main__':
    main()

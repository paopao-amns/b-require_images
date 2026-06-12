#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""教育用途 / Educational Use Only — 仅用于学习爬虫技术。"""

import os
import re
import time
import hashlib
import requests
from selenium import webdriver
from selenium.webdriver.edge.service import Service
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.microsoft import EdgeChromiumDriverManager

VIDEO_URL = 'https://www.bilibili.com/bangumi/play/ep4231458?from_spmid=666.9.recommend.4'
OUTPUT_DIR = 'bangumi_images'

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://www.bilibili.com/',
}

# ============================================================
# 辅助函数
# ============================================================

def clean_url(src):
    src = re.sub(r'@[^?]+', '', src)
    return src.split('?')[0]

def normalize_url(src):
    if src.startswith('//'):
        return 'https:' + src
    elif src.startswith('/'):
        return 'https://www.bilibili.com' + src
    elif src.startswith('http'):
        return src
    else:
        return 'https://www.bilibili.com/' + src

def is_ui_component(url):
    if '/bfs/vc/' in url or '/bfs/static/' in url or '/bfs/sycp/' in url:
        return True
    if re.search(r'/(icon|btn|logo|sprite|dot|arrow|loading)\.', url, re.I):
        return True
    if re.search(r'@1c\.', url):
        return True
    return False

# ============================================================
# 从页面源码提取 bvid 和 season_id
# ============================================================

def extract_ids():
    print(f'Fetching page to extract video IDs...')
    r = requests.get(VIDEO_URL, headers=HEADERS, timeout=15)
    r.encoding = 'utf-8'

    bvid = None
    m = re.search(r'"bvid"\s*:\s*"(BV[^"]+)"', r.text)
    if m:
        bvid = m.group(1)

    season_id = None
    m = re.search(r'"season_id"\s*:\s*(\d+)', r.text)
    if m:
        season_id = m.group(1)

    ep_id = None
    m = re.search(r'"ep_id"\s*:\s*(\d+)', r.text)
    if m:
        ep_id = m.group(1)

    print(f'  bvid={bvid}  season_id={season_id}  ep_id={ep_id}')
    return bvid, season_id, ep_id

# ============================================================
# API 数据源
# ============================================================

def collect_from_video_api(session, bvid):
    """单个视频详情 API — 视频封面、UP主头像"""
    found = set()
    try:
        r = session.get(
            'https://api.bilibili.com/x/web-interface/view',
            params={'bvid': bvid},
            headers=HEADERS, timeout=10
        )
        data = r.json()
        v = data.get('data', {})
        pic = v.get('pic', '')
        if pic:
            found.add(clean_url(pic))
            print(f'  Video cover: OK')
        face = v.get('owner', {}).get('face', '')
        if face:
            found.add(clean_url(face))
            print(f'  Owner face: OK')
    except Exception as e:
        print(f'  Video API failed: {e}')
    return found

def collect_from_season_api(session, season_id, max_eps=50):
    """剧集/番剧 API — 系列封面 + 各集封面"""
    found = set()
    try:
        r = session.get(
            'https://api.bilibili.com/pgc/view/web/season',
            params={'season_id': season_id},
            headers=HEADERS, timeout=10
        )
        data = r.json()
        season = data.get('result', {})

        # 系列封面
        cover = season.get('cover', '')
        if cover:
            found.add(clean_url(cover))
            print(f'  Season cover: OK')

        # 新系列可能用 horizontal_cover
        h_cover = season.get('horizontal_cover', '')
        if h_cover:
            found.add(clean_url(h_cover))

        # 各集封面
        episodes = season.get('episodes', [])
        print(f'  Episodes total: {len(episodes)}, downloading {min(len(episodes), max_eps)}')
        for ep in episodes[:max_eps]:
            ep_cover = ep.get('cover', '')
            if ep_cover:
                found.add(clean_url(ep_cover))
    except Exception as e:
        print(f'  Season API failed: {e}')
    return found

# ============================================================
# Selenium 页面渲染
# ============================================================

def create_driver():
    options = Options()
    options.add_argument('--headless')
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--window-size=1920,1080')
    options.add_argument(f'user-agent={HEADERS["User-Agent"]}')
    service = Service(EdgeChromiumDriverManager().install())
    driver = webdriver.Edge(service=service, options=options)
    return driver

def collect_from_page(driver):
    """用浏览器渲染页面，抓取懒加载的图片"""
    found = set()
    driver.get(VIDEO_URL)
    print(f'  Page loaded: {driver.title[:40]}')

    WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, 'img')))
    time.sleep(2)

    # 滚动触发懒加载
    for i in range(1, 6):
        driver.execute_script(f'window.scrollTo(0, document.body.scrollHeight * {i}/5)')
        time.sleep(0.8)

    # <img> 标签
    for img in driver.find_elements(By.TAG_NAME, 'img'):
        for attr in ('src', 'data-src', 'data-original'):
            src = img.get_attribute(attr)
            if src:
                found.add(clean_url(normalize_url(src)))

    print(f'  DOM images found: {len(found)}')
    return found

# ============================================================
# 下载
# ============================================================

def download_image(session, url, idx, total):
    try:
        resp = session.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        ct = resp.headers.get('Content-Type', '')
        if 'image' not in ct and len(resp.content) < 500:
            return None
        ext_map = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif',
                   'image/webp': '.webp', 'image/bmp': '.bmp', 'image/svg+xml': '.svg'}
        ext = ext_map.get(ct.split(';')[0], '.png')
        name = f'{idx:03d}_{hashlib.md5(url.encode()).hexdigest()[:8]}{ext}'
        path = os.path.join(OUTPUT_DIR, name)
        with open(path, 'wb') as f:
            f.write(resp.content)
        return path, len(resp.content)
    except:
        return None

# ============================================================
# 主流程
# ============================================================

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    session = requests.Session()

    # 1. 提取页面中的视频 ID
    print('=== Step 1: Extract video IDs ===')
    bvid, season_id, ep_id = extract_ids()

    # 2. API 抓取
    all_urls = set()

    if bvid:
        print('\n=== Step 2: Video API ===')
        all_urls |= collect_from_video_api(session, bvid)

    if season_id:
        print('\n=== Step 3: Season API (50 episode covers) ===')
        all_urls |= collect_from_season_api(session, season_id, max_eps=50)

    # 3. 浏览器渲染
    print('\n=== Step 4: Browser rendering ===')
    driver = create_driver()
    try:
        all_urls |= collect_from_page(driver)
    finally:
        driver.quit()

    # 4. 过滤
    keep = []
    for u in sorted(set(all_urls)):
        if not is_ui_component(u) and re.search(r'\.(jpg|jpeg|png|webp)(\?|$)', u, re.I):
            keep.append(u)

    print(f'\n=== Total: {len(keep)} images to download ===')

    # 5. 下载
    total = len(keep)
    success = 0
    total_size = 0
    for i, url in enumerate(keep):
        print(f'[{i+1}/{total}] {url[:90]}', end=' ', flush=True)
        result = download_image(session, url, i, total)
        if result:
            path, size = result
            total_size += size
            print(f'OK ({size//1024}KB)')
            success += 1
        else:
            print('FAIL')

    print(f'\n=== Done. {success}/{total} downloaded ({total_size//1024}KB) → {OUTPUT_DIR}/ ===')

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bilibili Video Downloader — 教育用途 / Educational Use Only
===========================================================
仅用于学习 Python 爬虫技术，请勿用于商业用途。
下载的视频版权归哔哩哔哩及原作者所有，请在24小时内删除，勿再分发。

用法/Usage:
  python video_downloader.py                          # 下载 VIDEO_URL 单集
  python video_downloader.py --season 26421           # 批量下载整个系列
  python video_downloader.py --ep 4231458             # 指定 ep_id 下载
  python video_downloader.py --season 26421 --start 1 --end 50  # 下载第1-50集
"""

import os
import re
import subprocess
import sys
import json
import time
from selenium import webdriver
from selenium.webdriver.edge.service import Service
from selenium.webdriver.edge.options import Options
from webdriver_manager.microsoft import EdgeChromiumDriverManager

# ============================================================
# 配置 — 修改这里
# ============================================================

VIDEO_URL = 'https://www.bilibili.com/bangumi/play/ep4231458'
OUTPUT_DIR = 'videos'
BROWSER = 'edge'  # 从哪个浏览器取 Cookie（edge / chrome / firefox）
USE_COOKIES = True  # 是否使用浏览器登录态（大会员必须开启）

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://www.bilibili.com/',
}

# ============================================================
# Cookie 提取（从浏览器用户数据中读取）
# ============================================================

def extract_cookies_via_selenium():
    """用 Selenium 打开 Edge 浏览器（加载用户配置），访问 B站 后提取 Cookie"""
    print('Opening Edge with your profile to extract B站 cookies...')
    print('  (Please login to B站 in the browser window if not already)')

    options = Options()
    # 加载用户的 Edge 配置（包含 B站登录态）
    user_data = os.path.expanduser('~/AppData/Local/Microsoft/Edge/User Data')
    options.add_argument(f'--user-data-dir={user_data}')
    options.add_argument('--profile-directory=Default')
    options.add_experimental_option('excludeSwitches', ['enable-automation'])
    options.add_argument('--window-size=800,600')

    service = Service(EdgeChromiumDriverManager().install())
    driver = webdriver.Edge(service=service, options=options)

    try:
        driver.get('https://www.bilibili.com/')
        time.sleep(3)

        # 检查是否已登录（页面右上角有用户头像）
        cookies = driver.get_cookies()
        cookie_str = '; '.join(f'{c["name"]}={c["value"]}' for c in cookies)

        # 保存为 Netscape 格式
        cookie_file = os.path.join(os.path.dirname(__file__), 'bilibili_cookies.txt')
        with open(cookie_file, 'w') as f:
            f.write('# Netscape HTTP Cookie File\n')
            for c in cookies:
                domain = c.get('domain', '.bilibili.com')
                flag = 'TRUE' if domain.startswith('.') else 'FALSE'
                path = c.get('path', '/')
                secure = 'TRUE' if c.get('secure', False) else 'FALSE'
                expiry = str(int(c.get('expiry', 0)) if c.get('expiry') else 0)
                f.write(f'{domain}\t{flag}\t{path}\t{secure}\t{expiry}\t{c["name"]}\t{c["value"]}\n')

        print(f'  Got {len(cookies)} cookies, saved to {cookie_file}')
        return cookie_file
    finally:
        driver.quit()

# ============================================================
# 工具函数
# ============================================================

def check_ffmpeg():
    # 先检查 imageio_ffmpeg 自带的
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if os.path.exists(exe):
            return exe
    except ImportError:
        pass
    # 再检查系统 PATH 中的
    try:
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, check=True)
        return 'ffmpeg'
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None

def base_cmd():
    cmd = [
        sys.executable, '-m', 'yt_dlp',
        '--format', 'bestvideo+bestaudio/best',
        '--merge-output-format', 'mp4',
        '--write-subs',
        '--write-auto-subs',
        '--sub-lang', 'zh-Hans,zh,en',
        '--user-agent', HEADERS['User-Agent'],
        '--referer', HEADERS['Referer'],
        '--sleep-interval', '3',
        '--max-sleep-interval', '8',
        '--no-playlist',
        '--ignore-errors',          # 某集失败不中断，继续下
        '--no-overwrites',          # 不覆盖已下载的文件
    ]
    if USE_COOKIES:
        cookie_file = os.path.join(os.path.dirname(__file__), 'bilibili_cookies.txt')
        if os.path.exists(cookie_file):
            cmd += ['--cookies', cookie_file]
        else:
            print('Cookie file not found, will try without login.')
    return cmd

# ============================================================
# 单集下载
# ============================================================

def download_video(url, output_dir, ffmpeg_path=None):
    os.makedirs(output_dir, exist_ok=True)
    cmd = base_cmd()
    if ffmpeg_path:
        cmd += ['--ffmpeg-location', ffmpeg_path]
    cmd += [
        url,
        '--output', os.path.join(output_dir, '%(title)s.%(ext)s'),
    ]
    print(f'Downloading: {url}')
    result = subprocess.run(cmd)
    return result.returncode == 0

# ============================================================
# 批量下载：通过 season_id 获取所有剧集
# ============================================================

def get_season_episodes(season_id):
    """从 API 获取某系列的所有集数信息"""
    import requests
    try:
        r = requests.get(
            'https://api.bilibili.com/pgc/view/web/season',
            params={'season_id': season_id},
            headers=HEADERS, timeout=15
        )
        data = r.json()
        season_title = data.get('result', {}).get('title', f'season_{season_id}')
        episodes = data.get('result', {}).get('episodes', [])
        return season_title, episodes
    except Exception as e:
        print(f'Failed to get season info: {e}')
        return None, []

def download_season(season_id, output_dir, start=1, end=None, ffmpeg_path=None):
    """批量下载整个系列"""
    season_title, episodes = get_season_episodes(season_id)
    if not episodes:
        print('No episodes found.')
        return

    # 过滤非法文件名字符
    safe_title = re.sub(r'[\\/:*?"<>|]', '_', season_title)
    season_dir = os.path.join(output_dir, safe_title)
    os.makedirs(season_dir, exist_ok=True)

    if end is None:
        end = len(episodes)

    print(f'\n{"="*60}')
    print(f'Season: {season_title}')
    print(f'Episodes: {len(episodes)} total, downloading {start}–{end}')
    print(f'Output: {season_dir}/')
    print(f'{"="*60}\n')

    # 生成每集的 URL
    success = 0
    fail = 0
    for ep in episodes:
        # title 格式通常是 "334"，直接当集数用
        ep_num = ep.get('title_num') or ep.get('episode_number') or ep.get('title')
        try:
            ep_num = int(str(ep_num))
        except (ValueError, TypeError):
            ep_num = episodes.index(ep) + 1

        if ep_num < start:
            continue
        if ep_num > end:
            break

        ep_id = ep['episode_id'] if 'episode_id' in ep else ep.get('id')
        url = f'https://www.bilibili.com/bangumi/play/ep{ep_id}'
        ep_title = ep.get('long_title') or ep.get('share_title') or ep.get('title') or f'ep{ep_num}'
        ep_title = re.sub(r'[\\/:*?"<>|]', '_', ep_title)

        ep_cmd = base_cmd()
        if ffmpeg_path:
            ep_cmd += ['--ffmpeg-location', ffmpeg_path]
        ep_cmd += [
            url,
            '--output', os.path.join(season_dir, f'E{ep_num:02d}_{ep_title}.%(ext)s'),
        ]
        print(f'[{ep_num}/{end}] {ep_title}')

        result = subprocess.run(ep_cmd)
        if result.returncode == 0:
            success += 1
        else:
            fail += 1
            print(f'  WARNING: download may have failed, continuing...')

    print(f'\n=== Batch done. {success} OK, {fail} failed → {season_dir}/ ===')

# ============================================================
# 主入口
# ============================================================

def main():
    ffmpeg_path = check_ffmpeg()
    if not ffmpeg_path:
        print('WARNING: ffmpeg not found. B站高清视频是音视频分离的，')
        print('  没有 ffmpeg 只能下载预合并的低清流。')
        print('  安装方式: winget install ffmpeg  或  pip install imageio-ffmpeg')
        print()

    # 提取 Cookie
    if USE_COOKIES:
        cookie_file = os.path.join(os.path.dirname(__file__), 'bilibili_cookies.txt')
        if not os.path.exists(cookie_file):
            try:
                extract_cookies_via_selenium()
            except Exception as e:
                print(f'Cookie extraction failed: {e}')
                print('Will try without login (may only get preview)...')

    # 解析命令行参数
    args = sys.argv[1:]

    if '--season' in str(args):
        # 批量下载模式: python video_downloader.py --season 26421 [--start 1] [--end 50]
        try:
            idx = args.index('--season')
            season_id = args[idx + 1]
        except (ValueError, IndexError):
            print('Usage: python video_downloader.py --season <season_id> [--start N] [--end M]')
            return

        start, end = 1, None
        if '--start' in args:
            try:
                start = int(args[args.index('--start') + 1])
            except: pass
        if '--end' in args:
            try:
                end = int(args[args.index('--end') + 1])
            except: pass

        download_season(season_id, OUTPUT_DIR, start, end, ffmpeg_path)

    elif '--ep' in str(args):
        # 单集 ep_id 模式
        try:
            idx = args.index('--ep')
            ep_id = args[idx + 1]
        except (ValueError, IndexError):
            print('Usage: python video_downloader.py --ep <ep_id>')
            return
        url = f'https://www.bilibili.com/bangumi/play/ep{ep_id}'
        download_video(url, OUTPUT_DIR, ffmpeg_path)

    else:
        # 默认：下载 VIDEO_URL 单集
        download_video(VIDEO_URL, OUTPUT_DIR, ffmpeg_path)

if __name__ == '__main__':
    main()

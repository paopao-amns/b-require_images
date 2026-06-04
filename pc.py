#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""教育用途 / Educational Use Only — 仅用于学习爬虫技术。"""

import requests
import re
import os

url = 'https://cdcm.sc.edu.cn/'
headers = {'User-Agent': 'Mozilla/5.0'}

res = requests.get(url, headers=headers)
res.encoding = 'utf-8'

pattern = r'''src=['"]([^'"]+\.(?:jpg|png))['"]'''
images = re.findall(pattern, res.text)

os.makedirs('images', exist_ok=True)

for i, src in enumerate(set(images), 1):
    if src.startswith('//'):
        full_url = 'https:' + src
    elif src.startswith('/'):
        full_url = url.rstrip('/') + src
    elif not src.startswith('http'):
        full_url = url.rstrip('/') + '/' + src
    else:
        full_url = src

    try:
        img = requests.get(full_url, headers=headers, timeout=10)
        ext = src.rsplit('.', 1)[-1]
        with open(f'images/{i:03d}.{ext}', 'wb') as f:
            f.write(img.content)
        print(f'[{i}] OK  {full_url[:60]}')
    except Exception as e:
        print(f'[{i}] FAIL  {e}')

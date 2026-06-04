# Python 爬虫学习项目

使用 Python 爬取网页图片的入门学习项目，包含从 requests+正则 到 Selenium 浏览器自动化的渐进式教程。

## 文件说明

| 文件 | 说明 |
|------|------|
| `pc.py` | 入门级：requests + 正则爬取网页图片 |
| `bilibili_image_crawler.py` | 进阶：API 调用 + Selenium 无头浏览器爬取 B站首页图片 |
| `爬虫教程.md` | 零基础爬虫教程（含 8 个完整案例） |

## 快速开始

```bash
# 1. 创建虚拟环境
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Mac/Linux

# 2. 安装依赖
pip install requests selenium webdriver-manager

# 3. 运行
python pc.py
python bilibili_image_crawler.py
```

## 法律声明 / Disclaimer

本项目**仅用于学习 Python 爬虫技术**。

- 请遵守目标网站的 [robots.txt](https://www.bilibili.com/robots.txt) 和 Terms of Service
- 请勿用于商业用途或大规模抓取
- 抓取的图片版权归原作者所有，请及时删除，勿再分发
- 合理控制请求频率，避免对目标服务器造成负担

This project is **for educational purposes only**. Please respect the target website's robots.txt and Terms of Service. Do not use for commercial purposes. All downloaded images belong to their respective copyright holders.

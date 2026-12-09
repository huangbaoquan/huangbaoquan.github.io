# huangbaoquan.github.io

个人文章归档站。纯静态（Jekyll + GitHub Pages），没有服务器、没有数据库，每月费用 0。

## 三种发文章的方式

### 1. 网页拖 Word（推荐，任何设备都行）

1. 打开 <https://github.com/huangbaoquan/huangbaoquan.github.io/tree/main/_inbox>
2. `Add file` → `Upload files`，把 `2026-12-09-标题.docx` 拖进去
3. `Commit changes`

约 1 分钟后自动上线：标题、日期、图片、归档条目全部自动生成。

### 2. 本地一条命令

```bash
./scripts/publish.sh ~/Desktop/读书笔记.docx reading-notes
```

它只是把文件复制到 `_inbox/` 并 push，转换仍然在云端做，**本地不需要装 pandoc**。

### 3. 直接写 Markdown

```bash
./scripts/publish.sh --md "一篇文章的标题"
```

会在 `_posts/` 里建好带 frontmatter 的文件并打开编辑器，存盘后自动提交。

想手写也可以，文件放 `_posts/YYYY-MM-DD-标题.md`：

```markdown
---
layout: post
title: "文章标题"
date: 2026-12-09 09:00:00 +0800
---

正文。
```

## 目录结构

```
_config.yml             站点配置（标题、URL、时区）
index.html              首页：按年份分组的文章列表
archive.html            目录页 /archive/ ：完整归档
about.md                关于页 /about/
_layouts/               三个模板：default / post / page
_includes/              页头、页脚、head 片段
assets/css/style.css    全部样式，一个文件，无框架
assets/img/<slug>/      文章图片（自动从 Word 里抽出来）
assets/files/<slug>.docx 原文，供"下载原文"
_inbox/                 待转换的 Word 丢这里
_source/                转换完的原文件存档
scripts/word2post.py    Word → Markdown 转换器（CI 里运行）
scripts/publish.sh      本地一键发布
.github/workflows/      自动转换的流水线
```

## 本地预览（可选）

不需要本地环境也能工作，但如果要预览：

```bash
docker run --rm -v "$PWD:/srv/jekyll" -p 4000:4000 jekyll/jekyll jekyll serve
```

然后打开 <http://localhost:4000>。

## Word 转换做了什么

`scripts/word2post.py` 用 pandoc 把 `.docx` 转成 Markdown，然后：

- 取正文第一个一级标题作为 `title`，并从正文里去重
- 图片抽到 `assets/img/<slug>/`，链接改写成绝对路径
- 正文整体包在 `{% raw %}` 里，避免文档里的 `{{ }}` 被 Liquid 误解析
- 原文另存到 `assets/files/`，文章页显示"下载原文"
- 同名的文件重复上传时覆盖更新，发布日期保持不变

## 修改站点

- 改站名/简介：`_config.yml` 的 `title`
- 改配色/字号：`assets/css/style.css` 顶部的 `:root` 变量
- 加 RSS：在 `_config.yml` 加 `plugins: [jekyll-feed]`（GitHub Pages 自带该插件）

## 已知限制

- 只支持 `.docx`，老的 `.doc` 需要另存
- 仓库是公开的，原文 `assets/files/*.docx` 也能被下载
- 中文标题会让网址变成 `%E4%B8%AD...` 的形式，想要短网址就用英文 slug 命名文件
- GitHub Pages 在国内偶尔访问慢

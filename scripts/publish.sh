#!/usr/bin/env bash
# 本地一键发布。作用只有一个：把文件送进仓库的 _inbox/ 并推上去，
# 真正的 Word 转换由 GitHub Actions 完成 —— 这样本地不需要装 pandoc。

set -euo pipefail

cd "$(dirname "$0")/.."

DATE=$(date +%Y-%m-%d)

usage() {
  cat <<'EOF'
用法:
  scripts/publish.sh <文件.docx> [slug]     把 Word 文件发上去
  scripts/publish.sh --md "文章标题"        新建一篇 Markdown 文章

说明:
  slug 是可选的 URL 名字，用英文/拼音会更短：
    scripts/publish.sh ~/Desktop/读书笔记.docx reading-notes

  文件名会自动加上当天日期，例如 2026-12-09-reading-notes.docx。
EOF
}

pull_and_push() {
  git pull --rebase --autostash --quiet || true
  # 只提交发布相关的目录，别把 output/、临时文件之类的顺手带上去
  git add _inbox _posts
  if git diff --staged --quiet; then
    echo "没有需要提交的改动。"
    return
  fi
  git commit --quiet -m "$1"
  git push --quiet
  echo "已推送。约 1 分钟后见 https://huangbaoquan.github.io/"
}

# ---------- 模式一：新建 Markdown ----------
if [[ "${1:-}" == "--md" ]]; then
  title="${2:-}"
  if [[ -z "$title" ]]; then usage; exit 1; fi
  slug=$(printf '%s' "$title" | sed -E 's/[[:space:]]+/-/g; s#[/:*?"<>|\\#%]##g')
  file="_posts/${DATE}-${slug}.md"
  if [[ -e "$file" ]]; then
    echo "已存在：$file"
    exit 1
  fi
  mkdir -p _posts
  cat > "$file" <<EOF
---
layout: post
title: "${title}"
date: ${DATE} 09:00:00 +0800
---

在这里开始写。

## 小标题
EOF
  echo "已创建 $file"
  "${EDITOR:-vi}" "$file"
  pull_and_push "新增文章：${title}"
  exit 0
fi

# ---------- 模式二：发布 Word ----------
if [[ $# -lt 1 ]]; then usage; exit 1; fi

src="$1"
slug="${2:-}"

if [[ ! -f "$src" ]]; then
  echo "找不到文件：$src"
  exit 1
fi

ext="${src##*.}"
ext=$(printf '%s' "$ext" | tr 'A-Z' 'a-z')
if [[ "$ext" != "docx" ]]; then
  echo "只支持 .docx（当前是 .$ext）。请在 Word 里另存为 .docx。"
  exit 1
fi

base=$(basename "$src" .docx)
if [[ -n "$slug" ]]; then
  base="$slug"
elif [[ "$base" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2} ]]; then
  : # 文件名里已经有日期，原样使用
else
  base="${DATE}-${base}"
fi

mkdir -p _inbox
dest="_inbox/${base}.docx"
cp "$src" "$dest"
echo "已放入 $dest"

pull_and_push "上传 Word：${base}"

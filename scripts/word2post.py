#!/usr/bin/env python3
"""
把 _inbox/ 目录里的 Word 文件转换成 Jekyll 文章。

这个脚本的设计目标只有一个：**在任何一台机器上结果一致**。
所以它只依赖 pandoc 和 Python 标准库，不引入 markdown 库、不联网。

文件名约定（推荐）：  YYYY-MM-DD-标题.docx
  2026-12-09-关于写作.docx          -> 日期 2026-12-09，版块标题取文章第一个一级标题
  2026-12-09-about-writing.docx     -> 同样的日期，URL 用英文 about-writing
  随便叫什么.docx                    -> 日期取当天，标题取正文第一个一级标题

生成的产物：
  _posts/YYYY-MM-DD-<slug>.md       文章
  assets/img/<slug>/**              文章里的图片
  assets/files/<slug>.docx          Word 原文（供"下载原文"）
  _source/<原文件名>.docx            归档副本，防止误删
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DATE_PREFIX = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})[-_ ]*(.*)$")
H1_LINE = re.compile(r"^#\s+(.+?)\s*#*\s*$")
BAD_SLUG_CHARS = re.compile(r'[\\/:*?"<>|#%\x00-\x1f]')
MULTI_DASH = re.compile(r"-{2,}")
MEDIA_REF = re.compile(r'(\]\(|<img[^>]*\bsrc=")((?:\./)?media/[^)"\s>]+)')
LIQUID_TAG = re.compile(r"\{%|%\}")

SUPPORTED = {".docx"}
SHANGHAI = dt.timezone(dt.timedelta(hours=8))


def log(msg: str) -> None:
    print(f"[word2post] {msg}", flush=True)


def slugify(text: str, fallback: str = "untitled") -> str:
    text = BAD_SLUG_CHARS.sub(" ", text)
    text = re.sub(r"\s+", "-", text.strip())
    text = MULTI_DASH.sub("-", text).strip("-. _")
    return text or fallback


def parse_filename(stem: str):
    """返回 (日期或 None, 日期之后的剩余部分)。"""
    m = DATE_PREFIX.match(stem)
    if m:
        y, mo, d, rest = m.groups()
        try:
            return dt.date(int(y), int(mo), int(d)), rest.strip()
        except ValueError:
            pass
    return None, stem.strip()


def run_pandoc(src: Path, workdir: Path) -> str:
    # 在 workdir 里跑，图片就会抽到 ./media/ 下，路径短且好改写
    cmd = [
        "pandoc",
        str(src.resolve()),
        "-f", "docx",
        "-t", "gfm",
        "--wrap=none",
        "--extract-media", ".",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(workdir))
    if proc.returncode != 0:
        raise RuntimeError(f"pandoc 失败：{proc.stderr.strip()[:500]}")
    return proc.stdout


def split_title(markdown: str, title_hint: str):
    """取正文里第一个一级标题当标题，并把它从正文里去掉。"""
    lines = markdown.splitlines()
    scanned = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        scanned += 1
        m = H1_LINE.match(stripped)
        if m:
            title = m.group(1).strip()
            del lines[i]
            while lines and not lines[0].strip():
                lines.pop(0)
            return (title or title_hint), "\n".join(lines)
        if scanned >= 15:
            break
    return title_hint, markdown


def rewrite_media(markdown: str, dest_rel: str) -> str:
    def repl(m: re.Match) -> str:
        path = m.group(2)
        for prefix in ("./media/", "media/"):
            if path.startswith(prefix):
                path = path[len(prefix):]
                break
        return f"{m.group(1)}/{dest_rel}/{path}"

    return MEDIA_REF.sub(repl, markdown)


def escape_liquid_tags(markdown: str) -> str:
    """
    正文会包在 {% raw %} 里，但文档里真的写了 {% ... %} 时仍然会破坏结构，
    所以把大括号换成实体，渲染出来还是原样。
    """
    if "{%" not in markdown and "%}" not in markdown:
        return markdown
    return markdown.replace("{%", "&#123;%").replace("%}", "%&#125;")


def collect_media(workdir: Path, dest: Path) -> int:
    src_dir = workdir / "media"
    if not src_dir.is_dir():
        return 0
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    for item in sorted(src_dir.rglob("*")):
        if item.is_file():
            target = dest / item.relative_to(src_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            count += 1
    return count


def existing_date(posts_dir: Path, origin: str):
    """同一个 Word 文件重新上传时，沿用第一次发布时确定的日期。"""
    needle = f"origin: {json.dumps(origin, ensure_ascii=False)}"
    for md in sorted(posts_dir.glob("*.md")):
        try:
            text = md.read_text(encoding="utf-8")
        except OSError:
            continue
        if needle not in text:
            continue
        m = re.search(r"^date:\s*(\d{4}-\d{2}-\d{2})", text, re.M)
        if m:
            return m.group(1), md
    return None, None


def build_frontmatter(title: str, date: str, slug: str, origin: str) -> str:
    lines = [
        "---",
        "layout: post",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"date: {date} 09:00:00 +0800",
        f"origin: {json.dumps(origin, ensure_ascii=False)}",
        f"source: /assets/files/{slug}.docx",
        "---",
        "",
    ]
    return "\n".join(lines)


def convert_one(src: Path, args, errors: list) -> None:
    stem = src.stem
    file_date, rest = parse_filename(stem)
    today = dt.datetime.now(SHANGHAI).date()
    date = file_date or today

    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        try:
            raw = run_pandoc(src, workdir)
        except RuntimeError as exc:
            errors.append(f"{src.name}：{exc}")
            return

        title_hint = rest or stem
        title, body = split_title(raw, title_hint)
        slug = slugify(rest) if rest else slugify(title)

        old_date, old_file = existing_date(args.posts, stem)
        date_str = old_date or date.strftime("%Y-%m-%d")
        if old_file is not None:
            old_file.unlink()
            log(f"{src.name}：更新已有文章（保留原日期 {date_str}）")

        img_rel = f"assets/img/{slug}"
        n_img = collect_media(workdir, args.root / img_rel)
        body = rewrite_media(body, img_rel)
        body = escape_liquid_tags(body)

        args.posts.mkdir(parents=True, exist_ok=True)
        (args.files_dir).mkdir(parents=True, exist_ok=True)

        target = args.posts / f"{date_str}-{slug}.md"
        content = build_frontmatter(title, date_str, slug, stem)
        content += "{% raw %}\n" + body.strip() + "\n{% endraw %}\n"
        target.write_text(content, encoding="utf-8")

        shutil.copy2(src, args.files_dir / f"{slug}.docx")

        args.source.mkdir(parents=True, exist_ok=True)
        archived = args.source / f"{stem}.docx"
        if archived.exists():
            archived.unlink()
        shutil.move(str(src), str(archived))

        log(f"{src.name}：已生成 {target.relative_to(args.root)}（{n_img} 张图片）")


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="把 _inbox 里的 Word 文件转成 Jekyll 文章")
    ap.add_argument("--root", type=Path, default=root)
    ap.add_argument("--inbox", type=Path, default=None)
    ap.add_argument("--posts", type=Path, default=None)
    ap.add_argument("--source", type=Path, default=None)
    ap.add_argument("--files-dir", type=Path, default=None)
    args = ap.parse_args()

    args.root = args.root.resolve()
    args.inbox = (args.inbox or args.root / "_inbox").resolve()
    args.posts = (args.posts or args.root / "_posts").resolve()
    args.source = (args.source or args.root / "_source").resolve()
    args.files_dir = (args.files_dir or args.root / "assets" / "files").resolve()

    if shutil.which("pandoc") is None:
        log("找不到 pandoc，请在环境里安装 pandoc 后重试")
        return 1

    args.inbox.mkdir(parents=True, exist_ok=True)
    docs = sorted(p for p in args.inbox.iterdir() if p.is_file() and not p.name.startswith("."))
    if not docs:
        log("_inbox 里没有待处理的文件")
        return 0

    errors: list[str] = []
    for p in docs:
        if p.suffix.lower() not in SUPPORTED:
            if p.suffix.lower() in {".doc", ".rtf", ".wps"}:
                errors.append(f"{p.name}：不支持 {p.suffix} 格式，请在 Word 里另存为 .docx 后重新上传")
                rejected = args.source / "rejected"
                rejected.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(rejected / p.name))
            continue
        convert_one(p, args, errors)

    if errors:
        log("有 %d 个文件没能转换：" % len(errors))
        for e in errors:
            log("  - " + e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

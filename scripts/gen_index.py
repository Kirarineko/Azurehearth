#!/usr/bin/env python3
"""生成 index.json —— 《青空归处》阅读器的章节清单。

平时不用手动跑：GitHub Actions 在每次 push 章节时自动执行（见 .github/workflows/index.yml）。
想本地预览就手动跑一次：

    python scripts/gen_index.py           # 写 index.json
    python scripts/gen_index.py --check   # 只检查，不写；内容不一致时退出码 1

输出格式（每章一行）：

    {"Chapter": 1, "Name": "落地过猛", "Count": 2869,
     "path": "心火长明/0000_落地过猛.md",
     "sha": "3f2a…", "size": 4123}

字段说明：
  Chapter  章节号 = 文件名数字 + 1（0000_xxx.md 是第 1 章）
  Name     章节名 = 文件名里下划线后面的部分
  Count    正文字数（口径与阅读器里的 countWords() 完全一致）
  path     相对仓库根目录的路径，用正斜杠
  sha      git blob sha1 —— 和 GitHub Contents API 返回的 sha 是同一个值，
           阅读器靠它判断"这一章改过了没"，决定要不要重新下载
  size     文件字节数
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOVEL = ROOT / "心火长明"
OUT = ROOT / "index.json"

CHAPTER_RE = re.compile(r"^(\d+)_(.+)\.md$")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
ESCAPE_RE = re.compile(r"\\[\\`*_{}\[\]()#+\-.!~>|]")
# 和 index.html 里的 RE_TAG 保持一致：只认白名单标签名，HTML 标签本身不计入字数
# （正文里写 "x<y 且 y>z" 这种不会被当成标签）
TAG_NAMES = (
    "div span p br hr wbr b i u s strong em del ins mark small sub sup "
    "ruby rb rt rtc rp blockquote pre code kbd samp var q cite abbr time "
    "a img figure figcaption table caption colgroup col thead tbody tfoot tr th td "
    "ul ol li dl dt dd h1 h2 h3 h4 h5 h6 "
    "section article aside header footer main nav details summary center font bdi bdo"
).split()
TAG_RE = re.compile(
    r"</?(" + "|".join(TAG_NAMES) + r")(?![a-zA-Z0-9-])"
    r"(?:\s+(?:[^>\"']|\"[^\"]*\"|'[^']*')*)?/?>",
    re.I,
)
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def git_blob_sha(rel_path: Path, data: bytes):
    """返回 (git blob sha1, blob 字节数)。

    优先用 `git hash-object`：Windows 上 core.autocrlf=true 时工作区是 CRLF，
    而 GitHub 记录的 blob 是 LF —— 直接对工作区字节算 sha 会和 GitHub API 对不上，
    那样阅读器就会把"没改过的章节"当成改过的，白白重新下载。
    拿不到 git（或对象不在库里）时退回原始字节的 sha1。
    """
    try:
        out = subprocess.run(
            ["git", "hash-object", "--path=" + rel_path.as_posix(), rel_path.as_posix()],
            cwd=ROOT, capture_output=True, text=True, timeout=20)
        sha = out.stdout.strip()
        if out.returncode == 0 and SHA_RE.match(sha):
            size = len(data)
            try:
                s = subprocess.run(["git", "cat-file", "-s", sha], cwd=ROOT,
                                   capture_output=True, text=True, timeout=20)
                if s.returncode == 0 and s.stdout.strip().isdigit():
                    size = int(s.stdout.strip())
            except (OSError, subprocess.SubprocessError):
                pass
            return sha, size
    except (OSError, subprocess.SubprocessError):
        pass
    h = hashlib.sha1()
    h.update(b"blob %d\0" % len(data))
    h.update(data)
    return h.hexdigest(), len(data)


def count_words(text: str) -> int:
    """字数口径必须和 index.html 里的 countWords() 一致：

    去掉首行标题、HTML 注释、HTML 标签、转义反斜杠，再去掉所有空白后数字符数。
    """
    body = text[1:] if text.startswith("\ufeff") else text
    body = re.sub(r"\r\n?", "\n", body)
    lines = body.split("\n")
    if lines and re.match(r"^#{1,6}\s", lines[0].strip()):
        body = "\n".join(lines[1:])
    body = COMMENT_RE.sub("", body)
    body = TAG_RE.sub("", body)
    body = ESCAPE_RE.sub("", body)
    return len(re.sub(r"\s+", "", body))


def collect():
    if not NOVEL.is_dir():
        sys.exit(f"找不到章节目录：{NOVEL}")
    rows = []
    for p in sorted(NOVEL.iterdir()):
        if not p.is_file():
            continue
        m = CHAPTER_RE.match(p.name)
        if not m:
            continue  # 不是 NNNN_章节名.md 的文件跳过（大纲、碎片、脚本等）
        file_no, name = int(m.group(1)), m.group(2)
        data = p.read_bytes()
        text = data.decode("utf-8")
        sha, size = git_blob_sha(p.relative_to(ROOT), data)
        rows.append({
            "Chapter": file_no + 1,
            "Name": name,
            "Count": count_words(text),
            "path": p.relative_to(ROOT).as_posix(),
            "sha": sha,
            "size": size,
        })
    rows.sort(key=lambda r: r["Chapter"])
    if not rows:
        sys.exit(f"{NOVEL} 里没有找到 NNNN_章节名.md 形式的章节")
    return rows


def render(rows) -> str:
    # 每章一行，diff 友好
    return "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n"


def main():
    check_only = "--check" in sys.argv[1:]
    rows = collect()
    new_text = render(rows)
    old_text = OUT.read_text(encoding="utf-8") if OUT.exists() else None

    if check_only:
        if old_text == new_text:
            print(f"index.json 是最新的（{len(rows)} 章）")
            return
        sys.exit("index.json 已过期，请运行 python scripts/gen_index.py")

    if old_text == new_text:
        print(f"index.json 没有变化（{len(rows)} 章，{sum(r['Count'] for r in rows)} 字）")
        return

    OUT.write_text(new_text, encoding="utf-8", newline="\n")
    print(f"已写入 {OUT.relative_to(ROOT)}：{len(rows)} 章，{sum(r['Count'] for r in rows)} 字")


if __name__ == "__main__":
    main()

"""统计小说字数（默认统计到第 17 章）。

用法：
    python wordcount.py                 # 心火长明，统计到第17章
    python wordcount.py 18              # 统计到第18章
    python wordcount.py 心火长明 17      # 指定书名与章号
    python wordcount.py -a              # 统计全书

章节号优先取正文首行的“第X章”，取不到时退回“文件名序号 + 1”
（本项目的文件从 0000 开始，对应第一章）。
"""
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
DEFAULT_NOVEL = '心火长明'
CHAPTER_RE = re.compile(r'^(\d+)_(.+)\.md$')
HEADER_RE = re.compile(r'^#*\s*第\s*([0-9零一二三四五六七八九十百千两]+)\s*[章回节]')
CJK_RE = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]')
COMMENT_RE = re.compile(r'<!--.*?-->', re.S)
CN_DIGITS = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
             '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
CN_UNITS = {'十': 10, '百': 100, '千': 1000}


def cn_to_int(text):
    """把“十七”“一百零三”这类中文数字转成 int。"""
    if text.isdigit():
        return int(text)
    total, section, number = 0, 0, 0
    for ch in text:
        if ch in CN_DIGITS:
            number = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            section += (number or 1) * unit
            number = 0
        else:
            raise ValueError(f'无法解析的章节号: {text}')
    return total + section + number


def chapter_no(path, file_no, first_line):
    """章节号：首行标题能用就用，否则用文件名序号 + 1。"""
    m = HEADER_RE.match(first_line.strip())
    if m:
        try:
            return cn_to_int(m.group(1))
        except ValueError:
            pass
    return file_no + 1


def load_chapters(novel_dir):
    chapters = []
    for p in novel_dir.iterdir():
        if not p.is_file():
            continue
        m = CHAPTER_RE.match(p.name)
        if not m:
            continue
        file_no, title = int(m.group(1)), m.group(2)
        text = p.read_text(encoding='utf-8')
        lines = text.strip().splitlines()
        first_line = lines[0] if lines else ''
        body = COMMENT_RE.sub('', text).strip()
        # 去掉首行标题，只统计正文
        if lines and HEADER_RE.match(lines[0].strip()):
            body = '\n'.join(lines[1:])
            body = COMMENT_RE.sub('', body).strip()
        chapters.append({
            'no': chapter_no(p, file_no, first_line),
            'file_no': file_no,
            'title': title,
            'path': p,
            'chars': len(re.sub(r'\s+', '', body)),   # 含标点，不含空白
            'cjk': len(CJK_RE.findall(body)),          # 纯汉字
        })
    chapters.sort(key=lambda c: (c['no'], c['file_no']))
    return chapters


def main(argv):
    args = [a for a in argv if not a.startswith('-')]
    show_all = '-a' in argv or '--all' in argv
    show_detail = '-d' in argv or '--detail' in argv

    novel_name = DEFAULT_NOVEL
    upto = 17
    for a in args:
        if a.isdigit():
            upto = int(a)
        else:
            novel_name = a

    novel_dir = ROOT / novel_name
    if not novel_dir.is_dir():
        print(f'目录不存在: {novel_dir}')
        return 1

    chapters = load_chapters(novel_dir)
    if not chapters:
        print(f'{novel_name} 下没有找到章节文件')
        return 1

    selected = chapters if show_all else [c for c in chapters if c['no'] <= upto]
    if not selected:
        print(f'没有找到第 {upto} 章及之前的章节')
        return 1

    if show_detail:
        print(f'{"章":>4} {"汉字":>7} {"字符":>7}  标题')
        for c in selected:
            print(f'{c["no"]:>4} {c["cjk"]:>7} {c["chars"]:>7}  {c["title"]}')

    total_cjk = sum(c['cjk'] for c in selected)
    total_chars = sum(c['chars'] for c in selected)
    scope = '全书' if show_all else f'第1–{selected[-1]["no"]}章'
    print(f'《{novel_name}》{scope}：共 {len(selected)} 章')
    print(f'汉字 {total_cjk:,} 字 | 含标点（不含空白） {total_chars:,} 字符')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

"""解析 dagang/ 下所有 docx 课程大纲文件，提取结构化数据并输出 JSON。"""

import json
import os
import re
from pathlib import Path
from docx import Document


def _first_nonempty(cells: list[str]) -> str:
    """从合并单元格的多个 cell 中取第一个非空值。"""
    for c in cells:
        if c.strip():
            return c.strip()
    return ''


def split_courses(text: str) -> list[str]:
    """将逗号/顿号/分号分隔的课程名拆分为列表，去除空白。"""
    if not text or not text.strip():
        return []
    parts = re.split(r'[,，、；;/]', text)
    return [p.strip() for p in parts if p.strip()]


def parse_info_table(table) -> dict:
    """解析表格0：课程基本信息。"""
    info = {
        'name': '',
        'name_en': '',
        'credits': '',
        'hours': '',
        'prerequisite': [],
        'subsequent': [],
        'related': [],
    }

    for row in table.rows:
        cells = [cell.text.strip() for cell in row.cells]
        # 合并单元格导致重复，取唯一值
        first = cells[0] if cells else ''

        if '课程名称' in first:
            # 第一行中文名，第二行英文名
            val = cells[1].strip() if len(cells) > 1 else ''
            if val and not info['name']:
                info['name'] = val
            elif val and info['name'] and val != info['name']:
                # 可能是英文名
                if any(c.isascii() and c.isalpha() for c in val):
                    info['name_en'] = val

        if '学分' in first and '学时' not in first:
            if len(cells) > 1:
                info['credits'] = cells[1].strip()
        if '学时' in cells:
            idx = cells.index('学时')
            if idx + 1 < len(cells):
                info['hours'] = cells[idx + 1].strip()
        # 学分学时可能在同一行
        if '学分' in first:
            for i, c in enumerate(cells):
                if '学时' in c and i + 1 < len(cells):
                    info['hours'] = cells[i + 1].strip()
                if c.isdigit() and not info['credits']:
                    info['credits'] = c

        # 关联课程（合并单元格会导致重复，取第一个非空值即可）
        if '先修课程' in cells:
            idx = cells.index('先修课程')
            rest = _first_nonempty(cells[idx + 1:])
            info['prerequisite'] = split_courses(rest)
        if '后续课程' in cells:
            idx = cells.index('后续课程')
            rest = _first_nonempty(cells[idx + 1:])
            info['subsequent'] = split_courses(rest)
        if '其他课程' in cells:
            idx = cells.index('其他课程')
            rest = _first_nonempty(cells[idx + 1:])
            info['related'] = split_courses(rest)

    return info


def parse_syllabus_table(table) -> list[dict]:
    """解析表格2：课程教学大纲（章节/知识点）。"""
    chapters = []
    for i, row in enumerate(table.rows):
        if i == 0:  # 表头
            continue
        cells = [cell.text.strip() for cell in row.cells]
        if len(cells) < 5:
            continue

        chapter_name = cells[0]
        hours = cells[1]
        teaching_units_raw = cells[2]
        knowledge_points_raw = cells[3]
        prior_knowledge_raw = cells[4]

        # 解析教学单元（按换行或编号分割）
        teaching_units = parse_list_text(teaching_units_raw)
        knowledge_points = parse_list_text(knowledge_points_raw)
        prior_knowledge = parse_list_text(prior_knowledge_raw)

        chapters.append({
            'chapter': chapter_name,
            'hours': hours,
            'teaching_units': teaching_units,
            'knowledge_points': knowledge_points,
            'prior_knowledge': prior_knowledge,
        })

    return chapters


def parse_list_text(text: str) -> list[str]:
    """将文本中的列表项拆分（支持数字编号、换行等）。"""
    if not text or not text.strip():
        return []

    # 按换行分割
    lines = text.split('\n')
    items = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # 去除开头的编号 如 "1、" "1." "(1)" "1）"
        line = re.sub(r'^[\d]+[、.．)）]\s*', '', line)
        line = re.sub(r'^\([\d]+\)\s*', '', line)
        # 如果一行内还有分号分隔的多项
        if '；' in line:
            for part in line.split('；'):
                part = part.strip()
                if part:
                    items.append(part)
        else:
            if line:
                items.append(line)
    return items


def find_syllabus_table(tables):
    """找到教学大纲表格（包含'课程章节'和'知识点'列头的表格）。"""
    for table in tables:
        if len(table.rows) < 2:
            continue
        header_cells = [cell.text.strip() for cell in table.rows[0].cells]
        header_text = ' '.join(header_cells)
        if '课程章节' in header_text and '知识点' in header_text:
            return table
    return None


def parse_one_file(filepath: str) -> dict | None:
    """解析单个 docx 文件。"""
    try:
        doc = Document(filepath)
    except Exception as e:
        print(f"  [ERROR] 无法打开 {filepath}: {e}")
        return None

    tables = doc.tables
    if not tables:
        print(f"  [WARN] {filepath} 没有表格，跳过")
        return None

    # 解析基本信息（第一个表格）
    info = parse_info_table(tables[0])
    info['file_name'] = os.path.basename(filepath)

    # 如果名字为空，从文件名推断
    if not info['name']:
        name = Path(filepath).stem
        # 去掉常见前缀
        name = re.sub(r'^本科课程教学大纲[-_]?', '', name)
        name = re.sub(r'^\d+', '', name)
        info['name'] = name.strip()

    # 找教学大纲表格
    syllabus_table = find_syllabus_table(tables)
    if syllabus_table:
        info['chapters'] = parse_syllabus_table(syllabus_table)
    else:
        print(f"  [WARN] {info['name']}: 未找到教学大纲表格")
        info['chapters'] = []

    return info


def parse_all(dagang_dir: str, output_path: str):
    """解析 dagang/ 下所有 docx 文件。"""
    courses = []
    files = sorted(Path(dagang_dir).glob('*.docx'))
    print(f"共找到 {len(files)} 个 docx 文件\n")

    for f in files:
        print(f"解析: {f.name}")
        result = parse_one_file(str(f))
        if result:
            courses.append(result)

    # 处理重名课程：在名称后追加文件名中的区分信息
    from collections import Counter
    name_count = Counter(c['name'] for c in courses)
    dup_names = {n for n, cnt in name_count.items() if cnt > 1}
    if dup_names:
        for c in courses:
            if c['name'] in dup_names:
                # 从文件名提取区分标识
                stem = Path(c['file_name']).stem
                suffix = stem.replace(c['name'], '').strip('-_ ')
                if suffix:
                    c['name'] = f"{c['name']}({suffix})"
                else:
                    c['name'] = f"{c['name']}({stem})"

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as fp:
        json.dump(courses, fp, ensure_ascii=False, indent=2)

    print(f"\n成功解析 {len(courses)} 门课程，输出到 {output_path}")
    return courses


if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    parse_all(
        os.path.join(base, 'dagang'),
        os.path.join(base, 'output', 'courses.json'),
    )

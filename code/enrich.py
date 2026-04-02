"""对解析后的课程数据进行enrichment：补全课程关系、关联先修知识点到具体课程。"""

import json
import os
import re


def _normalize(text: str) -> str:
    """标准化文本用于模糊匹配：去空格、标点、统一括号。"""
    t = text.strip().lower()
    t = re.sub(r'[（）()\s\-_、，,．.：:；;]', '', t)
    return t


def _build_course_name_index(courses: list[dict]) -> dict[str, str]:
    """构建课程名称的模糊匹配索引：normalized_name -> actual_name。"""
    index = {}
    for c in courses:
        name = c['name']
        index[_normalize(name)] = name
        # 也用简短形式索引（去掉括号内的区分标识）
        short = re.sub(r'\(.*?\)$', '', name).strip()
        if short != name:
            norm_short = _normalize(short)
            if norm_short not in index:
                index[norm_short] = name
    return index


def _find_course(name: str, name_index: dict[str, str]) -> str | None:
    """通过模糊匹配查找课程名。"""
    norm = _normalize(name)
    if norm in name_index:
        return name_index[norm]
    # 尝试子串匹配
    for key, actual in name_index.items():
        if norm in key or key in norm:
            return actual
    return None


def _build_knowledge_index(courses: list[dict]) -> dict[str, list[dict]]:
    """构建全局知识点索引：normalized_kp_text -> [{course, chapter, knowledge_point}]。"""
    index = {}
    for c in courses:
        for ch in c.get('chapters', []):
            for kp in ch.get('knowledge_points', []):
                norm = _normalize(kp)
                entry = {
                    'course': c['name'],
                    'chapter': ch.get('chapter', ''),
                    'knowledge_point': kp,
                }
                index.setdefault(norm, []).append(entry)
            # 教学单元也可能匹配先修知识点
            for tu in ch.get('teaching_units', []):
                norm = _normalize(tu)
                entry = {
                    'course': c['name'],
                    'chapter': ch.get('chapter', ''),
                    'knowledge_point': tu,
                }
                index.setdefault(norm, []).append(entry)
    return index


def _match_prior_knowledge(pk_text: str, prereq_names: set[str],
                           kp_index: dict[str, list[dict]]) -> list[dict]:
    """将一条先修知识点匹配到先修课程的具体知识点。"""
    norm = _normalize(pk_text)
    matches = []

    # 精确匹配
    if norm in kp_index:
        for entry in kp_index[norm]:
            if entry['course'] in prereq_names:
                matches.append(entry)

    # 如果没有精确匹配，尝试子串匹配
    if not matches:
        for key, entries in kp_index.items():
            if len(norm) < 3 or len(key) < 3:
                continue
            if norm in key or key in norm:
                for entry in entries:
                    if entry['course'] in prereq_names:
                        matches.append(entry)

    # 去重
    seen = set()
    unique = []
    for m in matches:
        k = (m['course'], m['chapter'], m['knowledge_point'])
        if k not in seen:
            seen.add(k)
            unique.append(m)

    return unique


def enrich_courses(courses: list[dict]) -> list[dict]:
    """主enrichment函数。"""
    name_index = _build_course_name_index(courses)
    course_map = {c['name']: c for c in courses}

    # ========== Step 1: 双向补全课程关系 ==========
    print("  [enrich] 补全课程间先修/后续关系...")

    added_prereq = 0
    added_subseq = 0

    for c in courses:
        name = c['name']

        # 如果A的先修有B → B的后续应有A
        for pre_raw in list(c.get('prerequisite', [])):
            pre_actual = _find_course(pre_raw, name_index)
            if pre_actual and pre_actual in course_map:
                subseq_list = course_map[pre_actual].setdefault('subsequent', [])
                if name not in subseq_list:
                    subseq_list.append(name)
                    added_subseq += 1

        # 如果A的后续有B → B的先修应有A
        for sub_raw in list(c.get('subsequent', [])):
            sub_actual = _find_course(sub_raw, name_index)
            if sub_actual and sub_actual in course_map:
                prereq_list = course_map[sub_actual].setdefault('prerequisite', [])
                if name not in prereq_list:
                    prereq_list.append(name)
                    added_prereq += 1

    print(f"    补全了 {added_subseq} 条后续关系，{added_prereq} 条先修关系")

    # ========== Step 2: 关联先修知识点到具体课程 ==========
    print("  [enrich] 关联先修知识点到具体先修课程...")

    kp_index = _build_knowledge_index(courses)
    total_links = 0

    for c in courses:
        # 收集所有先修课程名称（包括模糊匹配后的实际名称）
        prereq_names = set()
        for pre_raw in c.get('prerequisite', []):
            actual = _find_course(pre_raw, name_index)
            if actual:
                prereq_names.add(actual)

        for ch in c.get('chapters', []):
            prior_links = []
            for pk in ch.get('prior_knowledge', []):
                matches = _match_prior_knowledge(pk, prereq_names, kp_index)
                if matches:
                    prior_links.append({
                        'knowledge_point': pk,
                        'linked_to': matches,
                    })
                    total_links += len(matches)
                else:
                    # 没有精确匹配到先修课的知识点，保留原文并标记未匹配
                    prior_links.append({
                        'knowledge_point': pk,
                        'linked_to': [],
                    })
            ch['prior_knowledge_links'] = prior_links

    print(f"    建立了 {total_links} 条先修知识点链接")

    return courses


def enrich_and_save(input_json: str, output_json: str):
    """加载、enrichment、保存。"""
    with open(input_json, 'r', encoding='utf-8') as f:
        courses = json.load(f)

    courses = enrich_courses(courses)

    with open(output_json, 'w', encoding='utf-8') as f:
        json.dump(courses, f, ensure_ascii=False, indent=2)

    print(f"  enrichment 完成，输出到 {output_json}")
    return courses


if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    enrich_and_save(
        os.path.join(base, 'output', 'courses.json'),
        os.path.join(base, 'output', 'courses.json'),
    )

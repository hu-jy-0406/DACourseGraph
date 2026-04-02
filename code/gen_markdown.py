"""从 courses.json 生成 Markdown 格式的课程知识图谱文档。"""

import json
import os
import re


def sanitize_filename(name: str) -> str:
    """将课程名转为安全文件名。"""
    return re.sub(r'[\\/:*?"<>|]', '_', name)


def generate_course_md(course: dict) -> str:
    """生成单门课程的 Markdown 内容。"""
    lines = []
    name = course['name']
    lines.append(f"# {name}")
    if course.get('name_en'):
        lines.append(f"**{course['name_en']}**")
    lines.append("")

    # 基本信息
    lines.append("## 基本信息")
    lines.append(f"- 学分: {course.get('credits', '-')}")
    lines.append(f"- 学时: {course.get('hours', '-')}")
    lines.append(f"- 来源文件: `{course.get('file_name', '')}`")
    lines.append("")

    # 关联课程
    lines.append("## 关联课程")
    if course.get('prerequisite'):
        lines.append(f"- **先修课程**: {', '.join(course['prerequisite'])}")
    if course.get('subsequent'):
        lines.append(f"- **后续课程**: {', '.join(course['subsequent'])}")
    if course.get('related'):
        lines.append(f"- **其他关联**: {', '.join(course['related'])}")
    if not any(course.get(k) for k in ('prerequisite', 'subsequent', 'related')):
        lines.append("（无）")
    lines.append("")

    # 教学大纲
    if course.get('chapters'):
        lines.append("## 教学大纲与知识点")
        lines.append("")
        for ch in course['chapters']:
            ch_name = ch.get('chapter', '未命名章节')
            hours = ch.get('hours', '')
            lines.append(f"### {ch_name}（{hours} 学时）")
            lines.append("")

            if ch.get('teaching_units'):
                lines.append("**教学单元:**")
                for unit in ch['teaching_units']:
                    lines.append(f"- {unit}")
                lines.append("")

            if ch.get('knowledge_points'):
                lines.append("**知识点:**")
                for kp in ch['knowledge_points']:
                    lines.append(f"- {kp}")
                lines.append("")

            if ch.get('prior_knowledge_links'):
                lines.append("**相关先修知识点:**")
                for pk_link in ch['prior_knowledge_links']:
                    pk_text = pk_link['knowledge_point']
                    linked = pk_link.get('linked_to', [])
                    if linked:
                        sources = []
                        for lk in linked:
                            src_name = sanitize_filename(lk['course'])
                            sources.append(
                                f"[{lk['course']} - {lk['chapter']}]({src_name}.md)"
                            )
                        lines.append(f"- {pk_text} ← {', '.join(sources)}")
                    else:
                        lines.append(f"- {pk_text}")
                lines.append("")
            elif ch.get('prior_knowledge'):
                lines.append("**相关先修知识点:**")
                for pk in ch['prior_knowledge']:
                    lines.append(f"- {pk}")
                lines.append("")

            # AI 发现的关联知识点
            ai = ch.get('ai_related_knowledge', {})
            ai_pre = ai.get('prerequisites', [])
            ai_sub = ai.get('subsequent', [])
            if ai_pre or ai_sub:
                lines.append("**AI 发现的关联知识点:**")
                lines.append("")
                if ai_pre:
                    lines.append("*前序知识点（学习本章前建议掌握）:*")
                    for item in ai_pre:
                        src_name = sanitize_filename(item.get('course', ''))
                        rel = item.get('relevance', '?')
                        reason = item.get('reason', '')
                        lines.append(
                            f"- [{item['course']}]({src_name}.md) - "
                            f"{item.get('knowledge_point', '?')} "
                            f"(相关度: {rel}/10) {reason}"
                        )
                    lines.append("")
                if ai_sub:
                    lines.append("*后序知识点（学完本章后可进一步学习）:*")
                    for item in ai_sub:
                        src_name = sanitize_filename(item.get('course', ''))
                        rel = item.get('relevance', '?')
                        reason = item.get('reason', '')
                        lines.append(
                            f"- [{item['course']}]({src_name}.md) - "
                            f"{item.get('knowledge_point', '?')} "
                            f"(相关度: {rel}/10) {reason}"
                        )
                    lines.append("")

    return '\n'.join(lines)


def generate_index_md(courses: list[dict]) -> str:
    """生成总索引。"""
    lines = []
    lines.append("# 课程知识图谱索引")
    lines.append("")
    lines.append(f"共 {len(courses)} 门课程")
    lines.append("")

    lines.append("## 课程列表")
    lines.append("")
    lines.append("| 序号 | 课程名称 | 学分 | 学时 | 先修课程数 | 后续课程数 | 章节数 |")
    lines.append("|------|---------|------|------|-----------|-----------|--------|")
    for i, c in enumerate(courses, 1):
        fname = sanitize_filename(c['name']) + '.md'
        lines.append(
            f"| {i} | [{c['name']}]({fname}) | "
            f"{c.get('credits', '-')} | {c.get('hours', '-')} | "
            f"{len(c.get('prerequisite', []))} | {len(c.get('subsequent', []))} | "
            f"{len(c.get('chapters', []))} |"
        )
    lines.append("")

    # 课程关联汇总
    lines.append("## 课程关联关系汇总")
    lines.append("")
    course_names = {c['name'] for c in courses}
    for c in courses:
        prereqs = c.get('prerequisite', [])
        subseqs = c.get('subsequent', [])
        if prereqs or subseqs:
            lines.append(f"### {c['name']}")
            if prereqs:
                items = []
                for p in prereqs:
                    if p in course_names:
                        items.append(f"[{p}]({sanitize_filename(p)}.md)")
                    else:
                        items.append(f"{p}（外部）")
                lines.append(f"- 先修: {', '.join(items)}")
            if subseqs:
                items = []
                for s in subseqs:
                    if s in course_names:
                        items.append(f"[{s}]({sanitize_filename(s)}.md)")
                    else:
                        items.append(f"{s}（外部）")
                lines.append(f"- 后续: {', '.join(items)}")
            lines.append("")

    return '\n'.join(lines)


def generate_markdown(courses_json: str, output_dir: str):
    """主函数：从 JSON 生成 Markdown 文件。"""
    with open(courses_json, 'r', encoding='utf-8') as f:
        courses = json.load(f)

    os.makedirs(output_dir, exist_ok=True)

    # 生成每门课程的文件
    for c in courses:
        md = generate_course_md(c)
        fname = sanitize_filename(c['name']) + '.md'
        with open(os.path.join(output_dir, fname), 'w', encoding='utf-8') as f:
            f.write(md)

    # 生成索引
    index = generate_index_md(courses)
    with open(os.path.join(output_dir, 'README.md'), 'w', encoding='utf-8') as f:
        f.write(index)

    print(f"Markdown 文档已生成到 {output_dir}/，共 {len(courses)} 个课程文件 + README.md 索引")


if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    generate_markdown(
        os.path.join(base, 'output', 'courses.json'),
        os.path.join(base, 'output', 'markdown'),
    )

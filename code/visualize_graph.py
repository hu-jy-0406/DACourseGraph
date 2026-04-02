"""用 pyvis 生成交互式知识图谱 HTML。"""

import json
import os
from pyvis.network import Network


OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output', 'graph')
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output', 'courses.json')

# 颜色方案
COLORS = {
    'course': '#4e79a7',
    'prereq': '#f28e2b',
    'subseq': '#76b7b2',
    'chapter': '#59a14f',
    'unit': '#edc948',
    'kp': '#b07aa1',
    'prior_kp': '#ff9da7',
    'linked_course': '#f28e2b',
}


def load_courses():
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def build_course_relation_graph(courses):
    """生成课程间先修/后续关系总图。"""
    net = Network(height='900px', width='100%', directed=True, bgcolor='#ffffff',
                  cdn_resources='in_line')
    net.barnes_hut(gravity=-3000, central_gravity=0.3, spring_length=200)

    course_names = {c['name'] for c in courses}

    # 添加课程节点
    for c in courses:
        label = c['name']
        title = f"<b>{c['name']}</b><br>学分: {c.get('credits','?')}<br>学时: {c.get('hours','?')}"
        net.add_node(c['name'], label=label, title=title,
                     color=COLORS['course'], size=25, font={'size': 14})

    # 添加边
    seen_edges = set()
    for c in courses:
        for pre in c.get('prerequisite', []):
            if pre in course_names and pre != c['name'] and pre != '无':
                key = (pre, c['name'])
                if key not in seen_edges:
                    seen_edges.add(key)
                    net.add_edge(pre, c['name'], color='#e15759',
                                 title=f"{pre} → {c['name']}", arrows='to', width=2)

        for sub in c.get('subsequent', []):
            if sub in course_names and sub != c['name'] and sub != '无':
                key = (c['name'], sub)
                if key not in seen_edges:
                    seen_edges.add(key)
                    net.add_edge(c['name'], sub, color='#76b7b2',
                                 title=f"{c['name']} → {sub}", arrows='to', width=1.5)

    out_path = os.path.join(OUTPUT_DIR, 'course_relations.html')
    net.save_graph(out_path)
    _inject_title(out_path, '课程先修/后续关系总图')
    print(f"  课程关系图 → {out_path}")


def build_single_course_graph(course, all_courses):
    """为单门课程生成知识图谱。"""
    name = course['name']
    net = Network(height='900px', width='100%', directed=True, bgcolor='#ffffff',
                  cdn_resources='in_line')
    net.barnes_hut(gravity=-2000, central_gravity=0.3, spring_length=150)

    # 课程中心节点
    net.add_node(name, label=name, color=COLORS['course'], size=35,
                 font={'size': 16, 'bold': True},
                 title=f"<b>{name}</b><br>学分: {course.get('credits','?')}<br>学时: {course.get('hours','?')}")

    # 先修课程节点
    course_names = {c['name'] for c in all_courses}
    prereq_set = set()
    for pre in course.get('prerequisite', []):
        if pre != '无' and pre != name:
            prereq_set.add(pre)
            color = COLORS['prereq'] if pre in course_names else '#cccccc'
            net.add_node(f"prereq_{pre}", label=f"[先修] {pre}", color=color, size=20,
                         shape='diamond', title=f"先修课程: {pre}")
            net.add_edge(f"prereq_{pre}", name, color=COLORS['prereq'],
                         title='先修', arrows='to', width=2, dashes=True)

    # 后续课程节点
    for sub in course.get('subsequent', []):
        if sub != '无' and sub != name:
            color = COLORS['subseq'] if sub in course_names else '#cccccc'
            net.add_node(f"subseq_{sub}", label=f"[后续] {sub}", color=color, size=20,
                         shape='diamond', title=f"后续课程: {sub}")
            net.add_edge(name, f"subseq_{sub}", color=COLORS['subseq'],
                         title='后续', arrows='to', width=2, dashes=True)

    # 章节、教学单元、知识点
    for i, ch in enumerate(course.get('chapters', [])):
        ch_name = ch.get('chapter', f'章节{i+1}')
        ch_id = f"ch_{i}"
        ch_title = f"<b>{ch_name}</b><br>学时: {ch.get('hours', '?')}"
        net.add_node(ch_id, label=ch_name, color=COLORS['chapter'], size=22,
                     shape='box', title=ch_title, font={'size': 12})
        net.add_edge(name, ch_id, color=COLORS['chapter'], width=2)

        # 教学单元
        for j, tu in enumerate(ch.get('teaching_units', [])):
            tu_id = f"tu_{i}_{j}"
            net.add_node(tu_id, label=tu, color=COLORS['unit'], size=14,
                         shape='ellipse', title=f"教学单元: {tu}", font={'size': 10})
            net.add_edge(ch_id, tu_id, color=COLORS['unit'], width=1)

        # 知识点
        for j, kp in enumerate(ch.get('knowledge_points', [])):
            kp_id = f"kp_{i}_{j}"
            net.add_node(kp_id, label=kp, color=COLORS['kp'], size=12,
                         shape='dot', title=f"知识点: {kp}", font={'size': 9})
            net.add_edge(ch_id, kp_id, color=COLORS['kp'], width=1)

        # 先修知识点及其链接
        for j, pl in enumerate(ch.get('prior_knowledge_links', [])):
            pk_text = pl['knowledge_point']
            pk_id = f"pk_{i}_{j}"
            linked = pl.get('linked_to', [])

            if linked:
                link_info = '<br>'.join(
                    f"← {l['course']} / {l['chapter']} / {l['knowledge_point']}"
                    for l in linked
                )
                tooltip = f"<b>先修知识点:</b> {pk_text}<br><br><b>来源:</b><br>{link_info}"
            else:
                tooltip = f"先修知识点: {pk_text}（未匹配到来源课程）"

            net.add_node(pk_id, label=f"⬅ {pk_text}", color=COLORS['prior_kp'], size=10,
                         shape='triangle', title=tooltip, font={'size': 9})
            net.add_edge(pk_id, ch_id, color=COLORS['prior_kp'], width=1, dashes=True,
                         title='先修知识')

            # 链接到先修课程节点
            for l in linked:
                src_course = l['course']
                prereq_node = f"prereq_{src_course}"
                if prereq_node in [n['id'] for n in net.nodes]:
                    net.add_edge(prereq_node, pk_id, color='#ff9da7',
                                 width=1, dashes=[2, 4],
                                 title=f"来自 {src_course}: {l['knowledge_point']}")

    # 保存
    safe_name = name.replace('/', '_').replace('\\', '_')
    out_path = os.path.join(OUTPUT_DIR, f'{safe_name}.html')
    net.save_graph(out_path)
    _inject_title(out_path, f'{name} - 知识图谱')
    return out_path


def _inject_title(html_path, title):
    """在 HTML 中注入标题。"""
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()

    legend = """
    <div style="position:fixed;top:10px;left:10px;background:white;padding:12px 16px;
         border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.15);z-index:999;font-family:sans-serif;font-size:13px;">
      <div style="font-size:16px;font-weight:bold;margin-bottom:8px;">TITLE_PLACEHOLDER</div>
      <div><span style="color:#4e79a7;">●</span> 课程
           <span style="color:#f28e2b;">◆</span> 先修课程
           <span style="color:#76b7b2;">◆</span> 后续课程
           <span style="color:#59a14f;">■</span> 章节</div>
      <div><span style="color:#edc948;">●</span> 教学单元
           <span style="color:#b07aa1;">●</span> 知识点
           <span style="color:#ff9da7;">▲</span> 先修知识点</div>
    </div>
    """.replace('TITLE_PLACEHOLDER', title)

    content = content.replace('<body>', f'<body>{legend}')
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(content)


def build_index(courses, graph_files):
    """生成索引页。"""
    count = len(graph_files)
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>课程知识图谱</title>
<style>
body{{font-family:sans-serif;max-width:900px;margin:40px auto;padding:0 20px;background:#f8f9fa;}}
h1{{color:#333;border-bottom:2px solid #4e79a7;padding-bottom:10px;}}
.card{{background:white;border-radius:8px;padding:16px 20px;margin:10px 0;
      box-shadow:0 1px 4px rgba(0,0,0,0.1);display:flex;justify-content:space-between;align-items:center;}}
.card:hover{{box-shadow:0 2px 8px rgba(0,0,0,0.2);}}
a{{color:#4e79a7;text-decoration:none;font-weight:bold;}}
a:hover{{text-decoration:underline;}}
.badge{{background:#edc948;color:#333;padding:2px 8px;border-radius:12px;font-size:12px;}}
.top-link{{display:inline-block;margin:10px 10px 20px 0;padding:8px 16px;
          background:#4e79a7;color:white;border-radius:6px;text-decoration:none;}}
.top-link:hover{{background:#3a6891;}}
</style></head><body>
<h1>课程知识图谱导航</h1>
<a class="top-link" href="course_relations.html">查看课程关系总图</a>
<p>共 {count} 门课程，点击查看各课程知识图谱：</p>
"""

    for name, path in sorted(graph_files.items()):
        fname = os.path.basename(path)
        course = next((c for c in courses if c['name'] == name), {})
        ch_count = len(course.get('chapters', []))
        html += f'<div class="card"><a href="{fname}">{name}</a><span class="badge">{ch_count} 章</span></div>\n'

    html += '</body></html>'
    idx_path = os.path.join(OUTPUT_DIR, 'index.html')
    with open(idx_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"  索引页 → {idx_path}")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    courses = load_courses()
    print(f"加载 {len(courses)} 门课程")

    # 1. 课程关系总图
    build_course_relation_graph(courses)

    # 2. 每门课的知识图谱
    graph_files = {}
    for c in courses:
        path = build_single_course_graph(c, courses)
        graph_files[c['name']] = path
        print(f"  {c['name']} → {os.path.basename(path)}")

    # 3. 索引页
    build_index(courses, graph_files)

    print(f"\n完成！共生成 {len(graph_files) + 2} 个 HTML 文件，位于 {OUTPUT_DIR}/")


if __name__ == '__main__':
    main()

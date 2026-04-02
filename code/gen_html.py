"""从 courses.json 生成交互式 HTML 可视化知识图谱（纯模板方式，无需 pyvis）。"""

import json
import os
import re
import html as html_mod
from pypinyin import lazy_pinyin
import hashlib


COLORS = {
    'course': '#4A90D9',
    'chapter': '#67B7DC',
    'knowledge': '#6CC644',
    'prior_knowledge': '#F5A623',
}

VIS_JS_CDN = "https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', '_', name)
  


def _vis_html(title: str, nodes_json: str, edges_json: str, height: str = '900px', simple_legend: bool = False) -> str:
    """生成包含 vis.js 的完整 HTML 页面。支持可选的简化图例（仅课程/章节/知识点）。"""
    # 构造图例 HTML，根据 simple_legend 决定显示内容
    if simple_legend:
        legend_html = (
            "<div id=\"legend\" style=\"position:absolute;top:10px;right:10px;background:rgba(255,255,255,0.9);"
            "\n           padding:10px;border-radius:5px;box-shadow:0 1px 4px rgba(0,0,0,0.2);font-size:13px;\">\n"
            "  <div><span style=\"background:" + COLORS['course'] + "\"></span>课程</div>\n"
            "  <div><span style=\"background:" + COLORS['chapter'] + "\"></span>章节</div>\n"
            "  <div><span style=\"background:" + COLORS['knowledge'] + "\"></span>知识点</div>\n"
            "</div>"
        )
    else:
        legend_html = (
            "<div id=\"legend\" style=\"position:absolute;top:10px;right:10px;background:rgba(255,255,255,0.9);"
            "\n           padding:10px;border-radius:5px;box-shadow:0 1px 4px rgba(0,0,0,0.2);font-size:13px;\">\n"
            "  <div><span style=\"background:" + COLORS['course'] + "\"></span>课程</div>\n"
            "  <div><span style=\"background:" + COLORS['chapter'] + "\"></span>章节</div>\n"
            "  <div><span style=\"background:" + COLORS['knowledge'] + "\"></span>知识点</div>\n"
            "  <div><span style=\"background:" + COLORS['prior_knowledge'] + "\"></span>先修知识点</div>\n"
            "  <div style=\"margin-top:8px;font-size:12px;color:#666;\">\n"
            "    <div>━━ 红色: 先修关系</div>\n"
            "    <div>━━ 绿色: 后续关系</div>\n"
            "    <div>- - 灰色: 关联关系</div>\n"
            "    <div>━━ 紫色: AI前序关联</div>\n"
            "    <div>━━ 青色: AI后序关联</div>\n"
            "  </div>\n"
            "</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html_mod.escape(title)}</title>
<script src="{VIS_JS_CDN}"></script>
<style>
body {{ margin: 0; padding: 0; font-family: 'Microsoft YaHei', sans-serif; }}
#graph {{ width: 100%; height: {height}; border: 1px solid #ddd; }}
#legend {{ /* 占位，由 legend_html 提供 */ }}
#legend div {{ margin: 4px 0; }}
#legend span {{ display: inline-block; width: 14px; height: 14px; border-radius: 50%;
               vertical-align: middle; margin-right: 6px; }}
h2 {{ margin: 10px 15px; color: #333; }}
#search {{ margin: 10px 15px; padding: 6px 12px; width: 300px; font-size: 14px; border: 1px solid #ccc; border-radius: 4px; }}
</style>
</head>
<body>
<h2>{html_mod.escape(title)}</h2>
<input id="search" placeholder="搜索节点..." oninput="filterNodes(this.value)">
<div id="graph"></div>
{legend_html}
<script>
var nodesData = {nodes_json};
var edgesData = {edges_json};
var nodes = new vis.DataSet(nodesData);
var edges = new vis.DataSet(edgesData);
var container = document.getElementById('graph');
var data = {{ nodes: nodes, edges: edges }};
var options = {{
  physics: {{
    barnesHut: {{ gravitationalConstant: -5000, centralGravity: 0.3, springLength: 200 }}
  }},
  interaction: {{ hover: true, tooltipDelay: 100 }},
  edges: {{ smooth: {{ type: 'curvedCW', roundness: 0.1 }} }}
}};
var network = new vis.Network(container, data, options);

function filterNodes(query) {{
  if (!query) {{
    nodes.forEach(function(n) {{ nodes.update({{id: n.id, hidden: false}}); }});
    edges.forEach(function(e) {{ edges.update({{id: e.id, hidden: false}}); }});
    return;
  }}
  query = query.toLowerCase();
  var matchIds = new Set();
  nodes.forEach(function(n) {{
    if (n.label && n.label.toLowerCase().includes(query)) matchIds.add(n.id);
  }});
  // also show connected nodes
  var expandedIds = new Set(matchIds);
  edges.forEach(function(e) {{
    if (matchIds.has(e.from) || matchIds.has(e.to)) {{
      expandedIds.add(e.from);
      expandedIds.add(e.to);
    }}
  }});
  nodes.forEach(function(n) {{ nodes.update({{id: n.id, hidden: !expandedIds.has(n.id)}}); }});
  edges.forEach(function(e) {{ edges.update({{id: e.id, hidden: !(expandedIds.has(e.from) && expandedIds.has(e.to))}}); }});
}}
</script>
</body>
</html>"""


def build_course_level_graph(courses: list[dict], output_path: str):
    """课程间关系图。"""
    course_names = {c['name'] for c in courses}
    nodes = []
    edges = []
    edge_id = 0

    for c in courses:
        name = c['name']
        title = (
            f"<b>{name}</b><br>"
            f"学分: {c.get('credits', '-')} | 学时: {c.get('hours', '-')}<br>"
            f"章节数: {len(c.get('chapters', []))}<br>"
            f"先修: {', '.join(c.get('prerequisite', [])) or '无'}<br>"
            f"后续: {', '.join(c.get('subsequent', [])) or '无'}"
        )
        nodes.append({
            'id': name, 'label': name, 'title': title,
            'color': COLORS['course'], 'size': 25,
            'font': {'size': 12},
        })

    for c in courses:
        name = c['name']
        for pre in c.get('prerequisite', []):
            if pre in course_names:
                edges.append({'id': edge_id, 'from': pre, 'to': name, 'color': '#D94A4A', 'title': '先修', 'arrows': 'to'})
                edge_id += 1
        for sub in c.get('subsequent', []):
            if sub in course_names:
                edges.append({'id': edge_id, 'from': name, 'to': sub, 'color': '#4AD94A', 'title': '后续', 'arrows': 'to'})
                edge_id += 1
        for rel in c.get('related', []):
            if rel in course_names:
                edges.append({'id': edge_id, 'from': name, 'to': rel, 'color': '#AAAAAA', 'title': '关联', 'arrows': 'to', 'dashes': True})
                edge_id += 1

    html_content = _vis_html("课程关系总图", json.dumps(nodes, ensure_ascii=False), json.dumps(edges, ensure_ascii=False))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"课程关系图已生成: {output_path}")


def build_single_course_graph(course: dict, output_dir: str):
    """单门课程内部知识图谱。"""
    name = course['name']
    nodes = []
    edges = []
    edge_id = 0

    nodes.append({
        'id': name, 'label': name,
        'color': COLORS['course'], 'size': 35,
        'font': {'size': 16, 'bold': True},
    })

    for ch in course.get('chapters', []):
        ch_name = ch.get('chapter', '')
        ch_id = f"{name}::{ch_name}"
        ch_label = f"{ch_name}\n({ch.get('hours', '')}学时)"
        nodes.append({'id': ch_id, 'label': ch_label, 'color': COLORS['chapter'], 'size': 20})
        edges.append({'id': edge_id, 'from': name, 'to': ch_id, 'color': '#888888'}); edge_id += 1

        for kp in ch.get('knowledge_points', []):
            kp_id = f"{ch_id}::kp::{kp}"
            nodes.append({'id': kp_id, 'label': kp, 'color': COLORS['knowledge'], 'size': 12, 'font': {'size': 10}})
            edges.append({'id': edge_id, 'from': ch_id, 'to': kp_id, 'color': '#AADDAA'}); edge_id += 1

        # 先修知识点（优先使用 enriched 的 prior_knowledge_links）
        pk_links = ch.get('prior_knowledge_links', [])
        if pk_links:
            for pk_link in pk_links:
                pk_text = pk_link['knowledge_point']
                linked = pk_link.get('linked_to', [])
                pk_id = f"{ch_id}::pk::{pk_text}"
                if linked:
                    sources = [f"← {lk['course']} ({lk['chapter']})" for lk in linked]
                    label = f"[先修] {pk_text}"
                    title = f"来源: {'；'.join(sources)}"
                    nodes.append({'id': pk_id, 'label': label, 'title': title, 'color': COLORS['prior_knowledge'], 'size': 14, 'font': {'size': 10}})
                else:
                    nodes.append({'id': pk_id, 'label': f"[先修] {pk_text}", 'color': COLORS['prior_knowledge'], 'size': 12, 'font': {'size': 10}})
                edges.append({'id': edge_id, 'from': pk_id, 'to': ch_id, 'color': '#F5A623', 'dashes': True, 'title': '先修知识点'}); edge_id += 1

                # 如果匹配到了先修课程，添加先修课程节点和连线
                for lk in linked:
                    src_course = lk['course']
                    src_id = f"prereq::{src_course}"
                    if not any(n['id'] == src_id for n in nodes):
                        safe_src = _safe_name(src_course)
                        nodes.append({
                            'id': src_id, 'label': f"[先修课] {src_course}",
                            'color': '#E8756D', 'size': 20,
                            'font': {'size': 11},
                            'url': f"{safe_src}.html",
                        })
                    edges.append({'id': edge_id, 'from': src_id, 'to': pk_id, 'color': '#E8756D', 'dashes': True, 'title': f'来自 {src_course}'}); edge_id += 1
        else:
            for pk in ch.get('prior_knowledge', []):
                pk_id = f"{ch_id}::pk::{pk}"
                nodes.append({'id': pk_id, 'label': f"[先修] {pk}", 'color': COLORS['prior_knowledge'], 'size': 12, 'font': {'size': 10}})
                edges.append({'id': edge_id, 'from': pk_id, 'to': ch_id, 'color': '#F5A623', 'dashes': True, 'title': '先修知识点'}); edge_id += 1

    # AI 发现的关联知识点
    for ch in course.get('chapters', []):
        ch_name = ch.get('chapter', '')
        ch_id = f"{name}::{ch_name}"
        ai = ch.get('ai_related_knowledge', {})

        for item in ai.get('prerequisites', []):
            src_course = item.get('course', '')
            kp = item.get('knowledge_point', '')
            rel = item.get('relevance', '?')
            reason = item.get('reason', '')
            ai_node_id = f"ai_pre::{src_course}::{kp}"
            if not any(n['id'] == ai_node_id for n in nodes):
                nodes.append({
                    'id': ai_node_id,
                    'label': f"[AI前序] {kp}",
                    'title': f"来自: {src_course}<br>相关度: {rel}/10<br>{reason}",
                    'color': '#9B59B6', 'size': 12, 'font': {'size': 9},
                })
            edges.append({
                'id': edge_id, 'from': ai_node_id, 'to': ch_id,
                'color': '#9B59B6', 'dashes': [5, 5],
                'title': f'AI前序: {src_course} - {kp} (相关度{rel})',
                'width': max(1, (rel or 6) / 5),
            }); edge_id += 1

        for item in ai.get('subsequent', []):
            dst_course = item.get('course', '')
            kp = item.get('knowledge_point', '')
            rel = item.get('relevance', '?')
            reason = item.get('reason', '')
            ai_node_id = f"ai_sub::{dst_course}::{kp}"
            if not any(n['id'] == ai_node_id for n in nodes):
                nodes.append({
                    'id': ai_node_id,
                    'label': f"[AI后序] {kp}",
                    'title': f"去向: {dst_course}<br>相关度: {rel}/10<br>{reason}",
                    'color': '#1ABC9C', 'size': 12, 'font': {'size': 9},
                })
            edges.append({
                'id': edge_id, 'from': ch_id, 'to': ai_node_id,
                'color': '#1ABC9C', 'dashes': [5, 5],
                'title': f'AI后序: {dst_course} - {kp} (相关度{rel})',
                'width': max(1, (rel or 6) / 5),
            }); edge_id += 1

    safe = _safe_name(name)
    path = os.path.join(output_dir, f"{safe}.html")
    html_content = _vis_html(
        f"{name} - 知识图谱",
        json.dumps(nodes, ensure_ascii=False),
        json.dumps(edges, ensure_ascii=False),
        '800px',
    )
    with open(path, 'w', encoding='utf-8') as f:
        f.write(html_content)


def build_index_html(courses: list[dict], output_dir: str):
    """索引页。"""
    rows = ""
    for i, c in enumerate(courses, 1):
        safe = _safe_name(c['name'])
        rows += f"""
        <tr>
            <td>{i}</td>
            <td><a href="single/{safe}.html" target="_blank">{html_mod.escape(c['name'])}</a></td>
            <td>{html_mod.escape(c.get('credits', '-'))}</td>
            <td>{html_mod.escape(c.get('hours', '-'))}</td>
            <td>{len(c.get('chapters', []))}</td>
            <td>{len(c.get('prerequisite', []))}</td>
            <td>{len(c.get('subsequent', []))}</td>
        </tr>"""

    index_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>课程知识图谱</title>
<style>
body {{ font-family: 'Microsoft YaHei', sans-serif; margin: 20px; background: #f5f5f5; }}
h1 {{ color: #333; }}
a {{ color: #4A90D9; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
table {{ border-collapse: collapse; width: 100%; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
th, td {{ border: 1px solid #ddd; padding: 8px 12px; text-align: left; }}
th {{ background: #4A90D9; color: white; }}
tr:nth-child(even) {{ background: #f9f9f9; }}
.links {{ margin: 15px 0; }}
.links a {{ margin-right: 20px; font-size: 16px; }}
</style>
</head>
<body>
<h1>课程知识图谱</h1>
<p>共 {len(courses)} 门课程</p>
<div class="links">
    <a href="course_relations.html" target="_blank">查看课程关系总图</a>
    <a href="knowledge_index.html" target="_blank">查看知识点索引</a>
</div>
<table>
<tr><th>序号</th><th>课程名称</th><th>学分</th><th>学时</th><th>章节数</th><th>先修</th><th>后续</th></tr>
{rows}
</table>
</body>
</html>"""

    with open(os.path.join(output_dir, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(index_html)


def collect_knowledge_index(courses: list[dict]) -> list[dict]:
    """收集所有知识点，直接使用 parse 后的 courses 数据。
    - 如果章节的 knowledge_points 已经是列表，逐项统计；
    - 但若列表只有一个元素且该元素包含多个分隔符（说明 parse 合并了多个知识点），则按分隔符拆分；
    - 如果是字符串，则将其视为单个知识点条目（不再拆分，除非是上述合并情况）。
    返回列表，元素为 {name, safe, courses: [course1,...], chapters: [{'course':..., 'chapter':...}, ...], count}
    """
    kp_map = {}
    for c in courses:
        cname = c.get('name')
        for ch in c.get('chapters', []):
            ch_name = ch.get('chapter', '')
            kps = ch.get('knowledge_points', [])
            # 支持 parse 结果中 knowledge_points 为 list 或 单个字符串
            items = []
            if isinstance(kps, list):
                if len(kps) == 1 and isinstance(kps[0], str) and re.search(r'[、,;；\n\r]', kps[0]):
                    # 列表只有一个元素且包含分隔符，说明可能是合并的长字符串，拆分它
                    items = [p.strip() for p in re.split(r'[、,;；\n\r]+', kps[0]) if p.strip()]
                else:
                    items = kps
            else:
                # 单个字符串
                if isinstance(kps, str) and re.search(r'[、,;；\n\r]', kps):
                    # 如果单个字符串里包含多个分隔符，可以认为是合并，需要拆分
                    items = [p.strip() for p in re.split(r'[、,;；\n\r]+', kps) if p.strip()]
                else:
                    items = [kps] if kps else []

            for kp in items:
                if not kp:
                    continue
                kp = kp.strip()
                if not kp:
                    continue
                entry = kp_map.setdefault(kp, {'name': kp, 'courses': set(), 'chapters': []})
                entry['courses'].add(cname)
                entry['chapters'].append({'course': cname, 'chapter': ch_name})

    # 转换为列表并排序（按拼音首字母）
    kp_list = []
    for name, v in kp_map.items():
        # 限制 safe 长度，防止文件名过长
        safe_raw = _safe_name(name)
        safe = safe_raw[:60]
        rid = f"kp::{safe}"
        kp_list.append({
            'name': name,
            'safe': safe,
            'id': rid,
            'courses': sorted(list(v['courses'])),
            'chapters': v['chapters'],
            'count': len(v['courses']),
            'fname': f"kp_{hashlib.md5(name.encode('utf-8')).hexdigest()[:10]}",
        })

    # 使用 pypinyin 对中文按拼音排序
    kp_list.sort(key=lambda x: ''.join(lazy_pinyin(x['name'])).lower())
    return kp_list


def build_knowledge_graph(kp_entry: dict, output_dir: str):
    """为单个知识点生成知识图谱页面：知识点 -> 章节 -> 课程（课程去重）。"""
    kp_name = kp_entry['name']
    nodes = []
    edges = []
    edge_id = 0

    # 中心知识点节点
    nodes.append({
        'id': kp_entry['id'], 'label': kp_name, 'color': COLORS['knowledge'], 'size': 30, 'font': {'size': 14, 'bold': True}
    })

    # 章节节点（id 使用 course::chapter）
    for ch in kp_entry['chapters']:
        course = ch['course']
        chapter = ch['chapter']
        ch_id = f"{course}:::{chapter}"
        ch_label = f"{chapter}\n({course})"
        if not any(n['id'] == ch_id for n in nodes):
            nodes.append({'id': ch_id, 'label': ch_label, 'color': COLORS['chapter'], 'size': 18, 'font': {'size': 11}})
        edges.append({'id': edge_id, 'from': kp_entry['id'], 'to': ch_id, 'color': '#AADDAA'}); edge_id += 1

    # 课程节点（去重）
    course_seen = set()
    for ch in kp_entry['chapters']:
        course = ch['course']
        if course in course_seen:
            continue
        course_seen.add(course)
        c_id = f"course::{course}"
        nodes.append({'id': c_id, 'label': course, 'color': COLORS['course'], 'size': 24, 'font': {'size': 12}})
        # connect course nodes from chapters that belong to it
        for ch in kp_entry['chapters']:
            if ch['course'] == course:
                ch_id = f"{course}:::{ch['chapter']}"
                edges.append({'id': edge_id, 'from': ch_id, 'to': c_id, 'color': '#888888'}); edge_id += 1

    safe = kp_entry.get('safe')
    # Ensure fname is short and deterministic: expect format kp_<hex>
    fname_candidate = kp_entry.get('fname') if isinstance(kp_entry.get('fname'), str) else None
    if not fname_candidate or not re.match(r'^kp_[0-9a-f]{10}$', fname_candidate):
        fname = f"kp_{hashlib.md5(kp_name.encode('utf-8')).hexdigest()[:10]}"
    else:
        fname = fname_candidate
    out_dir = os.path.join(output_dir, 'knowledge')
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{fname}.html")
    html_content = _vis_html(
        f"知识点: {kp_name}",
        json.dumps(nodes, ensure_ascii=False),
        json.dumps(edges, ensure_ascii=False),
        '800px',
        simple_legend=True,
    )
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(html_content)
    except Exception as e:
        # Log detailed info for debugging filename issues
        print(f"[ERROR] 无法写入知识点页面: {path}")
        print(f"kp_entry (truncated): name={kp_name[:80]} count_courses={len(kp_entry.get('courses',[]))}")
        raise


def build_knowledge_index_page(kp_list: list[dict], output_dir: str):
    """生成知识点索引 HTML 页面和 JSON 文件（kp_list 已经按拼音排序）。"""
    # 写入 JSON
    json_path = os.path.join(output_dir, 'knowledge_index.json')
    with open(json_path, 'w', encoding='utf-8') as jf:
        json.dump(kp_list, jf, ensure_ascii=False, indent=2)

    # 构造表格行
    rows = []
    for i, kp in enumerate(kp_list, 1):
        rows.append(
            '        <tr>'
            f'<td>{i}</td>'
            f'<td><a href="knowledge/{kp["fname"]}.html" target="_blank">{html_mod.escape(kp["name"])}</a></td>'
            f'<td>{kp["count"]}</td>'
            '</tr>'
        )
    rows_html = "\n".join(rows)

    # 拼接完整页面（避免在长三引号中嵌入会与 Python f-string 冲突的花括号）
    page = (
        '<!DOCTYPE html>\n'
        '<html lang="zh-CN">\n'
        '<head>\n'
        '<meta charset="utf-8">\n'
        '<title>知识点索引</title>\n'
        '<style>\n'
        "body { font-family: \'Microsoft YaHei\', sans-serif; margin: 20px; background: #f5f5f5; }\n"
        "h1 { color: #333; }\n"
        "a { color: #4A90D9; text-decoration: none; }\n"
        "a:hover { text-decoration: underline; }\n"
        " .table-wrap { background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.1); padding: 12px; }\n"
        " .table-search { margin-bottom: 10px; }\n"
        " input.search { padding: 6px 10px; width: 320px; font-size: 14px; border: 1px solid #ccc; border-radius: 4px; }\n"
        " table { border-collapse: collapse; width: 100%; }\n"
        " th, td { border: 1px solid #ddd; padding: 8px 12px; text-align: left; }\n"
        " th { background: #4A90D9; color: white; }\n"
        " tr:nth-child(even) { background: #f9f9f9; }\n"
        '</style>\n'
        '</head>\n'
        '<body>\n'
        '<div class="table-wrap">\n'
        '<h1>知识点索引</h1>\n'
        '<p>共 ' + str(len(kp_list)) + ' 个知识点</p>\n'
        '<div class="table-search"><input id="kp_search" class="search" placeholder="搜索知识点..." oninput="filterKp()"></div>\n'
        '<table id="kp_table">\n'
        '<tr><th>序号</th><th>知识点名称</th><th>所属课程数</th></tr>\n'
        + rows_html +
        '\n</table>\n'
        '</div>\n'
        '<script>\n'
        'function filterKp(){\n'
        "  var q = document.getElementById('kp_search').value.toLowerCase();\n"
        "  var table = document.getElementById('kp_table');\n"
        "  var trs = table.getElementsByTagName('tr');\n"
        "  for(var i=1;i<trs.length;i++){\n"
        "    var tds = trs[i].getElementsByTagName('td');\n"
        "    var name = tds[1].innerText || tds[1].textContent;\n"
        "    if(!q || name.toLowerCase().indexOf(q) !== -1){\n"
        "      trs[i].style.display = '';\n"
        "    } else {\n"
        "      trs[i].style.display = 'none';\n"
        "    }\n"
        "  }\n"
        '}\n'
        '</script>\n'
        '</body>\n'
        '</html>'
    )

    with open(os.path.join(output_dir, 'knowledge_index.html'), 'w', encoding='utf-8') as f:
        f.write(page)


def generate_html(courses_json: str, output_dir: str):
    # main function.
    with open(courses_json, 'r', encoding='utf-8') as f:
        courses = json.load(f)

    os.makedirs(output_dir, exist_ok=True)
    single_dir = os.path.join(output_dir, 'single')
    os.makedirs(single_dir, exist_ok=True)

    build_course_level_graph(courses, os.path.join(output_dir, 'course_relations.html'))

    for c in courses:
        build_single_course_graph(c, single_dir)

    build_index_html(courses, output_dir)

    # 生成知识点索引
    kp_list = collect_knowledge_index(courses)
    build_knowledge_index_page(kp_list, output_dir)

    # 为每个知识点生成知识图谱页面
    for kp in kp_list:
        build_knowledge_graph(kp, output_dir)

    print(f"HTML 可视化已生成到 {output_dir}/，包含 index.html 入口")


if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    generate_html(
        os.path.join(base, 'output', 'courses.json'),
        os.path.join(base, 'output', 'html'),
    )

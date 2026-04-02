"""生成三层梯状知识图谱 HTML 页面 + CSV 数据导出。

三层结构：
  左列（前序课程及知识点）→ 中列（本课程章节）→ 右列（后序课程及知识点）
连线基于 ai_related_knowledge 数据，用 SVG 动态绘制。
"""

import csv
import json
import os
import re
import html as html_mod
from collections import defaultdict


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', '_', name)


# ======================== CSV 生成 ========================

def generate_csv(courses: list[dict], output_dir: str):
    """生成 CSV 文件：每门课程一个 + 汇总 all_relations.csv。"""
    os.makedirs(output_dir, exist_ok=True)
    header = ['课程名', '章节', '关系类型', '关联课程', '关联知识点', '关联章节', '相关度', '原因']

    all_rows = []
    for c in courses:
        course_rows = []
        for ch in c.get('chapters', []):
            ai = ch.get('ai_related_knowledge', {})
            for item in ai.get('prerequisites', []):
                row = [
                    c['name'], ch.get('chapter', ''),
                    '前序', item.get('course', ''), item.get('knowledge_point', ''),
                    item.get('chapter', ''), item.get('relevance', ''), item.get('reason', ''),
                ]
                course_rows.append(row)
            for item in ai.get('subsequent', []):
                row = [
                    c['name'], ch.get('chapter', ''),
                    '后序', item.get('course', ''), item.get('knowledge_point', ''),
                    item.get('chapter', ''), item.get('relevance', ''), item.get('reason', ''),
                ]
                course_rows.append(row)

        if course_rows:
            fname = os.path.join(output_dir, f"{_safe_name(c['name'])}.csv")
            with open(fname, 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.writer(f)
                w.writerow(header)
                w.writerows(course_rows)
            all_rows.extend(course_rows)

    # 汇总
    with open(os.path.join(output_dir, 'all_relations.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(all_rows)

    print(f"  CSV 已生成到 {output_dir}/，共 {len(all_rows)} 条关联记录")


# ======================== 三层梯状 HTML ========================

def _collect_tiered_data(course: dict):
    """从课程数据中提取三层结构所需的信息。

    返回:
      pre_courses: {course_name: {chapter_name: [(kp, relevance, reason, target_chapter)]}}
      sub_courses: {course_name: {chapter_name: [(kp, relevance, reason, source_chapter)]}}
      links: [(from_id, to_id, relevance, reason)]  用于 SVG 连线
    """
    pre_courses = defaultdict(lambda: defaultdict(list))
    sub_courses = defaultdict(lambda: defaultdict(list))
    links = []

    for ch in course.get('chapters', []):
        ch_name = ch.get('chapter', '')
        ai = ch.get('ai_related_knowledge', {})

        for item in ai.get('prerequisites', []):
            src_course = item.get('course', '')
            kp = item.get('knowledge_point', '')
            rel = item.get('relevance', 0)
            reason = item.get('reason', '')
            src_chapter = item.get('chapter', '')
            pre_courses[src_course][src_chapter].append((kp, rel, reason, ch_name))
            links.append(('pre', src_course, kp, ch_name, rel, reason))

        for item in ai.get('subsequent', []):
            dst_course = item.get('course', '')
            kp = item.get('knowledge_point', '')
            rel = item.get('relevance', 0)
            reason = item.get('reason', '')
            dst_chapter = item.get('chapter', '')
            sub_courses[dst_course][dst_chapter].append((kp, rel, reason, ch_name))
            links.append(('sub', dst_course, kp, ch_name, rel, reason))

    return dict(pre_courses), dict(sub_courses), links


def _make_id(text: str) -> str:
    """生成 HTML id 安全字符串。"""
    return re.sub(r'[^a-zA-Z0-9\u4e00-\u9fff]', '_', text)


def build_tiered_html(course: dict, courses: list[dict], output_dir: str):
    """为单门课程生成三层梯状 HTML。"""
    name = course['name']
    pre_courses, sub_courses, links = _collect_tiered_data(course)
    chapters = course.get('chapters', [])

    # 构建连线数据 (JSON)
    link_data = []
    for link in links:
        direction, rel_course, kp, ch_name, relevance, reason = link
        if direction == 'pre':
            from_id = f"pre_{_make_id(rel_course)}_{_make_id(kp)}"
            to_id = f"ch_{_make_id(ch_name)}"
        else:
            from_id = f"ch_{_make_id(ch_name)}"
            to_id = f"sub_{_make_id(rel_course)}_{_make_id(kp)}"
        link_data.append({
            'from': from_id, 'to': to_id,
            'relevance': relevance, 'reason': reason,
            'direction': direction,
            'course': rel_course, 'kp': kp, 'chapter': ch_name,
        })

    # 构建每个章节关联的 kp id 集合（用于聚焦模式过滤）
    ch_to_pre_ids = defaultdict(set)  # ch_name -> set of pre kp element ids
    ch_to_sub_ids = defaultdict(set)  # ch_name -> set of sub kp element ids
    for link in links:
        direction, rel_course, kp, ch_name, relevance, reason = link
        if direction == 'pre':
            kid = f"pre_{_make_id(rel_course)}_{_make_id(kp)}"
            ch_to_pre_ids[ch_name].add(kid)
        else:
            kid = f"sub_{_make_id(rel_course)}_{_make_id(kp)}"
            ch_to_sub_ids[ch_name].add(kid)

    # 为每个 kp-item 标注它关联了哪些章节（用空格分隔的 ch_id 列表）
    pre_kp_to_chapters = defaultdict(set)
    sub_kp_to_chapters = defaultdict(set)
    for link in links:
        direction, rel_course, kp, ch_name, relevance, reason = link
        ch_id = f"ch_{_make_id(ch_name)}"
        if direction == 'pre':
            kid = f"pre_{_make_id(rel_course)}_{_make_id(kp)}"
            pre_kp_to_chapters[kid].add(ch_id)
        else:
            kid = f"sub_{_make_id(rel_course)}_{_make_id(kp)}"
            sub_kp_to_chapters[kid].add(ch_id)

    # === 构建左列 HTML ===
    left_html = ""
    if pre_courses:
        for pc_name, pc_chapters in pre_courses.items():
            left_html += f'<div class="tier-course pre-course">\n'
            left_html += f'  <div class="course-title">{html_mod.escape(pc_name)}</div>\n'
            for pc_ch, kp_list in pc_chapters.items():
                if pc_ch:
                    left_html += f'  <div class="sub-chapter">{html_mod.escape(pc_ch)}</div>\n'
                for kp, rel, reason, target_ch in kp_list:
                    kid = f"pre_{_make_id(pc_name)}_{_make_id(kp)}"
                    linked_chs = ' '.join(pre_kp_to_chapters.get(kid, []))
                    left_html += (
                        f'  <div class="kp-item" id="{kid}" '
                        f'data-rel="{rel}" data-reason="{html_mod.escape(reason)}" '
                        f'data-target-ch="{html_mod.escape(target_ch)}" '
                        f'data-linked-chapters="{linked_chs}">'
                        f'{html_mod.escape(kp)}'
                        f'<span class="rel-badge">{rel}</span>'
                        f'</div>\n'
                    )
            left_html += '</div>\n'
    else:
        left_html = '<div class="empty-hint">暂无 AI 前序关联数据</div>\n'

    # === 构建中列 HTML ===
    mid_html = ""
    mid_html += f'<div class="tier-course center-course">\n'
    mid_html += f'  <div class="course-title center-title">{html_mod.escape(name)}</div>\n'
    for ch in chapters:
        ch_name = ch.get('chapter', '')
        ch_id = f"ch_{_make_id(ch_name)}"
        hours = ch.get('hours', '')
        kps = ch.get('knowledge_points', [])
        has_links = ch_name in ch_to_pre_ids or ch_name in ch_to_sub_ids
        mid_html += f'  <div class="chapter-box" id="{ch_id}" data-has-links="{1 if has_links else 0}">\n'
        mid_html += f'    <div class="chapter-title" onclick="onChapterClick(this)">'
        mid_html += f'{html_mod.escape(ch_name)}'
        if hours:
            mid_html += f' <span class="hours">({hours}学时)</span>'
        mid_html += f' <span class="toggle-icon">▶</span></div>\n'
        mid_html += f'    <div class="chapter-kps" style="display:none;">\n'
        for kp in kps:
            mid_html += f'      <div class="kp-item-center">{html_mod.escape(kp)}</div>\n'
        mid_html += f'    </div>\n'
        mid_html += f'  </div>\n'
    mid_html += '</div>\n'

    # === 构建右列 HTML ===
    right_html = ""
    if sub_courses:
        for sc_name, sc_chapters in sub_courses.items():
            right_html += f'<div class="tier-course sub-course">\n'
            right_html += f'  <div class="course-title">{html_mod.escape(sc_name)}</div>\n'
            for sc_ch, kp_list in sc_chapters.items():
                if sc_ch:
                    right_html += f'  <div class="sub-chapter">{html_mod.escape(sc_ch)}</div>\n'
                for kp, rel, reason, source_ch in kp_list:
                    kid = f"sub_{_make_id(sc_name)}_{_make_id(kp)}"
                    linked_chs = ' '.join(sub_kp_to_chapters.get(kid, []))
                    right_html += (
                        f'  <div class="kp-item" id="{kid}" '
                        f'data-rel="{rel}" data-reason="{html_mod.escape(reason)}" '
                        f'data-source-ch="{html_mod.escape(source_ch)}" '
                        f'data-linked-chapters="{linked_chs}">'
                        f'{html_mod.escape(kp)}'
                        f'<span class="rel-badge">{rel}</span>'
                        f'</div>\n'
                    )
            right_html += '</div>\n'
    else:
        right_html = '<div class="empty-hint">暂无 AI 后序关联数据</div>\n'

    csv_name = _safe_name(name) + '.csv'
    links_json = json.dumps(link_data, ensure_ascii=False)

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html_mod.escape(name)} - 知识图谱（梯状视图）</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: 'Microsoft YaHei', 'PingFang SC', sans-serif; background: #f0f2f5; padding: 20px; }}

.header {{
  text-align: center; margin-bottom: 20px;
}}
.header h1 {{ font-size: 22px; color: #333; margin-bottom: 8px; }}
.header .subtitle {{ color: #888; font-size: 14px; }}
.header .actions {{ margin-top: 10px; }}
.header .actions a {{
  display: inline-block; padding: 6px 16px; margin: 0 6px;
  background: #4A90D9; color: white; border-radius: 4px;
  text-decoration: none; font-size: 13px;
}}
.header .actions a:hover {{ background: #3a7bc8; }}

.tier-container {{
  display: grid;
  grid-template-columns: 1fr 1.2fr 1fr;
  gap: 0;
  position: relative;
  min-height: 600px;
}}

.tier-column {{
  padding: 10px;
  position: relative;
  z-index: 1;
}}

.tier-label {{
  text-align: center; font-size: 14px; font-weight: bold;
  color: #fff; padding: 8px; border-radius: 6px 6px 0 0;
  margin-bottom: 0;
}}
.label-pre {{ background: #e8756d; }}
.label-center {{ background: #4A90D9; }}
.label-sub {{ background: #1ABC9C; }}

.tier-course {{
  background: white; border-radius: 8px; padding: 12px;
  margin-bottom: 12px; box-shadow: 0 1px 4px rgba(0,0,0,0.1);
}}
.course-title {{
  font-weight: bold; font-size: 15px; color: #333;
  padding: 6px 8px; margin-bottom: 6px;
  border-left: 4px solid #4A90D9; background: #f8f9fa;
  border-radius: 2px;
}}
.pre-course .course-title {{ border-left-color: #e8756d; }}
.sub-course .course-title {{ border-left-color: #1ABC9C; }}
.center-title {{
  text-align: center; font-size: 18px;
  border-left: none; border-bottom: 3px solid #4A90D9;
  background: #e8f0fe;
}}

.sub-chapter {{
  font-size: 11px; color: #999; padding: 2px 8px; margin-top: 4px;
}}

.kp-item {{
  display: flex; align-items: center; justify-content: space-between;
  padding: 5px 10px; margin: 3px 0; border-radius: 4px;
  font-size: 13px; cursor: pointer; transition: all 0.2s;
  border: 1px solid #eee; background: #fafafa;
}}
.kp-item:hover {{
  background: #fff3cd; border-color: #ffc107;
}}
.kp-item.highlight {{
  background: #fff3cd; border-color: #ffc107;
  box-shadow: 0 0 6px rgba(255,193,7,0.5);
}}

.rel-badge {{
  display: inline-block; min-width: 22px; height: 22px;
  line-height: 22px; text-align: center; border-radius: 50%;
  font-size: 11px; font-weight: bold; color: white;
  background: #4A90D9; flex-shrink: 0; margin-left: 6px;
}}

.chapter-box {{
  margin: 6px 0; border-radius: 6px; overflow: hidden;
  border: 1px solid #ddd; background: white;
}}
.chapter-title {{
  padding: 8px 12px; font-size: 14px; font-weight: 500;
  cursor: pointer; display: flex; align-items: center;
  justify-content: space-between; background: #f0f7ff;
  transition: background 0.2s;
}}
.chapter-title:hover {{ background: #d6eaff; }}
.chapter-title.highlight {{
  background: #fff3cd;
}}
.hours {{ font-size: 12px; color: #888; font-weight: normal; }}
.toggle-icon {{ font-size: 10px; color: #999; transition: transform 0.2s; }}
.toggle-icon.open {{ transform: rotate(90deg); }}

.chapter-kps {{
  padding: 0 12px 8px;
}}
.kp-item-center {{
  padding: 3px 8px; margin: 2px 0; font-size: 12px;
  color: #555; border-left: 2px solid #6CC644;
}}

.empty-hint {{
  text-align: center; color: #bbb; padding: 40px 20px;
  font-size: 14px;
}}

/* 模式切换 */
.mode-switch {{
  margin-top: 12px; display: flex; align-items: center;
  justify-content: center; gap: 8px;
}}
.mode-btn {{
  padding: 7px 20px; border: 2px solid #4A90D9; border-radius: 20px;
  background: white; color: #4A90D9; font-size: 13px; font-weight: 600;
  cursor: pointer; transition: all 0.2s;
}}
.mode-btn:hover {{ background: #e8f0fe; }}
.mode-btn.active {{ background: #4A90D9; color: white; }}
.mode-hint {{
  font-size: 12px; color: #999; margin-left: 10px;
}}

/* 聚焦模式下的选中章节 */
.chapter-box.selected > .chapter-title {{
  background: #4A90D9; color: white;
}}
.chapter-box.selected > .chapter-title .hours {{ color: rgba(255,255,255,0.7); }}
.chapter-box.selected > .chapter-title .toggle-icon {{ color: rgba(255,255,255,0.7); }}

/* 聚焦模式下隐藏不相关的项 */
.kp-item.focus-hidden {{
  display: none !important;
}}
.tier-course.focus-hidden {{
  display: none !important;
}}
.sub-chapter.focus-hidden {{
  display: none !important;
}}

/* 聚焦模式下的左右列空提示 */
.focus-empty-hint {{
  text-align: center; color: #bbb; padding: 30px 20px;
  font-size: 13px; display: none;
}}

/* SVG 连线层 */
#svg-layer {{
  position: absolute; top: 0; left: 0;
  width: 100%; height: 100%;
  pointer-events: none; z-index: 0;
}}
#svg-layer path {{
  fill: none; stroke-width: 1.5; opacity: 0.35;
  transition: opacity 0.2s, stroke-width 0.2s;
}}
#svg-layer path.highlight {{
  opacity: 0.9; stroke-width: 3;
}}
#svg-layer path.pre-link {{ stroke: #e8756d; }}
#svg-layer path.sub-link {{ stroke: #1ABC9C; }}

/* tooltip */
#tooltip {{
  display: none; position: fixed; z-index: 100;
  background: rgba(0,0,0,0.85); color: white; padding: 8px 12px;
  border-radius: 6px; font-size: 12px; max-width: 320px;
  pointer-events: none; line-height: 1.5;
}}

/* 图例 */
.legend {{
  display: flex; gap: 20px; justify-content: center;
  margin: 12px 0; font-size: 13px; color: #666;
}}
.legend-item {{ display: flex; align-items: center; gap: 4px; }}
.legend-dot {{
  display: inline-block; width: 12px; height: 12px; border-radius: 2px;
}}
</style>
</head>
<body>

<div class="header">
  <h1>{html_mod.escape(name)} - 课程知识图谱</h1>
  <div class="subtitle">三层梯状结构：前序课程 → 本课程章节 → 后序课程</div>
  <div class="actions">
    <a href="../csv/{csv_name}" download>下载 CSV 数据</a>
    <a href="../html/single/{_safe_name(name)}.html">查看力导向图</a>
    <a href="index.html">返回索引</a>
  </div>
  <div class="mode-switch">
    <button id="btnFocus" class="mode-btn active" onclick="setMode('focus')">聚焦模式</button>
    <button id="btnFull" class="mode-btn" onclick="setMode('full')">全部展示</button>
    <span class="mode-hint" id="modeHint">点击中间的章节，查看该章节的前序/后序关联</span>
  </div>
</div>

<div class="legend">
  <div class="legend-item"><span class="legend-dot" style="background:#e8756d;"></span> 前序课程/知识点</div>
  <div class="legend-item"><span class="legend-dot" style="background:#4A90D9;"></span> 本课程章节</div>
  <div class="legend-item"><span class="legend-dot" style="background:#1ABC9C;"></span> 后序课程/知识点</div>
  <div class="legend-item"><span class="legend-dot" style="background:#ffc107; border: 1px solid #e0a800;"></span> 相关度评分</div>
</div>

<div class="tier-container" id="tierContainer">
  <svg id="svg-layer"></svg>

  <div class="tier-column" id="col-pre">
    <div class="tier-label label-pre">前序课程</div>
    <div class="focus-empty-hint" id="preEmptyHint">← 点击中间的章节查看前序关联</div>
    {left_html}
  </div>

  <div class="tier-column" id="col-center">
    <div class="tier-label label-center">本课程章节</div>
    {mid_html}
  </div>

  <div class="tier-column" id="col-sub">
    <div class="tier-label label-sub">后序课程</div>
    <div class="focus-empty-hint" id="subEmptyHint">点击中间的章节查看后序关联 →</div>
    {right_html}
  </div>
</div>

<div id="tooltip"></div>

<script>
var linkData = {links_json};
var currentMode = 'focus';   // 'focus' or 'full'
var selectedChapterId = null;

// ==================== 模式切换 ====================

function setMode(mode) {{
  currentMode = mode;
  document.getElementById('btnFocus').classList.toggle('active', mode === 'focus');
  document.getElementById('btnFull').classList.toggle('active', mode === 'full');

  if (mode === 'full') {{
    document.getElementById('modeHint').textContent = '显示所有章节的前序/后序关联';
    selectedChapterId = null;
    showAll();
  }} else {{
    document.getElementById('modeHint').textContent = '点击中间的章节，查看该章节的前序/后序关联';
    if (selectedChapterId) {{
      focusOnChapter(selectedChapterId);
    }} else {{
      hideAllSides();
    }}
  }}
  setTimeout(drawLinks, 80);
}}

function showAll() {{
  // 取消所有 chapter 选中态
  document.querySelectorAll('.chapter-box').forEach(function(el) {{
    el.classList.remove('selected');
  }});
  // 显示所有 kp-item
  document.querySelectorAll('.kp-item').forEach(function(el) {{
    el.classList.remove('focus-hidden');
  }});
  document.querySelectorAll('.tier-course.pre-course, .tier-course.sub-course').forEach(function(el) {{
    el.classList.remove('focus-hidden');
  }});
  document.querySelectorAll('.sub-chapter').forEach(function(el) {{
    el.classList.remove('focus-hidden');
  }});
  document.getElementById('preEmptyHint').style.display = 'none';
  document.getElementById('subEmptyHint').style.display = 'none';
}}

function hideAllSides() {{
  // 隐藏所有左右列内容
  document.querySelectorAll('#col-pre .kp-item, #col-sub .kp-item').forEach(function(el) {{
    el.classList.add('focus-hidden');
  }});
  document.querySelectorAll('#col-pre .tier-course, #col-sub .tier-course').forEach(function(el) {{
    el.classList.add('focus-hidden');
  }});
  document.querySelectorAll('#col-pre .sub-chapter, #col-sub .sub-chapter').forEach(function(el) {{
    el.classList.add('focus-hidden');
  }});
  document.querySelectorAll('.chapter-box').forEach(function(el) {{
    el.classList.remove('selected');
  }});
  document.getElementById('preEmptyHint').style.display = 'block';
  document.getElementById('subEmptyHint').style.display = 'block';
}}

function focusOnChapter(chId) {{
  // 先全部隐藏
  document.querySelectorAll('#col-pre .kp-item, #col-sub .kp-item').forEach(function(el) {{
    el.classList.add('focus-hidden');
  }});
  document.querySelectorAll('#col-pre .sub-chapter, #col-sub .sub-chapter').forEach(function(el) {{
    el.classList.add('focus-hidden');
  }});

  // 选中态
  document.querySelectorAll('.chapter-box').forEach(function(el) {{
    el.classList.toggle('selected', el.id === chId);
  }});

  // 显示与该章节关联的 kp-item
  var hasPreVisible = false;
  var hasSubVisible = false;
  document.querySelectorAll('#col-pre .kp-item').forEach(function(el) {{
    var linked = (el.getAttribute('data-linked-chapters') || '').split(' ');
    if (linked.indexOf(chId) >= 0) {{
      el.classList.remove('focus-hidden');
      // 显示其 sub-chapter（前一个兄弟节点如果是 sub-chapter）
      var prev = el.previousElementSibling;
      if (prev && prev.classList.contains('sub-chapter')) prev.classList.remove('focus-hidden');
      hasPreVisible = true;
    }}
  }});
  document.querySelectorAll('#col-sub .kp-item').forEach(function(el) {{
    var linked = (el.getAttribute('data-linked-chapters') || '').split(' ');
    if (linked.indexOf(chId) >= 0) {{
      el.classList.remove('focus-hidden');
      var prev = el.previousElementSibling;
      if (prev && prev.classList.contains('sub-chapter')) prev.classList.remove('focus-hidden');
      hasSubVisible = true;
    }}
  }});

  // 显示/隐藏课程卡片（如果卡片下的所有 kp 都隐藏了，则隐藏整个卡片）
  document.querySelectorAll('#col-pre .tier-course').forEach(function(card) {{
    var visibleKps = card.querySelectorAll('.kp-item:not(.focus-hidden)');
    card.classList.toggle('focus-hidden', visibleKps.length === 0);
  }});
  document.querySelectorAll('#col-sub .tier-course').forEach(function(card) {{
    var visibleKps = card.querySelectorAll('.kp-item:not(.focus-hidden)');
    card.classList.toggle('focus-hidden', visibleKps.length === 0);
  }});

  document.getElementById('preEmptyHint').style.display = hasPreVisible ? 'none' : 'block';
  document.getElementById('subEmptyHint').style.display = hasSubVisible ? 'none' : 'block';
}}

// ==================== 章节点击 ====================

function onChapterClick(el) {{
  var box = el.parentElement;
  var chId = box.id;

  if (currentMode === 'focus') {{
    // 聚焦模式：点击切换选中章节
    if (selectedChapterId === chId) {{
      // 再次点击取消选中
      selectedChapterId = null;
      hideAllSides();
    }} else {{
      selectedChapterId = chId;
      focusOnChapter(chId);
    }}
    setTimeout(drawLinks, 80);
  }}

  // 两种模式都支持展开/收起知识点
  var kps = el.nextElementSibling;
  var icon = el.querySelector('.toggle-icon');
  if (kps.style.display === 'none') {{
    kps.style.display = 'block';
    icon.classList.add('open');
  }} else {{
    kps.style.display = 'none';
    icon.classList.remove('open');
  }}
  setTimeout(drawLinks, 80);
}}

// ==================== 连线绘制 ====================

function drawLinks() {{
  var svg = document.getElementById('svg-layer');
  var container = document.getElementById('tierContainer');
  var rect = container.getBoundingClientRect();

  svg.setAttribute('width', container.scrollWidth);
  svg.setAttribute('height', container.scrollHeight);
  svg.style.width = container.scrollWidth + 'px';
  svg.style.height = container.scrollHeight + 'px';

  var paths = '';
  linkData.forEach(function(link, idx) {{
    var fromEl = document.getElementById(link.from);
    var toEl = document.getElementById(link.to);
    if (!fromEl || !toEl) return;
    // 在聚焦模式下，隐藏的元素不画线
    if (fromEl.classList.contains('focus-hidden') || toEl.classList.contains('focus-hidden')) return;
    if (fromEl.offsetParent === null || toEl.offsetParent === null) return;

    var fromRect = fromEl.getBoundingClientRect();
    var toRect = toEl.getBoundingClientRect();

    var x1 = fromRect.right - rect.left;
    var y1 = fromRect.top + fromRect.height / 2 - rect.top;
    var x2 = toRect.left - rect.left;
    var y2 = toRect.top + toRect.height / 2 - rect.top;

    var cx1 = x1 + (x2 - x1) * 0.4;
    var cx2 = x1 + (x2 - x1) * 0.6;
    var cls = link.direction === 'pre' ? 'pre-link' : 'sub-link';

    // 隐形宽 path 用于 hover 检测
    paths += '<path class="' + cls + '" data-idx="' + idx + '" '
           + 'd="M' + x1 + ',' + y1 + ' C' + cx1 + ',' + y1 + ' ' + cx2 + ',' + y2 + ' ' + x2 + ',' + y2 + '" '
           + 'style="pointer-events:stroke; stroke-width: 8; opacity: 0;" />';
    // 可见 path
    paths += '<path class="' + cls + '" data-idx="' + idx + '" '
           + 'd="M' + x1 + ',' + y1 + ' C' + cx1 + ',' + y1 + ' ' + cx2 + ',' + y2 + ' ' + x2 + ',' + y2 + '" />';
  }});
  svg.innerHTML = paths;

  // 绑定 hover
  svg.querySelectorAll('path').forEach(function(p) {{
    p.addEventListener('mouseenter', function(e) {{
      var idx = parseInt(this.getAttribute('data-idx'));
      highlightLink(idx, true);
      showTooltip(e, idx);
    }});
    p.addEventListener('mouseleave', function(e) {{
      var idx = parseInt(this.getAttribute('data-idx'));
      highlightLink(idx, false);
      hideTooltip();
    }});
    p.addEventListener('mousemove', moveTooltip);
  }});
}}

// ==================== 高亮 & Tooltip ====================

function highlightLink(idx, on) {{
  var link = linkData[idx];
  if (!link) return;
  document.querySelectorAll('#svg-layer path[data-idx="' + idx + '"]').forEach(function(p) {{
    if (on) p.classList.add('highlight'); else p.classList.remove('highlight');
  }});
  var fromEl = document.getElementById(link.from);
  var toEl = document.getElementById(link.to);
  if (fromEl) {{ if (on) fromEl.classList.add('highlight'); else fromEl.classList.remove('highlight'); }}
  if (toEl) {{ if (on) toEl.classList.add('highlight'); else toEl.classList.remove('highlight'); }}
}}

function showTooltip(e, idx) {{
  var link = linkData[idx];
  var tip = document.getElementById('tooltip');
  var dir = link.direction === 'pre' ? '前序' : '后序';
  tip.innerHTML = '<b>' + dir + '关联</b><br>'
    + '课程: ' + link.course + '<br>'
    + '知识点: ' + link.kp + '<br>'
    + '章节: ' + link.chapter + '<br>'
    + '相关度: <b>' + link.relevance + '/10</b><br>'
    + '原因: ' + link.reason;
  tip.style.display = 'block';
  moveTooltip(e);
}}

function moveTooltip(e) {{
  var tip = document.getElementById('tooltip');
  tip.style.left = (e.clientX + 12) + 'px';
  tip.style.top = (e.clientY + 12) + 'px';
}}

function hideTooltip() {{
  document.getElementById('tooltip').style.display = 'none';
}}

// ==================== 节点 hover 高亮 ====================

document.querySelectorAll('.kp-item').forEach(function(el) {{
  el.addEventListener('mouseenter', function() {{
    var id = this.id;
    linkData.forEach(function(link, idx) {{
      if (link.from === id || link.to === id) highlightLink(idx, true);
    }});
  }});
  el.addEventListener('mouseleave', function() {{
    var id = this.id;
    linkData.forEach(function(link, idx) {{
      if (link.from === id || link.to === id) highlightLink(idx, false);
    }});
  }});
}});

document.querySelectorAll('.chapter-box').forEach(function(el) {{
  el.addEventListener('mouseenter', function() {{
    var id = this.id;
    linkData.forEach(function(link, idx) {{
      if (link.from === id || link.to === id) highlightLink(idx, true);
    }});
  }});
  el.addEventListener('mouseleave', function() {{
    var id = this.id;
    linkData.forEach(function(link, idx) {{
      if (link.from === id || link.to === id) highlightLink(idx, false);
    }});
  }});
}});

// ==================== 初始化 ====================

window.addEventListener('load', function() {{
  // 默认聚焦模式：左右列先隐藏
  hideAllSides();
  setTimeout(drawLinks, 100);
}});
window.addEventListener('resize', drawLinks);
</script>
</body>
</html>"""

    safe = _safe_name(name)
    out_path = os.path.join(output_dir, f"{safe}.html")
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(page_html)


def build_tiered_index(courses: list[dict], output_dir: str):
    """生成梯状视图的索引页。"""
    rows = ""
    for i, c in enumerate(courses, 1):
        safe = _safe_name(c['name'])
        # 统计 AI 关联数
        ai_pre = sum(
            len(ch.get('ai_related_knowledge', {}).get('prerequisites', []))
            for ch in c.get('chapters', [])
        )
        ai_sub = sum(
            len(ch.get('ai_related_knowledge', {}).get('subsequent', []))
            for ch in c.get('chapters', [])
        )
        rows += f"""
        <tr>
            <td>{i}</td>
            <td><a href="{safe}.html">{html_mod.escape(c['name'])}</a></td>
            <td>{c.get('credits', '-')}</td>
            <td>{len(c.get('chapters', []))}</td>
            <td>{ai_pre}</td>
            <td>{ai_sub}</td>
        </tr>"""

    index_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>课程知识图谱 - 梯状视图索引</title>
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
.links a {{ margin-right: 20px; font-size: 14px; padding: 6px 14px; background: #4A90D9; color: white; border-radius: 4px; }}
.links a:hover {{ background: #3a7bc8; color: white; }}
</style>
</head>
<body>
<h1>课程知识图谱 - 梯状视图</h1>
<p>共 {len(courses)} 门课程，点击查看三层梯状知识图谱</p>
<div class="links">
    <a href="../csv/all_relations.csv" download>下载全部关联 CSV</a>
    <a href="../html/index.html">返回力导向图索引</a>
</div>
<table>
<tr><th>序号</th><th>课程名称</th><th>学分</th><th>章节数</th><th>AI前序关联</th><th>AI后序关联</th></tr>
{rows}
</table>
</body>
</html>"""

    with open(os.path.join(output_dir, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(index_html)


def generate_tiered(courses_json: str, output_base: str):
    """主函数：生成梯状 HTML + CSV。"""
    with open(courses_json, 'r', encoding='utf-8') as f:
        courses = json.load(f)

    tiered_dir = os.path.join(output_base, 'tiered')
    csv_dir = os.path.join(output_base, 'csv')
    os.makedirs(tiered_dir, exist_ok=True)
    os.makedirs(csv_dir, exist_ok=True)

    # CSV
    generate_csv(courses, csv_dir)

    # 梯状 HTML
    for c in courses:
        build_tiered_html(c, courses, tiered_dir)

    build_tiered_index(courses, tiered_dir)

    print(f"  梯状视图已生成到 {tiered_dir}/，含 index.html 索引")


if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    generate_tiered(
        os.path.join(base, 'output', 'courses.json'),
        os.path.join(base, 'output'),
    )

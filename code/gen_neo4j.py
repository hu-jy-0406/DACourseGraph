"""从 courses.json 生成 Neo4j Cypher 导入脚本。"""

import json
import os


def escape_cypher(s: str) -> str:
    """转义 Cypher 字符串中的特殊字符。"""
    return s.replace('\\', '\\\\').replace("'", "\\'").replace('"', '\\"')


def generate_neo4j(courses_json: str, output_path: str):
    """生成 Cypher 导入脚本。"""
    with open(courses_json, 'r', encoding='utf-8') as f:
        courses = json.load(f)

    lines = []
    lines.append("// 课程知识图谱 Neo4j 导入脚本")
    lines.append("// 使用方法: 在 Neo4j Browser 中执行，或 cypher-shell < neo4j_import.cypher")
    lines.append("")

    # 创建约束和索引
    lines.append("// === 创建约束 ===")
    lines.append("CREATE CONSTRAINT IF NOT EXISTS FOR (c:Course) REQUIRE c.name IS UNIQUE;")
    lines.append("CREATE INDEX IF NOT EXISTS FOR (ch:Chapter) ON (ch.id);")
    lines.append("CREATE INDEX IF NOT EXISTS FOR (tu:TeachingUnit) ON (tu.id);")
    lines.append("CREATE INDEX IF NOT EXISTS FOR (kp:KnowledgePoint) ON (kp.id);")
    lines.append("")

    # 创建课程节点
    lines.append("// === 创建课程节点 ===")
    for c in courses:
        name = escape_cypher(c['name'])
        name_en = escape_cypher(c.get('name_en', ''))
        credits = escape_cypher(c.get('credits', ''))
        hours = escape_cypher(c.get('hours', ''))
        fname = escape_cypher(c.get('file_name', ''))
        lines.append(
            f"MERGE (c:Course {{name: '{name}'}}) "
            f"SET c.name_en = '{name_en}', c.credits = '{credits}', "
            f"c.hours = '{hours}', c.file_name = '{fname}';"
        )
    lines.append("")

    # 创建章节、教学单元、知识点节点及关系
    lines.append("// === 创建章节及知识点 ===")
    for c in courses:
        cname = escape_cypher(c['name'])
        for i, ch in enumerate(c.get('chapters', [])):
            ch_name = escape_cypher(ch.get('chapter', f'章节{i+1}'))
            ch_hours = escape_cypher(ch.get('hours', ''))
            ch_id = escape_cypher(f"{c['name']}::{ch.get('chapter', f'章节{i+1}')}")

            lines.append(
                f"MERGE (ch:Chapter {{id: '{ch_id}'}}) "
                f"SET ch.name = '{ch_name}', ch.hours = '{ch_hours}';"
            )
            lines.append(
                f"MATCH (c:Course {{name: '{cname}'}}), (ch:Chapter {{id: '{ch_id}'}}) "
                f"MERGE (c)-[:HAS_CHAPTER]->(ch);"
            )

            # 教学单元
            for j, unit in enumerate(ch.get('teaching_units', [])):
                tu_name = escape_cypher(unit)
                tu_id = escape_cypher(f"{c['name']}::{ch.get('chapter', '')}::tu::{unit}")
                lines.append(
                    f"MERGE (tu:TeachingUnit {{id: '{tu_id}'}}) "
                    f"SET tu.name = '{tu_name}';"
                )
                lines.append(
                    f"MATCH (ch:Chapter {{id: '{ch_id}'}}), (tu:TeachingUnit {{id: '{tu_id}'}}) "
                    f"MERGE (ch)-[:HAS_UNIT]->(tu);"
                )

            # 知识点
            for kp in ch.get('knowledge_points', []):
                kp_name = escape_cypher(kp)
                kp_id = escape_cypher(f"{c['name']}::{ch.get('chapter', '')}::kp::{kp}")
                lines.append(
                    f"MERGE (kp:KnowledgePoint {{id: '{kp_id}'}}) "
                    f"SET kp.name = '{kp_name}';"
                )
                lines.append(
                    f"MATCH (ch:Chapter {{id: '{ch_id}'}}), (kp:KnowledgePoint {{id: '{kp_id}'}}) "
                    f"MERGE (ch)-[:HAS_KNOWLEDGE_POINT]->(kp);"
                )

            # 先修知识点（使用 enriched 的 prior_knowledge_links）
            pk_links = ch.get('prior_knowledge_links', [])
            if pk_links:
                for pk_link in pk_links:
                    pk_text = pk_link['knowledge_point']
                    pk_name = escape_cypher(pk_text)
                    pk_id = escape_cypher(f"prior::{pk_text}")
                    lines.append(
                        f"MERGE (pk:KnowledgePoint {{id: '{pk_id}'}}) "
                        f"SET pk.name = '{pk_name}', pk.is_prior = true;"
                    )
                    lines.append(
                        f"MATCH (ch:Chapter {{id: '{ch_id}'}}), (pk:KnowledgePoint {{id: '{pk_id}'}}) "
                        f"MERGE (ch)-[:REQUIRES_PRIOR_KNOWLEDGE]->(pk);"
                    )
                    # 链接到先修课程的具体知识点
                    for lk in pk_link.get('linked_to', []):
                        src_kp_id = escape_cypher(
                            f"{lk['course']}::{lk['chapter']}::kp::{lk['knowledge_point']}"
                        )
                        lines.append(
                            f"MATCH (pk:KnowledgePoint {{id: '{pk_id}'}}), "
                            f"(src:KnowledgePoint {{id: '{src_kp_id}'}}) "
                            f"MERGE (pk)-[:DERIVED_FROM]->(src);"
                        )
            else:
                for pk in ch.get('prior_knowledge', []):
                    pk_name = escape_cypher(pk)
                    pk_id = escape_cypher(f"prior::{pk}")
                    lines.append(
                        f"MERGE (pk:KnowledgePoint {{id: '{pk_id}'}}) "
                        f"SET pk.name = '{pk_name}', pk.is_prior = true;"
                    )
                    lines.append(
                        f"MATCH (ch:Chapter {{id: '{ch_id}'}}), (pk:KnowledgePoint {{id: '{pk_id}'}}) "
                        f"MERGE (ch)-[:REQUIRES_PRIOR_KNOWLEDGE]->(pk);"
                    )

    # AI 发现的关联知识点
    lines.append("")
    lines.append("// === AI 发现的关联关系 ===")
    for c in courses:
        cname = escape_cypher(c['name'])
        for i, ch in enumerate(c.get('chapters', [])):
            ch_id = escape_cypher(f"{c['name']}::{ch.get('chapter', f'章节{i+1}')}")
            ai = ch.get('ai_related_knowledge', {})

            for item in ai.get('prerequisites', []):
                src_course = escape_cypher(item.get('course', ''))
                kp = escape_cypher(item.get('knowledge_point', ''))
                rel = item.get('relevance', 0)
                reason = escape_cypher(item.get('reason', ''))
                lines.append(
                    f"MATCH (ch:Chapter {{id: '{ch_id}'}}), "
                    f"(src:Course {{name: '{src_course}'}}) "
                    f"MERGE (src)-[:AI_PREREQUISITE {{knowledge_point: '{kp}', "
                    f"relevance: {rel}, reason: '{reason}'}}]->(ch);"
                )

            for item in ai.get('subsequent', []):
                dst_course = escape_cypher(item.get('course', ''))
                kp = escape_cypher(item.get('knowledge_point', ''))
                rel = item.get('relevance', 0)
                reason = escape_cypher(item.get('reason', ''))
                lines.append(
                    f"MATCH (ch:Chapter {{id: '{ch_id}'}}), "
                    f"(dst:Course {{name: '{dst_course}'}}) "
                    f"MERGE (ch)-[:AI_SUBSEQUENT {{knowledge_point: '{kp}', "
                    f"relevance: {rel}, reason: '{reason}'}}]->(dst);"
                )

    lines.append("")

    # 课程间关系
    lines.append("// === 课程间关系 ===")
    course_names = {c['name'] for c in courses}
    for c in courses:
        cname = escape_cypher(c['name'])
        for pre in c.get('prerequisite', []):
            if pre in course_names:
                lines.append(
                    f"MATCH (a:Course {{name: '{escape_cypher(pre)}'}}), "
                    f"(b:Course {{name: '{cname}'}}) "
                    f"MERGE (a)-[:PREREQUISITE]->(b);"
                )
        for sub in c.get('subsequent', []):
            if sub in course_names:
                lines.append(
                    f"MATCH (a:Course {{name: '{cname}'}}), "
                    f"(b:Course {{name: '{escape_cypher(sub)}'}}) "
                    f"MERGE (a)-[:SUBSEQUENT]->(b);"
                )
        for rel in c.get('related', []):
            if rel in course_names:
                lines.append(
                    f"MATCH (a:Course {{name: '{cname}'}}), "
                    f"(b:Course {{name: '{escape_cypher(rel)}'}}) "
                    f"MERGE (a)-[:RELATED_COURSE]->(b);"
                )

    lines.append("")
    lines.append(f"// 共处理 {len(courses)} 门课程")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"Neo4j Cypher 脚本已生成: {output_path}")


if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    generate_neo4j(
        os.path.join(base, 'output', 'courses.json'),
        os.path.join(base, 'output', 'neo4j_import.cypher'),
    )

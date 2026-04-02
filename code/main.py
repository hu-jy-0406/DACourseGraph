"""课程知识图谱生成主入口 - 一键运行全部流程。"""

import os

from parse_docx import parse_all
from enrich import enrich_and_save
from ai_enrich import ai_enrich_and_save
from gen_markdown import generate_markdown
from gen_html import generate_html
from gen_neo4j import generate_neo4j
from gen_tiered import generate_tiered


def main():
    # base = os.path.dirname(os.path.abspath(__file__))
    # base = "E:\spring2026\CourseGraph"
    base = "/Users/hujinyuan.11/Desktop/repos/CourseGraph"
    dagang_dir = os.path.join(base, 'dagang')
    output_dir = os.path.join(base, 'output')
    courses_json = os.path.join(output_dir, 'courses.json')

    print("=" * 60)
    print("课程知识图谱生成工具")
    print("=" * 60)

    # Step 1: 解析 docx
    print("\n[Step 1/7] 解析 docx 文件...")
    parse_all(dagang_dir, courses_json)

    # Step 2: 数据增强（补全关系 + 知识点关联）
    print("\n[Step 2/7] 数据增强...")
    enrich_and_save(courses_json, courses_json)

    # Step 3: AI 智能关联分析
    print("\n[Step 3/7] AI 智能关联分析...")
    print("  （需要设置 MIFY_API_KEY 环境变量）")
    if os.environ.get('MIFY_API_KEY'):
        ai_enrich_and_save(courses_json, courses_json)
    else:
        print("  [SKIP] 未设置 MIFY_API_KEY，跳过 AI 增强步骤")

    # Step 4: 生成 Markdown
    print("\n[Step 4/7] 生成 Markdown 文档...")
    generate_markdown(courses_json, os.path.join(output_dir, 'markdown'))

    # Step 5: 生成 HTML 可视化
    print("\n[Step 5/7] 生成 HTML 可视化...")
    generate_html(courses_json, os.path.join(output_dir, 'html'))

    # Step 6: 生成梯状视图 + CSV
    print("\n[Step 6/7] 生成梯状知识图谱视图 + CSV...")
    generate_tiered(courses_json, output_dir)

    # Step 7: 生成 Neo4j 导入脚本
    print("\n[Step 7/7] 生成 Neo4j Cypher 脚本...")
    generate_neo4j(courses_json, os.path.join(output_dir, 'neo4j_import.cypher'))

    print("\n" + "=" * 60)
    print("全部完成！输出目录结构:")
    print(f"  {output_dir}/")
    print(f"    courses.json          - 结构化 JSON 数据")
    print(f"    ai_cache.json         - AI 分析缓存（支持断点续跑）")
    print(f"    markdown/             - Markdown 文档（含 README.md 索引）")
    print(f"    html/index.html       - 可视化网页入口（力导向图）")
    print(f"    tiered/index.html     - 梯状视图入口（三层结构）")
    print(f"    csv/                  - CSV 数据导出")
    print(f"    neo4j_import.cypher   - Neo4j 导入脚本")
    print("=" * 60)


if __name__ == '__main__':
    main()

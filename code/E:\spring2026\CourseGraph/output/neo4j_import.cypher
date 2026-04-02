// 课程知识图谱 Neo4j 导入脚本
// 使用方法: 在 Neo4j Browser 中执行，或 cypher-shell < neo4j_import.cypher

// === 创建约束 ===
CREATE CONSTRAINT IF NOT EXISTS FOR (c:Course) REQUIRE c.name IS UNIQUE;
CREATE INDEX IF NOT EXISTS FOR (ch:Chapter) ON (ch.id);
CREATE INDEX IF NOT EXISTS FOR (tu:TeachingUnit) ON (tu.id);
CREATE INDEX IF NOT EXISTS FOR (kp:KnowledgePoint) ON (kp.id);

// === 创建课程节点 ===

// === 创建章节及知识点 ===

// === AI 发现的关联关系 ===

// === 课程间关系 ===

// 共处理 0 门课程
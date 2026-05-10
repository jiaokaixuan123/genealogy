-- 03_indexes_and_performance.sql
-- 目标：对比“查询某曾祖父的所有曾孙（四代查询）”在有无索引下的性能

-- 1) 姓名模糊查询索引（PostgreSQL 推荐 trigram）
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS idx_member_name_trgm
ON genealogy_member
USING gin (name gin_trgm_ops);

-- 2) 父/母节点到子节点索引
CREATE INDEX IF NOT EXISTS idx_member_father ON genealogy_member(father_id);
CREATE INDEX IF NOT EXISTS idx_member_mother ON genealogy_member(mother_id);

-- 3) 四代后代查询（输入 :root_id）
-- depth=1 子代, depth=2 孙代, depth=3 曾孙
WITH RECURSIVE descendants AS (
    SELECT id, 0 AS depth
    FROM genealogy_member
    WHERE id = :root_id

    UNION ALL

    SELECT c.id, d.depth + 1
    FROM descendants d
    JOIN genealogy_member c
      ON c.father_id = d.id OR c.mother_id = d.id
    WHERE d.depth < 3
)
SELECT id
FROM descendants
WHERE depth = 3;

-- 4) 无索引测试（仅测试环境执行）
-- DROP INDEX IF EXISTS idx_member_father;
-- DROP INDEX IF EXISTS idx_member_mother;
-- EXPLAIN (ANALYZE, BUFFERS)
-- WITH RECURSIVE descendants AS (
--     SELECT id, 0 AS depth FROM genealogy_member WHERE id = :root_id
--     UNION ALL
--     SELECT c.id, d.depth + 1
--     FROM descendants d
--     JOIN genealogy_member c ON c.father_id = d.id OR c.mother_id = d.id
--     WHERE d.depth < 3
-- )
-- SELECT id FROM descendants WHERE depth = 3;

-- 5) 建索引后测试
EXPLAIN (ANALYZE, BUFFERS)
WITH RECURSIVE descendants AS (
    SELECT id, 0 AS depth FROM genealogy_member WHERE id = :root_id
    UNION ALL
    SELECT c.id, d.depth + 1
    FROM descendants d
    JOIN genealogy_member c ON c.father_id = d.id OR c.mother_id = d.id
    WHERE d.depth < 3
)
SELECT id FROM descendants WHERE depth = 3;

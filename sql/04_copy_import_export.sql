-- 04_copy_import_export.sql
-- CSV 批量导入导出示例（PostgreSQL）

-- 1) 导入（服务器本地路径）
-- COPY genealogy_genealogy(id,title,surname,compiled_at,creator_id,created_at)
-- FROM 'G:/Code/Python/DataBase_course/exports/genealogies.csv'
-- WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

-- COPY genealogy_member(id,genealogy_id,name,gender,birth_year,death_year,bio,generation,father_id,mother_id,created_by_id,created_at)
-- FROM 'G:/Code/Python/DataBase_course/exports/members.csv'
-- WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

-- COPY genealogy_marriage(id,genealogy_id,spouse1_id,spouse2_id,marriage_year,divorced_year)
-- FROM 'G:/Code/Python/DataBase_course/exports/marriages.csv'
-- WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');


-- 2) psql 客户端导入（推荐）
-- \copy genealogy_genealogy(id,title,surname,compiled_at,creator_id,created_at)
-- FROM 'G:/Code/Python/DataBase_course/exports/genealogies.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

-- \copy genealogy_member(id,genealogy_id,name,gender,birth_year,death_year,bio,generation,father_id,mother_id,created_by_id,created_at)
-- FROM 'G:/Code/Python/DataBase_course/exports/members.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

-- \copy genealogy_marriage(id,genealogy_id,spouse1_id,spouse2_id,marriage_year,divorced_year)
-- FROM 'G:/Code/Python/DataBase_course/exports/marriages.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');


-- 3) 导出某分支备份（以 :root_member_id 为根）
-- \copy (
-- WITH RECURSIVE branch AS (
--     SELECT id, 0 AS depth, ARRAY[id] AS path
--     FROM genealogy_member
--     WHERE id = :root_member_id
--
--     UNION ALL
--
--     SELECT c.id, b.depth + 1, b.path || c.id
--     FROM branch b
--     JOIN genealogy_member c
--       ON c.father_id = b.id OR c.mother_id = b.id
--     WHERE NOT c.id = ANY(b.path)
-- )
-- SELECT m.*
-- FROM genealogy_member m
-- JOIN branch b ON b.id = m.id
-- ORDER BY b.depth, m.id
-- ) TO 'G:/Code/Python/DataBase_course/exports/branch_backup.csv'
-- WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

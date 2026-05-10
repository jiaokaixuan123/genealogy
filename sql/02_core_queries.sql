-- 02_core_queries.sql
-- 参数说明：
-- :genealogy_id 族谱ID
-- :member_id / :member_a / :member_b 成员ID

-- Q1. 给定一个成员ID，查询其配偶及所有子女（单SQL）
WITH spouse AS (
    SELECT
        CASE WHEN m.spouse1_id = :member_id THEN m.spouse2_id ELSE m.spouse1_id END AS related_id,
        'spouse'::text AS relation_type
    FROM genealogy_marriage m
    WHERE m.spouse1_id = :member_id OR m.spouse2_id = :member_id
),
children AS (
    SELECT c.id AS related_id, 'child'::text AS relation_type
    FROM genealogy_member c
    WHERE c.father_id = :member_id OR c.mother_id = :member_id
),
unioned AS (
    SELECT * FROM spouse
    UNION ALL
    SELECT * FROM children
)
SELECT u.relation_type, gm.id, gm.name, gm.gender, gm.birth_year, gm.death_year
FROM unioned u
JOIN genealogy_member gm ON gm.id = u.related_id
ORDER BY u.relation_type, gm.id;


-- Q2. Recursive CTE：输入成员A，向上追溯所有祖先
WITH RECURSIVE ancestors AS (
    SELECT
        m.id,
        m.name,
        m.father_id,
        m.mother_id,
        0 AS depth,
        ARRAY[m.id] AS path
    FROM genealogy_member m
    WHERE m.id = :member_id

    UNION ALL

    SELECT
        p.id,
        p.name,
        p.father_id,
        p.mother_id,
        a.depth + 1,
        a.path || p.id
    FROM ancestors a
    JOIN genealogy_member c ON c.id = a.id
    JOIN LATERAL (
        SELECT c.father_id AS parent_id WHERE c.father_id IS NOT NULL
        UNION ALL
        SELECT c.mother_id AS parent_id WHERE c.mother_id IS NOT NULL
    ) x ON TRUE
    JOIN genealogy_member p ON p.id = x.parent_id
    WHERE NOT p.id = ANY(a.path)
)
SELECT id, name, depth
FROM ancestors
ORDER BY depth, id;


-- Q3. 统计某个家族中平均寿命最长的一代人（辈分）
SELECT generation,
       AVG(death_year - birth_year) AS avg_lifespan
FROM genealogy_member
WHERE genealogy_id = :genealogy_id
  AND birth_year IS NOT NULL
  AND death_year IS NOT NULL
  AND death_year >= birth_year
GROUP BY generation
ORDER BY avg_lifespan DESC
LIMIT 1;


-- Q4. 查询所有年龄超过50岁且没有配偶的男性成员
SELECT m.id, m.name, m.birth_year,
       EXTRACT(YEAR FROM AGE(CURRENT_DATE, MAKE_DATE(m.birth_year, 1, 1)))::INT AS age
FROM genealogy_member m
WHERE m.gender = 'M'
  AND m.birth_year IS NOT NULL
  AND EXTRACT(YEAR FROM AGE(CURRENT_DATE, MAKE_DATE(m.birth_year, 1, 1))) > 50
  AND NOT EXISTS (
      SELECT 1
      FROM genealogy_marriage gm
      WHERE gm.spouse1_id = m.id OR gm.spouse2_id = m.id
  )
ORDER BY age DESC;


-- Q5. 找出出生年份早于该辈分平均出生年份的成员
WITH generation_avg AS (
    SELECT genealogy_id, generation, AVG(birth_year) AS avg_birth_year
    FROM genealogy_member
    WHERE birth_year IS NOT NULL
    GROUP BY genealogy_id, generation
)
SELECT m.id, m.name, m.generation, m.birth_year, ga.avg_birth_year
FROM genealogy_member m
JOIN generation_avg ga
  ON ga.genealogy_id = m.genealogy_id
 AND ga.generation = m.generation
WHERE m.genealogy_id = :genealogy_id
  AND m.birth_year IS NOT NULL
  AND m.birth_year < ga.avg_birth_year
ORDER BY m.generation, m.birth_year;

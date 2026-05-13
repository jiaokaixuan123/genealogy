from collections import OrderedDict

from django.db import connection
from django.db.models import Q

from .models import Genealogy


def accessible_genealogies(user):
    return (
        Genealogy.objects.filter(Q(creator=user) | Q(genealogycollaborator__user=user))
        .distinct()
        .order_by("-created_at")
    )


def descendant_rows(genealogy_id, root_member_id):
    sql = """
    WITH RECURSIVE edges AS (
        SELECT id AS child_id, father_id AS parent_id
        FROM genealogy_member
        WHERE genealogy_id = %s AND father_id IS NOT NULL

        UNION ALL

        SELECT id AS child_id, mother_id AS parent_id
        FROM genealogy_member
        WHERE genealogy_id = %s AND mother_id IS NOT NULL
    ),
    family_tree AS (
        SELECT
            m.id,
            m.name,
            m.gender,
            m.generation,
            0 AS depth,
            NULL::bigint AS parent_id,
            ARRAY[m.id] AS path
        FROM genealogy_member m
        WHERE m.genealogy_id = %s AND m.id = %s

        UNION ALL

        SELECT
            c.id,
            c.name,
            c.gender,
            c.generation,
            ft.depth + 1 AS depth,
            e.parent_id,
            ft.path || c.id
        FROM family_tree ft
        JOIN edges e ON e.parent_id = ft.id
        JOIN genealogy_member c ON c.id = e.child_id
        WHERE NOT c.id = ANY(ft.path)
    )
    SELECT id, name, gender, generation, depth, parent_id
    FROM family_tree
    ORDER BY depth, id;
    """

    with connection.cursor() as cursor:
        cursor.execute(sql, [genealogy_id, genealogy_id, genealogy_id, root_member_id])
        rows = cursor.fetchall()

    return [
        {
            "id": row[0],
            "name": row[1],
            "gender": row[2],
            "generation": row[3],
            "depth": row[4],
            "parent_id": row[5],
        }
        for row in rows
    ]


def ancestor_rows(genealogy_id, member_id):
    sql = """
    WITH RECURSIVE ancestors AS (
        SELECT
            m.id,
            m.name,
            m.gender,
            m.generation,
            0 AS depth,
            NULL::bigint AS child_id,
            NULL::text AS relation,
            ARRAY[m.id] AS path
        FROM genealogy_member m
        WHERE m.genealogy_id = %s AND m.id = %s

        UNION ALL

        SELECT
            p.id,
            p.name,
            p.gender,
            p.generation,
            a.depth + 1,
            a.id AS child_id,
            x.relation,
            a.path || p.id
        FROM ancestors a
        JOIN genealogy_member child ON child.id = a.id
        JOIN LATERAL (
            SELECT child.father_id AS parent_id, 'father'::text AS relation
            WHERE child.father_id IS NOT NULL
            UNION ALL
            SELECT child.mother_id AS parent_id, 'mother'::text AS relation
            WHERE child.mother_id IS NOT NULL
        ) x ON TRUE
        JOIN genealogy_member p ON p.id = x.parent_id
        WHERE NOT p.id = ANY(a.path)
    ),
    ranked AS (
        SELECT
            id,
            name,
            gender,
            generation,
            depth,
            child_id,
            relation,
            ROW_NUMBER() OVER (PARTITION BY id ORDER BY depth, child_id NULLS LAST) AS rn
        FROM ancestors
    )
    SELECT id, name, gender, generation, depth, child_id, relation
    FROM ranked
    WHERE rn = 1
    ORDER BY depth, id;
    """

    with connection.cursor() as cursor:
        cursor.execute(sql, [genealogy_id, member_id])
        rows = cursor.fetchall()

    return [
        {
            "id": row[0],
            "name": row[1],
            "gender": row[2],
            "generation": row[3],
            "depth": row[4],
            "child_id": row[5],
            "relation": row[6],
        }
        for row in rows
    ]


def kinship_path(genealogy_id, member_a_id, member_b_id, max_depth=64):
    blood_path = blood_kinship_path(genealogy_id, member_a_id, member_b_id)
    if blood_path:
        return blood_path

    direct_marriage_path = direct_marriage_kinship_path(genealogy_id, member_a_id, member_b_id)
    if direct_marriage_path:
        return direct_marriage_path

    return graph_kinship_path(genealogy_id, member_a_id, member_b_id, max_depth=max_depth)


def blood_kinship_path(genealogy_id, member_a_id, member_b_id):
    sql = """
    WITH RECURSIVE
    a_ancestors AS (
        SELECT id, ARRAY[id] AS path
        FROM genealogy_member
        WHERE genealogy_id = %s AND id = %s

        UNION ALL

        SELECT p.id, a.path || p.id
        FROM a_ancestors a
        JOIN genealogy_member child ON child.id = a.id
        JOIN LATERAL (
            SELECT child.father_id AS parent_id WHERE child.father_id IS NOT NULL
            UNION ALL
            SELECT child.mother_id AS parent_id WHERE child.mother_id IS NOT NULL
        ) x ON TRUE
        JOIN genealogy_member p ON p.id = x.parent_id
        WHERE NOT p.id = ANY(a.path)
    ),
    b_ancestors AS (
        SELECT id, ARRAY[id] AS path
        FROM genealogy_member
        WHERE genealogy_id = %s AND id = %s

        UNION ALL

        SELECT p.id, b.path || p.id
        FROM b_ancestors b
        JOIN genealogy_member child ON child.id = b.id
        JOIN LATERAL (
            SELECT child.father_id AS parent_id WHERE child.father_id IS NOT NULL
            UNION ALL
            SELECT child.mother_id AS parent_id WHERE child.mother_id IS NOT NULL
        ) x ON TRUE
        JOIN genealogy_member p ON p.id = x.parent_id
        WHERE NOT p.id = ANY(b.path)
    )
    SELECT a.path, b.path
    FROM a_ancestors a
    JOIN b_ancestors b ON b.id = a.id
    ORDER BY array_length(a.path, 1) + array_length(b.path, 1)
    LIMIT 1;
    """

    with connection.cursor() as cursor:
        cursor.execute(sql, [genealogy_id, member_a_id, genealogy_id, member_b_id])
        row = cursor.fetchone()

    if not row:
        return None

    a_path, b_path = row
    combined_path = list(a_path) + list(reversed(b_path[:-1]))
    return {
        "ids": combined_path,
        "relations": ["blood"] * max(len(combined_path) - 1, 0),
    }


def direct_marriage_kinship_path(genealogy_id, member_a_id, member_b_id):
    sql = """
    SELECT 1
    FROM genealogy_marriage
    WHERE genealogy_id = %s
      AND (
          (spouse1_id = %s AND spouse2_id = %s)
          OR
          (spouse1_id = %s AND spouse2_id = %s)
      )
    LIMIT 1;
    """

    with connection.cursor() as cursor:
        cursor.execute(sql, [genealogy_id, member_a_id, member_b_id, member_b_id, member_a_id])
        row = cursor.fetchone()

    if not row:
        return None

    return {
        "ids": [member_a_id, member_b_id],
        "relations": ["marriage"],
    }


def graph_kinship_path(genealogy_id, member_a_id, member_b_id, max_depth=64):
    sql = """
    WITH RECURSIVE edges AS (
        SELECT father_id AS src, id AS dst, 'parent-child'::text AS rel
        FROM genealogy_member
        WHERE genealogy_id = %s AND father_id IS NOT NULL

        UNION ALL
        SELECT id AS src, father_id AS dst, 'parent-child'::text AS rel
        FROM genealogy_member
        WHERE genealogy_id = %s AND father_id IS NOT NULL

        UNION ALL
        SELECT mother_id AS src, id AS dst, 'parent-child'::text AS rel
        FROM genealogy_member
        WHERE genealogy_id = %s AND mother_id IS NOT NULL

        UNION ALL
        SELECT id AS src, mother_id AS dst, 'parent-child'::text AS rel
        FROM genealogy_member
        WHERE genealogy_id = %s AND mother_id IS NOT NULL

        UNION ALL
        SELECT spouse1_id AS src, spouse2_id AS dst, 'marriage'::text AS rel
        FROM genealogy_marriage
        WHERE genealogy_id = %s

        UNION ALL
        SELECT spouse2_id AS src, spouse1_id AS dst, 'marriage'::text AS rel
        FROM genealogy_marriage
        WHERE genealogy_id = %s
    ),
    search AS (
        SELECT
            %s::bigint AS node,
            ARRAY[%s::bigint] AS path,
            ARRAY[]::text[] AS rel_path

        UNION ALL

        SELECT
            e.dst AS node,
            s.path || e.dst AS path,
            s.rel_path || e.rel AS rel_path
        FROM search s
        JOIN edges e ON e.src = s.node
        WHERE NOT e.dst = ANY(s.path)
          AND array_length(s.path, 1) < %s
    )
    SELECT path, rel_path
    FROM search
    WHERE node = %s
    ORDER BY array_length(path, 1)
    LIMIT 1;
    """

    params = [
        genealogy_id,
        genealogy_id,
        genealogy_id,
        genealogy_id,
        genealogy_id,
        genealogy_id,
        member_a_id,
        member_a_id,
        max_depth,
        member_b_id,
    ]

    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        row = cursor.fetchone()

    if not row:
        return None

    ids, relations = row
    return {
        "ids": ids,
        "relations": relations,
    }


def member_name_map(member_ids):
    if not member_ids:
        return {}

    placeholders = ",".join(["%s"] * len(member_ids))
    sql = f"SELECT id, name FROM genealogy_member WHERE id IN ({placeholders})"
    with connection.cursor() as cursor:
        cursor.execute(sql, member_ids)
        rows = cursor.fetchall()

    return {row[0]: row[1] for row in rows}


def lifespan_generation_stats(genealogy_id):
    sql = """
    SELECT generation,
           AVG(death_year - birth_year) AS avg_lifespan
    FROM genealogy_member
    WHERE genealogy_id = %s
      AND birth_year IS NOT NULL
      AND death_year IS NOT NULL
      AND death_year >= birth_year
    GROUP BY generation
    ORDER BY avg_lifespan DESC NULLS LAST
    LIMIT 1;
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [genealogy_id])
        row = cursor.fetchone()

    if not row:
        return None
    return {"generation": row[0], "avg_lifespan": round(float(row[1]), 2)}


def build_indent_text(rows, relation_field=None):
    lines = []
    for row in rows:
        depth = row["depth"]
        relation = ""
        if relation_field and row.get(relation_field):
            relation = f"[{row[relation_field]}] "
        lines.append(
            {
                "depth": depth,
                "text": f"{'  ' * depth}{relation}{row['id']} - {row['name']} (第{row['generation']}代)",
            }
        )
    return lines


def stringify_kinship_path(path_info):
    ids = path_info["ids"]
    rels = path_info["relations"]
    name_dict = member_name_map(ids)

    segments = []
    for index, member_id in enumerate(ids):
        label = f"{member_id}:{name_dict.get(member_id, 'Unknown')}"
        segments.append(label)
        if index < len(rels):
            segments.append(f"--{rels[index]}-->")

    return " ".join(segments)

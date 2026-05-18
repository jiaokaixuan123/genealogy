from collections import OrderedDict

from django.db import connection
from django.db.models import Q

from .models import Genealogy


def accessible_genealogies(user):
    if user.is_superuser:
        return Genealogy.objects.all().order_by("-created_at")
    return (
        Genealogy.objects.filter(Q(creator=user) | Q(genealogycollaborator__user=user))
        .distinct()
        .order_by("-created_at")
    )


def descendant_rows(genealogy_id, root_member_id, max_depth=3):
    sql = """
    WITH RECURSIVE edges AS (
        SELECT id AS child_id, father_id AS parent_id, 0::smallint AS parent_priority
        FROM genealogy_member
        WHERE genealogy_id = %s AND father_id IS NOT NULL

        UNION ALL

        SELECT id AS child_id, mother_id AS parent_id, 1::smallint AS parent_priority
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
            NULL::smallint AS parent_priority,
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
            e.parent_priority,
            ft.path || c.id
        FROM family_tree ft
        JOIN edges e ON e.parent_id = ft.id
        JOIN genealogy_member c ON c.id = e.child_id
        WHERE NOT c.id = ANY(ft.path)
          AND ft.depth + 1 <= %s
    ),
    ranked AS (
        SELECT
            id,
            name,
            gender,
            generation,
            depth,
            parent_id,
            parent_priority,
            ROW_NUMBER() OVER (
                PARTITION BY id
                ORDER BY depth, parent_priority NULLS LAST, parent_id NULLS LAST
            ) AS rn
        FROM family_tree
    )
    SELECT id, name, gender, generation, depth, parent_id,
           (EXISTS(
               SELECT 1 FROM genealogy_member ch
               WHERE ch.genealogy_id = %s
                 AND (ch.father_id = ranked.id OR ch.mother_id = ranked.id)
           )) AS has_children
    FROM ranked
    WHERE rn = 1
    ORDER BY depth, id;
    """

    with connection.cursor() as cursor:
        cursor.execute(sql, [genealogy_id, genealogy_id, genealogy_id, root_member_id, max_depth, genealogy_id])
        rows = cursor.fetchall()

    return [
        {
            "id": row[0],
            "name": row[1],
            "gender": row[2],
            "generation": row[3],
            "depth": row[4],
            "parent_id": row[5],
            "has_children": row[6],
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
    direct_family_path = direct_family_kinship_path(genealogy_id, member_a_id, member_b_id)
    if direct_family_path:
        return direct_family_path

    blood_path = blood_kinship_path(genealogy_id, member_a_id, member_b_id)
    if blood_path:
        return blood_path

    direct_marriage_path = direct_marriage_kinship_path(genealogy_id, member_a_id, member_b_id)
    if direct_marriage_path:
        return direct_marriage_path

    return graph_kinship_path(genealogy_id, member_a_id, member_b_id, max_depth=max_depth)


def direct_family_kinship_path(genealogy_id, member_a_id, member_b_id):
    members = member_detail_map([member_a_id, member_b_id])
    member_a = members.get(member_a_id)
    member_b = members.get(member_b_id)

    if not member_a or not member_b:
        return None

    if member_a["genealogy_id"] != genealogy_id or member_b["genealogy_id"] != genealogy_id:
        return None

    if member_a["father_id"] == member_b_id:
        return {"ids": [member_a_id, member_b_id], "relations": ["father"]}
    if member_a["mother_id"] == member_b_id:
        return {"ids": [member_a_id, member_b_id], "relations": ["mother"]}
    if member_b["father_id"] == member_a_id:
        return {"ids": [member_a_id, member_b_id], "relations": [child_relation_label(member_b)]}
    if member_b["mother_id"] == member_a_id:
        return {"ids": [member_a_id, member_b_id], "relations": [child_relation_label(member_b)]}

    direct_marriage_path = direct_marriage_kinship_path(genealogy_id, member_a_id, member_b_id)
    if direct_marriage_path:
        return direct_marriage_path

    shared_father = member_a["father_id"] and member_a["father_id"] == member_b["father_id"]
    shared_mother = member_a["mother_id"] and member_a["mother_id"] == member_b["mother_id"]
    if shared_father or shared_mother:
        return {"ids": [member_a_id, member_b_id], "relations": [sibling_relation_label(member_b)]}

    return None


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


def member_detail_map(member_ids):
    if not member_ids:
        return {}

    placeholders = ",".join(["%s"] * len(member_ids))
    sql = f"""
    SELECT id, genealogy_id, name, gender, generation, father_id, mother_id
    FROM genealogy_member
    WHERE id IN ({placeholders})
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, member_ids)
        rows = cursor.fetchall()

    return {
        row[0]: {
            "id": row[0],
            "genealogy_id": row[1],
            "name": row[2],
            "gender": row[3],
            "generation": row[4],
            "father_id": row[5],
            "mother_id": row[6],
        }
        for row in rows
    }


def marriage_pair_set(member_ids):
    if not member_ids:
        return set()

    placeholders = ",".join(["%s"] * len(member_ids))
    sql = f"""
    SELECT spouse1_id, spouse2_id
    FROM genealogy_marriage
    WHERE spouse1_id IN ({placeholders}) AND spouse2_id IN ({placeholders})
    """
    params = member_ids + member_ids
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        rows = cursor.fetchall()

    pairs = set()
    for spouse1_id, spouse2_id in rows:
        pairs.add((spouse1_id, spouse2_id))
        pairs.add((spouse2_id, spouse1_id))
    return pairs


def child_relation_label(member):
    return "daughter" if member["gender"] == "F" else "son"


def sibling_relation_label(member):
    if member["gender"] == "M":
        return "brother"
    if member["gender"] == "F":
        return "sister"
    return "sibling"


def relation_label_between(from_member, to_member, marriage_pairs):
    if from_member["father_id"] == to_member["id"]:
        return "父亲"
    if from_member["mother_id"] == to_member["id"]:
        return "母亲"
    if to_member["father_id"] == from_member["id"] or to_member["mother_id"] == from_member["id"]:
        return "女儿" if to_member["gender"] == "F" else "儿子"
    if (from_member["id"], to_member["id"]) in marriage_pairs:
        return "配偶"

    shared_father = from_member["father_id"] and from_member["father_id"] == to_member["father_id"]
    shared_mother = from_member["mother_id"] and from_member["mother_id"] == to_member["mother_id"]
    if shared_father or shared_mother:
        if to_member["gender"] == "M":
            return "兄弟"
        if to_member["gender"] == "F":
            return "姐妹"
        return "兄弟姐妹"

    return "亲缘"


def relation_type_label(relation):
    return {
        "father": "父亲",
        "mother": "母亲",
        "son": "儿子",
        "daughter": "女儿",
        "brother": "兄弟",
        "sister": "姐妹",
        "sibling": "兄弟姐妹",
        "marriage": "配偶",
        "blood": "血缘",
        "parent-child": "亲子",
    }.get(relation, relation)


def build_kinship_graph(path_info):
    ids = path_info["ids"]
    relation_hints = path_info.get("relations", [])
    members = member_detail_map(ids)
    marriage_pairs = marriage_pair_set(ids)

    nodes = [
        {
            "id": member_id,
            "name": members.get(member_id, {}).get("name", "Unknown"),
            "gender": members.get(member_id, {}).get("gender", "U"),
            "generation": members.get(member_id, {}).get("generation"),
        }
        for member_id in ids
    ]

    edges = []
    for index in range(len(ids) - 1):
        from_member = members.get(ids[index])
        to_member = members.get(ids[index + 1])
        if from_member and to_member:
            label = relation_label_between(from_member, to_member, marriage_pairs)
        else:
            label = relation_type_label(relation_hints[index] if index < len(relation_hints) else "亲缘")

        edges.append(
            {
                "from": ids[index],
                "to": ids[index + 1],
                "label": label,
            }
        )

    steps = []
    for index, node in enumerate(nodes):
        steps.append(
            {
                "node": node,
                "edge": edges[index] if index < len(edges) else None,
            }
        )

    return {
        "nodes": nodes,
        "edges": edges,
        "steps": steps,
        "summary": " -> ".join(
            f"{edge['from']} --{edge['label']}--> {edge['to']}" for edge in edges
        ),
    }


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
    graph = build_kinship_graph(path_info)
    if not graph["nodes"]:
        return ""

    segments = []
    for index, node in enumerate(graph["nodes"]):
        segments.append(f"{node['id']}:{node['name']}")
        if index < len(graph["edges"]):
            segments.append(f"--{graph['edges'][index]['label']}-->")

    return " ".join(segments)

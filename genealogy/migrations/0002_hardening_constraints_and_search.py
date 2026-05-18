from django.db import migrations, models
from django.db.models import F, Q


def _create_postgres_objects(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    sql_statements = [
        "CREATE EXTENSION IF NOT EXISTS pg_trgm;",
        """
        CREATE INDEX IF NOT EXISTS idx_member_name_trgm
        ON genealogy_member USING gin (name gin_trgm_ops);
        """,
        """
        CREATE OR REPLACE FUNCTION fn_check_member_integrity_guard()
        RETURNS TRIGGER AS $$
        DECLARE
            v_parent_id BIGINT;
            v_parent_label TEXT;
            v_parent_genealogy BIGINT;
            v_parent_birth INT;
            v_parent_generation INT;
            v_cycle_hit INT;
        BEGIN
            IF NEW.generation IS NOT NULL AND NEW.generation < 1 THEN
                RAISE EXCEPTION 'generation must be >= 1';
            END IF;

            FOR v_parent_id, v_parent_label IN
                SELECT NEW.father_id, 'father'
                UNION ALL
                SELECT NEW.mother_id, 'mother'
            LOOP
                IF v_parent_id IS NULL THEN
                    CONTINUE;
                END IF;

                SELECT genealogy_id, birth_year, generation
                INTO v_parent_genealogy, v_parent_birth, v_parent_generation
                FROM genealogy_member
                WHERE id = v_parent_id;

                IF v_parent_genealogy IS NULL THEN
                    RAISE EXCEPTION '% does not exist', v_parent_label;
                END IF;

                IF v_parent_genealogy <> NEW.genealogy_id THEN
                    RAISE EXCEPTION '% must be in same genealogy', v_parent_label;
                END IF;

                IF NEW.birth_year IS NOT NULL AND v_parent_birth IS NOT NULL AND v_parent_birth >= NEW.birth_year THEN
                    RAISE EXCEPTION '% birth year must be earlier than child birth year', v_parent_label;
                END IF;

                IF NEW.generation IS NOT NULL AND v_parent_generation IS NOT NULL AND v_parent_generation >= NEW.generation THEN
                    RAISE EXCEPTION '% generation must be earlier than child generation', v_parent_label;
                END IF;

                IF NEW.id IS NOT NULL THEN
                    WITH RECURSIVE ancestors AS (
                        SELECT v_parent_id AS node_id, ARRAY[v_parent_id] AS path

                        UNION ALL

                        SELECT rel.parent_id AS node_id, a.path || rel.parent_id
                        FROM ancestors a
                        JOIN genealogy_member m ON m.id = a.node_id
                        JOIN LATERAL (
                            SELECT m.father_id AS parent_id WHERE m.father_id IS NOT NULL
                            UNION ALL
                            SELECT m.mother_id AS parent_id WHERE m.mother_id IS NOT NULL
                        ) rel ON TRUE
                        WHERE NOT rel.parent_id = ANY(a.path)
                    )
                    SELECT 1 INTO v_cycle_hit
                    FROM ancestors
                    WHERE node_id = NEW.id
                    LIMIT 1;

                    IF v_cycle_hit = 1 THEN
                        RAISE EXCEPTION '% relationship would create ancestor cycle', v_parent_label;
                    END IF;
                END IF;
            END LOOP;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """,
        """
        DROP TRIGGER IF EXISTS trg_check_member_integrity_guard ON genealogy_member;
        CREATE TRIGGER trg_check_member_integrity_guard
        BEFORE INSERT OR UPDATE ON genealogy_member
        FOR EACH ROW EXECUTE FUNCTION fn_check_member_integrity_guard();
        """,
        """
        CREATE OR REPLACE FUNCTION fn_check_marriage_integrity_guard()
        RETURNS TRIGGER AS $$
        DECLARE
            v_g1 BIGINT;
            v_g2 BIGINT;
            v_dup INT;
        BEGIN
            SELECT genealogy_id INTO v_g1 FROM genealogy_member WHERE id = NEW.spouse1_id;
            SELECT genealogy_id INTO v_g2 FROM genealogy_member WHERE id = NEW.spouse2_id;

            IF v_g1 IS NULL OR v_g2 IS NULL THEN
                RAISE EXCEPTION 'spouses must exist';
            END IF;

            IF v_g1 <> NEW.genealogy_id OR v_g2 <> NEW.genealogy_id THEN
                RAISE EXCEPTION 'spouses must belong to current genealogy';
            END IF;

            IF NEW.marriage_year IS NOT NULL
               AND NEW.divorced_year IS NOT NULL
               AND NEW.divorced_year < NEW.marriage_year THEN
                RAISE EXCEPTION 'divorced year cannot be earlier than marriage year';
            END IF;

            SELECT 1 INTO v_dup
            FROM genealogy_marriage gm
            WHERE gm.genealogy_id = NEW.genealogy_id
              AND gm.id <> COALESCE(NEW.id, -1)
              AND (
                  (gm.spouse1_id = NEW.spouse1_id AND gm.spouse2_id = NEW.spouse2_id)
                  OR
                  (gm.spouse1_id = NEW.spouse2_id AND gm.spouse2_id = NEW.spouse1_id)
              )
            LIMIT 1;

            IF v_dup = 1 THEN
                RAISE EXCEPTION 'duplicate marriage pair (order-insensitive)';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """,
        """
        DROP TRIGGER IF EXISTS trg_check_marriage_integrity_guard ON genealogy_marriage;
        CREATE TRIGGER trg_check_marriage_integrity_guard
        BEFORE INSERT OR UPDATE ON genealogy_marriage
        FOR EACH ROW EXECUTE FUNCTION fn_check_marriage_integrity_guard();
        """,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_marriage_pair_unordered
        ON genealogy_marriage (
            LEAST(spouse1_id, spouse2_id),
            GREATEST(spouse1_id, spouse2_id)
        );
        """,
    ]

    with schema_editor.connection.cursor() as cursor:
        for statement in sql_statements:
            cursor.execute(statement)


def _drop_postgres_objects(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    sql_statements = [
        "DROP INDEX IF EXISTS uq_marriage_pair_unordered;",
        "DROP TRIGGER IF EXISTS trg_check_marriage_integrity_guard ON genealogy_marriage;",
        "DROP FUNCTION IF EXISTS fn_check_marriage_integrity_guard();",
        "DROP TRIGGER IF EXISTS trg_check_member_integrity_guard ON genealogy_member;",
        "DROP FUNCTION IF EXISTS fn_check_member_integrity_guard();",
        "DROP INDEX IF EXISTS idx_member_name_trgm;",
    ]

    with schema_editor.connection.cursor() as cursor:
        for statement in sql_statements:
            cursor.execute(statement)


class Migration(migrations.Migration):
    dependencies = [
        ("genealogy", "0001_initial"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="member",
            constraint=models.CheckConstraint(check=Q(generation__gte=1), name="ck_member_generation_positive"),
        ),
        migrations.AddConstraint(
            model_name="marriage",
            constraint=models.CheckConstraint(
                check=Q(marriage_year__isnull=True)
                | Q(divorced_year__isnull=True)
                | Q(divorced_year__gte=F("marriage_year")),
                name="ck_marriage_year_order",
            ),
        ),
        migrations.RunPython(_create_postgres_objects, _drop_postgres_objects),
    ]

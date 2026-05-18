from django.db import migrations


def _update_postgres_member_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    sql = """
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
        IF NEW.father_id IS NOT NULL
           AND NEW.mother_id IS NOT NULL
           AND NEW.father_id = NEW.mother_id THEN
            RAISE EXCEPTION 'father and mother cannot be the same person';
        END IF;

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
    """

    with schema_editor.connection.cursor() as cursor:
        cursor.execute(sql)


class Migration(migrations.Migration):
    dependencies = [
        ("genealogy", "0002_hardening_constraints_and_search"),
    ]

    operations = [
        migrations.RunPython(_update_postgres_member_trigger, migrations.RunPython.noop),
    ]

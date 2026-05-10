-- 01_schema_postgresql.sql
-- 核心业务表（与 Django auth_user 兼容）

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS genealogy_genealogy (
    id BIGSERIAL PRIMARY KEY,
    title VARCHAR(128) NOT NULL,
    surname VARCHAR(64) NOT NULL,
    compiled_at DATE NOT NULL,
    creator_id BIGINT NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS genealogy_genealogycollaborator (
    id BIGSERIAL PRIMARY KEY,
    genealogy_id BIGINT NOT NULL REFERENCES genealogy_genealogy(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
    invited_by_id BIGINT REFERENCES auth_user(id) ON DELETE SET NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'editor',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_genealogy_collaborator UNIQUE (genealogy_id, user_id)
);

CREATE TABLE IF NOT EXISTS genealogy_member (
    id BIGSERIAL PRIMARY KEY,
    genealogy_id BIGINT NOT NULL REFERENCES genealogy_genealogy(id) ON DELETE CASCADE,
    name VARCHAR(128) NOT NULL,
    gender CHAR(1) NOT NULL DEFAULT 'U' CHECK (gender IN ('M', 'F', 'U')),
    birth_year INT,
    death_year INT,
    bio TEXT NOT NULL DEFAULT '',
    generation INT NOT NULL DEFAULT 1 CHECK (generation >= 1),
    father_id BIGINT REFERENCES genealogy_member(id) ON DELETE SET NULL,
    mother_id BIGINT REFERENCES genealogy_member(id) ON DELETE SET NULL,
    created_by_id BIGINT REFERENCES auth_user(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_member_birth_death_order CHECK (
        birth_year IS NULL OR death_year IS NULL OR birth_year <= death_year
    ),
    CONSTRAINT ck_member_father_not_self CHECK (father_id IS NULL OR father_id <> id),
    CONSTRAINT ck_member_mother_not_self CHECK (mother_id IS NULL OR mother_id <> id)
);

CREATE TABLE IF NOT EXISTS genealogy_marriage (
    id BIGSERIAL PRIMARY KEY,
    genealogy_id BIGINT NOT NULL REFERENCES genealogy_genealogy(id) ON DELETE CASCADE,
    spouse1_id BIGINT NOT NULL REFERENCES genealogy_member(id) ON DELETE CASCADE,
    spouse2_id BIGINT NOT NULL REFERENCES genealogy_member(id) ON DELETE CASCADE,
    marriage_year INT,
    divorced_year INT,
    CONSTRAINT ck_spouse_not_self CHECK (spouse1_id <> spouse2_id),
    CONSTRAINT ck_marriage_year CHECK (marriage_year IS NULL OR divorced_year IS NULL OR marriage_year <= divorced_year),
    CONSTRAINT uq_marriage_pair UNIQUE (spouse1_id, spouse2_id)
);

-- 触发器：跨行约束（父母必须同族谱，且出生年早于子女）
CREATE OR REPLACE FUNCTION fn_check_member_parent_integrity()
RETURNS TRIGGER AS $$
DECLARE
    v_father_genealogy BIGINT;
    v_mother_genealogy BIGINT;
    v_father_birth INT;
    v_mother_birth INT;
BEGIN
    IF NEW.father_id IS NOT NULL THEN
        SELECT genealogy_id, birth_year
        INTO v_father_genealogy, v_father_birth
        FROM genealogy_member
        WHERE id = NEW.father_id;

        IF v_father_genealogy IS DISTINCT FROM NEW.genealogy_id THEN
            RAISE EXCEPTION 'father must be in same genealogy';
        END IF;

        IF NEW.birth_year IS NOT NULL AND v_father_birth IS NOT NULL AND v_father_birth >= NEW.birth_year THEN
            RAISE EXCEPTION 'father birth year must be earlier than child birth year';
        END IF;
    END IF;

    IF NEW.mother_id IS NOT NULL THEN
        SELECT genealogy_id, birth_year
        INTO v_mother_genealogy, v_mother_birth
        FROM genealogy_member
        WHERE id = NEW.mother_id;

        IF v_mother_genealogy IS DISTINCT FROM NEW.genealogy_id THEN
            RAISE EXCEPTION 'mother must be in same genealogy';
        END IF;

        IF NEW.birth_year IS NOT NULL AND v_mother_birth IS NOT NULL AND v_mother_birth >= NEW.birth_year THEN
            RAISE EXCEPTION 'mother birth year must be earlier than child birth year';
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_check_member_parent_integrity ON genealogy_member;
CREATE TRIGGER trg_check_member_parent_integrity
BEFORE INSERT OR UPDATE ON genealogy_member
FOR EACH ROW EXECUTE FUNCTION fn_check_member_parent_integrity();

-- 常用索引
CREATE INDEX IF NOT EXISTS idx_member_genealogy_name ON genealogy_member(genealogy_id, name);
CREATE INDEX IF NOT EXISTS idx_member_father ON genealogy_member(father_id);
CREATE INDEX IF NOT EXISTS idx_member_mother ON genealogy_member(mother_id);
CREATE INDEX IF NOT EXISTS idx_member_generation ON genealogy_member(genealogy_id, generation);
CREATE INDEX IF NOT EXISTS idx_marriage_spouse1 ON genealogy_marriage(spouse1_id);
CREATE INDEX IF NOT EXISTS idx_marriage_spouse2 ON genealogy_marriage(spouse2_id);

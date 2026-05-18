"""
Generate mock CSV data for the genealogy system.

Targets:
- 10 genealogies
- at least one genealogy with >= 50,000 members
- total members >= 100,000
- each genealogy has at least 30 generations
"""

from __future__ import annotations

import csv
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

RANDOM_SEED = 20260509
random.seed(RANDOM_SEED)

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "exports"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

GENEALOGY_SIZES = [50000, 7000, 7000, 6000, 6000, 5000, 5000, 5000, 5000, 4000]
assert sum(GENEALOGY_SIZES) == 100000
MAX_GENERATION = 30

SURNAMES = [
    "李", "王", "张", "刘", "陈", "杨", "黄", "赵", "吴", "周",
]

# 用于嫁入女性的姓氏池（排除当前族谱本姓）
OTHER_SURNAMES = [
    "林", "郑", "何", "马", "罗", "梁", "宋", "唐", "许", "邓",
    "冯", "韩", "曹", "曾", "彭", "萧", "蔡", "潘", "田", "董",
]

MALE_GIVEN = [
    "伟", "强", "磊", "军", "勇", "杰", "涛", "明", "超", "华",
    "刚", "辉", "鹏", "飞", "斌", "波", "宁", "龙", "浩", "凯",
]

FEMALE_GIVEN = [
    "芳", "娜", "敏", "静", "丽", "霞", "秀", "娟", "英", "华",
    "慧", "婷", "雪", "琳", "晶", "燕", "玲", "萍", "红", "梅",
]

GENERATION_MARKERS = [
    "安", "柏", "承", "德", "恩", "福", "贵", "和", "嘉", "康",
    "礼", "茂", "年", "庆", "仁", "寿", "泰", "文", "信", "义",
    "兆", "志", "宏", "坤", "荣", "善", "同", "贤", "元", "宗",
]


@dataclass
class MemberRow:
    id: int
    genealogy_id: int
    name: str
    gender: str
    birth_year: int | None
    death_year: int | None
    bio: str
    generation: int
    father_id: int | None
    mother_id: int | None
    created_by_id: int
    created_at: str


@dataclass
class MarriageRow:
    id: int
    genealogy_id: int
    spouse1_id: int
    spouse2_id: int
    marriage_year: int | None
    divorced_year: int | None


def random_name(surname: str, gender: str, generation: int, serial: int, is_married_in: bool = False) -> str:
    """生成两字或三字中文姓名。约30%为两字名，70%为三字名。允许重名。
    
    如果 is_married_in=True，则使用随机异姓（模拟嫁入/入赘）。
    """
    if is_married_in:
        surname = random.choice(OTHER_SURNAMES)
    
    pool = MALE_GIVEN if gender == "M" else FEMALE_GIVEN
    given = random.choice(pool)

    # 约30%概率生成两字名（姓+单字），70%生成三字名（姓+双字）
    if random.random() < 0.30:
        return f"{surname}{given}"
    else:
        # 三字名：姓 + 辈分字/随机字 + 名字
        marker = GENERATION_MARKERS[(generation - 1) % len(GENERATION_MARKERS)]
        # 嫁入的人不用辈分字
        if is_married_in or random.random() < 0.5:
            second = random.choice(pool)
            return f"{surname}{given}{second}"
        else:
            return f"{surname}{marker}{given}"


def maybe_death_year(birth_year: int) -> int | None:
    if random.random() < 0.12:
        return None
    lifespan = random.randint(48, 92)
    return birth_year + lifespan


def safe_birth_year(base_year: int, generation: int) -> int:
    return base_year + (generation - 1) * 26 + random.randint(-4, 4)


def generate_family(
    genealogy_id: int,
    surname: str,
    creator_id: int,
    size: int,
    member_id_start: int,
    marriage_id_start: int,
) -> tuple[list[MemberRow], list[MarriageRow], int, int]:
    members: list[MemberRow] = []
    marriages: list[MarriageRow] = []

    male_by_generation: dict[int, list[int]] = defaultdict(list)
    female_by_generation: dict[int, list[int]] = defaultdict(list)
    all_males: list[int] = []
    all_females: list[int] = []

    member_id = member_id_start
    marriage_id = marriage_id_start
    base_year = random.randint(1580, 1650)
    now = datetime(2026, 5, 1)

    marriage_pairs: set[tuple[int, int]] = set()

    def add_member(generation: int, gender: str, father_id: int | None, mother_id: int | None, birth_year: int | None = None, is_married_in: bool = False) -> int:
        nonlocal member_id
        byear = birth_year if birth_year is not None else safe_birth_year(base_year, generation)
        dyear = maybe_death_year(byear)
        created_at = (now - timedelta(days=random.randint(1, 1400))).isoformat(sep=" ")

        row = MemberRow(
            id=member_id,
            genealogy_id=genealogy_id,
            name=random_name(surname, gender, generation, member_id, is_married_in=is_married_in),
            gender=gender,
            birth_year=byear,
            death_year=dyear,
            bio=f"第{generation}代{surname}氏族人。",
            generation=generation,
            father_id=father_id,
            mother_id=mother_id,
            created_by_id=creator_id,
            created_at=created_at,
        )
        members.append(row)

        if gender == "M":
            male_by_generation[generation].append(member_id)
            all_males.append(member_id)
        else:
            female_by_generation[generation].append(member_id)
            all_females.append(member_id)

        member_id += 1
        return row.id

    def add_marriage(person_a: int, person_b: int, generation: int) -> None:
        nonlocal marriage_id
        if person_a == person_b:
            return
        spouse1, spouse2 = sorted((person_a, person_b))
        key = (spouse1, spouse2)
        if key in marriage_pairs:
            return

        marriage_pairs.add(key)
        year = safe_birth_year(base_year, generation) + random.randint(18, 35)
        marriages.append(
            MarriageRow(
                id=marriage_id,
                genealogy_id=genealogy_id,
                spouse1_id=spouse1,
                spouse2_id=spouse2,
                marriage_year=year,
                divorced_year=None,
            )
        )
        marriage_id += 1

    # Seed lineage ensuring at least 30 generations.
    founder_male = add_member(generation=1, gender="M", father_id=None, mother_id=None)
    founder_female = add_member(generation=1, gender="F", father_id=None, mother_id=None, is_married_in=True)
    add_marriage(founder_male, founder_female, generation=1)

    line_father = founder_male
    line_mother = founder_female

    for generation in range(2, MAX_GENERATION + 1):
        child_gender = "M" if generation % 2 == 0 else "F"
        child_birth = safe_birth_year(base_year, generation)
        child_id = add_member(
            generation=generation,
            gender=child_gender,
            father_id=line_father,
            mother_id=line_mother,
            birth_year=child_birth,
        )

        spouse_gender = "F" if child_gender == "M" else "M"
        spouse_id = add_member(
            generation=generation,
            gender=spouse_gender,
            father_id=None,
            mother_id=None,
            birth_year=child_birth + random.randint(-2, 2),
            is_married_in=True,
        )
        add_marriage(child_id, spouse_id, generation)

        if child_gender == "M":
            line_father, line_mother = child_id, spouse_id
        else:
            line_father, line_mother = spouse_id, child_id

    # Fill the rest with parent-child links.
    while len(members) < size:
        generation = random.choices(range(2, MAX_GENERATION + 1), weights=[g * g for g in range(2, MAX_GENERATION + 1)], k=1)[0]
        gender = "M" if random.random() < 0.52 else "F"

        father_candidates = male_by_generation[generation - 1] if male_by_generation[generation - 1] else all_males
        mother_candidates = female_by_generation[generation - 1] if female_by_generation[generation - 1] else all_females

        father_id = random.choice(father_candidates) if father_candidates else None
        mother_id = random.choice(mother_candidates) if mother_candidates else None

        # Keep parent relation always available.
        if father_id is None and mother_id is None:
            if all_males:
                father_id = random.choice(all_males)
            elif all_females:
                mother_id = random.choice(all_females)

        # Members without any parent in the clan are "married-in"
        is_married_in = (father_id is None and mother_id is None)

        new_member_id = add_member(generation=generation, gender=gender, father_id=father_id, mother_id=mother_id, is_married_in=is_married_in)

        # Partially generate marriages in adult generations.
        if generation >= 3 and random.random() < 0.15:
            if gender == "M" and all_females:
                add_marriage(new_member_id, random.choice(all_females), generation)
            elif gender == "F" and all_males:
                add_marriage(new_member_id, random.choice(all_males), generation)

    # Extra marriage pairing per generation for richer spouse data.
    for generation in range(2, MAX_GENERATION + 1):
        males = male_by_generation[generation][:]
        females = female_by_generation[generation][:]
        random.shuffle(males)
        random.shuffle(females)
        pair_count = int(min(len(males), len(females)) * 0.28)
        for idx in range(pair_count):
            add_marriage(males[idx], females[idx], generation)

    return members, marriages, member_id, marriage_id


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    users = []
    genealogies = []
    collaborators = []
    all_members: list[dict] = []
    all_marriages: list[dict] = []

    now_str = datetime(2026, 5, 1, 8, 0, 0).isoformat(sep=" ")

    # Create 20 users for creator/collaborator simulation.
    for user_id in range(1, 21):
        users.append(
            {
                "id": user_id,
                "password": "!",
                "last_login": "",
                "is_superuser": "false",
                "username": f"user{user_id}",
                "first_name": f"User{user_id}",
                "last_name": "Demo",
                "email": f"user{user_id}@example.com",
                "is_staff": "false",
                "is_active": "true",
                "date_joined": now_str,
            }
        )

    member_id_cursor = 1
    marriage_id_cursor = 1

    for idx, family_size in enumerate(GENEALOGY_SIZES, start=1):
        creator_id = (idx % 10) + 1
        surname = SURNAMES[idx - 1]

        genealogies.append(
            {
                "id": idx,
                "title": f"{surname}氏族谱",
                "surname": surname,
                "compiled_at": f"2026-0{(idx % 9) + 1}-01",
                "creator_id": creator_id,
                "created_at": now_str,
            }
        )

        members, marriages, member_id_cursor, marriage_id_cursor = generate_family(
            genealogy_id=idx,
            surname=surname,
            creator_id=creator_id,
            size=family_size,
            member_id_start=member_id_cursor,
            marriage_id_start=marriage_id_cursor,
        )

        all_members.extend([m.__dict__ for m in members])
        all_marriages.extend([mr.__dict__ for mr in marriages])

        # each genealogy invite 2 collaborators
        invite_user_a = ((idx + 3) % 20) + 1
        invite_user_b = ((idx + 7) % 20) + 1
        collaborators.extend(
            [
                {
                    "id": len(collaborators) + 1,
                    "genealogy_id": idx,
                    "user_id": invite_user_a,
                    "invited_by_id": creator_id,
                    "role": "editor",
                    "created_at": now_str,
                },
                {
                    "id": len(collaborators) + 2,
                    "genealogy_id": idx,
                    "user_id": invite_user_b,
                    "invited_by_id": creator_id,
                    "role": "editor",
                    "created_at": now_str,
                },
            ]
        )

    write_csv(
        OUTPUT_DIR / "auth_users.csv",
        [
            "id",
            "password",
            "last_login",
            "is_superuser",
            "username",
            "first_name",
            "last_name",
            "email",
            "is_staff",
            "is_active",
            "date_joined",
        ],
        users,
    )

    write_csv(
        OUTPUT_DIR / "genealogies.csv",
        ["id", "title", "surname", "compiled_at", "creator_id", "created_at"],
        genealogies,
    )

    write_csv(
        OUTPUT_DIR / "genealogy_collaborators.csv",
        ["id", "genealogy_id", "user_id", "invited_by_id", "role", "created_at"],
        collaborators,
    )

    write_csv(
        OUTPUT_DIR / "members.csv",
        [
            "id",
            "genealogy_id",
            "name",
            "gender",
            "birth_year",
            "death_year",
            "bio",
            "generation",
            "father_id",
            "mother_id",
            "created_by_id",
            "created_at",
        ],
        all_members,
    )

    write_csv(
        OUTPUT_DIR / "marriages.csv",
        ["id", "genealogy_id", "spouse1_id", "spouse2_id", "marriage_year", "divorced_year"],
        all_marriages,
    )

    print("Data generated:")
    print(f"  Users: {len(users)}")
    print(f"  Genealogies: {len(genealogies)}")
    print(f"  Collaborators: {len(collaborators)}")
    print(f"  Members: {len(all_members)}")
    print(f"  Marriages: {len(all_marriages)}")
    print(f"  Output dir: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

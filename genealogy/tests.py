import json

from django.contrib.auth.models import User
from django.test import Client
from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st
from hypothesis.extra.django import TestCase

from genealogy.models import Genealogy, Member
from genealogy.services import descendant_rows


class DescendantRowsDepthPropertyTest(TestCase):
    """
    Property 1: 深度限制正确性

    For any valid genealogy_id and root_member_id, calling
    descendant_rows(genealogy_id, root_member_id, max_depth=N) SHALL return
    only rows with depth values in the range [0, N].

    **Validates: Requirements 1.1, 1.2, 1.3**
    """

    def setUp(self):
        """Create a user and genealogy for use in all property tests."""
        self.user, _ = User.objects.get_or_create(
            username="testuser",
            defaults={"password": "testpass"},
        )
        self.genealogy = Genealogy.objects.create(
            title="Test Genealogy",
            surname="Test",
            compiled_at="2024-01-01",
            creator=self.user,
        )

    def _build_deep_tree(self, depth):
        """
        Build a linear chain tree of the given depth.
        Returns the root member. The tree has depth+1 members total
        (root at depth 0, last member at depth=depth).
        Uses bulk_create for speed — saves root first (needs PK for FK),
        then bulk-inserts the chain.
        """
        root = Member(
            genealogy=self.genealogy,
            name="Root",
            gender="M",
            generation=1,
            created_by=self.user,
        )
        root.save(skip_validation=True)

        # Build chain: each child references the previous as father.
        # We need sequential saves because each child needs the parent's PK.
        members = []
        current_parent = root
        for i in range(1, depth + 1):
            child = Member(
                genealogy=self.genealogy,
                name=f"Member_depth_{i}",
                gender="M",
                generation=i + 1,
                father=current_parent,
                created_by=self.user,
            )
            child.save(skip_validation=True)
            members.append(child)
            current_parent = child

        return root

    def _build_branching_tree(self, total_depth, branching_factor=2):
        """
        Build a branching tree with the given depth and branching factor.
        Uses bulk_create per level for speed.
        Returns the root member.
        """
        root = Member(
            genealogy=self.genealogy,
            name="Root",
            gender="M",
            generation=1,
            created_by=self.user,
        )
        root.save(skip_validation=True)

        # Build tree level by level using BFS with bulk_create
        current_level = [root]
        for level in range(1, total_depth + 1):
            children = []
            for parent in current_level:
                for b in range(branching_factor):
                    children.append(Member(
                        genealogy=self.genealogy,
                        name=f"L{level}_B{b}_{parent.id}",
                        gender="M" if b % 2 == 0 else "F",
                        generation=level + 1,
                        father=parent if parent.gender == "M" else None,
                        mother=parent if parent.gender == "F" else None,
                        created_by=self.user,
                    ))
            current_level = Member.objects.bulk_create(children)

        return root

    @given(max_depth=st.integers(min_value=1, max_value=5))
    @settings(
        max_examples=30,
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
        deadline=None,
    )
    def test_depth_constraint_linear_tree(self, max_depth):
        """
        Property test: for a linear tree deeper than max_depth,
        all returned rows must have 0 <= depth <= max_depth.

        **Validates: Requirements 1.1, 1.2, 1.3**
        """
        # Build a tree that is definitely deeper than max_depth
        tree_depth = max_depth + 3
        root = self._build_deep_tree(tree_depth)

        rows = descendant_rows(self.genealogy.id, root.id, max_depth=max_depth)

        # Property: all rows have depth in [0, max_depth]
        for row in rows:
            self.assertGreaterEqual(
                row["depth"], 0,
                f"Row depth {row['depth']} is negative"
            )
            self.assertLessEqual(
                row["depth"], max_depth,
                f"Row depth {row['depth']} exceeds max_depth {max_depth}"
            )

        # Also verify root is present (depth=0)
        self.assertTrue(
            any(row["depth"] == 0 for row in rows),
            "Root member (depth=0) should always be in the result"
        )

    @given(max_depth=st.integers(min_value=1, max_value=5))
    @settings(
        max_examples=20,
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
        deadline=None,
    )
    def test_depth_constraint_branching_tree(self, max_depth):
        """
        Property test: for a branching tree deeper than max_depth,
        all returned rows must have 0 <= depth <= max_depth.

        **Validates: Requirements 1.1, 1.2, 1.3**
        """
        # Build a branching tree deeper than max_depth
        tree_depth = max_depth + 2
        root = self._build_branching_tree(tree_depth, branching_factor=2)

        rows = descendant_rows(self.genealogy.id, root.id, max_depth=max_depth)

        # Property: all rows have depth in [0, max_depth]
        for row in rows:
            self.assertGreaterEqual(
                row["depth"], 0,
                f"Row depth {row['depth']} is negative"
            )
            self.assertLessEqual(
                row["depth"], max_depth,
                f"Row depth {row['depth']} exceeds max_depth {max_depth}"
            )


class SubtreeEndpointNonExistentMemberTest(TestCase):
    """
    Edge-case test: request with non-existent member_id returns 404.

    **Validates: Requirements 3.3**
    """

    def setUp(self):
        """Create a user and genealogy for testing."""
        self.password = "testpass123"
        self.user = User.objects.create_user(
            username="nonexist_testuser",
            password=self.password,
        )
        self.genealogy = Genealogy.objects.create(
            title="NonExist Test Genealogy",
            surname="NonExistTest",
            compiled_at="2024-01-01",
            creator=self.user,
        )

    def test_nonexistent_member_id_returns_404(self):
        """
        An authenticated user with access to a genealogy, making a request
        with a non-existent member_id, gets a 404 JSON response with an
        error message.

        **Validates: Requirements 3.3**
        """
        client = Client()
        client.login(username="nonexist_testuser", password=self.password)

        # Use a member_id that does not exist in this genealogy
        response = client.get(
            f"/genealogies/{self.genealogy.id}/tree/subtree/",
            {"member_id": 99999},
        )

        self.assertEqual(response.status_code, 404)
        data = json.loads(response.content)
        self.assertIn("error", data)
        self.assertTrue(len(data["error"]) > 0)


class SubtreePermissionEdgeCaseTest(TestCase):
    """
    Property 5: 权限控制

    For any unauthenticated user or user without access to the specified
    genealogy, requests to the subtree endpoint SHALL be rejected with HTTP 403
    or a redirect to the login page.

    **Validates: Requirements 3.4, 3.5**
    """

    def setUp(self):
        """Create test users, a genealogy owned by one user, and a member."""
        self.owner_password = "ownerpass123"
        self.owner = User.objects.create_user(
            username="perm_owner",
            password=self.owner_password,
        )
        self.other_user = User.objects.create_user(
            username="perm_other",
            password="otherpass123",
        )

        self.genealogy = Genealogy.objects.create(
            title="Private Genealogy",
            surname="PermTest",
            compiled_at="2024-01-01",
            creator=self.owner,
        )

        self.member = Member(
            genealogy=self.genealogy,
            name="TestMember",
            gender="M",
            generation=1,
            created_by=self.owner,
        )
        self.member.save(skip_validation=True)

    def _subtree_url(self):
        return f"/genealogies/{self.genealogy.id}/tree/subtree/"

    def test_unauthenticated_request_redirects_to_login(self):
        """
        An unauthenticated client requesting the subtree endpoint should
        receive a 302 redirect to the login page.

        **Validates: Requirements 3.4**
        """
        client = Client()
        response = client.get(
            self._subtree_url(),
            {"member_id": self.member.id},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.url)

    def test_user_without_access_is_rejected(self):
        """
        An authenticated user who is neither the creator nor a collaborator
        of the genealogy should be rejected (404 from get_object_or_404).

        **Validates: Requirements 3.5**
        """
        client = Client()
        client.login(username="perm_other", password="otherpass123")

        response = client.get(
            self._subtree_url(),
            {"member_id": self.member.id},
        )
        # The view uses _genealogy_for_user → get_object_or_404 which returns
        # 404 when the genealogy is not in the user's accessible set.
        self.assertIn(response.status_code, [403, 404])

    def test_owner_can_access_subtree(self):
        """
        The owner of the genealogy should successfully access the subtree endpoint.
        This confirms the permission check is selective, not blanket-blocking.

        **Validates: Requirements 3.4, 3.5**
        """
        client = Client()
        client.login(username="perm_owner", password=self.owner_password)

        response = client.get(
            self._subtree_url(),
            {"member_id": self.member.id},
        )
        self.assertEqual(response.status_code, 200)


class DescendantRowsGenealogyIsolationPropertyTest(TestCase):
    """
    Property 4: 后代归属正确性

    For any genealogy_id and root_member_id, all members returned by
    descendant_rows SHALL belong exclusively to the specified genealogy_id,
    with no members from other genealogies included.

    **Validates: Requirements 6.2**
    """

    def setUp(self):
        """Create a user and two genealogies for isolation testing."""
        self.user, _ = User.objects.get_or_create(
            username="isolation_testuser",
            defaults={"password": "testpass"},
        )

        self.genealogy_a = Genealogy.objects.create(
            title="Genealogy A",
            surname="FamilyA",
            compiled_at="2024-01-01",
            creator=self.user,
        )
        self.genealogy_b = Genealogy.objects.create(
            title="Genealogy B",
            surname="FamilyB",
            compiled_at="2024-01-01",
            creator=self.user,
        )

    def _build_tree_for_genealogy(self, genealogy, depth, branching_factor=2):
        """
        Build a branching tree in the specified genealogy using bulk_create.
        Returns the root member.
        """
        root = Member(
            genealogy=genealogy,
            name=f"{genealogy.surname}_Root",
            gender="M",
            generation=1,
            created_by=self.user,
        )
        root.save(skip_validation=True)

        current_level = [root]
        for level in range(1, depth + 1):
            children = []
            for parent in current_level:
                for b in range(branching_factor):
                    children.append(Member(
                        genealogy=genealogy,
                        name=f"{genealogy.surname}_L{level}_B{b}_{parent.id}",
                        gender="M" if b % 2 == 0 else "F",
                        generation=level + 1,
                        father=parent if parent.gender == "M" else None,
                        mother=parent if parent.gender == "F" else None,
                        created_by=self.user,
                    ))
            current_level = Member.objects.bulk_create(children)

        return root

    @given(
        depth_a=st.integers(min_value=1, max_value=4),
        depth_b=st.integers(min_value=1, max_value=4),
        max_depth=st.integers(min_value=1, max_value=5),
    )
    @settings(
        max_examples=30,
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
        deadline=None,
    )
    def test_descendant_rows_only_returns_members_from_specified_genealogy(
        self, depth_a, depth_b, max_depth
    ):
        """
        Property test: for two genealogies with independent trees, calling
        descendant_rows for genealogy A's root returns ONLY members that
        belong to genealogy A. No members from genealogy B should appear.

        Feature: tree-lazy-loading, Property 4: 后代归属正确性

        **Validates: Requirements 6.2**
        """
        # Build independent trees in each genealogy
        root_a = self._build_tree_for_genealogy(self.genealogy_a, depth_a)
        self._build_tree_for_genealogy(self.genealogy_b, depth_b)

        # Query descendants for genealogy A's root
        rows = descendant_rows(self.genealogy_a.id, root_a.id, max_depth=max_depth)

        # Collect all member IDs from genealogy B for comparison
        genealogy_b_member_ids = set(
            Member.objects.filter(genealogy=self.genealogy_b).values_list("id", flat=True)
        )

        # Property: every returned row's member belongs to genealogy A
        for row in rows:
            # Verify the member exists and belongs to genealogy A
            member = Member.objects.filter(id=row["id"]).first()
            self.assertIsNotNone(
                member,
                f"Row references member id={row['id']} which does not exist"
            )
            self.assertEqual(
                member.genealogy_id,
                self.genealogy_a.id,
                f"Member id={row['id']} belongs to genealogy_id={member.genealogy_id}, "
                f"expected genealogy_id={self.genealogy_a.id}"
            )

            # Also verify no member from genealogy B leaked in
            self.assertNotIn(
                row["id"],
                genealogy_b_member_ids,
                f"Member id={row['id']} from genealogy B leaked into genealogy A's results"
            )


class SubtreeEndpointExcludesRootPropertyTest(TestCase):
    """
    Property 3: 子树端点结果排除根节点

    For any valid member with descendants, the subtree API response SHALL NOT
    contain the requested member itself (all rows have depth > 0), and all
    rows SHALL have depth <= max_depth (10).

    **Validates: Requirements 3.1, 3.2**
    """

    def setUp(self):
        """Create a user, genealogy, and a tree structure for testing."""
        self.password = "testpass123"
        self.user, _ = User.objects.get_or_create(
            username="subtree_testuser",
            defaults={"password": "unusable"},
        )
        self.user.set_password(self.password)
        self.user.save()

        self.genealogy = Genealogy.objects.create(
            title="Subtree Test Genealogy",
            surname="SubtreeTest",
            compiled_at="2024-01-01",
            creator=self.user,
        )
        # Build a tree with depth 5, branching 2 (63 nodes — fast to create)
        # Enough to test the property without being excessive
        self.members = self._build_tree(depth=5, branching_factor=2)

    def _build_tree(self, depth, branching_factor=2):
        """
        Build a branching tree with the given depth using bulk_create per level.
        Returns a list of all members.
        """
        root = Member(
            genealogy=self.genealogy,
            name="Root",
            gender="M",
            generation=1,
            created_by=self.user,
        )
        root.save(skip_validation=True)

        all_members = [root]
        current_level = [root]

        for level in range(1, depth + 1):
            children = []
            for parent in current_level:
                for b in range(branching_factor):
                    children.append(Member(
                        genealogy=self.genealogy,
                        name=f"L{level}_B{b}_{parent.id}",
                        gender="M" if b % 2 == 0 else "F",
                        generation=level + 1,
                        father=parent if parent.gender == "M" else None,
                        mother=parent if parent.gender == "F" else None,
                        created_by=self.user,
                    ))
            created = Member.objects.bulk_create(children)
            all_members.extend(created)
            current_level = created

        return all_members

    @given(member_index=st.integers(min_value=0, max_value=20))
    @settings(
        max_examples=20,
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
        deadline=None,
    )
    def test_subtree_excludes_root_and_respects_depth_limit(self, member_index):
        """
        Property test: for any member in the tree, the subtree endpoint:
        1. Never returns the root member itself (all rows have depth > 0)
        2. All returned rows have depth <= 10

        **Validates: Requirements 3.1, 3.2**
        """
        # Pick a member from the tree using the generated index (wrap around)
        member = self.members[member_index % len(self.members)]

        client = Client()
        client.login(username="subtree_testuser", password=self.password)

        response = client.get(
            f"/genealogies/{self.genealogy.id}/tree/subtree/",
            {"member_id": member.id},
        )

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)
        rows = data["rows"]

        # Property 1: No row should have depth == 0 (root excluded)
        for row in rows:
            self.assertGreater(
                row["depth"], 0,
                f"Subtree response should not include the root member itself "
                f"(got depth=0 for member id={row['id']})"
            )

        # Property 2: All rows should have depth <= 10
        for row in rows:
            self.assertLessEqual(
                row["depth"], 10,
                f"Subtree response row has depth {row['depth']} which exceeds "
                f"max_depth=10 (member id={row['id']})"
            )


class DescendantRowsDedupPathTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="dedup_user", password="pass123456")
        self.genealogy = Genealogy.objects.create(
            title="DedupTest",
            surname="Li",
            compiled_at="2024-01-01",
            creator=self.user,
        )

    def test_descendant_rows_deduplicates_multi_parent_paths(self):
        root = Member(
            genealogy=self.genealogy,
            name="Root",
            gender="M",
            generation=1,
            created_by=self.user,
        )
        root.save(skip_validation=True)

        father = Member(
            genealogy=self.genealogy,
            name="Father",
            gender="M",
            generation=2,
            father=root,
            created_by=self.user,
        )
        father.save(skip_validation=True)

        mother = Member(
            genealogy=self.genealogy,
            name="Mother",
            gender="F",
            generation=2,
            father=root,
            created_by=self.user,
        )
        mother.save(skip_validation=True)

        child = Member(
            genealogy=self.genealogy,
            name="Child",
            gender="M",
            generation=3,
            father=father,
            mother=mother,
            created_by=self.user,
        )
        child.save(skip_validation=True)

        rows = descendant_rows(self.genealogy.id, root.id, max_depth=5)
        child_rows = [r for r in rows if r["id"] == child.id]

        self.assertEqual(len(child_rows), 1)
        self.assertEqual(child_rows[0]["depth"], 2)


class MemberSearchApiTest(TestCase):
    def setUp(self):
        self.password = "searchpass123"
        self.user = User.objects.create_user(username="search_user", password=self.password)
        self.genealogy = Genealogy.objects.create(
            title="SearchTest",
            surname="Zhang",
            compiled_at="2024-01-01",
            creator=self.user,
        )
        self.member_a = Member(
            genealogy=self.genealogy,
            name="张安伟",
            gender="M",
            generation=1,
            created_by=self.user,
        )
        self.member_a.save(skip_validation=True)

        self.member_b = Member(
            genealogy=self.genealogy,
            name="张安华",
            gender="F",
            generation=2,
            created_by=self.user,
        )
        self.member_b.save(skip_validation=True)

    def test_member_search_returns_labelled_results(self):
        client = Client()
        client.login(username="search_user", password=self.password)
        response = client.get(
            f"/genealogies/{self.genealogy.id}/members/search/",
            {"q": "张安"},
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)
        self.assertIn("results", data)
        ids = {item["id"] for item in data["results"]}
        self.assertIn(self.member_a.id, ids)
        self.assertIn(self.member_b.id, ids)


class MemberParentValidationTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="parent_rule_user", password="pass123456")
        self.genealogy = Genealogy.objects.create(
            title="ParentRule",
            surname="Wang",
            compiled_at="2024-01-01",
            creator=self.user,
        )
        self.parent = Member(
            genealogy=self.genealogy,
            name="OnlyParent",
            gender="M",
            generation=1,
            created_by=self.user,
        )
        self.parent.save(skip_validation=True)

    def test_father_and_mother_cannot_be_same_person(self):
        child = Member(
            genealogy=self.genealogy,
            name="Child",
            gender="F",
            generation=2,
            father=self.parent,
            mother=self.parent,
            created_by=self.user,
        )

        with self.assertRaisesMessage(Exception, "父母不能是同一人"):
            child.full_clean()

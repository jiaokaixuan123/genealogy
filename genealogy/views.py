import json

import re

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import GenealogyForm, InviteCollaboratorForm, MarriageForm, MemberForm, RegisterForm
from .models import Genealogy, GenealogyCollaborator, Marriage, Member
from .services import (
    accessible_genealogies,
    ancestor_rows,
    build_kinship_graph,
    descendant_rows,
    kinship_path,
    lifespan_generation_stats,
    stringify_kinship_path,
)


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("dashboard")
    else:
        form = RegisterForm()

    return render(request, "auth/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect("dashboard")

    return render(request, "auth/login.html", {"form": form})


def logout_view(request):
    logout(request)
    return redirect("login")


def _genealogy_for_user(user, genealogy_id, request=None):
    queryset = accessible_genealogies(user)
    genealogy = get_object_or_404(queryset, id=genealogy_id)
    if request is not None:
        request.session["current_genealogy_id"] = genealogy.id
    return genealogy


def _dashboard_selection(request):
    genealogies = accessible_genealogies(request.user)
    selected_genealogy = None

    requested_id = request.GET.get("genealogy_id")
    session_id = request.session.get("current_genealogy_id")

    for candidate_id in (requested_id, session_id):
        if candidate_id:
            selected_genealogy = genealogies.filter(id=candidate_id).first()
            if selected_genealogy:
                break

    if selected_genealogy is None and genealogies.exists():
        selected_genealogy = genealogies.first()

    if selected_genealogy:
        request.session["current_genealogy_id"] = selected_genealogy.id

    return genealogies, selected_genealogy


def _extract_member_id(raw_value):
    if raw_value in (None, ""):
        return None
    match = re.match(r"^#?(\d+)", str(raw_value).strip())
    if match:
        return int(match.group(1))
    return None


@login_required
def dashboard_view(request):
    genealogies, selected_genealogy = _dashboard_selection(request)
    member_stats = None
    lifespan_stat = None

    if selected_genealogy:
        members = selected_genealogy.members.all()
        total_count = members.count()
        male_count = members.filter(gender=Member.Gender.MALE).count()
        female_count = members.filter(gender=Member.Gender.FEMALE).count()

        male_ratio = round((male_count / total_count) * 100, 2) if total_count else 0
        female_ratio = round((female_count / total_count) * 100, 2) if total_count else 0

        member_stats = {
            "total": total_count,
            "male": male_count,
            "female": female_count,
            "male_ratio": male_ratio,
            "female_ratio": female_ratio,
        }
        lifespan_stat = lifespan_generation_stats(selected_genealogy.id)

    context = {
        "genealogies": genealogies,
        "selected_genealogy": selected_genealogy,
        "member_stats": member_stats,
        "lifespan_stat": lifespan_stat,
    }
    return render(request, "dashboard.html", context)


@login_required
def genealogy_list_view(request):
    genealogies = accessible_genealogies(request.user)
    return render(request, "genealogy/list.html", {"genealogies": genealogies})


@login_required
def genealogy_create_view(request):
    form = GenealogyForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        genealogy = form.save(commit=False)
        genealogy.creator = request.user
        genealogy.save()
        messages.success(request, "族谱创建成功。")
        return redirect("genealogy_list")

    return render(request, "genealogy/form.html", {"form": form, "is_edit": False})


@login_required
def genealogy_edit_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    if not request.user.is_superuser and genealogy.creator != request.user:
        return HttpResponseForbidden("只有创建者可以编辑族谱基本信息。")

    form = GenealogyForm(request.POST or None, instance=genealogy)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "族谱更新成功。")
        return redirect("genealogy_list")

    return render(request, "genealogy/form.html", {"form": form, "is_edit": True, "genealogy": genealogy})


@login_required
def genealogy_delete_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    if not request.user.is_superuser and genealogy.creator != request.user:
        return HttpResponseForbidden("只有创建者可以删除族谱。")

    if request.method == "POST":
        genealogy.delete()
        messages.success(request, "族谱已删除。")
        return redirect("genealogy_list")

    return render(request, "genealogy/delete_confirm.html", {"genealogy": genealogy})


@login_required
def genealogy_invite_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    if not request.user.is_superuser and genealogy.creator != request.user:
        return HttpResponseForbidden("只有创建者可以邀请协作者。")

    form = InviteCollaboratorForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        username = form.cleaned_data["username"].strip()
        user = User.objects.filter(username=username).first()
        if user is None:
            form.add_error("username", "用户不存在。")
        elif user == request.user:
            form.add_error("username", "不能邀请自己。")
        else:
            _, created = GenealogyCollaborator.objects.get_or_create(
                genealogy=genealogy,
                user=user,
                defaults={"invited_by": request.user, "role": "editor"},
            )
            if created:
                messages.success(request, f"已邀请用户 {username}。")
            else:
                messages.info(request, f"用户 {username} 已经在协作者列表。")
            return redirect("genealogy_invite", genealogy_id=genealogy.id)

    collaborators = GenealogyCollaborator.objects.filter(genealogy=genealogy).select_related("user", "invited_by")
    return render(
        request,
        "genealogy/invite.html",
        {
            "genealogy": genealogy,
            "form": form,
            "collaborators": collaborators,
        },
    )


@login_required
def member_list_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)

    keyword = request.GET.get("keyword", "").strip()
    members = genealogy.members.select_related("father", "mother").order_by("id")
    if keyword:
        members = members.filter(name__icontains=keyword)

    # 分页：每页10条
    paginator = Paginator(members, 10)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    marriages = genealogy.marriages.select_related("spouse1", "spouse2").filter(
        Q(spouse1__in=page_obj.object_list) | Q(spouse2__in=page_obj.object_list)
    ).order_by("id")

    return render(
        request,
        "member/list.html",
        {
            "genealogy": genealogy,
            "members": page_obj,
            "page_obj": page_obj,
            "keyword": keyword,
            "marriages": marriages,
        },
    )


@login_required
def member_create_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)

    form = MemberForm(request.POST or None, genealogy=genealogy)
    if request.method == "POST" and form.is_valid():
        member = form.save(commit=False)
        member.genealogy = genealogy
        member.created_by = request.user
        member.save()
        messages.success(request, "成员创建成功。")
        return redirect("member_list", genealogy_id=genealogy.id)

    return render(request, "member/form.html", {"form": form, "genealogy": genealogy, "is_edit": False})


@login_required
def member_edit_view(request, genealogy_id, member_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    member = get_object_or_404(Member, id=member_id, genealogy=genealogy)

    form = MemberForm(request.POST or None, instance=member, genealogy=genealogy)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "成员更新成功。")
        return redirect("member_list", genealogy_id=genealogy.id)

    return render(
        request,
        "member/form.html",
        {"form": form, "genealogy": genealogy, "is_edit": True, "member": member},
    )


@login_required
def member_delete_view(request, genealogy_id, member_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    member = get_object_or_404(Member, id=member_id, genealogy=genealogy)

    if request.method == "POST":
        member.delete()
        messages.success(request, "成员已删除。")
        return redirect("member_list", genealogy_id=genealogy.id)

    return render(request, "member/delete_confirm.html", {"genealogy": genealogy, "member": member})


@login_required
def marriage_create_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)

    form = MarriageForm(request.POST or None, genealogy=genealogy)
    if request.method == "POST" and form.is_valid():
        marriage = form.save(commit=False)
        marriage.genealogy = genealogy
        marriage.save()
        messages.success(request, "婚姻关系创建成功。")
        return redirect("member_list", genealogy_id=genealogy.id)

    return render(request, "member/marriage_form.html", {"form": form, "genealogy": genealogy})


@login_required
def tree_preview_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    root_member_input = request.GET.get("root_member_id", "")
    root_member_id = _extract_member_id(root_member_input)

    tree_rows = []
    tree_nested = None
    tree_nested_json = "null"
    root_member = None
    root_member_label = root_member_input
    if root_member_input:
        if root_member_id is None:
            messages.error(request, "成员ID格式不正确，请输入数字ID或从搜索结果选择。")
        else:
            root_member = genealogy.members.filter(id=root_member_id).first()
            if root_member:
                root_member_label = f"#{root_member.id} {root_member.name}（第{root_member.generation}代）"
                tree_rows = descendant_rows(genealogy.id, root_member.id, max_depth=3)
                # Build nested tree structure for top-down rendering
                tree_nested = _build_nested_tree(tree_rows)
                if tree_nested:
                    tree_nested_json = json.dumps(tree_nested, ensure_ascii=False)
            else:
                messages.error(request, "输入的成员ID不存在。")

    return render(
        request,
        "genealogy/tree_preview.html",
        {"genealogy": genealogy, "root_member": root_member, "root_member_label": root_member_label, "tree_rows": tree_rows,
         "tree_nested": tree_nested, "tree_nested_json": tree_nested_json},
    )


def _build_nested_tree(rows):
    """Build a nested tree structure from flat descendant_rows result.
    
    Returns the root node dict with a 'children' list, recursively nested.
    Each node: {id, name, gender, generation, depth, has_children, children: [...]}
    """
    if not rows:
        return None

    unique_rows = []
    seen_ids = set()
    for row in rows:
        if row["id"] in seen_ids:
            continue
        seen_ids.add(row["id"])
        unique_rows.append(row)

    nodes = {}
    for row in unique_rows:
        nodes[row["id"]] = {**row, "children": []}

    root = None
    for row in unique_rows:
        node = nodes[row["id"]]
        if row["depth"] == 0:
            root = node
        else:
            parent_id = row.get("parent_id")
            if parent_id and parent_id in nodes:
                nodes[parent_id]["children"].append(node)

    return root


@login_required
def ancestor_query_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    member_input = request.GET.get("member_id", "")
    member_id = _extract_member_id(member_input)

    ancestor_data = []
    member = None
    member_label = member_input
    max_depth = 0
    if member_input:
        if member_id is None:
            messages.error(request, "成员ID格式不正确，请输入数字ID或从搜索结果选择。")
        else:
            member = genealogy.members.filter(id=member_id).first()
            if member:
                member_label = f"#{member.id} {member.name}（第{member.generation}代）"
                ancestor_data = ancestor_rows(genealogy.id, member.id)
                if ancestor_data:
                    max_depth = max(row["depth"] for row in ancestor_data)
                    # Build a name lookup so we can show "XXX 的父/母" for each ancestor
                    name_map = {row["id"]: row["name"] for row in ancestor_data}
                    for row in ancestor_data:
                        if row["child_id"] and row["child_id"] in name_map:
                            row["child_name"] = name_map[row["child_id"]]
                        else:
                            row["child_name"] = None
            else:
                messages.error(request, "输入的成员ID不存在。")

    return render(
        request,
        "genealogy/ancestor_query.html",
        {"genealogy": genealogy, "member": member, "member_label": member_label, "ancestor_data": ancestor_data, "max_depth": max_depth},
    )


@login_required
def kinship_query_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)

    member_a_input = request.GET.get("member_a", "")
    member_b_input = request.GET.get("member_b", "")
    member_a = _extract_member_id(member_a_input)
    member_b = _extract_member_id(member_b_input)

    result_text = None
    result_graph = None
    has_relation = None
    member_a_label = member_a_input
    member_b_label = member_b_input

    if member_a_input or member_b_input:
        if member_a is None or member_b is None:
            messages.error(request, "请为成员A和成员B输入有效ID，或从搜索结果选择。")
        elif member_a == member_b:
            result_text = "两人是同一成员。"
            has_relation = True
        else:
            member_a_obj = genealogy.members.filter(id=member_a).first()
            member_b_obj = genealogy.members.filter(id=member_b).first()
            exists_a = member_a_obj is not None
            exists_b = member_b_obj is not None
            if not exists_a or not exists_b:
                messages.error(request, "至少有一个成员ID不存在。")
            else:
                member_a_label = f"#{member_a_obj.id} {member_a_obj.name}（第{member_a_obj.generation}代）"
                member_b_label = f"#{member_b_obj.id} {member_b_obj.name}（第{member_b_obj.generation}代）"
                path_info = kinship_path(genealogy.id, int(member_a), int(member_b))
                if path_info:
                    has_relation = True
                    result_text = stringify_kinship_path(path_info)
                    result_graph = build_kinship_graph(path_info)
                else:
                    has_relation = False
                    result_text = "未找到亲缘关系通路。"

    return render(
        request,
        "genealogy/kinship_query.html",
        {
            "genealogy": genealogy,
            "result_text": result_text,
            "result_graph": result_graph,
            "has_relation": has_relation,
            "member_a": member_a_label,
            "member_b": member_b_label,
        },
    )


@login_required
def member_relation_view(request, genealogy_id, member_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    member = get_object_or_404(Member, id=member_id, genealogy=genealogy)

    spouses = Member.objects.filter(
        Q(marriages_as_spouse1__spouse2=member) | Q(marriages_as_spouse2__spouse1=member)
    ).distinct()
    children = genealogy.members.filter(Q(father=member) | Q(mother=member)).order_by("id")

    return render(
        request,
        "member/relation.html",
        {
            "genealogy": genealogy,
            "member": member,
            "spouses": spouses,
            "children": children,
        },
    )


@login_required
def subtree_api_view(request, genealogy_id):
    """AJAX端点：返回指定成员3代以内子树的JSON数据"""
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    member_id = request.GET.get("member_id")

    if not member_id:
        return JsonResponse({"error": "member_id is required"}, status=400)

    member = genealogy.members.filter(id=member_id).first()
    if not member:
        return JsonResponse({"error": "Member not found"}, status=404)

    rows = descendant_rows(genealogy.id, int(member_id), max_depth=1)
    # 排除根节点本身（depth=0），只返回其后代
    children_rows = [r for r in rows if r["depth"] > 0]

    return JsonResponse({"rows": children_rows})


@login_required
def member_search_api_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    query = request.GET.get("q", "").strip()
    limit_raw = request.GET.get("limit", "20")

    try:
        limit = max(1, min(int(limit_raw), 50))
    except ValueError:
        limit = 20

    if not query:
        return JsonResponse({"results": []})

    conditions = Q(name__icontains=query)
    if query.isdigit():
        conditions = Q(id=int(query)) | conditions
    elif query.startswith("#") and query[1:].isdigit():
        conditions = Q(id=int(query[1:])) | conditions

    members = (
        genealogy.members.filter(conditions)
        .only("id", "name", "generation")
        .order_by("id")[:limit]
    )

    payload = [
        {
            "id": member.id,
            "name": member.name,
            "generation": member.generation,
            "label": f"#{member.id} {member.name}（第{member.generation}代）",
        }
        for member in members
    ]
    return JsonResponse({"results": payload})

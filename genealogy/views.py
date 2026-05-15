from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseForbidden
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
    if genealogy.creator != request.user:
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
    if genealogy.creator != request.user:
        return HttpResponseForbidden("只有创建者可以删除族谱。")

    if request.method == "POST":
        genealogy.delete()
        messages.success(request, "族谱已删除。")
        return redirect("genealogy_list")

    return render(request, "genealogy/delete_confirm.html", {"genealogy": genealogy})


@login_required
def genealogy_invite_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    if genealogy.creator != request.user:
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
    root_member_id = request.GET.get("root_member_id")

    tree_rows = []
    root_member = None
    if root_member_id:
        root_member = genealogy.members.filter(id=root_member_id).first()
        if root_member:
            tree_rows = descendant_rows(genealogy.id, root_member.id)
        else:
            messages.error(request, "输入的成员ID不存在。")

    return render(
        request,
        "genealogy/tree_preview.html",
        {"genealogy": genealogy, "root_member": root_member, "tree_rows": tree_rows},
    )


@login_required
def ancestor_query_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)
    member_id = request.GET.get("member_id")

    ancestor_data = []
    member = None
    if member_id:
        member = genealogy.members.filter(id=member_id).first()
        if member:
            ancestor_data = ancestor_rows(genealogy.id, member.id)
        else:
            messages.error(request, "输入的成员ID不存在。")

    return render(
        request,
        "genealogy/ancestor_query.html",
        {"genealogy": genealogy, "member": member, "ancestor_data": ancestor_data},
    )


@login_required
def kinship_query_view(request, genealogy_id):
    genealogy = _genealogy_for_user(request.user, genealogy_id, request)

    member_a = request.GET.get("member_a")
    member_b = request.GET.get("member_b")

    result_text = None
    result_graph = None
    has_relation = None

    if member_a and member_b:
        if member_a == member_b:
            result_text = "两人是同一成员。"
            has_relation = True
        else:
            exists_a = genealogy.members.filter(id=member_a).exists()
            exists_b = genealogy.members.filter(id=member_b).exists()
            if not exists_a or not exists_b:
                messages.error(request, "至少有一个成员ID不存在。")
            else:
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
            "member_a": member_a,
            "member_b": member_b,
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

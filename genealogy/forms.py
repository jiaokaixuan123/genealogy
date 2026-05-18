import re

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.urls import reverse

from .models import Genealogy, Marriage, Member


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")


class GenealogyForm(forms.ModelForm):
    class Meta:
        model = Genealogy
        fields = ("title", "surname", "compiled_at")
        widgets = {
            "compiled_at": forms.DateInput(attrs={"type": "date"}),
        }


class InviteCollaboratorForm(forms.Form):
    username = forms.CharField(label="被邀请用户名", max_length=150)


def _member_label(member):
    if member is None:
        return ""
    return f"#{member.id} {member.name}（第{member.generation}代）"


def _resolve_member_reference(genealogy, value):
    if genealogy is None or value in (None, ""):
        return None

    raw = str(value).strip()
    if not raw:
        return None

    match = re.match(r"^#?(\d+)", raw)
    if match:
        return genealogy.members.filter(id=int(match.group(1))).first()

    matches = genealogy.members.filter(name__iexact=raw)
    if matches.count() == 1:
        return matches.first()
    return None


class MemberForm(forms.ModelForm):
    father_query = forms.CharField(label="父亲搜索", required=False)
    mother_query = forms.CharField(label="母亲搜索", required=False)

    class Meta:
        model = Member
        fields = (
            "name",
            "gender",
            "birth_year",
            "death_year",
            "generation",
            "father_query",
            "mother_query",
            "father",
            "mother",
            "bio",
        )
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, genealogy=None, **kwargs):
        self.genealogy = genealogy
        super().__init__(*args, **kwargs)

        if genealogy is not None:
            qs = genealogy.members.all().order_by("id")
            self.fields["father"].queryset = qs
            self.fields["mother"].queryset = qs

        self.fields["father"].required = False
        self.fields["mother"].required = False
        self.fields["father"].widget = forms.HiddenInput()
        self.fields["mother"].widget = forms.HiddenInput()

        if self.instance and self.instance.pk:
            self.fields["father_query"].initial = _member_label(self.instance.father)
            self.fields["mother_query"].initial = _member_label(self.instance.mother)

        search_url = reverse("member_search_api", args=[genealogy.id]) if genealogy else ""
        for query_field, target_field, placeholder in (
            ("father_query", "father", "搜索父亲姓名或ID"),
            ("mother_query", "mother", "搜索母亲姓名或ID"),
        ):
            self.fields[query_field].widget.attrs.update(
                {
                    "class": "form-control js-member-search-input",
                    "autocomplete": "off",
                    "data-search-url": search_url,
                    "data-target-hidden": f"#id_{target_field}",
                    "placeholder": placeholder,
                }
            )

    def clean(self):
        cleaned_data = super().clean()
        for query_field, target_field in (("father_query", "father"), ("mother_query", "mother")):
            if cleaned_data.get(target_field):
                continue
            member = _resolve_member_reference(self.genealogy, cleaned_data.get(query_field))
            if member is not None:
                cleaned_data[target_field] = member
            elif cleaned_data.get(query_field):
                self.add_error(query_field, "请输入成员ID，或从搜索结果中选择一个成员。")
        return cleaned_data


class MarriageForm(forms.ModelForm):
    spouse1_query = forms.CharField(label="配偶1搜索", required=False)
    spouse2_query = forms.CharField(label="配偶2搜索", required=False)

    class Meta:
        model = Marriage
        fields = ("spouse1_query", "spouse2_query", "spouse1", "spouse2", "marriage_year", "divorced_year")

    def __init__(self, *args, genealogy=None, **kwargs):
        self.genealogy = genealogy
        super().__init__(*args, **kwargs)

        if genealogy is not None:
            qs = genealogy.members.all().order_by("id")
            self.fields["spouse1"].queryset = qs
            self.fields["spouse2"].queryset = qs

        self.fields["spouse1"].required = False
        self.fields["spouse2"].required = False
        self.fields["spouse1"].widget = forms.HiddenInput()
        self.fields["spouse2"].widget = forms.HiddenInput()

        if self.instance and self.instance.pk:
            self.fields["spouse1_query"].initial = _member_label(self.instance.spouse1)
            self.fields["spouse2_query"].initial = _member_label(self.instance.spouse2)

        search_url = reverse("member_search_api", args=[genealogy.id]) if genealogy else ""
        for query_field, target_field, placeholder in (
            ("spouse1_query", "spouse1", "搜索配偶1姓名或ID"),
            ("spouse2_query", "spouse2", "搜索配偶2姓名或ID"),
        ):
            self.fields[query_field].widget.attrs.update(
                {
                    "class": "form-control js-member-search-input",
                    "autocomplete": "off",
                    "data-search-url": search_url,
                    "data-target-hidden": f"#id_{target_field}",
                    "placeholder": placeholder,
                }
            )

    def clean(self):
        cleaned_data = super().clean()
        for query_field, target_field in (("spouse1_query", "spouse1"), ("spouse2_query", "spouse2")):
            if cleaned_data.get(target_field):
                continue
            member = _resolve_member_reference(self.genealogy, cleaned_data.get(query_field))
            if member is not None:
                cleaned_data[target_field] = member
            elif cleaned_data.get(query_field):
                self.add_error(query_field, "请输入成员ID，或从搜索结果中选择一个成员。")
            else:
                self.add_error(query_field, "该字段为必填，请选择一个成员。")
        return cleaned_data

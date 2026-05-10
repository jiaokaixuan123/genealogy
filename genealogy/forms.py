from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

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


class MemberForm(forms.ModelForm):
    class Meta:
        model = Member
        fields = (
            "name",
            "gender",
            "birth_year",
            "death_year",
            "generation",
            "father",
            "mother",
            "bio",
        )
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, genealogy=None, **kwargs):
        super().__init__(*args, **kwargs)
        if genealogy is not None:
            qs = genealogy.members.all().order_by("id")
            self.fields["father"].queryset = qs
            self.fields["mother"].queryset = qs


class MarriageForm(forms.ModelForm):
    class Meta:
        model = Marriage
        fields = ("spouse1", "spouse2", "marriage_year", "divorced_year")

    def __init__(self, *args, genealogy=None, **kwargs):
        super().__init__(*args, **kwargs)
        if genealogy is not None:
            qs = genealogy.members.all().order_by("id")
            self.fields["spouse1"].queryset = qs
            self.fields["spouse2"].queryset = qs

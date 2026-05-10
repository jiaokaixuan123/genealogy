from django.contrib import admin

from .models import Genealogy, GenealogyCollaborator, Marriage, Member


@admin.register(Genealogy)
class GenealogyAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "surname", "compiled_at", "creator", "created_at")
    search_fields = ("title", "surname", "creator__username")


@admin.register(GenealogyCollaborator)
class GenealogyCollaboratorAdmin(admin.ModelAdmin):
    list_display = ("id", "genealogy", "user", "role", "invited_by", "created_at")
    search_fields = ("genealogy__title", "user__username")


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "genealogy", "gender", "generation", "birth_year", "death_year")
    list_filter = ("genealogy", "gender")
    search_fields = ("name",)


@admin.register(Marriage)
class MarriageAdmin(admin.ModelAdmin):
    list_display = ("id", "genealogy", "spouse1", "spouse2", "marriage_year", "divorced_year")
    list_filter = ("genealogy",)

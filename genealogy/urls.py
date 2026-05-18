from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("genealogies/", views.genealogy_list_view, name="genealogy_list"),
    path("genealogies/new/", views.genealogy_create_view, name="genealogy_create"),
    path("genealogies/<int:genealogy_id>/edit/", views.genealogy_edit_view, name="genealogy_edit"),
    path("genealogies/<int:genealogy_id>/delete/", views.genealogy_delete_view, name="genealogy_delete"),
    path("genealogies/<int:genealogy_id>/invite/", views.genealogy_invite_view, name="genealogy_invite"),
    path("genealogies/<int:genealogy_id>/members/", views.member_list_view, name="member_list"),
    path("genealogies/<int:genealogy_id>/members/new/", views.member_create_view, name="member_create"),
    path("genealogies/<int:genealogy_id>/members/search/", views.member_search_api_view, name="member_search_api"),
    path("genealogies/<int:genealogy_id>/members/<int:member_id>/edit/", views.member_edit_view, name="member_edit"),
    path("genealogies/<int:genealogy_id>/members/<int:member_id>/delete/", views.member_delete_view, name="member_delete"),
    path("genealogies/<int:genealogy_id>/members/<int:member_id>/relation/", views.member_relation_view, name="member_relation"),
    path("genealogies/<int:genealogy_id>/marriages/new/", views.marriage_create_view, name="marriage_create"),
    path("genealogies/<int:genealogy_id>/tree/", views.tree_preview_view, name="tree_preview"),
    path("genealogies/<int:genealogy_id>/tree/subtree/", views.subtree_api_view, name="tree_subtree_api"),
    path("genealogies/<int:genealogy_id>/ancestors/", views.ancestor_query_view, name="ancestor_query"),
    path("genealogies/<int:genealogy_id>/kinship/", views.kinship_query_view, name="kinship_query"),
]

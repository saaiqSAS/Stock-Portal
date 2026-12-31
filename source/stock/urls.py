from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="stock/login.html"), name="login"),
    path("sso/login/", views.sso_login, name="sso_login"),
    path("sso/issue/", views.sso_issue, name="sso_issue"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("setup/", views.initial_setup, name="initial_setup"),
    path("stock/", views.dashboard, name="stock_management"),
    path("stock/next-item-code/", views.next_item_code, name="next_item_code"),
    path("stock/users/", views.user_list, name="user_list"),
    path("stock/users/create/", views.user_create, name="user_create"),
    path("stock/users/<int:pk>/edit/", views.user_edit, name="user_edit"),
    path("stock/sso/", views.sso_settings, name="sso_settings"),
    path("stock/category/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("stock/category/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("", views.dashboard, name="dashboard"),
]

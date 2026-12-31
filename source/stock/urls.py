from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="stock/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("setup/", views.initial_setup, name="initial_setup"),
    path("stock/", views.dashboard, name="stock_management"),
    path("", views.dashboard, name="dashboard"),
]

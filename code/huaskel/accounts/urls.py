from django.contrib.auth import views as auth_views
from django.urls import path, include

from . import views
from .forms import loginForm, passwordResetForm

urlpatterns = [
    # Index view
    path('', views.index, name = 'index'),
    path('accounts/profile/', views.profile, name = 'profile'),
    path('accounts/register/', views.register, name = 'register'),
    path('accounts/register/confirm/<str:token>/', views.registerConfirm, name = 'register_confirm'),
    path('accounts/login/', auth_views.LoginView.as_view(authentication_form = loginForm), name = 'login'),
    path('accounts/logout/', views.logoutView, name = 'logout'),
    path('accounts/password_reset/', auth_views.PasswordResetView.as_view(form_class = passwordResetForm), name = 'password_reset'),
    path('accounts/', include('django.contrib.auth.urls'))

]

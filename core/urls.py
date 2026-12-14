from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard_root'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    path('change-password/', views.change_password, name='change_password'),
    path('milk-rates/', views.milk_rates, name='milk_rates'),
    path('milk-rates/<int:pk>/toggle/', views.toggle_milk_rate, name='toggle_milk_rate'),
    path('users/', views.user_management, name='user_management'),
    path('users/<int:pk>/edit/', views.user_edit, name='user_edit'),
    path('users/<int:pk>/toggle/', views.toggle_user_status, name='toggle_user_status'),
]

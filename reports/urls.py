from django.urls import path
from . import views

urlpatterns = [
    path('daily/', views.daily_report, name='daily_report'),
    path('weekly/', views.weekly_report, name='weekly_report'),
    path('monthly/', views.monthly_report, name='monthly_report'),
    path('farmer/', views.farmer_report, name='farmer_report'),
    path('shift/', views.shift_report, name='shift_report'),
    path('payments/', views.payment_report, name='payment_report'),
    path('pending-payments/', views.pending_payment_report, name='pending_payment_report'),
    path('fat/', views.fat_report, name='fat_report'),
]

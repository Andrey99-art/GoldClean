# File: accounts/urls.py
from django.urls import path
from django.contrib.auth import views as auth_views
from django_ratelimit.decorators import ratelimit

from core.ratelimit_keys import client_ip
from .forms import EmailOrUsernameAuthenticationForm
from . import views

urlpatterns = [
    # Лимиты на POST: перебор паролей и массовые регистрации с одного IP
    path('login/', ratelimit(key=client_ip, rate='5/m', method='POST', block=True)(
        auth_views.LoginView.as_view(
            template_name='accounts/login.html',
            authentication_form=EmailOrUsernameAuthenticationForm,
            redirect_authenticated_user=True,
        )), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),

    path('register/', ratelimit(key=client_ip, rate='3/m', method='POST', block=True)(
        views.RegisterView.as_view()), name='register'),

    # URL для сброса пароля
    path('password-reset/', ratelimit(key=client_ip, rate='3/m', method='POST', block=True)(
        auth_views.PasswordResetView.as_view(template_name='registration/password_reset_form.html')),
        name='password_reset'),
    path('password-reset/done/',
         auth_views.PasswordResetDoneView.as_view(template_name='registration/password_reset_done.html'),
         name='password_reset_done'),
    path('password-reset/confirm/<uidb64>/<token>/',
         auth_views.PasswordResetConfirmView.as_view(template_name='registration/password_reset_confirm.html'),
         name='password_reset_confirm'),
    path('password-reset/complete/',
         auth_views.PasswordResetCompleteView.as_view(template_name='registration/password_reset_complete.html'),
         name='password_reset_complete'),

    # URL для личного кабинета
    path('orders/', views.order_list, name='order_list'),
    path('orders/<int:order_id>/', views.order_detail, name='order_detail'),
    path('orders/<int:order_id>/edit/', views.order_edit, name='order_edit'),
    path('orders/<int:order_id>/cancel/', views.cancel_order, name='cancel_order'),

]

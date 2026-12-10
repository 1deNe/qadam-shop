from django.urls import path
from django.contrib import admin
from django.contrib.auth import views as auth_views
from store import views
from store.forms import LoginForm
from reports.views import report
from store import search_views

admin.site.site_header = "Qadam · Басқару панелі"
admin.site.site_title = "Qadam Admin"
admin.site.index_title = "Дүкенді басқару"

urlpatterns = [
    path('search/', search_views.search_page, name='semantic_search'),
    path('ask/', search_views.ask_page, name='ask'),
    path('api/search/', search_views.api_search, name='api_search'),
    path('api/ask/', search_views.api_ask, name='api_ask'),
    path('report/', report, name='report'),
    path("", views.index, name="index"),
    path("admin/", admin.site.urls),
    path("catalog/", views.catalog, name="catalog"),
    path("product/<int:pk>/", views.product_detail, name="product"),
    path("register/", views.register, name="register"),
    path("login/", auth_views.LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password/change/", auth_views.PasswordChangeView.as_view(
        template_name="registration/password_change.html", success_url="/account/"), name="password_change"),
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/<int:pk>/", views.cart_add, name="cart_add"),
    path("cart/update/<int:pk>/", views.cart_update, name="cart_update"),
    path("checkout/", views.checkout, name="checkout"),
    path("account/", views.dashboard, name="dashboard"),
    path("account/profile/", views.profile_edit, name="profile"),
    path("account/transfer/", views.wallet_transfer, name="transfer"),
    path("account/topup/", views.wallet_topup, name="topup"),
    path("orders/", views.orders, name="orders"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),
    path("orders/<int:pk>/cancel/", views.cancel_order, name="cancel_order"),
    path("favorites/", views.favorites, name="favorites"),
    path("favorites/<int:pk>/", views.favorite_toggle, name="favorite_toggle"),
    path("product/<int:pk>/review/", views.review_save, name="review_save"),
    path("info/<slug:page>/", views.info, name="info"),
    path("lab/", views.lab, name="lab"),
    path("buy/<int:product_id>/", views.buy, name="buy"),
    path("buy-opt/<int:product_id>/", views.buy_opt, name="buy_opt"),
]

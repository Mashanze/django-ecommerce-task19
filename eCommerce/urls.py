"""URL patterns for the eCommerce application."""

from django.urls import path
from . import views

app_name = "eCommerce"

urlpatterns = [
    path("", views.welcome_view, name="welcome"),
    path("register/", views.register_user, name="register"),
    path("login/", views.login_user, name="login"),
    path("logout/", views.logout_user, name="logout"),
    # Cart & Checkout
    path("cart/add/", views.add_item_to_cart, name="add_to_cart"),
    path("cart/", views.show_user_cart, name="cart_page"),
    path("checkout/", views.checkout_view, name="checkout"),
    path("products/", views.view_product_page, name="products"),
    path(
        "products/change-price/",
        views.change_product_price,
        name="change_product_price",
    ),
    path(
        "products/<int:product_id>/",
        views.product_detail,
        name="product_detail",
    ),
    path(
        "products/<int:product_id>/reviews/add/",
        views.add_product_review,
        name="add_product_review",
    ),
    # Store Management
    path("stores/create/", views.create_store, name="create_store"),
    path("products/create/", views.create_product, name="create_product"),
    path("stores/edit/<int:store_id>/", views.edit_store, name="edit_store"),
    path(
        "stores/remove/<int:store_id>/",
        views.remove_store,
        name="remove_store",
    ),
    # Password Reset
    path(
        "password-reset/",
        views.password_reset_request,
        name="password_reset_request",
    ),
    path(
        "password-reset/confirm/<str:token>/",
        views.password_reset_confirm,
        name="password_reset_confirm",
    ),
    # DRF API Endpoints
    path(
        "api/stores/",
        views.StoreListCreateAPIView.as_view(),
        name="api_store_list_create",
    ),
    path(
        "api/products/",
        views.ProductListCreateAPIView.as_view(),
        name="api_product_list_create",
    ),
    path(
        "api/reviews/",
        views.ReviewListAPIView.as_view(),
        name="api_review_list",
    ),
    path(
        "api/vendors/<int:vendor_id>/stores/",
        views.VendorStoreListAPIView.as_view(),
        name="api_vendor_stores",
    ),
    path(
        "api/stores/<int:store_id>/products/",
        views.StoreProductListAPIView.as_view(),
        name="api_store_products",
    ),
    path(
        "api/vendors/<int:vendor_id>/reviews/",
        views.VendorReviewListAPIView.as_view(),
        name="api_vendor_reviews",
    ),
    # Reddit Feed
    path("reddit/", views.reddit_feed_view, name="reddit_feed"),
]

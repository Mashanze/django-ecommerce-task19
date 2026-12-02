"""Handle eCommerce pages, authentication, checkout and API endpoints."""

from decimal import Decimal, InvalidOperation
import logging
import uuid
from datetime import timedelta
from django.utils import timezone
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.models import User, Group, Permission
from django.core.exceptions import (
    ValidationError as DjangoValidationError,
)
from django.core.mail import send_mail
from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError, PermissionDenied

from .models import Product, ResetToken, Order, OrderItem, Review, Store
from .serializers import StoreSerializer, ProductSerializer, ReviewSerializer
from .functions.reddit import get_reddit_posts

logger = logging.getLogger(__name__)


def welcome_view(request):
    """Display role-based vendor, store and product catalogues."""
    catalog = request.GET.get("catalog", "products")
    if catalog not in {"vendors", "stores", "products"}:
        catalog = "products"

    is_vendor = (
        request.user.is_authenticated
        and request.user.groups.filter(name="Vendors").exists()
    )

    vendors = (
        User.objects.filter(groups__name="Vendors").order_by("username").distinct()
    )

    stores = Store.objects.select_related("vendor").order_by("name")
    products = Product.objects.select_related("store", "store__vendor").order_by("name")

    vendor_id = request.GET.get("vendor", "")
    store_id = request.GET.get("store", "")

    if is_vendor:
        stores = stores.filter(vendor=request.user)
        products = products.filter(store__vendor=request.user)
    elif vendor_id.isdigit():
        stores = stores.filter(vendor_id=int(vendor_id))
        products = products.filter(store__vendor_id=int(vendor_id))

    if store_id.isdigit():
        products = products.filter(store_id=int(store_id))

    return render(
        request,
        "eCommerce/welcome.html",
        {
            "catalog": catalog,
            "is_vendor": is_vendor,
            "vendors": vendors,
            "stores": stores,
            "products": products,
            "selected_vendor": vendor_id,
            "selected_store": store_id,
        },
    )


def checkout_view(request):
    """Display an order summary and safely process an authenticated order."""
    if not request.user.is_authenticated:
        return redirect(reverse("eCommerce:login"))

    cart_items = retrieve_products(request)
    if not cart_items:
        return render(
            request,
            "eCommerce/checkout.html",
            {"error": "Your cart is empty.", "cart_items": []},
        )

    if request.method != "POST":
        total_price = sum(item["subtotal"] for item in cart_items)
        return render(
            request,
            "eCommerce/checkout.html",
            {"cart_items": cart_items, "total": total_price},
        )

    locked_items = []

    with transaction.atomic():
        for item in cart_items:
            try:
                product = Product.objects.select_for_update().get(pk=item["product"].pk)
            except Product.DoesNotExist:
                return render(
                    request,
                    "eCommerce/checkout.html",
                    {
                        "error": "A product in your cart is no longer available.",
                        "cart_items": retrieve_products(request),
                    },
                )

            quantity = item["quantity"]
            if quantity > product.stock:
                return render(
                    request,
                    "eCommerce/checkout.html",
                    {
                        "error": (
                            f"Only {product.stock} units of "
                            f"{product.name} are currently available. "
                            "Please update your cart."
                        ),
                        "cart_items": retrieve_products(request),
                    },
                )

            locked_items.append({"product": product, "quantity": quantity})

        total_price = sum(
            item["product"].price * item["quantity"] for item in locked_items
        )

        order = Order.objects.create(
            user=request.user,
            total_price=total_price,
        )

        order_items = []
        for item in locked_items:
            product = item["product"]
            quantity = item["quantity"]
            product.stock -= quantity
            product.save(update_fields=["stock"])

            order_items.append(
                OrderItem(
                    order=order,
                    product=product,
                    quantity=quantity,
                    price=product.price,
                )
            )

        OrderItem.objects.bulk_create(order_items)

    invoice_lines = [
        (
            f"- {item['product'].name} "
            f"(Qty: {item['quantity']}): "
            f"${item['product'].price * item['quantity']:.2f}"
        )
        for item in locked_items
    ]

    invoice_body = (
        f"Hello {request.user.username},\\n\\n"
        "Thank you for your purchase! Here is your invoice:\\n\\n"
        + "\\n".join(invoice_lines)
        + f"\\n\\nTotal: ${total_price:.2f}\\n\\n"
        "Best regards,\\nYour eCommerce Team"
    )

    if request.user.email:
        try:
            send_mail(
                subject="Your eCommerce Order Invoice",
                message=invoice_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[request.user.email],
                fail_silently=False,
            )
        except Exception:
            logger.exception("Unable to send invoice for order %s.", order.id)
    else:
        logger.warning("No email address available for order %s.", order.id)

    request.session.pop("cart", None)
    request.session.modified = True

    return render(
        request,
        "eCommerce/checkout_success.html",
        {"total": total_price, "order": order},
    )


def register_user(request):
    """Register a buyer or vendor account."""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")
        email = request.POST.get("email", "").strip()
        account_type = request.POST.get("account_type", "buyer").lower()

        if account_type not in ["buyer", "vendor"]:
            return render(
                request,
                "eCommerce/register.html",
                {"error": "Please select a valid account type."},
            )

        if not username or not password or not confirm_password or not email:
            return render(
                request,
                "eCommerce/register.html",
                {"error": "Please complete all required fields."},
            )

        if password != confirm_password:
            return render(
                request,
                "eCommerce/register.html",
                {"error": "The passwords do not match."},
            )

        if User.objects.filter(email__iexact=email).exists():
            return render(
                request,
                "eCommerce/register.html",
                {"error": "An account with this email address already exists."},
            )

        if User.objects.filter(username=username).exists():
            return render(
                request,
                "eCommerce/register.html",
                {
                    "error": (
                        "That username is already taken. " "Please choose another."
                    )
                },
            )

        try:
            user = User.objects.create_user(
                username=username, password=password, email=email
            )

            group_name = "Vendors" if account_type == "vendor" else "Buyers"
            user_group = Group.objects.get_or_create(name=group_name)[0]
            user.groups.add(user_group)

            try:
                permission = Permission.objects.get(
                    codename="view_products",
                    content_type__app_label="eCommerce",
                )
                user.user_permissions.add(permission)
            except Permission.DoesNotExist:
                pass

            login(request, user)
            return redirect(reverse("eCommerce:welcome"))

        except IntegrityError:
            return render(
                request,
                "eCommerce/register.html",
                {"error": "Registration failed. Please check your details."},
            )

    return render(request, "eCommerce/register.html")


def login_user(request):
    """Authenticate a user and start their session."""
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect(reverse("eCommerce:welcome"))
        else:
            return render(
                request,
                "eCommerce/login.html",
                {"error": "Invalid credentials"},
            )
    return render(request, "eCommerce/login.html")


def logout_user(request):
    """Log out the current user."""
    if request.user.is_authenticated:
        logout(request)
    return redirect(reverse("eCommerce:login"))


def view_product_page(request):
    """Display products to users with the required viewing permission."""
    user = request.user
    has_permission = user.is_authenticated and (
        user.has_perm("eCommerce.view_product")
        or user.has_perm("eCommerce.view_products")
    )

    if not has_permission:
        return render(
            request,
            "eCommerce/product_page.html",
            {
                "error": "You do not have permission to view this page.",
                "products": [],
            },
        )

    if request.method == "POST":
        product_id = request.POST.get("product_id", "").strip()
        product = Product.objects.filter(pk=product_id).first()

        if not product:
            return render(
                request,
                "eCommerce/product_page.html",
                {
                    "error": "Product not found.",
                    "products": Product.objects.all(),
                },
            )

        return redirect(reverse("eCommerce:product_detail", args=[product.id]))

    return render(
        request,
        "eCommerce/product_page.html",
        {"products": Product.objects.all().order_by("name")},
    )


def product_detail(request, product_id):
    """Display an individual product and its reviews."""
    product = get_object_or_404(
        Product.objects.prefetch_related("reviews"),
        id=product_id,
    )
    return render(
        request,
        "eCommerce/product_detail.html",
        {"product": product, "reviews": product.reviews.all()},
    )


def change_product_price(request):
    """Update a product price when the user has permission."""
    user = request.user
    has_permission = user.is_authenticated and (
        user.has_perm("eCommerce.change_product")
        or user.has_perm("eCommerce.change_products")
    )

    if not has_permission:
        return render(
            request,
            "eCommerce/change_price.html",
            {"error": "You do not have permission to change prices."},
        )

    if request.method == "POST":
        product_id = request.POST.get("product_id", "").strip()
        raw_price = request.POST.get("new_price", "").strip()

        try:
            new_price = Decimal(raw_price)
            if not new_price.is_finite() or new_price <= 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            return render(
                request,
                "eCommerce/change_price.html",
                {
                    "error": "Enter a valid price greater than zero.",
                    "products": Product.objects.all(),
                },
            )

        product = Product.objects.filter(pk=product_id).first()
        if not product:
            return render(
                request,
                "eCommerce/change_price.html",
                {
                    "error": "Product not found.",
                    "products": Product.objects.all(),
                },
            )

        product.price = new_price
        product.save(update_fields=["price"])
        return redirect(reverse("eCommerce:products"))

    return render(
        request,
        "eCommerce/change_price.html",
        {"products": Product.objects.all()},
    )


def add_item_to_cart(request):
    """Add a product and quantity to the session cart using product IDs."""
    if request.method != "POST":
        return redirect(reverse("eCommerce:cart_page"))

    item_id = request.POST.get("item_id")
    raw_quantity = request.POST.get("quantity", "1")

    try:
        product_id = int(item_id)
        quantity = int(raw_quantity)
    except (TypeError, ValueError):
        return redirect(reverse("eCommerce:cart_page"))

    if quantity < 1:
        return redirect(reverse("eCommerce:cart_page"))

    product = Product.objects.filter(id=product_id).first()
    if product is None:
        return redirect(reverse("eCommerce:cart_page"))

    cart = request.session.get("cart", {})
    product_key = str(product_id)
    requested_quantity = cart.get(product_key, 0) + quantity

    if requested_quantity > product.stock:
        return redirect(reverse("eCommerce:cart_page"))

    cart[product_key] = requested_quantity

    request.session["cart"] = cart
    request.session.modified = True
    return redirect(reverse("eCommerce:cart_page"))


def retrieve_products(request):
    """Retrieve all valid cart products with a single database query."""
    cart = request.session.get("cart", {})
    if not isinstance(cart, dict) or not cart:
        return []

    valid_quantities = {}
    for product_id, quantity in cart.items():
        try:
            normalized_id = str(int(product_id))
            normalized_quantity = int(quantity)
        except (TypeError, ValueError):
            continue

        if normalized_quantity > 0:
            valid_quantities[normalized_id] = normalized_quantity

    products = Product.objects.filter(id__in=valid_quantities.keys()).order_by("id")

    return [
        {
            "product": product,
            "quantity": valid_quantities[str(product.id)],
            "subtotal": product.price * valid_quantities[str(product.id)],
        }
        for product in products
    ]


def show_user_cart(request):
    """Display the current user's shopping cart."""
    cart = retrieve_products(request)
    return render(request, "eCommerce/main_cart.html", {"cart": cart})


def add_product_review(request, product_id):
    """Create a validated product review for an authenticated user."""
    if not request.user.is_authenticated:
        return redirect(reverse("eCommerce:login"))

    product = get_object_or_404(Product, id=product_id)

    if request.method == "POST":
        raw_rating = request.POST.get("rating", "").strip()
        comment = request.POST.get("comment", "").strip()

        try:
            rating = int(raw_rating)
        except (TypeError, ValueError):
            rating = 0

        if rating not in range(1, 6):
            error = "Rating must be a whole number between 1 and 5."
        elif not comment:
            error = "Please provide a comment."
        else:
            has_purchased = OrderItem.objects.filter(
                order__user=request.user,
                product=product,
            ).exists()

            Review.objects.create(
                product=product,
                user=request.user,
                rating=rating,
                comment=comment,
                is_verified=has_purchased,
            )

            return redirect(reverse("eCommerce:product_detail", args=[product.id]))

        return render(
            request,
            "eCommerce/add_review.html",
            {"product": product, "error": error},
        )

    return render(
        request,
        "eCommerce/add_review.html",
        {"product": product},
    )


def create_store(request):
    """Allow an authenticated vendor to create a store."""
    if not request.user.is_authenticated:
        return redirect(reverse("eCommerce:login"))

    if not request.user.groups.filter(name="Vendors").exists():
        return render(
            request,
            "eCommerce/create_store.html",
            {"error": "Only registered vendors can create stores."},
        )

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "")

        if not name:
            return render(
                request,
                "eCommerce/create_store.html",
                {"error": "Store name is required."},
            )

        Store.objects.create(vendor=request.user, name=name, description=description)
        return redirect(reverse("eCommerce:welcome"))

    return render(request, "eCommerce/create_store.html")


def create_product(request):
    """Allow a vendor to create a product in their own store."""
    if not request.user.is_authenticated:
        return redirect(reverse("eCommerce:login"))

    if not request.user.groups.filter(name="Vendors").exists():
        return render(
            request,
            "eCommerce/create_product.html",
            {"error": "Only registered vendors can create products."},
        )

    stores = Store.objects.filter(vendor=request.user).order_by("name")

    if request.method == "POST":
        store_id = request.POST.get("store", "")
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        raw_price = request.POST.get("price", "").strip()
        raw_stock = request.POST.get("stock", "").strip()

        if not stores.exists():
            error = "Create a store before adding products."
        elif not name or not raw_price or not raw_stock or not store_id:
            error = "Please complete all required fields."
        else:
            store = get_object_or_404(stores, pk=store_id)

            try:
                price = Decimal(raw_price)
                stock = int(raw_stock)
            except (InvalidOperation, ValueError):
                error = "Enter a valid price and whole-number stock quantity."
            else:
                if not price.is_finite() or price <= 0:
                    error = "The product price must be greater than zero."
                elif stock < 0:
                    error = "Stock cannot be negative."
                else:
                    Product.objects.create(
                        store=store,
                        name=name,
                        description=description,
                        price=price,
                        stock=stock,
                    )
                    return redirect(f"{reverse('eCommerce:welcome')}?catalog=products")

        return render(
            request,
            "eCommerce/create_product.html",
            {"stores": stores, "error": error},
        )

    return render(
        request,
        "eCommerce/create_product.html",
        {"stores": stores},
    )


def edit_store(request, store_id):
    """Update a store owned by the current user."""
    if not request.user.is_authenticated:
        return redirect(reverse("eCommerce:login"))

    store = get_object_or_404(Store, id=store_id, vendor=request.user)
    if request.method == "POST":
        name = request.POST.get("name", "").strip()

        if not name:
            return render(
                request,
                "eCommerce/edit_store.html",
                {
                    "store": store,
                    "error": "Store name is required.",
                },
            )

        store.name = name
        store.description = request.POST.get("description", store.description)
        store.save()
        return redirect(reverse("eCommerce:welcome"))

    return render(request, "eCommerce/edit_store.html", {"store": store})


def remove_store(request, store_id):
    """Delete a store owned by the current user using POST only."""
    if not request.user.is_authenticated:
        return redirect(reverse("eCommerce:login"))

    store = get_object_or_404(Store, id=store_id, vendor=request.user)
    if request.method == "POST":
        store.delete()
        return redirect(reverse("eCommerce:welcome"))

    return render(request, "eCommerce/remove_store_confirm.html", {"store": store})


def password_reset_request(request):
    """Send a password-reset link without revealing whether an account exists."""
    if request.method == "POST":
        email = request.POST.get("email", "").strip()

        user = User.objects.filter(email__iexact=email).order_by("id").first()

        if user and email:
            token = str(uuid.uuid4())
            expiry = timezone.now() + timedelta(hours=1)

            ResetToken.objects.create(
                user=user,
                token=token,
                expiry_date=expiry,
            )

            reset_url = request.build_absolute_uri(
                reverse(
                    "eCommerce:password_reset_confirm",
                    kwargs={"token": token},
                )
            )

            message = (
                f"Hello {user.username},\n\n"
                "We received a request to reset your password. "
                "Use the link below within one hour:\n\n"
                f"{reset_url}\n\n"
                "If you did not request this, you can ignore this email."
            )

            try:
                send_mail(
                    subject="Your eCommerce Password Reset",
                    message=message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    fail_silently=False,
                )
            except Exception:
                logger.exception("Unable to send password-reset email.")

        return render(
            request,
            "eCommerce/password_reset_sent.html",
        )

    return render(
        request,
        "eCommerce/password_reset_request.html",
    )


def password_reset_confirm(request, token):
    """Validate a reset token and securely update the user's password."""
    reset_token = (
        ResetToken.objects.select_related("user")
        .filter(token=token, used=False)
        .first()
    )

    if not reset_token or reset_token.expiry_date <= timezone.now():
        return render(
            request,
            "eCommerce/password_reset_invalid.html",
            {"error": "This password-reset link is invalid or has expired."},
        )

    errors = []

    if request.method == "POST":
        new_password = request.POST.get("password", "")

        try:
            validate_password(new_password, user=reset_token.user)
        except DjangoValidationError as exc:
            errors = exc.messages

        if new_password and not errors:
            reset_token.user.set_password(new_password)
            reset_token.user.save(update_fields=["password"])

            reset_token.used = True
            reset_token.save(update_fields=["used"])

            return redirect(reverse("eCommerce:login"))

        if not new_password:
            errors = ["Please enter a new password."]

    return render(
        request,
        "eCommerce/password_reset_form.html",
        {
            "token": token,
            "errors": errors,
        },
    )


# --- DRF API Views ---


class IsVendorOrReadOnly(permissions.BasePermission):
    """
    Allow public read access, but restrict write operations to vendors.
    """

    def has_permission(self, request, view):
        """Allow safe requests and restrict write requests to vendors."""
        if request.method in permissions.SAFE_METHODS:
            return True

        return (
            request.user.is_authenticated
            and request.user.groups.filter(name="Vendors").exists()
        )


def get_optional_positive_id(request, parameter):
    """Validate an optional positive-integer API query parameter."""
    raw_value = request.query_params.get(parameter)

    if raw_value in (None, ""):
        return None

    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        raise ValidationError({parameter: "Enter a valid positive integer."})

    if value < 1:
        raise ValidationError({parameter: "Enter a valid positive integer."})

    return value


class StoreListCreateAPIView(generics.ListCreateAPIView):
    """List stores and allow vendors to create stores."""

    serializer_class = StoreSerializer
    permission_classes = [IsVendorOrReadOnly]

    def get_queryset(self):
        """Return stores filtered by vendor, with related products and reviews."""
        queryset = Store.objects.prefetch_related("products__reviews").order_by("id")
        vendor_id = get_optional_positive_id(self.request, "vendor")

        if vendor_id is not None:
            queryset = queryset.filter(vendor_id=vendor_id)

        return queryset

    def perform_create(self, serializer):
        """Save the new API object with the required ownership details."""
        serializer.save(vendor=self.request.user)


class VendorStoreListAPIView(generics.ListAPIView):
    """List stores belonging to a specific vendor."""

    serializer_class = StoreSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        """Return stores owned by the vendor identified in the URL."""
        get_object_or_404(User, pk=self.kwargs["vendor_id"])
        return (
            Store.objects.filter(vendor_id=self.kwargs["vendor_id"])
            .prefetch_related("products__reviews")
            .order_by("id")
        )


class ProductListCreateAPIView(generics.ListCreateAPIView):
    """List products and allow vendors to create their own products."""

    serializer_class = ProductSerializer
    permission_classes = [IsVendorOrReadOnly]

    def get_queryset(self):
        """Return products filtered by store or vendor, with their reviews."""
        queryset = Product.objects.prefetch_related("reviews").all().order_by("id")
        store_id = get_optional_positive_id(self.request, "store")
        vendor_id = get_optional_positive_id(self.request, "vendor")

        if store_id is not None:
            queryset = queryset.filter(store_id=store_id)

        if vendor_id is not None:
            queryset = queryset.filter(store__vendor_id=vendor_id)

        return queryset

    def perform_create(self, serializer):
        """Save the new API object with the required ownership details."""
        store = serializer.validated_data.get("store")

        if store is None:
            raise ValidationError(
                {"store": "A store is required when creating a product."}
            )

        if store.vendor_id != self.request.user.id:
            raise PermissionDenied("You can only add products to your own stores.")

        serializer.save()


class StoreProductListAPIView(generics.ListAPIView):
    """List products belonging to a specific store."""

    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        """Return products belonging to the store identified in the URL."""
        return (
            Product.objects.filter(store_id=self.kwargs["store_id"])
            .prefetch_related("reviews")
            .order_by("id")
        )


class ReviewListAPIView(generics.ListAPIView):
    """List product reviews with optional filters."""

    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        """Return reviews, optionally filtered by product or vendor."""
        queryset = Review.objects.all().order_by("id")

        product_id = get_optional_positive_id(self.request, "product")
        vendor_id = get_optional_positive_id(self.request, "vendor")

        if product_id is not None:
            queryset = queryset.filter(product_id=product_id)

        if vendor_id is not None:
            queryset = queryset.filter(product__store__vendor_id=vendor_id)

        return queryset


class VendorReviewListAPIView(generics.ListAPIView):
    """List reviews for products belonging to a vendor."""

    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        """Return reviews for products belonging to the vendor identified in the URL."""
        return Review.objects.filter(
            product__store__vendor_id=self.kwargs["vendor_id"]
        ).order_by("id")


# --- Reddit Feed View ---


def reddit_feed_view(request):
    """Display posts retrieved from the Reddit feed."""
    posts = get_reddit_posts(subreddit="Python", limit=10)
    return render(request, "eCommerce/reddit_feed.html", {"posts": posts})

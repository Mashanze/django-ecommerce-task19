from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User, Group, Permission
from django.test import TestCase
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Store, Product, Review


class RegistrationTests(TestCase):
    """Test buyer and vendor registration."""

    def test_vendor_registration_assigns_vendor_group(self):
        """Verify that vendor registration assigns vendor group."""
        response = self.client.post(
            reverse("eCommerce:register"),
            {
                "username": "test_vendor",
                "email": "vendor@example.com",
                "password": "SecurePass123!",
                "confirm_password": "SecurePass123!",
                "account_type": "vendor",
            },
        )

        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="test_vendor")
        self.assertTrue(user.groups.filter(name="Vendors").exists())

    def test_buyer_registration_assigns_buyer_group(self):
        """Verify that buyer registration assigns buyer group."""
        response = self.client.post(
            reverse("eCommerce:register"),
            {
                "username": "test_buyer",
                "email": "buyer@example.com",
                "password": "SecurePass123!",
                "confirm_password": "SecurePass123!",
                "account_type": "buyer",
            },
        )

        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="test_buyer")
        self.assertTrue(user.groups.filter(name="Buyers").exists())

    def test_registration_rejects_mismatched_passwords(self):
        """Verify registration rejects passwords that do not match."""
        response = self.client.post(
            reverse("eCommerce:register"),
            {
                "username": "mismatch_user",
                "email": "mismatch@example.com",
                "password": "SecurePass123!",
                "confirm_password": "DifferentPass123!",
                "account_type": "buyer",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="mismatch_user").exists())
        self.assertContains(response, "The passwords do not match.")

    def test_registration_rejects_duplicate_email_case_insensitively(self):
        """Verify registration rejects an email address already in use."""
        User.objects.create_user(
            username="existing_user",
            email="duplicate@example.com",
            password="SecurePass123!",
        )

        response = self.client.post(
            reverse("eCommerce:register"),
            {
                "username": "new_user",
                "email": "DUPLICATE@example.com",
                "password": "SecurePass123!",
                "confirm_password": "SecurePass123!",
                "account_type": "buyer",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="new_user").exists())
        self.assertEqual(
            User.objects.filter(email__iexact="duplicate@example.com").count(),
            1,
        )
        self.assertContains(
            response,
            "An account with this email address already exists.",
        )


class EcommerceAPITests(APITestCase):
    """Test eCommerce API permissions, filtering and review endpoints."""

    def setUp(self):
        """Prepare test users, groups and store data."""
        self.vendor = User.objects.create_user(
            username="vendor", password="SecurePass123!"
        )
        self.other_vendor = User.objects.create_user(
            username="other_vendor", password="SecurePass123!"
        )
        self.buyer = User.objects.create_user(
            username="buyer", password="SecurePass123!"
        )

        vendor_group, _ = Group.objects.get_or_create(name="Vendors")
        buyer_group, _ = Group.objects.get_or_create(name="Buyers")

        self.vendor.groups.add(vendor_group)
        self.other_vendor.groups.add(vendor_group)
        self.buyer.groups.add(buyer_group)

        self.store = Store.objects.create(
            vendor=self.vendor, name="Vendor Store", description="Test store"
        )

    def create_product_with_review(self, store=None):
        """Create a product and buyer review for API tests."""
        product = Product.objects.create(
            store=store or self.store,
            name="Reviewed Product",
            description="A product with a review",
            price=Decimal("50.00"),
            stock=5,
        )

        review = Review.objects.create(
            product=product,
            user=self.buyer,
            rating=5,
            comment="Excellent product",
            is_verified=True,
        )

        return product, review

    def test_buyer_cannot_create_store(self):
        """Verify that buyer cannot create store."""
        self.client.force_authenticate(user=self.buyer)

        response = self.client.post(
            reverse("eCommerce:api_store_list_create"),
            {"name": "Buyer Store", "description": "Not allowed"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_vendor_can_create_store(self):
        """Verify that vendor can create store."""
        self.client.force_authenticate(user=self.vendor)

        response = self.client.post(
            reverse("eCommerce:api_store_list_create"),
            {"name": "New Vendor Store", "description": "Allowed"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Store.objects.get(name="New Vendor Store").vendor, self.vendor)

    def test_vendor_can_add_product_to_own_store(self):
        """Verify that vendor can add product to own store."""
        self.client.force_authenticate(user=self.vendor)

        response = self.client.post(
            reverse("eCommerce:api_product_list_create"),
            {
                "store": self.store.id,
                "name": "Test Product",
                "description": "A product",
                "price": "99.99",
                "stock": 5,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            Product.objects.filter(store=self.store, name="Test Product").exists()
        )

    def test_vendor_cannot_add_product_to_another_vendors_store(self):
        """Verify that vendor cannot add product to another vendors store."""
        self.client.force_authenticate(user=self.other_vendor)

        response = self.client.post(
            reverse("eCommerce:api_product_list_create"),
            {
                "store": self.store.id,
                "name": "Unauthorised Product",
                "description": "Should be blocked",
                "price": "50.00",
                "stock": 2,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Product.objects.filter(name="Unauthorised Product").exists())

    def test_public_can_retrieve_vendor_stores(self):
        """Verify that public can retrieve vendor stores."""
        response = self.client.get(
            reverse(
                "eCommerce:api_vendor_stores",
                kwargs={"vendor_id": self.vendor.id},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_public_can_retrieve_store_products(self):
        """Verify that public can retrieve store products."""
        Product.objects.create(
            store=self.store,
            name="Public Product",
            description="Visible product",
            price=Decimal("25.00"),
            stock=3,
        )

        response = self.client.get(
            reverse(
                "eCommerce:api_store_products",
                kwargs={"store_id": self.store.id},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_public_can_retrieve_reviews(self):
        """Verify that public can retrieve reviews."""
        product, review = self.create_product_with_review()

        response = self.client.get(
            reverse("eCommerce:api_review_list"), {"product": product.id}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["id"], review.id)

    def test_review_api_does_not_expose_reviewer_user_id(self):
        """Verify that review api does not expose reviewer user id."""
        product, _ = self.create_product_with_review()

        response = self.client.get(
            reverse("eCommerce:api_review_list"), {"product": product.id}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        review_data = response.data["results"][0]
        self.assertNotIn("user", review_data)

    def test_vendor_can_retrieve_reviews_for_own_store(self):
        """Verify that vendor can retrieve reviews for own store."""
        product, review = self.create_product_with_review()

        response = self.client.get(
            reverse(
                "eCommerce:api_vendor_reviews",
                kwargs={"vendor_id": self.vendor.id},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["id"], review.id)

    def test_vendor_reviews_endpoint_excludes_other_vendors_reviews(self):
        """Verify vendor reviews exclude other vendors reviews."""
        other_store = Store.objects.create(
            vendor=self.other_vendor,
            name="Other Vendor Store",
            description="Another store",
        )
        self.create_product_with_review(store=self.store)
        self.create_product_with_review(store=other_store)

        response = self.client.get(
            reverse(
                "eCommerce:api_vendor_reviews",
                kwargs={"vendor_id": self.vendor.id},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_invalid_api_filter_values_return_bad_request(self):
        """Verify malformed numeric API filters return HTTP 400."""
        test_cases = [
            ("api_store_list_create", {"vendor": "abc"}),
            ("api_product_list_create", {"store": "abc"}),
            ("api_product_list_create", {"vendor": "abc"}),
            ("api_review_list", {"product": "abc"}),
            ("api_review_list", {"vendor": "abc"}),
            ("api_store_list_create", {"vendor": "0"}),
            ("api_product_list_create", {"store": "-1"}),
        ]

        for route_name, query_params in test_cases:
            with self.subTest(
                route=route_name,
                query_params=query_params,
            ):
                response = self.client.get(
                    reverse(f"eCommerce:{route_name}"),
                    query_params,
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_vendor_stores_endpoint_returns_404_for_missing_vendor(self):
        """Verify a nonexistent vendor ID returns HTTP 404."""
        response = self.client.get(
            reverse(
                "eCommerce:api_vendor_stores",
                kwargs={"vendor_id": 999999},
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )


class RedditFeedTests(TestCase):
    """Test Reddit feed rendering when no posts are available."""

    @patch("eCommerce.views.get_reddit_posts", return_value=[])
    def test_reddit_page_renders_when_no_posts_are_available(self, mock_posts):
        """Verify that reddit page renders when no posts are available."""
        response = self.client.get(reverse("eCommerce:reddit_feed"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Latest Posts from r/Python")
        self.assertContains(response, "No posts found")
        mock_posts.assert_called_once()

    @patch(
        "eCommerce.views.get_reddit_posts",
        return_value=[
            {
                "title": "Django REST Framework Tutorial",
                "author": "test_author",
                "permalink": "https://www.reddit.com/r/Python/comments/abc123/",
            }
        ],
    )
    def test_reddit_page_displays_posts(self, mock_posts):
        """Verify that Reddit posts display their title, author and link."""
        response = self.client.get(reverse("eCommerce:reddit_feed"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Django REST Framework Tutorial")
        self.assertContains(response, "Posted by: u/test_author")
        self.assertContains(
            response,
            'href="https://www.reddit.com/r/Python/comments/abc123/"',
        )
        mock_posts.assert_called_once_with(subreddit="Python", limit=10)


class BrowserWorkflowTests(TestCase):
    """Test storefront, cart, checkout, product and store workflows."""

    def setUp(self):
        """Create users, a store and a product for browser tests."""
        from .models import Order, OrderItem

        self.Order = Order
        self.OrderItem = OrderItem

        self.vendor = User.objects.create_user(
            username="workflow_vendor",
            password="SecurePass123!",
        )
        vendor_group, _ = Group.objects.get_or_create(name="Vendors")
        self.vendor.groups.add(vendor_group)
        self.buyer = User.objects.create_user(
            username="workflow_buyer",
            password="SecurePass123!",
            email="buyer@example.com",
        )
        self.store = Store.objects.create(
            vendor=self.vendor,
            name="Workflow Store",
            description="Store for workflow tests",
        )
        self.product = Product.objects.create(
            store=self.store,
            name="Workflow Product",
            description="Test product",
            price=Decimal("10.00"),
            stock=10,
        )

    def test_storefront_displays_products(self):
        """Verify that the public storefront displays products."""
        response = self.client.get(reverse("eCommerce:welcome"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Workflow Product")

    def test_vendor_cannot_create_store_with_blank_name(self):
        """Verify blank store names are rejected."""
        self.client.force_login(self.vendor)

        response = self.client.post(
            reverse("eCommerce:create_store"),
            {"name": "   ", "description": "Invalid store"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Store name is required.")
        self.assertFalse(Store.objects.filter(vendor=self.vendor, name="").exists())

    def test_vendor_cannot_edit_store_with_blank_name(self):
        """Verify a blank store name does not overwrite an existing name."""
        self.client.force_login(self.vendor)

        response = self.client.post(
            reverse("eCommerce:edit_store", args=[self.store.id]),
            {"name": "   ", "description": "Changed description"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Store name is required.")

        self.store.refresh_from_db()
        self.assertEqual(self.store.name, "Workflow Store")
        self.assertEqual(
            self.store.description,
            "Store for workflow tests",
        )

    def test_vendor_can_create_product_in_own_store(self):
        """Verify a vendor can create a product in their own store."""
        self.client.force_login(self.vendor)

        response = self.client.post(
            reverse("eCommerce:create_product"),
            {
                "store": self.store.id,
                "name": "New Browser Product",
                "description": "Created through the vendor dashboard",
                "price": "24.99",
                "stock": "8",
            },
        )

        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(name="New Browser Product")
        self.assertEqual(product.store, self.store)
        self.assertEqual(product.price, Decimal("24.99"))
        self.assertEqual(product.stock, 8)

    def test_product_creation_rejects_invalid_price_and_stock(self):
        """Verify invalid product prices and stock values are rejected."""
        self.client.force_login(self.vendor)

        invalid_products = [
            {"price": "-5.00", "stock": "3"},
            {"price": "10.00", "stock": "-1"},
            {"price": "10.00", "stock": "1.5"},
        ]

        for values in invalid_products:
            with self.subTest(values=values):
                response = self.client.post(
                    reverse("eCommerce:create_product"),
                    {
                        "store": self.store.id,
                        "name": "Invalid Product",
                        "description": "Should not be created",
                        **values,
                    },
                )
                self.assertEqual(response.status_code, 200)

        self.assertFalse(Product.objects.filter(name="Invalid Product").exists())

    def test_buyer_cannot_create_product(self):
        """Verify buyers cannot use the vendor product creation page."""
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse("eCommerce:create_product"),
            {
                "store": self.store.id,
                "name": "Buyer Product",
                "price": "10.00",
                "stock": "2",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Only registered vendors")
        self.assertFalse(Product.objects.filter(name="Buyer Product").exists())

    def test_vendor_cannot_create_product_in_another_vendors_store(self):
        """Verify vendors cannot select another vendor's store."""
        other_vendor = User.objects.create_user(
            username="other_workflow_vendor",
            password="SecurePass123!",
        )
        other_vendor.groups.add(Group.objects.get(name="Vendors"))
        other_store = Store.objects.create(
            vendor=other_vendor,
            name="Other Vendor Store",
            description="Not owned by the current vendor",
        )

        self.client.force_login(self.vendor)
        response = self.client.post(
            reverse("eCommerce:create_product"),
            {
                "store": other_store.id,
                "name": "Unauthorised Browser Product",
                "price": "15.00",
                "stock": "4",
            },
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            Product.objects.filter(name="Unauthorised Browser Product").exists()
        )

    def test_cart_uses_product_id_and_calculates_quantity(self):
        """Verify cart quantities and line subtotals."""
        response = self.client.post(
            reverse("eCommerce:add_to_cart"),
            {"item_id": self.product.id, "quantity": "3"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.client.session["cart"],
            {str(self.product.id): 3},
        )

        response = self.client.get(reverse("eCommerce:cart_page"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Workflow Product")
        self.assertContains(response, "30.00")

    @patch("eCommerce.views.send_mail")
    def test_checkout_creates_order_and_order_items(self, mock_send_mail):
        """Verify checkout totals and creates order items."""
        self.client.force_login(self.buyer)
        session = self.client.session
        session["cart"] = {str(self.product.id): 3}
        session.save()

        response = self.client.post(reverse("eCommerce:checkout"))

        self.assertEqual(response.status_code, 200)

        order = self.Order.objects.get(user=self.buyer)
        self.assertEqual(order.total_price, Decimal("30.00"))

        order_item = self.OrderItem.objects.get(order=order)
        self.assertEqual(order_item.product, self.product)
        self.assertEqual(order_item.quantity, 3)
        self.assertEqual(order_item.price, Decimal("10.00"))

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 7)

        self.assertNotIn("cart", self.client.session)
        mock_send_mail.assert_called_once()

    def test_checkout_rejects_quantity_above_available_stock(self):
        """Verify checkout does not create orders without sufficient stock."""
        self.client.force_login(self.buyer)

        self.product.stock = 2
        self.product.save(update_fields=["stock"])

        session = self.client.session
        session["cart"] = {str(self.product.id): 3}
        session.save()

        response = self.client.post(reverse("eCommerce:checkout"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Only 2 units")

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 2)
        self.assertFalse(self.Order.objects.filter(user=self.buyer).exists())
        self.assertEqual(
            self.client.session["cart"],
            {str(self.product.id): 3},
        )

    def test_checkout_requires_login(self):
        """Verify anonymous users are redirected to login."""
        response = self.client.get(reverse("eCommerce:checkout"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(
            reverse("eCommerce:login"),
            response.url,
        )

    def test_product_detail_displays_product(self):
        """Verify that the product detail page renders."""
        response = self.client.get(
            reverse(
                "eCommerce:product_detail",
                args=[self.product.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Workflow Product")

    def test_authorised_user_can_change_product_price(self):
        """Verify users with permission can update product prices."""
        permission = Permission.objects.get(
            codename="change_product",
            content_type__app_label="eCommerce",
        )
        manager = User.objects.create_user(
            username="price_manager",
            password="SecurePass123!",
        )
        manager.user_permissions.add(permission)
        self.client.force_login(manager)

        response = self.client.post(
            reverse("eCommerce:change_product_price"),
            {
                "product_id": str(self.product.id),
                "new_price": "25.50",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("25.50"))

    def test_invalid_product_price_is_rejected(self):
        """Verify invalid product prices are rejected."""
        permission = Permission.objects.get(
            codename="change_product",
            content_type__app_label="eCommerce",
        )
        manager = User.objects.create_user(
            username="price_manager_invalid",
            password="SecurePass123!",
        )
        manager.user_permissions.add(permission)
        self.client.force_login(manager)

        response = self.client.post(
            reverse("eCommerce:change_product_price"),
            {
                "product_id": str(self.product.id),
                "new_price": "-5.00",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "valid price greater than zero")
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("10.00"))

    def test_user_without_permission_cannot_change_price(self):
        """Verify users without permission cannot update product prices."""
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse("eCommerce:change_product_price"),
            {
                "product_id": str(self.product.id),
                "new_price": "25.50",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "do not have permission")
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("10.00"))

    def test_invalid_review_rating_is_rejected(self):
        """Verify ratings outside the 1-to-5 range are rejected."""
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse(
                "eCommerce:add_product_review",
                args=[self.product.id],
            ),
            {"rating": "8", "comment": "Invalid rating"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "between 1 and 5")
        self.assertFalse(
            Review.objects.filter(
                product=self.product,
                user=self.buyer,
            ).exists()
        )

    def test_review_without_purchase_is_unverified(self):
        """Verify reviews are unverified when no purchase exists."""
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse(
                "eCommerce:add_product_review",
                args=[self.product.id],
            ),
            {"rating": "5", "comment": "Good product"},
        )

        self.assertEqual(response.status_code, 302)

        review = Review.objects.get(
            product=self.product,
            user=self.buyer,
        )
        self.assertFalse(review.is_verified)

    def test_non_owner_cannot_edit_store(self):
        """Verify another user cannot edit a vendor's store."""
        self.client.force_login(self.buyer)

        response = self.client.get(
            reverse(
                "eCommerce:edit_store",
                args=[self.store.id],
            )
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            Store.objects.get(id=self.store.id).name,
            "Workflow Store",
        )

    def test_store_is_not_deleted_by_get_request(self):
        """Verify store removal requires a POST request."""
        self.client.force_login(self.vendor)

        response = self.client.get(
            reverse(
                "eCommerce:remove_store",
                args=[self.store.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(Store.objects.filter(id=self.store.id).exists())

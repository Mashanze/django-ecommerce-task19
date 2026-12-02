"""Define the database models for stores, products, orders and reviews."""

from django.db import models
from django.conf import settings


class Store(models.Model):
    """Represent a vendor-owned store."""

    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stores",
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Return the object name."""
        return self.name


class Product(models.Model):
    """Represent a product available in a store."""

    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="products",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField()

    def __str__(self):
        """Return the product name."""
        return self.name

    class Meta:
        """Define custom permissions for products."""

        permissions = [
            ("add_products", "Can add products"),
            ("change_products", "Can change products"),
            ("delete_products", "Can delete products"),
            ("view_products", "Can view products"),
        ]


class Order(models.Model):
    """Represent a customer order."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="orders",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    total_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        """Return the order number and customer username."""
        return f"Order #{self.id} by {self.user.username}"


class OrderItem(models.Model):
    """Represent a product and quantity within an order."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        """Describe the product quantity and associated order."""
        return f"{self.quantity}x {self.product.name} in Order #{self.order.id}"


class Review(models.Model):
    """Represent a user review of a product."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="reviews"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    rating = models.PositiveIntegerField()  # e.g., 1 to 5
    comment = models.TextField()
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Describe the review and its verification status."""
        status = "Verified" if self.is_verified else "Unverified"
        return f"Review by {self.user.username} for " f"{self.product.name} ({status})"


class ResetToken(models.Model):
    """Store a password-reset token and its expiry status."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    token = models.CharField(max_length=500)
    expiry_date = models.DateTimeField()
    used = models.BooleanField(default=False)

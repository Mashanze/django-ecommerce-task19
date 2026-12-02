"""Serialize eCommerce models for the REST API."""

from rest_framework import serializers

from .models import Store, Product, Review


class ReviewSerializer(serializers.ModelSerializer):
    """Serialize product reviews without exposing reviewer user IDs."""

    class Meta:
        """Define the fields exposed for product reviews."""

        model = Review
        fields = (
            "id",
            "product",
            "rating",
            "comment",
            "is_verified",
            "created_at",
        )
        read_only_fields = fields


class ProductSerializer(serializers.ModelSerializer):
    """Serialize products together with their related reviews."""

    reviews = ReviewSerializer(many=True, read_only=True)

    class Meta:
        """Define the fields exposed for products."""

        model = Product
        fields = "__all__"


class StoreSerializer(serializers.ModelSerializer):
    """Serialize stores together with their products."""

    products = ProductSerializer(many=True, read_only=True)

    class Meta:
        """Define the fields exposed for stores."""

        model = Store
        fields = "__all__"
        read_only_fields = ("vendor",)

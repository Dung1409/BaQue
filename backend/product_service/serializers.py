from rest_framework import serializers

from .models import Category, Inventory, Product, ProductImage, Review


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description"]


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image_url", "alt_text", "is_primary", "sort_order"]


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ["id", "user_identifier", "rating", "title", "comment", "created_at"]
        read_only_fields = ["id", "created_at"]


class InventorySerializer(serializers.ModelSerializer):
    available_quantity = serializers.IntegerField(read_only=True)

    class Meta:
        model = Inventory
        fields = [
            "sku",
            "quantity",
            "reserved_quantity",
            "restock_threshold",
            "available_quantity",
            "updated_at",
        ]
        read_only_fields = ["updated_at", "available_quantity"]


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    images = ProductImageSerializer(many=True, required=False)
    reviews = ReviewSerializer(many=True, read_only=True)
    inventory = InventorySerializer(required=False, allow_null=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "category",
            "category_name",
            "name",
            "description",
            "price",
            "is_active",
            "cached_rating",
            "review_count",
            "images",
            "reviews",
            "inventory",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "cached_rating", "review_count", "created_at", "updated_at"]

    def create(self, validated_data):
        images_data = validated_data.pop("images", [])
        inventory_data = validated_data.pop("inventory", None)

        product = Product.objects.create(**validated_data)
        ProductImage.objects.bulk_create(
            [ProductImage(product=product, **image_data) for image_data in images_data]
        )
        if inventory_data:
            Inventory.objects.create(product=product, **inventory_data)
        return product

    def update(self, instance, validated_data):
        images_data = validated_data.pop("images", None)
        inventory_data = validated_data.pop("inventory", None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if images_data is not None:
            instance.images.all().delete()
            ProductImage.objects.bulk_create(
                [ProductImage(product=instance, **image_data) for image_data in images_data]
            )

        if inventory_data is not None:
            inventory, _created = Inventory.objects.get_or_create(product=instance)
            for attr, value in inventory_data.items():
                setattr(inventory, attr, value)
            inventory.save()

        return instance

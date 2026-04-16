from django.utils import timezone
from rest_framework import serializers

from .models import BehaviorEvent


class BehaviorEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = BehaviorEvent
        fields = [
            "id",
            "user_id",
            "event_type",
            "product",
            "category",
            "metadata",
            "occurred_at",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_occurred_at(self, value):
        if value > timezone.now():
            raise serializers.ValidationError("occurred_at cannot be in the future.")
        return value


class RecommendationRequestSerializer(serializers.Serializer):
    user_id = serializers.CharField(max_length=120)
    top_k = serializers.IntegerField(min_value=1, max_value=50, default=10)


class ChatRequestSerializer(serializers.Serializer):
    user_id = serializers.CharField(max_length=120)
    question = serializers.CharField(max_length=2000)
    top_k = serializers.IntegerField(min_value=1, max_value=20, default=5)

import uuid

from django.db import models

from product_service.models import Category, Product


class BehaviorEvent(models.Model):
    EVENT_CLICK = "click"
    EVENT_VIEW = "view"
    EVENT_PURCHASE = "purchase"
    EVENT_CHOICES = [
        (EVENT_CLICK, "Click"),
        (EVENT_VIEW, "View"),
        (EVENT_PURCHASE, "Purchase"),
    ]

    user_id = models.CharField(max_length=120, db_index=True)
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES, db_index=True)
    product = models.ForeignKey(Product, related_name="behavior_events", on_delete=models.CASCADE)
    category = models.ForeignKey(
        Category,
        related_name="behavior_events",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    metadata = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["user_id", "occurred_at"], name="behavior_user_time_idx"),
            models.Index(fields=["event_type", "occurred_at"], name="behavior_type_time_idx"),
        ]


class ModelArtifact(models.Model):
    name = models.CharField(max_length=120)
    version = models.CharField(max_length=50)
    artifact_path = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["name", "version"], name="unique_model_version")
        ]


class RecommendationLog(models.Model):
    request_id = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)
    user_id = models.CharField(max_length=120, db_index=True)
    context = models.JSONField(default=dict, blank=True)
    recommendations = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ChatMessage(models.Model):
    request_id = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)
    user_id = models.CharField(max_length=120, db_index=True)
    question = models.TextField()
    answer = models.TextField()
    retrieved_context = models.JSONField(default=list, blank=True)
    suggested_products = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

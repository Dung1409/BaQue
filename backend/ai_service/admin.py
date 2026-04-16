from django.contrib import admin

from .models import BehaviorEvent, ChatMessage, ModelArtifact, RecommendationLog


@admin.register(BehaviorEvent)
class BehaviorEventAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "event_type", "product", "occurred_at")
    list_filter = ("event_type",)
    search_fields = ("user_id", "product__name")


@admin.register(ModelArtifact)
class ModelArtifactAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "version", "is_active", "created_at")
    list_filter = ("name", "is_active")


@admin.register(RecommendationLog)
class RecommendationLogAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "request_id", "created_at")
    search_fields = ("user_id", "request_id")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "request_id", "created_at")
    search_fields = ("user_id", "request_id", "question")

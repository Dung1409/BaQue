from django.contrib import admin

from .models import ChatMessage, ChatThread, UserBehaviorEvent


@admin.register(UserBehaviorEvent)
class UserBehaviorEventAdmin(admin.ModelAdmin):
    list_display = ("user_id", "action", "product", "event_source", "created_at")
    list_filter = ("action", "event_source")
    search_fields = ("user_id",)


@admin.register(ChatThread)
class ChatThreadAdmin(admin.ModelAdmin):
    list_display = ("thread_id", "user_id", "updated_at")
    search_fields = ("thread_id", "user_id")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("thread", "role", "source", "created_at")
    list_filter = ("role", "source")
    search_fields = ("content",)

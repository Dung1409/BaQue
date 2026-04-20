from django.urls import path

from . import views

urlpatterns = [
    path("ai/health", views.health, name="ai_health"),
    path("ai/analytics", views.analytics, name="ai_analytics"),
    path("recommend", views.recommend, name="recommend"),
    path("chat", views.chat, name="chat"),
    path("chat/threads/<str:thread_id>", views.get_chat_thread, name="get_chat_thread"),
]

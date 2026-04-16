from django.urls import path

from .views import ChatAPIView, RecommendAPIView, UserBehaviorAPIView

urlpatterns = [
    path("user-behavior/", UserBehaviorAPIView.as_view(), name="user-behavior"),
    path("recommend/", RecommendAPIView.as_view(), name="recommend"),
    path("chat/", ChatAPIView.as_view(), name="chat"),
]

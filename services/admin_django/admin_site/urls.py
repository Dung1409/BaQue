"""
URL configuration for admin_site project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def home(_request):
    return JsonResponse(
        {
            "service": "django_admin",
            "admin_url": "/admin/",
            "health": "/api/health",
            "seed_endpoint": "/api/seed-products",
            "search": "/search",
            "cart_add": "/cart/items",
            "cart_remove": "/cart/items/remove",
            "cart_get": "/cart/{user_id}",
            "recommend": "/recommend",
            "chat": "/chat",
            "ai_analytics": "/ai/analytics",
        }
    )

urlpatterns = [
    path('', home),
    path('admin/', admin.site.urls),
    path('', include('products.urls')),
    path('', include('ai_service.urls')),
    path('', include('users.urls')),
    path('api/', include('catalog_admin.urls')),
    path('api/', include('products.urls')),
    path('api/', include('ai_service.urls')),
    path('api/', include('users.urls')),
]

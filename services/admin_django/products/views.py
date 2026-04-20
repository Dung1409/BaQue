import json

from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from catalog_admin.models import Product

from .models import CartItem


def _record_cart_behavior_event(
    user_id: str,
    product_id: str,
    action: str,
    quantity_delta: int,
    cart_size: int,
) -> None:
    # Keep products app resilient even if AI app changes; skip logging on import/runtime failure.
    try:
        from ai_service.services import record_behavior_event

        record_behavior_event(
            user_id=user_id,
            action=action,
            product_id=product_id,
            event_source="cart_api",
            metadata={
                "quantity_delta": quantity_delta,
                "cart_size": cart_size,
            },
        )
    except Exception:
        return


def _serialize_product(product: Product) -> dict:
    return {
        "product_id": product.product_id,
        "name": product.name,
        "category": product.category.name,
        "price": str(product.price),
        "description": product.description,
    }


def _serialize_cart_item(item: CartItem) -> dict:
    return {
        "product_id": item.product.product_id,
        "quantity": item.quantity,
        "name": item.product.name,
        "category": item.product.category.name,
        "price": str(item.product.price),
    }


def _parse_json_body(request) -> dict:
    if not request.body:
        return {}

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except Exception:
        return {}

    return payload if isinstance(payload, dict) else {}


@require_GET
def search_products(request):
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()

    try:
        limit = int(request.GET.get("limit", "20"))
    except ValueError:
        limit = 20

    limit = max(1, min(limit, 100))

    queryset = Product.objects.select_related("category").all()

    if q:
        queryset = queryset.filter(Q(name__icontains=q) | Q(description__icontains=q))

    if category:
        queryset = queryset.filter(category__name__iexact=category)

    total = queryset.count()
    items = [_serialize_product(item) for item in queryset[:limit]]

    return JsonResponse({"count": total, "items": items})


@csrf_exempt
@require_POST
def add_to_cart(request):
    payload = _parse_json_body(request)

    user_id = str(payload.get("user_id") or "").strip()
    product_id = str(payload.get("product_id") or "").strip()

    try:
        quantity = int(payload.get("quantity", 1))
    except Exception:
        quantity = 1

    if not user_id or not product_id:
        return JsonResponse(
            {"status": "error", "message": "user_id and product_id are required"},
            status=400,
        )

    if quantity < 1:
        return JsonResponse(
            {"status": "error", "message": "quantity must be >= 1"},
            status=400,
        )

    product = Product.objects.select_related("category").filter(product_id=product_id).first()
    if product is None:
        return JsonResponse(
            {"status": "error", "message": "Product not found"},
            status=404,
        )

    cart_item, created = CartItem.objects.select_related("product__category").get_or_create(
        user_id=user_id,
        product=product,
        defaults={"quantity": quantity},
    )

    if not created:
        cart_item.quantity += quantity
        cart_item.save(update_fields=["quantity", "updated_at"])

    items_qs = CartItem.objects.select_related("product__category").filter(user_id=user_id)
    items = [_serialize_cart_item(item) for item in items_qs]
    total_qty = sum(item["quantity"] for item in items)

    _record_cart_behavior_event(
        user_id=user_id,
        product_id=product_id,
        action="add_to_cart",
        quantity_delta=quantity,
        cart_size=total_qty,
    )

    return JsonResponse(
        {
            "message": "added" if created else "updated",
            "user_id": user_id,
            "items": items,
            "total_quantity": total_qty,
        }
    )


@csrf_exempt
@require_POST
def remove_from_cart(request):
    payload = _parse_json_body(request)

    user_id = str(payload.get("user_id") or "").strip()
    product_id = str(payload.get("product_id") or "").strip()

    try:
        quantity = int(payload.get("quantity", 1))
    except Exception:
        quantity = 1

    if not user_id or not product_id:
        return JsonResponse(
            {"status": "error", "message": "user_id and product_id are required"},
            status=400,
        )

    if quantity < 1:
        return JsonResponse(
            {"status": "error", "message": "quantity must be >= 1"},
            status=400,
        )

    cart_item = CartItem.objects.select_related("product__category").filter(
        user_id=user_id,
        product__product_id=product_id,
    ).first()
    if cart_item is None:
        return JsonResponse(
            {"status": "error", "message": "Cart item not found"},
            status=404,
        )

    removed_quantity = min(quantity, cart_item.quantity)
    remaining = cart_item.quantity - removed_quantity

    if remaining > 0:
        cart_item.quantity = remaining
        cart_item.save(update_fields=["quantity", "updated_at"])
        result_message = "updated"
    else:
        cart_item.delete()
        result_message = "removed"

    items_qs = CartItem.objects.select_related("product__category").filter(user_id=user_id)
    items = [_serialize_cart_item(item) for item in items_qs]
    total_qty = sum(item["quantity"] for item in items)

    _record_cart_behavior_event(
        user_id=user_id,
        product_id=product_id,
        action="remove_from_cart",
        quantity_delta=-removed_quantity,
        cart_size=total_qty,
    )

    return JsonResponse(
        {
            "message": result_message,
            "user_id": user_id,
            "items": items,
            "total_quantity": total_qty,
            "removed_quantity": removed_quantity,
        }
    )


@require_GET
def get_cart(_request, user_id: str):
    items_qs = CartItem.objects.select_related("product__category").filter(user_id=user_id)
    items = [_serialize_cart_item(item) for item in items_qs]
    total_qty = sum(item["quantity"] for item in items)

    return JsonResponse({"user_id": user_id, "items": items, "total_quantity": total_qty})

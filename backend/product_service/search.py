from django.db import connection
from django.db.models import Q
from django.db.models import QuerySet

from .models import Product


def apply_full_text_search(queryset: QuerySet[Product], search_term: str) -> QuerySet[Product]:
    search_term = (search_term or "").strip()
    if not search_term:
        return queryset

    if connection.vendor != "postgresql":
        return queryset.filter(
            Q(name__icontains=search_term) | Q(description__icontains=search_term)
        ).order_by("-created_at")

    from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector

    vector = SearchVector("name", weight="A") + SearchVector("description", weight="B")
    query = SearchQuery(search_term)

    return (
        queryset.annotate(rank=SearchRank(vector, query))
        .filter(rank__gte=0.05)
        .order_by("-rank", "-created_at")
    )

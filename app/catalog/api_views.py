# trace: FR-010, FR-011, FR-012
"""Web API for catalog browsing (no authentication required)."""

from rest_framework.response import Response

from catalog import services
from core.api import ApiView


# trace: FR-010
class CategoryListApi(ApiView):
    """GET /api/categories (FR-010): all categories as a plain array (no paging)."""

    def get(self, request):
        return Response(services.list_categories())


# trace: FR-011
class ProductListApi(ApiView):
    """GET /api/products?category_id=&keyword=&sort=newest|price_asc|price_desc|name&page= (FR-011)."""

    def get(self, request):
        query = request.query_params
        return Response(
            services.search_products(
                query.get("category_id"), query.get("keyword"), query.get("sort"), query.get("page")
            )
        )


# trace: FR-012
class ProductDetailApi(ApiView):
    """GET /api/products/{product_id} (FR-012)."""

    def get(self, request, product_id):
        return Response(services.product_detail(product_id))

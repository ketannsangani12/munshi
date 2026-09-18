from rest_framework.pagination import PageNumberPagination


class StandardPageNumberPagination(PageNumberPagination):
    """``?page=2&page_size=50`` style pagination used across the API."""

    page_size_query_param = "page_size"
    max_page_size = 200

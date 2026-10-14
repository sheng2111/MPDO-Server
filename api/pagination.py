from rest_framework.pagination import PageNumberPagination


class ApplicationPagination(PageNumberPagination):
    """Paginated applications — client may pick page size, capped to protect the server."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50

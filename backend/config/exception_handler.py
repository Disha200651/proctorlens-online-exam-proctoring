import traceback
from django.http import JsonResponse
from django.db import models
from rest_framework import status
from rest_framework.views import exception_handler as drf_exception_handler


def exception_handler(exc, context):
    """
    Custom DRF exception handler that standardizes error responses.

    - Permission errors -> 403 with clear message
    - Not found errors -> 404 with clear message
    - Validation errors -> 400 with field-level details
    - All others -> 400 or 500 with a safe message
    """
    response = drf_exception_handler(exc, context)

    if response is None:
        # Unhandled exception: log and return a safe generic error
        return _generic_error_response()

    # ---------- 403 Permission Denied ----------
    if response.status_code == status.HTTP_403_FORBIDDEN:
        data = response.data or {}
        if isinstance(data, dict) and "detail" not in data:
            data["detail"] = "You do not have permission to access this resource."
        return response

    # ---------- 404 Not Found ----------
    if response.status_code == status.HTTP_404_NOT_FOUND:
        data = response.data or {}
        if isinstance(data, dict) and "detail" not in data:
            data["detail"] = "The requested resource was not found."
        return response

    # ---------- 400 Bad Request (validation errors) ----------
    if response.status_code == status.HTTP_400_BAD_REQUEST:
        data = response.data or {}
        if isinstance(data, dict) and "detail" not in data:
            data["detail"] = "Validation failed. Please check the request data."
        return response

    # ---------- 401 Unauthorized ----------
    if response.status_code == status.HTTP_401_UNAUTHORIZED:
        return response

    # ---------- 405 Method Not Allowed ----------
    if response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED:
        return response

    # ---------- Fallback: generic 500 ----------
    return _generic_error_response()


def _generic_error_response():
    """Return a safe, generic error response for unexpected failures."""
    return JsonResponse(
        {
            "detail": "An unexpected error occurred. Please try again later.",
            "error": "internal_server_error",
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )

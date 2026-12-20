"""One error shape for every failure: {"error": {"code", "message", "details"}}.

Planning errors (a place not found, a fuel gap, an outside service down) map to fixed status
codes here, so views and services never deal with HTTP.
"""

import logging
from typing import Any

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import exception_handler as drf_exception_handler

from routeplanner.services.geocoding import LocationError, OutsideUSAError
from routeplanner.services.outbound import UpstreamError, UpstreamTimeoutError
from routeplanner.services.planner import FuelGapError, SamePlaceError
from routeplanner.services.routing import NoRouteError

logger = logging.getLogger(__name__)

PLANNING_ERRORS = (
    LocationError,
    SamePlaceError,
    FuelGapError,
    NoRouteError,
    UpstreamError,
)


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"error": error}


def planning_error(exc: Exception) -> tuple[int, dict[str, Any]]:
    """The status code and body for a planning error."""
    message = str(exc)
    if isinstance(exc, OutsideUSAError):
        return 422, error_body("outside_usa", message, {"query": exc.query})
    if isinstance(exc, LocationError):
        return 422, error_body("location_not_found", message, {"query": exc.query})
    if isinstance(exc, SamePlaceError):
        return 422, error_body("same_place", message)
    if isinstance(exc, FuelGapError):
        details = {
            "reason": exc.reason,
            "gap_start_mile": exc.start_mile,
            "gap_end_mile": exc.end_mile,
            "near": {"lat": exc.near[0], "lon": exc.near[1]},
        }
        return 422, error_body("no_fuel_plan", message, details)
    if isinstance(exc, NoRouteError):
        return 422, error_body("no_route", f"No driving route found: {message}")
    if isinstance(exc, UpstreamTimeoutError):
        return 504, error_body(
            "upstream_timeout",
            f"The {exc.service} service did not answer in time. Please try again.",
            {"service": exc.service},
        )
    if isinstance(exc, UpstreamError):
        return 502, error_body(
            "upstream_error",
            f"The {exc.service} service failed ({message}). Please try again.",
            {"service": exc.service},
        )
    raise TypeError(f"Not a planning error: {exc!r}")  # pragma: no cover


def _validation_message(detail: Any) -> str:  # noqa: ANN401 (DRF detail is any JSON)
    if isinstance(detail, dict):
        name, value = next(iter(detail.items()))
        message = _validation_message(value)
        return message if name == api_settings.NON_FIELD_ERRORS_KEY else f"{name}: {message}"
    if isinstance(detail, list) and detail:
        return _validation_message(detail[0])
    return str(detail)


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF's handler, reshaped. Anything unexpected becomes a logged 500 with no internals.

    Planning errors never get here: the view turns them into responses itself, so it can add
    the request's meta (calls made, time spent).
    """
    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled error", exc_info=exc)
        return Response(
            error_body("internal_error", "Something went wrong on our side."),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    if isinstance(exc, exceptions.ValidationError):
        response.data = error_body(
            "invalid_request", _validation_message(exc.detail), {"fields": exc.detail}
        )
    else:  # 404, 405, 415, malformed JSON...
        detail = response.data.get("detail", "") if isinstance(response.data, dict) else ""
        response.data = error_body(str(getattr(detail, "code", "error")), str(detail))
    return response

from django.urls import URLPattern, path, re_path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from routeplanner.api.views import HealthView, RoutePlanView, route_plan_map

urlpatterns: list[URLPattern] = [
    path("", RedirectView.as_view(pattern_name="docs"), name="home"),
    path("api/v1/route-plans/", RoutePlanView.as_view(), name="route-plans"),
    re_path(
        r"^api/v1/route-plans/(?P<plan_id>[0-9a-f]{16})/map/$",
        route_plan_map,
        name="route-plan-map",
    ),
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

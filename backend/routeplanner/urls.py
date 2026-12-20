from django.urls import URLPattern, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from routeplanner.api.views import HealthView, PlaceSearchView, RoutePlanView, route_plan_map

urlpatterns: list[URLPattern] = [
    path("", RedirectView.as_view(pattern_name="docs"), name="home"),
    path("api/v1/route-plans/", RoutePlanView.as_view(), name="route-plans"),
    path("api/v1/route-plans/map/", route_plan_map, name="route-plan-map"),
    path("api/v1/places/", PlaceSearchView.as_view(), name="places"),
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

from django.apps import AppConfig


class RouteplannerConfig(AppConfig):
    name = "routeplanner"
    verbose_name = "Route planner"

    def ready(self) -> None:
        # Load the fuel stops and the US outline once, at start-up, not on the first request.
        from routeplanner.services.stops import get_catalog
        from routeplanner.services.usa import in_usa

        get_catalog()
        in_usa(39.8, -98.6)

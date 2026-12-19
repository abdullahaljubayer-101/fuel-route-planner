from django.apps import AppConfig


class RouteplannerConfig(AppConfig):
    name = "routeplanner"
    verbose_name = "Route planner"

    def ready(self) -> None:
        # Load the fuel stops, the place tables and the US outline once, at start-up, so the
        # first request does not pay for reading them.
        from routeplanner.services.geocoding import local_lookup
        from routeplanner.services.place_search import search_places
        from routeplanner.services.stops import get_catalog
        from routeplanner.services.usa import in_usa

        get_catalog()
        local_lookup("Tulsa, OK")
        in_usa(39.8, -98.6)
        search_places("Tulsa")

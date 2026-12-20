from routeplanner.api.serializers import LocationField, RoutePlanRequestSerializer


def test_coordinates_become_text_the_geocoder_reads_without_a_call() -> None:
    serializer = RoutePlanRequestSerializer(
        data={"start": {"lat": 36.15, "lon": -95.99}, "finish": "  Dallas,   TX "}
    )
    assert serializer.is_valid()
    assert serializer.validated_data["start"] == "36.150000,-95.990000"
    assert serializer.validated_data["finish"] == "Dallas, TX"
    assert "options" not in serializer.validated_data


def test_location_field_writes_text_back_unchanged() -> None:
    assert LocationField().to_representation("Dallas, TX") == "Dallas, TX"

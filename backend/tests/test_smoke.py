from django.test import Client


def test_openapi_schema_is_served() -> None:
    response = Client().get("/api/schema/")
    assert response.status_code == 200

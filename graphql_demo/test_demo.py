"""Smoke tests for the standalone Strawberry GraphQL demo schema."""

from demo_schema import schema


def test_sensor_query_returns_demo_sensors():
    result = schema.execute_sync(
        """
        query {
          sensors {
            id
            name
          }
        }
        """
    )

    assert result.errors is None
    assert len(result.data["sensors"]) == 3
    assert result.data["sensors"][0]["name"] == "Capteur parcelle 1"


def test_telemetry_query_returns_demo_readings():
    result = schema.execute_sync(
        """
        query {
          telemetry {
            sensorId
            soilHumidity
            temperature
            waterFlow
          }
        }
        """
    )

    assert result.errors is None
    assert len(result.data["telemetry"]) == 2
    assert result.data["telemetry"][0]["soilHumidity"] == 18.5

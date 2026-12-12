from django.utils import timezone
from rest_framework import serializers

from .weather import HEATMAP_HOURS, HOUR, last_forecast_hour


class DepartureField(serializers.DateTimeField):
    def enforce_timezone(self, value):
        if timezone.is_naive(value):
            raise serializers.ValidationError("Include a UTC offset or Z.")
        return super().enforce_timezone(value)


class CoordinatesSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class TripSerializer(serializers.Serializer):
    origin_coordinates = CoordinatesSerializer(required=False)
    destination_coordinates = CoordinatesSerializer(required=False)
    origin = serializers.CharField(max_length=200)
    destination = serializers.CharField(max_length=200)
    departure_at = DepartureField()
    load_weight_lb = serializers.IntegerField(min_value=0)
    interval_miles = serializers.ChoiceField(choices=(10, 25, 50), default=25)

    def validate_departure_at(self, value):
        now = timezone.now()
        if value < now.replace(second=0, microsecond=0):
            raise serializers.ValidationError("Choose a current or future departure.")
        if value > last_forecast_hour() - HEATMAP_HOURS * HOUR:
            raise serializers.ValidationError(
                "Choose an earlier departure to allow for a full 48-hour forecast."
            )
        return value

    def validate(self, attrs):
        if attrs["origin"].casefold() == attrs["destination"].casefold():
            raise serializers.ValidationError(
                {"destination": ["Choose a destination different from the origin."]}
            )
        return attrs

from django.urls import path
from rest_framework.decorators import api_view
from rest_framework.response import Response

from routing.views import location_suggestions, plan_trip


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/locations/", location_suggestions, name="location-suggestions"),
    path("api/routes/", plan_trip, name="plan-trip"),
]

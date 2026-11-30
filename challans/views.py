from datetime import datetime, time, timedelta
from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from accounts.permissions import RolePermission
from common.views import DocumentDownloadMixin
from common.serializers import date_range
from rentals.models import Rental
from .models import Challan
from .serializers import ChallanSerializer, RentalSuggestionSerializer

class ChallanViewSet(DocumentDownloadMixin, viewsets.ModelViewSet):
    queryset = Challan.objects.select_related("vehicle", "rental", "customer")
    serializer_class = ChallanSerializer
    permission_classes = [RolePermission]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["vehicle", "payment_status", "rental"]
    search_fields = ["challan_number", "violation_type", "vehicle__registration_number"]
    ordering_fields = ["challan_date", "amount", "created_at"]
    def get_queryset(self):
        qs = self.queryset
        period = date_range(self.request.query_params)
        start = period.get("start")
        end = period.get("end")
        if start:
            qs = qs.filter(challan_date__gte=start)
        if end:
            qs = qs.filter(challan_date__lte=end)
        return qs
    @action(detail=False, methods=["get"], url_path="rental-suggestions")
    def rental_suggestions(self, request):
        query = RentalSuggestionSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = query.validated_data
        day = data.get("challan_date")
        if day is None:
            # The current frontend sends midnight through the legacy parameter.
            day = timezone.localdate(data["incident_at"])
        start = timezone.make_aware(datetime.combine(day, time.min))
        end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))
        qs = Rental.objects.select_related("customer").filter(vehicle_id=data["vehicle"],
            actual_start_datetime__lt=end, status__in=[Rental.Status.ACTIVE, Rental.Status.COMPLETED])
        qs = qs.filter(Q(actual_return_datetime__gt=start) | Q(actual_return_datetime__isnull=True))
        return Response([{"id": rental.id, "booking_number": rental.booking_number,
            "customer_id": rental.customer_id, "customer_name": rental.customer.name} for rental in qs[:10]])

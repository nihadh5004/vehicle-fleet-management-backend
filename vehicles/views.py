from django.db import transaction
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from accounts.permissions import RolePermission
from rentals.models import Rental
from .models import Vehicle
from .serializers import VehicleSerializer

class VehicleViewSet(viewsets.ModelViewSet):
    serializer_class = VehicleSerializer
    permission_classes = [RolePermission]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["operational_state", "vehicle_type", "manufacturer", "model"]
    search_fields = ["registration_number", "manufacturer", "model"]
    ordering_fields = ["registration_number", "manufacturing_year", "created_at"]
    @transaction.atomic
    def update(self, request, *args, **kwargs):
        vehicle = get_object_or_404(Vehicle.objects.select_for_update(), pk=kwargs["pk"])
        serializer = self.get_serializer(vehicle, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        new_state = serializer.validated_data.get("operational_state")
        if new_state and new_state != Vehicle.State.AVAILABLE and Rental.objects.filter(
            vehicle=vehicle, status__in=[Rental.Status.RESERVED, Rental.Status.ACTIVE]).exists():
            raise serializers.ValidationError({"operational_state": "Cancel or complete outstanding rentals before changing this state."})
        serializer.save()
        return Response(self.get_serializer(self.get_queryset().get(pk=vehicle.pk)).data)
    def get_queryset(self):
        now = timezone.now()
        qs = Vehicle.objects.annotate(
            has_active=Exists(Rental.objects.filter(vehicle=OuterRef("pk"), status=Rental.Status.ACTIVE)),
            has_current_reservation=Exists(Rental.objects.filter(vehicle=OuterRef("pk"), status=Rental.Status.RESERVED,
                allocation_start_datetime__lte=now, expected_return_datetime__gt=now)),
        )
        status = self.request.query_params.get("status")
        if status == "RENTED":
            qs = qs.filter(has_active=True)
        elif status == "RESERVED":
            qs = qs.filter(operational_state=Vehicle.State.AVAILABLE, has_active=False, has_current_reservation=True)
        elif status == "AVAILABLE":
            qs = qs.filter(operational_state=Vehicle.State.AVAILABLE, has_active=False, has_current_reservation=False)
        elif status in (Vehicle.State.SERVICE, Vehicle.State.UNAVAILABLE, Vehicle.State.RETIRED):
            qs = qs.filter(operational_state=status)
        return qs
    @action(detail=False, methods=["get"])
    def available(self, request):
        parser = serializers.DateTimeField()
        try:
            start = parser.run_validation(request.query_params.get("start"))
            end = parser.run_validation(request.query_params.get("end"))
        except serializers.ValidationError as error:
            raise serializers.ValidationError({"period": error.detail})
        if start >= end:
            raise serializers.ValidationError({"end": "Must be after start."})
        now = timezone.now()
        conflicts = Rental.objects.filter(vehicle=OuterRef("pk"), status__in=[Rental.Status.RESERVED, Rental.Status.ACTIVE],
            allocation_start_datetime__lt=end, expected_return_datetime__gt=start)
        overdue = Rental.objects.filter(vehicle=OuterRef("pk"), status=Rental.Status.ACTIVE, expected_return_datetime__lt=now)
        qs = self.filter_queryset(self.get_queryset().filter(operational_state=Vehicle.State.AVAILABLE)
            .annotate(has_conflict=Exists(conflicts), has_overdue=Exists(overdue)).filter(has_conflict=False, has_overdue=False))
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from accounts.permissions import RolePermission
from common.serializers import date_range
from .models import Rental
from .serializers import RentalSerializer, StartSerializer, ExtendSerializer, ReturnSerializer, RentalExtensionSerializer
from .services import create_booking, start_rental, extend_rental, complete_rental, cancel_rental

class RentalViewSet(viewsets.ModelViewSet):
    serializer_class = RentalSerializer
    permission_classes = [RolePermission]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["status", "vehicle", "customer"]
    search_fields = ["booking_number", "customer__name", "customer__phone", "vehicle__registration_number"]
    ordering_fields = ["booking_date", "rental_start_datetime", "expected_return_datetime"]
    action_roles = {"create": ("Admin", "Manager", "Staff"), "start": ("Admin", "Manager", "Staff"),
                    "return_rental": ("Admin", "Manager", "Staff"), "extend": ("Admin", "Manager"), "cancel": ("Admin", "Manager")}
    def get_queryset(self):
        qs = Rental.objects.select_related("customer", "vehicle", "return_record").prefetch_related("extensions", "extensions__extended_by")
        if self.request.query_params.get("overdue") == "true":
            qs = qs.filter(status=Rental.Status.ACTIVE, expected_return_datetime__lt=timezone.now())
        period = date_range(self.request.query_params)
        start = period.get("start")
        end = period.get("end")
        if start:
            qs = qs.filter(rental_start_datetime__date__gte=start)
        if end:
            qs = qs.filter(rental_start_datetime__date__lte=end)
        return qs
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rental = create_booking(serializer.validated_data, request.user)
        return Response(self.get_serializer(rental).data, status=201)
    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        rental_id = self.get_object().pk
        data = StartSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        rental = start_rental(rental_id, **data.validated_data)
        return Response(self.get_serializer(rental).data)
    @action(detail=True, methods=["post"])
    def extend(self, request, pk=None):
        rental_id = self.get_object().pk
        data = ExtendSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        extension = extend_rental(rental_id, actor=request.user, **data.validated_data)
        return Response(RentalExtensionSerializer(extension).data, status=201)
    @action(detail=True, methods=["post"], url_path="return")
    def return_rental(self, request, pk=None):
        rental_id = self.get_object().pk
        data = ReturnSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        record = complete_rental(rental_id, actor=request.user, **data.validated_data)
        return Response(self.get_serializer(record.rental).data)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        rental = cancel_rental(self.get_object().pk)
        return Response(self.get_serializer(rental).data)
    @action(detail=True, methods=["get"])
    def extensions(self, request, pk=None):
        rental = self.get_object()
        return Response(RentalExtensionSerializer(rental.extensions.all(), many=True).data)

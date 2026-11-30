from datetime import datetime, time, timedelta
from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from accounts.permissions import RolePermission
from challans.models import Challan
from expenses.models import Expense
from rentals.models import Rental
from rentals.serializers import RentalSerializer
from vehicles.models import Vehicle

class DashboardViewSet(viewsets.ViewSet):
    permission_classes = [RolePermission]
    http_method_names = ["get", "head", "options"]
    def _range_today(self):
        today = timezone.localdate()
        zone = timezone.get_current_timezone()
        return timezone.make_aware(datetime.combine(today, time.min), zone), timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min), zone)
    @action(detail=False, methods=["get"])
    def summary(self, request):
        now = timezone.now()
        start, end = self._range_today()
        active_vehicle_ids = Rental.objects.filter(status=Rental.Status.ACTIVE).values("vehicle_id")
        current_reserved_ids = Rental.objects.filter(status=Rental.Status.RESERVED, allocation_start_datetime__lte=now,
            expected_return_datetime__gt=now).values("vehicle_id")
        month_start = start.date().replace(day=1)
        return Response({
            "total_vehicles": Vehicle.objects.count(),
            "available_vehicles": Vehicle.objects.filter(operational_state=Vehicle.State.AVAILABLE).exclude(id__in=active_vehicle_ids).exclude(id__in=current_reserved_ids).count(),
            "rented_vehicles": Vehicle.objects.filter(id__in=active_vehicle_ids).count(),
            "reserved_vehicles": Vehicle.objects.filter(id__in=current_reserved_ids).count(),
            "service_vehicles": Vehicle.objects.filter(operational_state=Vehicle.State.SERVICE).count(),
            "active_rentals": Rental.objects.filter(status=Rental.Status.ACTIVE).count(),
            "due_today": Rental.objects.filter(status=Rental.Status.ACTIVE, expected_return_datetime__gte=start, expected_return_datetime__lt=end).count(),
            "overdue_rentals": Rental.objects.filter(status=Rental.Status.ACTIVE, expected_return_datetime__lt=now).count(),
            "pending_challans": Challan.objects.filter(payment_status=Challan.PaymentStatus.PENDING).count(),
            "expenses_this_month": Expense.objects.filter(expense_date__gte=month_start, expense_date__lte=start.date()).aggregate(total=Sum("amount"))["total"] or 0,
        })
    @action(detail=False, methods=["get"], url_path="due-today")
    def due_today(self, request):
        start, end = self._range_today()
        qs = Rental.objects.select_related("customer", "vehicle", "return_record").prefetch_related("extensions").filter(
            status=Rental.Status.ACTIVE, expected_return_datetime__gte=start, expected_return_datetime__lt=end).order_by("expected_return_datetime")[:20]
        return Response(RentalSerializer(qs, many=True).data)
    @action(detail=False, methods=["get"])
    def overdue(self, request):
        qs = Rental.objects.select_related("customer", "vehicle", "return_record").prefetch_related("extensions").filter(
            status=Rental.Status.ACTIVE, expected_return_datetime__lt=timezone.now()).order_by("expected_return_datetime")[:20]
        return Response(RentalSerializer(qs, many=True).data)
    @action(detail=False, methods=["get"])
    def recent(self, request):
        qs = Rental.objects.select_related("customer", "vehicle", "return_record").prefetch_related("extensions").order_by("-updated_at")[:10]
        return Response(RentalSerializer(qs, many=True).data)
    @action(detail=False, methods=["get"], url_path="expense-summary")
    def expense_summary(self, request):
        month_start = timezone.localdate().replace(day=1)
        qs = Expense.objects.filter(expense_date__gte=month_start).values("expense_type").annotate(total=Sum("amount"), count=Count("id")).order_by("expense_type")
        return Response(list(qs))

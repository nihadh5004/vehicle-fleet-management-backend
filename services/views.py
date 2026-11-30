from django.db import transaction
from rest_framework import viewsets
from accounts.permissions import RolePermission
from expenses.models import Expense
from .models import ServiceRecord
from .serializers import ServiceRecordSerializer

class ServiceViewSet(viewsets.ModelViewSet):
    queryset = ServiceRecord.objects.select_related("vehicle", "expense", "created_by")
    serializer_class = ServiceRecordSerializer
    permission_classes = [RolePermission]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["vehicle", "service_type"]
    search_fields = ["work_done", "vehicle__registration_number"]
    ordering_fields = ["service_date", "created_at"]
    @transaction.atomic
    def perform_create(self, serializer):
        data = serializer.validated_data
        expense = Expense.objects.create(vehicle=data["vehicle"], expense_type=Expense.Type.SERVICE,
            amount=data["total_amount"],
            expense_date=data["service_date"], description=data["work_done"], created_by=self.request.user)
        serializer.save(expense=expense, created_by=self.request.user)
    @transaction.atomic
    def perform_update(self, serializer):
        serializer.instance = ServiceRecord.objects.select_for_update().get(pk=serializer.instance.pk)
        instance = serializer.save()
        expense = Expense.objects.select_for_update().get(pk=instance.expense_id)
        expense.vehicle = instance.vehicle
        expense.amount = instance.total_amount
        expense.expense_date = instance.service_date
        expense.description = instance.work_done
        expense.save()

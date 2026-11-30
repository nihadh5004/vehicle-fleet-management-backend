from rest_framework import viewsets
from accounts.permissions import RolePermission
from common.serializers import date_range
from .models import Expense
from .serializers import ExpenseSerializer

class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.select_related("vehicle", "created_by", "service_record")
    serializer_class = ExpenseSerializer
    permission_classes = [RolePermission]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["vehicle", "expense_type"]
    search_fields = ["description", "vehicle__registration_number"]
    ordering_fields = ["expense_date", "amount", "created_at"]
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
    def get_queryset(self):
        qs = self.queryset
        period = date_range(self.request.query_params)
        start = period.get("start")
        end = period.get("end")
        if start:
            qs = qs.filter(expense_date__gte=start)
        if end:
            qs = qs.filter(expense_date__lte=end)
        return qs
    def perform_update(self, serializer):
        if hasattr(serializer.instance, "service_record"):
            from rest_framework.exceptions import ValidationError
            raise ValidationError("Edit the linked service record instead.")
        serializer.save()

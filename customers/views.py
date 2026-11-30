from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Q
from accounts.permissions import RolePermission
from .models import Customer
from .serializers import CustomerSerializer

class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [RolePermission]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["city", "state"]
    search_fields = ["name", "phone", "driving_license_number", "email"]
    ordering_fields = ["name", "created_at"]
    action_roles = {"create": ("Admin", "Manager", "Staff")}
    @action(detail=False, methods=["get"])
    def duplicates(self, request):
        phone = "".join(ch for ch in request.query_params.get("phone", "") if ch.isdigit() or ch == "+")
        licence = request.query_params.get("licence", "").strip()
        criteria = Q()
        if len(phone.replace("+", "")) >= 10:
            criteria |= Q(phone=phone)
        if len(licence) >= 5:
            criteria |= Q(driving_license_number__iexact=licence)
        if not criteria:
            return Response([])
        return Response(CustomerSerializer(Customer.objects.filter(criteria)[:10], many=True).data)

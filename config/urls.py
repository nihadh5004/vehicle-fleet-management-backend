from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from accounts.views import LogoutView, MeView, RentalTokenObtainPairView
from rest_framework_simplejwt.views import TokenRefreshView
from vehicles.views import VehicleViewSet
from customers.views import CustomerViewSet
from rentals.views import RentalViewSet
from expenses.views import ExpenseViewSet
from services.views import ServiceViewSet
from challans.views import ChallanViewSet
from dashboard.views import DashboardViewSet

router = DefaultRouter()
for prefix, view, base in [
    ("vehicles", VehicleViewSet, "vehicle"), ("customers", CustomerViewSet, "customer"),
    ("rentals", RentalViewSet, "rental"), ("expenses", ExpenseViewSet, "expense"),
    ("services", ServiceViewSet, "service"), ("challans", ChallanViewSet, "challan"),
    ("dashboard", DashboardViewSet, "dashboard"),
]:
    router.register(prefix, view, basename=base)
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/login/", RentalTokenObtainPairView.as_view()),
    path("api/auth/refresh/", TokenRefreshView.as_view()),
    path("api/auth/logout/", LogoutView.as_view()),
    path("api/auth/me/", MeView.as_view()),
    path("api/", include(router.urls)),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


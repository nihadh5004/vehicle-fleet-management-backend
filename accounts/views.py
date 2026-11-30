from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken
from accounts.permissions import role

class RentalTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        if not role(self.user):
            raise serializers.ValidationError("Your account has no application role.")
        data["user"] = {"id": self.user.id, "username": self.user.username, "display_name": str(self.user), "role": role(self.user)}
        return data

class RentalTokenObtainPairView(TokenObtainPairView):
    serializer_class = RentalTokenObtainPairSerializer

class MeView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        return Response({"id": request.user.id, "username": request.user.username, "display_name": str(request.user), "role": role(request.user)})

class LogoutView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        token = request.data.get("refresh")
        if not token:
            raise serializers.ValidationError({"refresh": "Required."})
        try:
            RefreshToken(token).blacklist()
        except Exception:
            raise serializers.ValidationError({"refresh": "Invalid token."})
        return Response(status=204)


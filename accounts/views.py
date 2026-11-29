from django.contrib.auth import authenticate
from knox.models import get_token_model
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import LoginSerializer, UserSerializer
from accounts.throttling import LoginRateThrottle


class LoginView(APIView):
    authentication_classes = []  # a stale token in the header must not block login
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)  # responds 400 with field errors

        # Returns None for a wrong password, unknown user or deactivated user alike.
        user = authenticate(request, **serializer.validated_data)
        if user is None:
            # 400, not 401: in this API 401 always means "your session is not valid".
            return Response({"detail": "Invalid username or password."}, status=400)

        # Only a hash is stored. This response is the one time the token is visible.
        record, token = get_token_model().objects.create(user=user)
        return Response(
            {"token": token, "expiry": record.expiry, "user": UserSerializer(user).data}
        )


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

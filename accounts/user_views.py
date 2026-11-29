"""User administration. Every view here is admin only."""
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import services
from accounts.permissions import IsAdmin
from accounts.serializers import (
    CreateUserSerializer,
    ManagedUserSerializer,
    RoleSerializer,
    SetPasswordSerializer,
)


class AdminAPIView(APIView):
    permission_classes = [IsAdmin]


def validated(serializer_class, request):
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class UserListCreateView(AdminAPIView):
    def get(self, request):
        return Response(ManagedUserSerializer(services.list_users(), many=True).data)

    def post(self, request):
        user = services.create_user(**validated(CreateUserSerializer, request))
        return Response(ManagedUserSerializer(user).data, status=201)


class UserDetailView(AdminAPIView):
    def patch(self, request, user_id):
        user = services.change_role(user_id, **validated(RoleSerializer, request))
        return Response(ManagedUserSerializer(user).data)


class SetPasswordView(AdminAPIView):
    def post(self, request, user_id):
        services.set_password(user_id, **validated(SetPasswordSerializer, request))
        return Response(status=204)


class DeactivateUserView(AdminAPIView):
    def post(self, request, user_id):
        user = services.deactivate_user(user_id)
        return Response(ManagedUserSerializer(user).data)

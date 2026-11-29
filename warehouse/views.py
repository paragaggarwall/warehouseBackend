"""Controllers: check access, validate input, call a service, shape the response."""
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import CanOperateStock, CanViewDashboard
from warehouse import services
from warehouse.serializers import LoadPalletSerializer, PalletSerializer, ShuttleSerializer


class MapView(APIView):
    # No permission_classes: the default allows any signed-in user.
    def get(self, request):
        return Response(services.get_map())


class ShuttleView(APIView):
    def get(self, request):
        return Response(ShuttleSerializer(services.get_shuttle()).data)


class LoadPalletView(APIView):
    permission_classes = [CanOperateStock]

    def post(self, request):
        serializer = LoadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pallet = services.load_pallet(user=request.user, **serializer.validated_data)
        return Response(PalletSerializer(pallet).data, status=201)


class UnloadPalletView(APIView):
    permission_classes = [CanOperateStock]

    def post(self, request, pallet_id):
        pallet = services.unload_pallet(user=request.user, pallet_id=pallet_id)
        return Response(PalletSerializer(pallet).data)


class DashboardView(APIView):
    permission_classes = [CanViewDashboard]

    def get(self, request):
        return Response(services.get_dashboard())

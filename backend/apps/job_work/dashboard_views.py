from rest_framework import permissions, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import HasCompany
from apps.parties.models import Party

from .dashboard import build_job_work_dashboard


class DashboardQuerySerializer(serializers.Serializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    party = serializers.IntegerField(required=False, min_value=1)


class JobWorkDashboardView(APIView):
    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request):
        params = DashboardQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        start = params.validated_data.get("start_date")
        end = params.validated_data.get("end_date")
        if (start is None) != (end is None):
            raise ValidationError(
                {"date_range": "Provide both start_date and end_date, or neither."}
            )
        if start is not None and start > end:
            raise ValidationError({"start_date": "Start date must be on or before end date."})
        party_id = params.validated_data.get("party")
        if (
            party_id
            and not Party.objects.filter(pk=party_id, company_id=request.user.company_id).exists()
        ):
            raise ValidationError({"party": "Invalid party for this company."})
        return Response(build_job_work_dashboard(request.user.company_id, start, end, party_id))

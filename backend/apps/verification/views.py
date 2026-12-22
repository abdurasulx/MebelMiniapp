from django.http import FileResponse
from rest_framework import permissions, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.companies.models import Company

from . import services
from .models import VerificationApplication as App
from .models import VerificationDocument
from .serializers import ApplicationSerializer


def _company_for_owner(request, slug):
    company = Company.objects.filter(slug=slug, is_deleted=False).first()
    if company is None:
        raise NotFound("Firma topilmadi")
    if company.owner_id != request.user.id:  # begona firma: mavjudligi ham sezdirilmaydi
        raise NotFound("Firma topilmadi")
    return company


def _admin_only(request):
    if request.user.role != "platform_admin":
        raise PermissionDenied("Faqat platforma administratori")


def _qs():
    return App.objects.select_related("company").prefetch_related("documents", "events")


class CompanyVerificationView(APIView):
    """`GET /companies/<slug>/verification/` — firma egasi: holat, joriy ariza va tarix."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, slug):
        company = _company_for_owner(request, slug)
        apps = list(_qs().filter(company=company))
        latest = apps[0] if apps else None
        approved = next((a for a in apps if a.status == App.Status.APPROVED), None)
        return Response({
            "is_verified": company.is_verified,
            "verified_at": company.verified_at,
            # Hujjatsiz, qo'lda belgilangan (eski) tasdiq
            "legacy": bool(company.is_verified and approved is None),
            "can_apply": not company.is_verified and not (latest and latest.status == App.Status.SUBMITTED),
            "latest": ApplicationSerializer(latest).data if latest else None,
            "history": ApplicationSerializer(apps[1:], many=True).data,
        })


class CompanyVerificationApplyView(APIView):
    """`POST /companies/<slug>/verification/applications/` (multipart: kind, legal_name, identifier,
    representative_name, consent, files)."""

    permission_classes = (permissions.IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def post(self, request, slug):
        company = _company_for_owner(request, slug)
        app = services.submit_application(
            company, request.user,
            {**request.data.dict(), "doc_types": request.data.getlist("doc_types")} if hasattr(request.data, "getlist") else request.data,
            request.FILES.getlist("files"),
        )
        return Response(ApplicationSerializer(_qs().get(pk=app.pk)).data, status=status.HTTP_201_CREATED)


class AdminVerificationListView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        _admin_only(request)
        qs = _qs()
        st = request.query_params.get("status")
        if st:
            qs = qs.filter(status=st)
        company = request.query_params.get("company")
        if company:
            qs = qs.filter(company__slug=company)
        return Response(ApplicationSerializer(qs[:200], many=True).data)


class AdminVerificationDetailView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, pk):
        _admin_only(request)
        app = _qs().filter(pk=pk).first()
        if app is None:
            raise NotFound("Ariza topilmadi")
        # Oldingi qarorlar yonma-yon ko'rinishi uchun shu firmaning boshqa arizalari ham beriladi
        others = _qs().filter(company=app.company).exclude(pk=app.pk)
        return Response({**ApplicationSerializer(app).data, "previous": ApplicationSerializer(others, many=True).data})


class AdminVerificationDecisionView(APIView):
    """`POST /admin/verifications/<id>/decision/` {decision: approve|reject, reason, version}."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, pk):
        _admin_only(request)
        try:
            app = services.decide(pk, request.user, request.data.get("decision"), request.data.get("reason"), request.data.get("version"))
        except App.DoesNotExist:
            raise NotFound("Ariza topilmadi")
        except services.Conflict as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(ApplicationSerializer(_qs().get(pk=app.pk)).data)


class AdminVerificationRevokeView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, pk):
        _admin_only(request)
        try:
            app = services.revoke(pk, request.user, request.data.get("reason"))
        except App.DoesNotExist:
            raise NotFound("Ariza topilmadi")
        except services.Conflict as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(ApplicationSerializer(_qs().get(pk=app.pk)).data)


class VerificationDocumentDownloadView(APIView):
    """Hujjatni yuklab olish: faqat arizachi firma egasi yoki platforma administratori (har safar tekshiriladi)."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, pk):
        doc = VerificationDocument.objects.select_related("application__company").filter(pk=pk, is_deleted=False).first()
        if doc is None:
            raise NotFound("Hujjat topilmadi")
        company = doc.application.company
        if not (request.user.role == "platform_admin" or company.owner_id == request.user.id):
            raise NotFound("Hujjat topilmadi")
        services.log_document_view(doc, request.user)
        resp = FileResponse(doc.file.open("rb"), content_type=doc.content_type)
        resp["Content-Disposition"] = f'attachment; filename="{doc.original_name}"'
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "private, no-store"
        return resp

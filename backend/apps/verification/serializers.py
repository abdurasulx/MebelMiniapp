from rest_framework import serializers

from .models import VerificationApplication, VerificationDocument, VerificationEvent


class DocumentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = VerificationDocument
        fields = ("id", "doc_type", "original_name", "content_type", "size", "download_url")

    def get_download_url(self, obj):
        # Faqat huquq tekshiriladigan endpoint (ommaviy fayl URL'i YO'Q).
        return f"/api/v1/verification-documents/{obj.id}/download/"


class EventSerializer(serializers.ModelSerializer):
    class Meta:
        model = VerificationEvent
        fields = ("action", "old_status", "new_status", "reason", "created_at")


class ApplicationSerializer(serializers.ModelSerializer):
    """Firma egasi va administrator uchun (identifikator ko'rinadi). Ommaviy API'ga CHIQMAYDI."""

    status_display = serializers.CharField(source="get_status_display", read_only=True)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    company_slug = serializers.CharField(source="company.slug", read_only=True)
    documents = DocumentSerializer(many=True, read_only=True)
    events = EventSerializer(many=True, read_only=True)

    class Meta:
        model = VerificationApplication
        fields = (
            "id", "company", "company_name", "company_slug", "kind", "kind_display", "legal_name", "identifier",
            "representative_name", "version", "status", "status_display", "submitted_at", "decided_at", "reason",
            "documents", "events",
        )

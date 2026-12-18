from rest_framework import serializers

from .models import Delivery, DeliveryEvent


class DeliveryEventSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = DeliveryEvent
        fields = ("id", "status", "status_display", "note", "created_at")
        read_only_fields = fields


class DeliverySerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    order_id = serializers.UUIDField(read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    pickup_address = serializers.CharField(source="company.address", read_only=True)
    pickup_latitude = serializers.DecimalField(source="company.latitude", max_digits=9, decimal_places=6, read_only=True)
    pickup_longitude = serializers.DecimalField(source="company.longitude", max_digits=9, decimal_places=6, read_only=True)
    courier_name = serializers.CharField(source="courier.user.first_name", read_only=True, default=None)
    customer_phone = serializers.CharField(source="order.phone", read_only=True)
    address = serializers.CharField(source="order.address", read_only=True)
    latitude = serializers.DecimalField(source="order.latitude", max_digits=9, decimal_places=6, read_only=True)
    longitude = serializers.DecimalField(source="order.longitude", max_digits=9, decimal_places=6, read_only=True)
    note = serializers.CharField(source="order.note", read_only=True)
    items = serializers.SerializerMethodField()
    events = DeliveryEventSerializer(many=True, read_only=True)

    class Meta:
        model = Delivery
        fields = (
            "id", "order_id", "company", "company_name", "status", "status_display", "attempt_no",
            "courier", "courier_name", "failure_reason",
            "pickup_address", "pickup_latitude", "pickup_longitude",
            "customer_phone", "address", "latitude", "longitude", "note", "items", "events",
            "assigned_at", "picked_up_at", "delivered_at", "created_at",
        )
        read_only_fields = fields

    def get_items(self, obj):
        return [
            {
                "product_name": i.product_name, "variant_name": i.variant_name,
                "width": str(i.width), "height": str(i.height), "depth": str(i.depth),
                "quantity": i.quantity,
            }
            for i in obj.order.items.filter(is_deleted=False)
        ]

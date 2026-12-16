from django.core.management.base import BaseCommand

from apps.products.models import Product
from apps.products.rendering import store


class Command(BaseCommand):
    help = "Avval o'chirilgan variantlardan qolib ketgan avtomatik rasmlarni tozalaydi (bir marta)."

    def handle(self, *args, **options):
        products = Product.objects.filter(variants__is_deleted=True, is_deleted=False).distinct()
        for product in products:
            store.after_variant_removed(product)
        self.stdout.write(self.style.SUCCESS(f"tekshirildi: {products.count()} ta mahsulot"))

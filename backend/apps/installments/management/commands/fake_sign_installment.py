from django.core.management.base import BaseCommand, CommandError

from apps.installments.models import FakeContract, InstallmentContract


class Command(BaseCommand):
    help = "SINOV (INSTALLMENT_MODE=fake): buyurtma shartnomasini 'imzolangan' qiladi. Haqiqiy rejimda ishlamaydi."

    def add_arguments(self, parser):
        parser.add_argument("order_id")

    def handle(self, *args, **opts):
        from django.conf import settings

        if getattr(settings, "INSTALLMENT_MODE", "off") != "fake":
            raise CommandError("Faqat INSTALLMENT_MODE=fake rejimida")
        c = InstallmentContract.objects.filter(order_id=opts["order_id"]).first()
        if c is None or not c.external_contract_id:
            raise CommandError("Shartnoma topilmadi yoki hali yaratilmagan")
        FakeContract.objects.filter(pk=int(c.external_contract_id)).update(is_signed=True)
        self.stdout.write("Imzolandi (sinov). Endi sync_installments yoki mijoz sahifasini yangilang.")

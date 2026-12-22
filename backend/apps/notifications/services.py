from .models import Notification, NotificationType
from .push import send_push
from .ws import push_unread_count


def notify_order_status(order):
    """Mijozga buyurtma holati o'zgarganda yuboriladi (qarang
    apps.orders.views.OrderViewSet.set_status)."""
    if not order.customer_id:
        return
    title = "Buyurtma holati yangilandi"
    body = f"Buyurtmangiz holati: {order.get_status_display()}"
    Notification.objects.create(
        recipient_id=order.customer_id,
        notif_type=NotificationType.ORDER_STATUS,
        title=title,
        body=body,
        order=order,
    )
    send_push(order.customer, title, body, data={"type": "order_status", "order_id": str(order.id)})
    push_unread_count(order.customer_id)


def notify_task_assigned(step):
    """Xodimga qo'lda vazifa tayinlanganda yuboriladi (qarang
    apps.workflow.views.WorkflowStepInstanceViewSet.perform_create)."""
    if not step.employee_id or not step.employee.user_id:
        return
    title = "Sizga yangi vazifa tayinlandi"
    Notification.objects.create(
        recipient_id=step.employee.user_id,
        notif_type=NotificationType.TASK_ASSIGNED,
        title=title,
        body=step.name,
        workflow_instance=step,
    )
    send_push(step.employee.user, title, step.name, data={"type": "task_assigned", "step_id": str(step.id)})
    push_unread_count(step.employee.user_id)


def notify_pool_open(step):
    """Xodimi biriktirilmagan ("erkin") bosqich boshlanishga tayyor bo'lganda
    (bog'liq bosqichlar tugagach yoki buyurtma yaratilganda) mos lavozimdagi
    BARCHA faol xodimlarga yuboriladi — ular ilovada bu topshiriqni ko'rib,
    zayavka yubora oladi (qarang apps.workflow.views::open/apply)."""
    if not step.role or not step.company_id:
        return
    from apps.companies.models import Employee

    candidates = list(
        Employee.objects.filter(
            company_id=step.company_id, is_active=True, positions__contains=[step.role]
        ).select_related("user")
    )
    Notification.objects.bulk_create(
        [
            Notification(
                recipient_id=emp.user_id,
                notif_type=NotificationType.TASK_POOL_OPEN,
                title="Yangi erkin topshiriq",
                body=step.name,
                workflow_instance=step,
            )
            for emp in candidates
            if emp.user_id
        ]
    )
    for emp in candidates:
        if emp.user_id:
            send_push(
                emp.user, "Yangi erkin topshiriq", step.name,
                data={"type": "task_pool_open", "step_id": str(step.id)},
            )
            push_unread_count(emp.user_id)


def notify_application_rejected(application):
    """Boshqa usta tanlanganda, tasdiqlanmagan zayavka egalariga yuboriladi."""
    if not application.employee.user_id:
        return
    title = "Zayavkangiz rad etildi"
    body = f"{application.step.name} — boshqa usta tanlandi"
    Notification.objects.create(
        recipient_id=application.employee.user_id,
        notif_type=NotificationType.TASK_APPLICATION_REJECTED,
        title=title,
        body=body,
        workflow_instance=application.step,
    )
    send_push(application.employee.user, title, body, data={"type": "task_application_rejected"})
    push_unread_count(application.employee.user_id)


def notify_attendance_rejected(employee, reason):
    """Davomat (ishga kelish/ketish) rad etilganda yoki shubhali deb
    belgilanganda xodimga yuboriladi (qarang apps.attendance.services)."""
    if not employee.user_id:
        return
    title = "Davomat tasdiqlanmadi"
    body = reason
    Notification.objects.create(
        recipient_id=employee.user_id,
        notif_type=NotificationType.ATTENDANCE_REJECTED,
        title=title,
        body=body,
    )
    send_push(employee.user, title, body, data={"type": "attendance_rejected"})
    push_unread_count(employee.user_id)


def notify_custom_order_location_suspicious(order):
    """Usta mijoz uyida turib individual (CUSTOM_PROJECT) buyurtma
    yaratganda qurilma GPS'i soxta (mock-location) deb aniqlansa — firma
    egasiga yuboriladi. Buyurtmaning o'zi baribir yaratiladi (savdoni
    bloklamaslik uchun), admin har birini qo'lda tekshirishi shart emas —
    faqat shubhali holatda xabar oladi (qarang
    apps.custom_orders.services.create_custom_order_on_site)."""
    owner = order.company.owner
    title = "Buyurtma joylashuvi shubhali"
    body = f"{order.company.name}: individual buyurtma #{str(order.id)[:8]} — {order.location_flag_reason}"
    Notification.objects.create(
        recipient_id=owner.id,
        notif_type=NotificationType.CUSTOM_ORDER_LOCATION_SUSPICIOUS,
        title=title,
        body=body,
    )
    send_push(owner, title, body, data={"type": "custom_order_location_suspicious", "order_id": str(order.id)})
    push_unread_count(owner.id)


def notify_material_suggestion(user, material, remnant_width, remnant_length, cut_width, cut_length):
    """Ishlab chiqarishda VARAQ material kerakli bo'lakka mavjud qoldiqdan
    moslashtirilganda yuboriladi — kimga qaysi o'lchamdagi qoldiqdan
    foydalanilgani (isrofni kamaytirish uchun) ma'lum bo'lishi uchun
    (qarang apps.inventory.views._consume_cut_pieces/ProduceView)."""
    title = "Material qoldig'idan foydalanildi"
    body = (
        f"{material.name}: {cut_width}x{cut_length}{material.unit} bo'lak uchun omborda "
        f"{remnant_width}x{remnant_length}{material.unit} qoldiq topilib ishlatildi — "
        "isrofgarchilik kamaydi."
    )
    Notification.objects.create(
        recipient=user,
        notif_type=NotificationType.MATERIAL_SUGGESTION,
        title=title,
        body=body,
    )
    send_push(user, title, body, data={"type": "material_suggestion"})
    push_unread_count(user.id)


def notify_task_available(step):
    """Bog'liq bosqich tugab, keyingi bosqich boshlanishga tayyor bo'lganda
    biriktirilgan xodimga yuboriladi (qarang
    apps.workflow.views.WorkflowStepInstanceViewSet.complete)."""
    if not step.employee_id or not step.employee.user_id:
        return
    title = "Vazifa boshlashga tayyor"
    Notification.objects.create(
        recipient_id=step.employee.user_id,
        notif_type=NotificationType.TASK_AVAILABLE,
        title=title,
        body=step.name,
        workflow_instance=step,
    )
    send_push(step.employee.user, title, step.name, data={"type": "task_available", "step_id": str(step.id)})
    push_unread_count(step.employee.user_id)


def notify_employee_invited(invitation):
    """Firma egasi xodimni `worker_id` orqali ishga taklif qilganda,
    taklif qilingan foydalanuvchiga yuboriladi (qarang
    apps.companies.views.EmployeeInvitationViewSet.perform_create)."""
    title = "Sizni ishga taklif qilishdi"
    body = f"{invitation.company.name} firmasi sizni xodim sifatida taklif qildi"
    Notification.objects.create(
        recipient_id=invitation.invited_user_id,
        notif_type=NotificationType.EMPLOYEE_INVITED,
        title=title,
        body=body,
    )
    send_push(
        invitation.invited_user, title, body,
        data={"type": "employee_invited", "invitation_id": str(invitation.id)},
    )
    push_unread_count(invitation.invited_user_id)


def notify_invitation_accepted(invitation):
    """Taklif qilingan foydalanuvchi qabul qilganda firma egasiga
    yuboriladi (qarang EmployeeInvitationViewSet.accept)."""
    title = "Taklif qabul qilindi"
    body = f"{invitation.invited_user.display_name} taklifingizni qabul qildi"
    Notification.objects.create(
        recipient_id=invitation.company.owner_id,
        notif_type=NotificationType.EMPLOYEE_INVITATION_ACCEPTED,
        title=title,
        body=body,
    )
    send_push(
        invitation.company.owner, title, body,
        data={"type": "employee_invitation_accepted", "invitation_id": str(invitation.id)},
    )
    push_unread_count(invitation.company.owner_id)


def notify_invitation_declined(invitation):
    """Taklif qilingan foydalanuvchi rad etganda firma egasiga yuboriladi
    (qarang EmployeeInvitationViewSet.decline)."""
    title = "Taklif rad etildi"
    body = f"{invitation.invited_user.display_name} taklifingizni rad etdi"
    Notification.objects.create(
        recipient_id=invitation.company.owner_id,
        notif_type=NotificationType.EMPLOYEE_INVITATION_DECLINED,
        title=title,
        body=body,
    )
    send_push(
        invitation.company.owner, title, body,
        data={"type": "employee_invitation_declined", "invitation_id": str(invitation.id)},
    )
    push_unread_count(invitation.company.owner_id)


def notify_deletion_requested(deletion_request):
    """Foydalanuvchi hisobini o'chirishni so'raganda BARCHA platforma
    adminlariga yuboriladi (qarang apps.users.views.AccountDeletionRequestView)."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    title = "Hisobni o'chirish so'rovi"
    body = f"{deletion_request.user.display_name} hisobini o'chirishni so'radi"
    admins = list(User.objects.filter(role=User.Role.PLATFORM_ADMIN, is_active=True))
    Notification.objects.bulk_create(
        [
            Notification(
                recipient=admin,
                notif_type=NotificationType.ACCOUNT_DELETION_REQUESTED,
                title=title,
                body=body,
            )
            for admin in admins
        ]
    )
    for admin in admins:
        send_push(
            admin, title, body,
            data={"type": "account_deletion_requested", "request_id": str(deletion_request.id)},
        )
        push_unread_count(admin.id)


def notify_deletion_reviewed(deletion_request):
    """Admin so'rovni tasdiqlagan/rad etganda so'rov egasiga yuboriladi
    (qarang AdminAccountDeletionApproveView/RejectView)."""
    approved = deletion_request.status == deletion_request.Status.APPROVED
    title = "Hisobingizni o'chirish so'rovi ko'rib chiqildi"
    body = (
        "So'rovingiz tasdiqlandi — hisobingiz o'chirildi."
        if approved
        else "So'rovingiz rad etildi. Savol bo'lsa qo'llab-quvvatlash bilan bog'laning."
    )
    notif_type = (
        NotificationType.ACCOUNT_DELETION_APPROVED
        if approved
        else NotificationType.ACCOUNT_DELETION_REJECTED
    )
    # Diqqat: `approved` holatda user allaqachon anonimlashtirilgan bo'lishi
    # mumkin — shu bois bu chaqiruv reviewer view'da userni anonimlashtirishdan
    # OLDIN amalga oshiriladi (qarang AdminAccountDeletionApproveView).
    Notification.objects.create(
        recipient_id=deletion_request.user_id,
        notif_type=notif_type,
        title=title,
        body=body,
    )
    send_push(deletion_request.user, title, body, data={"type": notif_type})
    push_unread_count(deletion_request.user_id)


def notify_delivery_assigned(delivery):
    """Haydovchiga yangi yetkazish topshirig'i biriktirilganda yuboriladi."""
    courier = delivery.courier
    if courier is None or not courier.user_id:
        return
    title = "Yangi yetkazish topshirig'i"
    body = f"Buyurtma #{str(delivery.order_id)[:8]}"
    Notification.objects.create(
        recipient_id=courier.user_id, notif_type=NotificationType.DELIVERY_ASSIGNED,
        title=title, body=body, order=delivery.order,
    )
    send_push(courier.user, title, body, data={"type": "delivery_assigned", "delivery_id": str(delivery.id)})
    push_unread_count(courier.user_id)


def notify_delivery_needs_courier(delivery):
    """Buyurtma tayyor bo'ldi, lekin haydovchi biriktirilmagan — firma egasiga."""
    owner = delivery.company.owner
    title = "Haydovchi biriktirish kerak"
    body = f"Buyurtma #{str(delivery.order_id)[:8]} yetkazishga tayyor"
    Notification.objects.create(
        recipient_id=owner.id, notif_type=NotificationType.DELIVERY_NEEDS_COURIER,
        title=title, body=body, order=delivery.order,
    )
    send_push(owner, title, body, data={"type": "delivery_needs_courier", "delivery_id": str(delivery.id)})
    push_unread_count(owner.id)


def notify_order_needs_confirmation(order):
    """Sotuvchi mijoz nomidan buyurtma kiritganda mijozga yuboriladi —
    mijoz tasdiqlamaguncha firma buyurtmani qabul qila olmaydi."""
    title = "Buyurtmani tasdiqlang"
    body = f"{order.company.name}: sotuvchi sizning nomingizdan buyurtma kiritdi"
    Notification.objects.create(
        recipient_id=order.customer_id, notif_type=NotificationType.ORDER_NEEDS_CONFIRMATION,
        title=title, body=body, order=order,
    )
    send_push(order.customer, title, body, data={"type": "order_needs_confirmation", "order_id": str(order.id)})
    push_unread_count(order.customer_id)


def notify_order_message(order, title, body, recipient=None):
    """Buyurtmaga bog'liq oddiy xabar (mijozga yoki `recipient`ga): ilovada
    buyurtma sahifasini ochadi (`order_status` turi)."""
    user = recipient or order.customer
    if user is None:
        return
    Notification.objects.create(
        recipient=user, notif_type=NotificationType.ORDER_STATUS, title=title, body=body, order=order
    )
    send_push(user, title, body, data={"type": "order_status", "order_id": str(order.id)})
    push_unread_count(user.id)

from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from apps.ar_collections.views import ARCollectionItemViewSet, ARCollectionViewSet
from apps.attendance.views import AttendanceRecordViewSet, WorkplaceViewSet
from apps.app_versions.views import AppVersionCheckView, AppVersionViewSet
from apps.custom_orders.views import (
    BazisPreviewView,
    CustomOrderCreateView,
    DesignBazisImportView,
    LinkCustomerView,
    DesignVersionViewSet,
    DesignViewSet,
    OrderItemCostViewSet,
)
from apps.ai3d.views import GenerationViewSet, WebhookView, blob as ai3d_blob
from apps.filestore.views import StorageView
from apps.assets.views import Model3DViewerView, Model3DViewSet
from apps.companies.views import (
    CompanyViewSet,
    EmployeeInvitationViewSet,
    EmployeeViewSet,
    ReviewViewSet,
    TariffPlanViewSet,
    UserBlockDetailView,
    UserBlockView,
    WorkerLookupView,
)
from apps.inventory.views import (
    BillOfMaterialViewSet,
    ManufacturedUnitViewSet,
    MaterialMovementViewSet,
    MaterialRemnantViewSet,
    MaterialStockViewSet,
    MaterialViewSet,
    ProduceView,
    ProductMovementViewSet,
    ProductStockViewSet,
    PurchaseOrderViewSet,
    SellUnitsView,
    SupplierViewSet,
    WarehouseViewSet,
)
from apps.cart.views import CartItemViewSet
from apps.deliveries.views import DeliveryViewSet
from apps.verification import views as verification_views
from apps.market_billing import views as billing_views
from apps.installments.views import (
    EligibilityView,
    RatesView,
    FirmPayableViewSet,
    OrderInstallmentRefreshView,
    OrderInstallmentResignView,
    OrderInstallmentView,
)
from apps.likes.views import LikeViewSet
from apps.notifications.views import NotificationViewSet
from apps.orders.seller import SellerCatalogView, SellerOrdersView
from apps.ar_studio.views import (
    ARMaterialAdminViewSet,
    ARProjectViewSet,
    ARPlanAdminViewSet,
    ARSubscriptionAdminViewSet,
    BillingWebhookView,
    EntitlementView,
    MaterialListView,
    PlansView,
    SessionCreateView,
    VerifyPurchaseView,
)
from apps.orders.views import DashboardMetricsView, FinanceSummaryView, OrderViewSet
from apps.production.views import PayslipViewSet
from apps.products.views import (
    CategoryViewSet,
    ProductImageViewSet,
    ProductSearchByImageView,
    ProductViewSet,
    ShowcaseImageViewSet,
    ShowcaseProductViewSet,
    VariantViewSet,
)
from apps.projects.views import (
    DetailAssetViewSet,
    ProjectItemViewSet,
    ProjectViewerView,
    ProjectViewSet,
)
from apps.users.stats import AdminUserStatsView
from apps.users.views import (
    AccountDeletionRequestView,
    AdminAccountDeletionApproveView,
    AdminAccountDeletionRejectView,
    AdminAccountDeletionRequestListView,
    AdminStatsView,
    AdminTokenObtainPairView,
    AppleLinkView,
    AppleLoginView,
    AppleNotificationView,
    AdminUserListView,
    AdminUserToggleActiveView,
    CareerView,
    CompleteRegistrationView,
    FirmaTokenObtainPairView,
    GoogleLinkCallbackView,
    GoogleLinkPrepareView,
    GoogleLinkStartView,
    GoogleLinkView,
    GoogleLoginCallbackView,
    GoogleLoginStartView,
    GoogleLoginView,
    MeView,
    OTPRequestView,
    OTPVerifyView,
    PhoneVerifyConfirmView,
    PhoneVerifyRequestView,
    TelegramBotInfoView,
    TelegramLinkSessionCreateView,
    TelegramLinkSessionPollView,
    TelegramSessionCreateView,
    TelegramSessionPollView,
    TelegramWebhookView,
)
from apps.workflow.views import (
    WorkflowCapacityView,
    WorkflowStatsView,
    WorkflowStepBazisImportView,
    WorkflowStepInstanceViewSet,
    WorkflowStepViewSet,
    WorkTypeViewSet,
)

router = DefaultRouter()
router.register("showcase/products", ShowcaseProductViewSet, basename="showcase-product")
router.register("showcase/images", ShowcaseImageViewSet, basename="showcase-image")
router.register("companies", CompanyViewSet, basename="company")
router.register("employees", EmployeeViewSet, basename="employee")
router.register("employee-invitations", EmployeeInvitationViewSet, basename="employee-invitation")
router.register("tariff-plans", TariffPlanViewSet, basename="tariff-plan")
router.register("orders", OrderViewSet, basename="order")
router.register("deliveries", DeliveryViewSet, basename="delivery")
router.register("firm-payables", FirmPayableViewSet, basename="firm-payable")
router.register("categories", CategoryViewSet, basename="category")
router.register("products", ProductViewSet, basename="product")
router.register("models3d", Model3DViewSet, basename="model3d")
router.register("ai3d", GenerationViewSet, basename="ai3d")
router.register("payslips", PayslipViewSet, basename="payslip")
router.register("likes", LikeViewSet, basename="like")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("ar-collections", ARCollectionViewSet, basename="ar-collection")
router.register("cart-items", CartItemViewSet, basename="cart-item")
router.register("reviews", ReviewViewSet, basename="review")
router.register("workflow-instances", WorkflowStepInstanceViewSet, basename="workflow-instance")
router.register("work-types", WorkTypeViewSet, basename="work-type")
router.register("detail-assets", DetailAssetViewSet, basename="detail-asset")
router.register("projects", ProjectViewSet, basename="project")
router.register("warehouses", WarehouseViewSet, basename="warehouse")
router.register("materials", MaterialViewSet, basename="material")
router.register("suppliers", SupplierViewSet, basename="supplier")
router.register("purchase-orders", PurchaseOrderViewSet, basename="purchase-order")
router.register("attendance/workplaces", WorkplaceViewSet, basename="workplace")
router.register("attendance/records", AttendanceRecordViewSet, basename="attendance-record")
router.register("admin/app-versions", AppVersionViewSet, basename="app-version")
router.register("admin/ar/plans", ARPlanAdminViewSet, basename="ar-plan-admin")
router.register("ar/projects", ARProjectViewSet, basename="ar-project")
router.register("admin/ar/materials", ARMaterialAdminViewSet, basename="ar-material-admin")
router.register("admin/ar/subscriptions", ARSubscriptionAdminViewSet, basename="ar-subscription-admin")
router.register("designs", DesignViewSet, basename="design")
router.register("design-versions", DesignVersionViewSet, basename="design-version")
router.register("order-item-cost", OrderItemCostViewSet, basename="order-item-cost")

variant_list = VariantViewSet.as_view({"get": "list", "post": "create"})
variant_detail = VariantViewSet.as_view(
    {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
)
variant_set_primary = VariantViewSet.as_view({"post": "set_primary"})
variant_confirm_dimensions = VariantViewSet.as_view({"post": "confirm_dimensions", "delete": "confirm_dimensions"})
product_image_list = ProductImageViewSet.as_view({"get": "list", "post": "create"})
product_image_detail = ProductImageViewSet.as_view(
    {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
)
workflow_step_list = WorkflowStepViewSet.as_view({"get": "list", "post": "create"})
workflow_step_detail = WorkflowStepViewSet.as_view(
    {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
)
project_item_list = ProjectItemViewSet.as_view({"get": "list", "post": "create"})
project_item_detail = ProjectItemViewSet.as_view(
    {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
)
material_stock_list = MaterialStockViewSet.as_view({"get": "list"})
material_remnant_list = MaterialRemnantViewSet.as_view({"get": "list"})
material_remnant_receive = MaterialRemnantViewSet.as_view({"post": "receive"})
material_movement_list = MaterialMovementViewSet.as_view({"get": "list", "post": "create"})
product_stock_list = ProductStockViewSet.as_view({"get": "list"})
product_movement_list = ProductMovementViewSet.as_view({"get": "list", "post": "create"})
bom_list = BillOfMaterialViewSet.as_view({"get": "list", "post": "create"})
bom_detail = BillOfMaterialViewSet.as_view(
    {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
)
manufactured_unit_list = ManufacturedUnitViewSet.as_view({"get": "list"})
ar_collection_item_list = ARCollectionItemViewSet.as_view({"get": "list", "post": "create"})
ar_collection_item_detail = ARCollectionItemViewSet.as_view({"delete": "destroy"})

urlpatterns = [
    path("blocks/", UserBlockView.as_view(), name="user-blocks"),
    path("blocks/<uuid:user_id>/", UserBlockDetailView.as_view(), name="user-block-detail"),
    path("auth/token/", AdminTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/token/firma/", FirmaTokenObtainPairView.as_view(), name="firma_token_obtain_pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("users/me/", MeView.as_view(), name="me"),
    path("users/me/career/", CareerView.as_view(), name="career"),
    path("users/me/complete-registration/", CompleteRegistrationView.as_view(), name="complete-registration"),
    path("users/me/phone/request-otp/", PhoneVerifyRequestView.as_view(), name="phone-verify-request"),
    path("users/me/phone/verify-otp/", PhoneVerifyConfirmView.as_view(), name="phone-verify-confirm"),
    path("auth/otp/request/", OTPRequestView.as_view(), name="otp-request"),
    path("auth/otp/verify/", OTPVerifyView.as_view(), name="otp-verify"),
    path("auth/apple/", AppleLoginView.as_view(), name="apple-login"),
    path("users/me/apple/link/", AppleLinkView.as_view(), name="apple-link"),
    path("auth/apple/notifications/", AppleNotificationView.as_view(), name="apple-notifications"),
    path("auth/google/", GoogleLoginView.as_view(), name="google-login"),
    path("auth/google/start/", GoogleLoginStartView.as_view(), name="google-login-start"),
    path("auth/google/callback/", GoogleLoginCallbackView.as_view(), name="google-login-callback"),
    path("auth/telegram/webhook/", TelegramWebhookView.as_view(), name="telegram-webhook"),
    path("auth/telegram/session/", TelegramSessionCreateView.as_view(), name="telegram-session-create"),
    path(
        "auth/telegram/session/<uuid:session_id>/",
        TelegramSessionPollView.as_view(),
        name="telegram-session-poll",
    ),
    path("auth/telegram/bot-info/", TelegramBotInfoView.as_view(), name="telegram-bot-info"),
    path("users/me/google/link/", GoogleLinkView.as_view(), name="google-link"),
    path("users/me/google/link/prepare/", GoogleLinkPrepareView.as_view(), name="google-link-prepare"),
    path("auth/google/link/start/", GoogleLinkStartView.as_view(), name="google-link-start"),
    path("auth/google/link/callback/", GoogleLinkCallbackView.as_view(), name="google-link-callback"),
    path(
        "users/me/telegram/link/session/",
        TelegramLinkSessionCreateView.as_view(),
        name="telegram-link-session-create",
    ),
    path(
        "users/me/telegram/link/session/<uuid:session_id>/",
        TelegramLinkSessionPollView.as_view(),
        name="telegram-link-session-poll",
    ),
    path("users/me/deletion-request/", AccountDeletionRequestView.as_view(), name="deletion-request"),
    path("admin/user-stats/", AdminUserStatsView.as_view(), name="admin-user-stats"),
    path("admin/stats/", AdminStatsView.as_view(), name="admin-stats"),
    path("admin/users/", AdminUserListView.as_view(), name="admin-users"),
    path(
        "admin/deletion-requests/",
        AdminAccountDeletionRequestListView.as_view(),
        name="admin-deletion-requests",
    ),
    path(
        "admin/deletion-requests/<uuid:pk>/approve/",
        AdminAccountDeletionApproveView.as_view(),
        name="admin-deletion-request-approve",
    ),
    path(
        "admin/deletion-requests/<uuid:pk>/reject/",
        AdminAccountDeletionRejectView.as_view(),
        name="admin-deletion-request-reject",
    ),
    path(
        "admin/users/<uuid:pk>/toggle-active/",
        AdminUserToggleActiveView.as_view(),
        name="admin-user-toggle-active",
    ),
    path("companies/worker-lookup/", WorkerLookupView.as_view(), name="worker-lookup"),
    path("products/search-by-image/", ProductSearchByImageView.as_view(), name="product-search-by-image"),
    path("products/<uuid:product_pk>/variants/", variant_list, name="variant-list"),
    path("products/<uuid:product_pk>/variants/<uuid:pk>/", variant_detail, name="variant-detail"),
    path("products/<uuid:product_pk>/variants/<uuid:pk>/set-primary/", variant_set_primary, name="variant-set-primary"),
    path("products/<uuid:product_pk>/variants/<uuid:pk>/confirm-dimensions/", variant_confirm_dimensions, name="variant-confirm-dimensions"),
    path("products/<uuid:product_pk>/images/", product_image_list, name="product-image-list"),
    path("products/<uuid:product_pk>/images/<uuid:pk>/", product_image_detail, name="product-image-detail"),
    path("products/<uuid:product_pk>/workflow-steps/", workflow_step_list, name="workflow-step-list"),
    path(
        "products/<uuid:product_pk>/workflow-steps/import-bazis/",
        WorkflowStepBazisImportView.as_view(),
        name="workflow-step-import-bazis",
    ),
    path(
        "products/<uuid:product_pk>/workflow-steps/<uuid:pk>/",
        workflow_step_detail,
        name="workflow-step-detail",
    ),
    path("workflow-stats/", WorkflowStatsView.as_view(), name="workflow-stats"),
    path("workflow-capacity/", WorkflowCapacityView.as_view(), name="workflow-capacity"),
    path("finance/summary/", FinanceSummaryView.as_view(), name="finance-summary"),
    path("dashboard/metrics/", DashboardMetricsView.as_view(), name="dashboard-metrics"),
    path("admin/storage/", StorageView.as_view(), name="admin-storage"),
    path("viewer/<uuid:token>/", Model3DViewerView.as_view(), name="model3d-viewer"),
    path("ai3d/blob/<str:token>/", ai3d_blob, name="ai3d-blob"),
    path("ai3d/webhook/<str:token>/", WebhookView.as_view(), name="ai3d-webhook"),
    path("projects/<uuid:project_pk>/items/", project_item_list, name="project-item-list"),
    path("projects/<uuid:project_pk>/items/<uuid:pk>/", project_item_detail, name="project-item-detail"),
    path("viewer/project/<uuid:token>/", ProjectViewerView.as_view(), name="project-viewer"),
    path("warehouses/<uuid:warehouse_pk>/material-stocks/", material_stock_list, name="material-stock-list"),
    path("warehouses/<uuid:warehouse_pk>/material-remnants/", material_remnant_list, name="material-remnant-list"),
    path(
        "warehouses/<uuid:warehouse_pk>/material-remnants/receive/",
        material_remnant_receive,
        name="material-remnant-receive",
    ),
    path("warehouses/<uuid:warehouse_pk>/material-movements/", material_movement_list, name="material-movement-list"),
    path("warehouses/<uuid:warehouse_pk>/product-stocks/", product_stock_list, name="product-stock-list"),
    path("warehouses/<uuid:warehouse_pk>/product-movements/", product_movement_list, name="product-movement-list"),
    path("warehouses/<uuid:warehouse_pk>/produce/", ProduceView.as_view(), name="warehouse-produce"),
    path("products/<uuid:product_pk>/bill-of-materials/", bom_list, name="bom-list"),
    path("products/<uuid:product_pk>/bill-of-materials/<uuid:pk>/", bom_detail, name="bom-detail"),
    path("products/<uuid:product_pk>/manufactured-units/", manufactured_unit_list, name="manufactured-unit-list"),
    path("products/<uuid:product_pk>/sell-units/", SellUnitsView.as_view(), name="product-sell-units"),
    path(
        "ar-collections/<uuid:collection_pk>/items/",
        ar_collection_item_list,
        name="ar-collection-item-list",
    ),
    path(
        "ar-collections/<uuid:collection_pk>/items/<uuid:pk>/",
        ar_collection_item_detail,
        name="ar-collection-item-detail",
    ),
    path("app/version/", AppVersionCheckView.as_view(), name="app-version-check"),
    path("companies/<slug:slug>/verification/", verification_views.CompanyVerificationView.as_view(), name="company-verification"),
    path("companies/<slug:slug>/verification/applications/", verification_views.CompanyVerificationApplyView.as_view(), name="company-verification-apply"),
    path("admin/verifications/", verification_views.AdminVerificationListView.as_view(), name="admin-verifications"),
    path("admin/verifications/<uuid:pk>/", verification_views.AdminVerificationDetailView.as_view(), name="admin-verification-detail"),
    path("admin/verifications/<uuid:pk>/decision/", verification_views.AdminVerificationDecisionView.as_view(), name="admin-verification-decision"),
    path("admin/verifications/<uuid:pk>/revoke/", verification_views.AdminVerificationRevokeView.as_view(), name="admin-verification-revoke"),
    path("verification-documents/<uuid:pk>/download/", verification_views.VerificationDocumentDownloadView.as_view(), name="verification-document-download"),
    path("installments/rates/", RatesView.as_view(), name="installment-rates"),
    path("installments/eligibility/", EligibilityView.as_view(), name="installment-eligibility"),
    path("orders/<uuid:order_id>/installment/", OrderInstallmentView.as_view(), name="order-installment"),
    path("orders/<uuid:order_id>/installment/refresh/", OrderInstallmentRefreshView.as_view(), name="order-installment-refresh"),
    path("orders/<uuid:order_id>/installment/resign/", OrderInstallmentResignView.as_view(), name="order-installment-resign"),
    path("market/billing/current/", billing_views.CurrentBillingView.as_view(), name="market-billing-current"),
    path("market/billing/invoices/", billing_views.InvoiceListView.as_view(), name="market-billing-invoices"),
    path("market/billing/invoices/<uuid:pk>/", billing_views.InvoiceDetailView.as_view(), name="market-billing-invoice"),
    path("market/billing/invoices/<uuid:pk>/payments/", billing_views.InvoicePaymentView.as_view(), name="market-billing-pay"),
    path("payments/click/", billing_views.ClickCallbackView.as_view(), name="click-callback"),
    path("payments/click/prepare/", billing_views.ClickCallbackView.as_view(), name="click-prepare"),
    path("payments/click/complete/", billing_views.ClickCallbackView.as_view(), name="click-complete"),
    path("admin/market/tariff-versions/", billing_views.TariffVersionsView.as_view(), name="market-tariff-versions"),
    path("admin/market/test-invoices/", billing_views.AdminTestInvoicesView.as_view(), name="market-test-invoices"),
    path("ar/entitlements/", EntitlementView.as_view(), name="ar-entitlements"),
    path("ar/plans/", PlansView.as_view(), name="ar-plans"),
    path("ar/materials/", MaterialListView.as_view(), name="ar-materials"),
    path("ar/sessions/", SessionCreateView.as_view(), name="ar-session-create"),
    path("ar/subscriptions/verify/", VerifyPurchaseView.as_view(), name="ar-verify"),
    path("ar/billing/webhooks/<str:provider>/", BillingWebhookView.as_view(), name="ar-webhook"),
    path("seller/catalog/", SellerCatalogView.as_view(), name="seller-catalog"),
    path("seller/orders/", SellerOrdersView.as_view(), name="seller-orders"),
    path("custom-orders/create/", CustomOrderCreateView.as_view(), name="custom-order-create"),
    path("custom-orders/parse-bazis/", BazisPreviewView.as_view(), name="custom-order-parse-bazis"),
    path(
        "custom-orders/<uuid:order_id>/link-customer/",
        LinkCustomerView.as_view(),
        name="custom-order-link-customer",
    ),
    path(
        "custom-orders/<uuid:order_id>/import-bazis/",
        DesignBazisImportView.as_view(),
        name="custom-order-import-bazis",
    ),
]

urlpatterns += router.urls

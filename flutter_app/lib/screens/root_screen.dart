import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../auth_store.dart';
import '../cart_store.dart';
import '../locale_store.dart';
import 'cart_screen.dart';
import 'home_screen.dart';
import 'auth_screen.dart' show authFlowActive;
import 'likes_screen.dart';
import 'profile_screen.dart';
import 'courier/courier_deliveries_screen.dart';
import '../ar_studio_store.dart';
import 'seller/seller_screens.dart';
import 'worker/worker_home_screen.dart';
import 'worker/worker_orders_screen.dart';
import 'worker/worker_payslips_screen.dart';

/// Xaridor — Bosh sahifa (endi katalog vazifasini ham bajaradi, qarang
/// home_screen.dart) / Sevimlilar / Savat / Profil (savat tabida
/// checkout, buyurtma tarixi Profil ichida ko'rsatiladi); `appMode ==
/// worker` bo'lganda usta paneli tablariga almashadi.
class RootScreen extends StatefulWidget {
  const RootScreen({super.key});
  @override
  State<RootScreen> createState() => _RootScreenState();
}

class _RootScreenState extends State<RootScreen> with WidgetsBindingObserver {
  int _index = 0;
  bool? _lastAuth;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// PRO huquqi serverdan: ilova oldinga qaytganda yangilanadi (superadmin obunani berganda/bekor
  /// qilganda qayta o'rnatish shart emas).
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && mounted) {
      context.read<ARStudioStore>().refresh(context.read<AuthStore>().isAuthenticated);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthStore>();
    if (_lastAuth != auth.isAuthenticated) {
      _lastAuth = auth.isAuthenticated;
      final studio = context.read<ARStudioStore>();
      final authed = auth.isAuthenticated;
      WidgetsBinding.instance.addPostFrameCallback((_) => studio.refresh(authed));
    }
    final isWorker =
        auth.appMode == AppMode.worker && auth.user?.company != null;

    final cartCount = context.watch<CartStore>().count;
    final loc = context.watch<LocaleStore>();

    // Tanlangan kasbga qarab alohida panel: yetkazib beruvchi (haydovchi) va
    // sotuvchi o'z ekranlarini ko'radi; qolgan kasblar — usta paneli.
    final position = auth.activePosition;
    final isCourier = isWorker && position == 'haydovchi';
    final isSeller = isWorker && position == 'sotuvchi';

    final tabs = isCourier
        ? const [CourierDeliveriesScreen(), ProfileScreen()]
        : isSeller
            ? const [SellerCatalogScreen(), SellerOrdersScreen(), ProfileScreen()]
            : isWorker
        ? const [
            WorkerHomeScreen(),
            WorkerOrdersScreen(),
            WorkerPayslipsScreen(),
            ProfileScreen(),
          ]
        : [
            const HomeScreen(),
            LikesScreen(visible: _index == 1),
            const CartScreen(),
            const ProfileScreen(),
          ];

    final items = isCourier
        ? [
            BottomNavigationBarItem(
                icon: const Icon(Icons.local_shipping_rounded), label: loc.t('courier_tab')),
            BottomNavigationBarItem(
                icon: const Icon(Icons.person), label: loc.t('nav_profile')),
          ]
        : isSeller
            ? [
                BottomNavigationBarItem(
                    icon: const Icon(Icons.storefront_rounded), label: loc.t('seller_tab_catalog')),
                BottomNavigationBarItem(
                    icon: const Icon(Icons.receipt_long_rounded), label: loc.t('seller_tab_orders')),
                BottomNavigationBarItem(
                    icon: const Icon(Icons.person), label: loc.t('nav_profile')),
              ]
            : isWorker
        ? [
            BottomNavigationBarItem(
              icon: const Icon(Icons.handyman),
              label: loc.t('worker_panel_tab'),
            ),
            BottomNavigationBarItem(
              icon: const Icon(Icons.assignment),
              label: loc.t('worker_orders_tab'),
            ),
            BottomNavigationBarItem(
              icon: const Icon(Icons.payments_outlined),
              label: loc.t('worker_payslip_tab'),
            ),
            BottomNavigationBarItem(
                icon: const Icon(Icons.person), label: loc.t('nav_profile')),
          ]
        : [
            BottomNavigationBarItem(
              icon: const Icon(Icons.home_rounded),
              label: loc.t('nav_home'),
            ),
            BottomNavigationBarItem(
              icon: const Icon(Icons.favorite_rounded),
              label: loc.t('nav_likes'),
            ),
            BottomNavigationBarItem(
              icon: Badge(
                label: Text('$cartCount'),
                isLabelVisible: cartCount > 0,
                child: const Icon(Icons.shopping_bag_rounded),
              ),
              label: loc.t('nav_cart'),
            ),
            BottomNavigationBarItem(
              icon: const Icon(Icons.person_rounded),
              label: loc.t('nav_profile'),
            ),
          ];

    final safeIndex = _index < tabs.length ? _index : 0;

    return Scaffold(
      body: IndexedStack(index: safeIndex, children: tabs),
      // Telefon+OTP kod/ism bosqichida pastki menyu yashiriladi (boshqa tabga
      // o'tib ketmasin); "Raqamni o'zgartirish" bilan qaytiladi.
      bottomNavigationBar: ValueListenableBuilder<bool>(
        valueListenable: authFlowActive,
        builder: (context, active, _) {
          final isProfileTab = safeIndex == tabs.length - 1;
          // Kirib bo'lingan foydalanuvchida menyu har doim ko'rinadi (bayroq eskirib qolsa ham).
          if (active && isProfileTab && !auth.isAuthenticated) return const SizedBox.shrink();
          return BottomNavigationBar(
            currentIndex: safeIndex,
            onTap: (i) => setState(() => _index = i),
            items: items,
          );
        },
      ),
    );
  }
}

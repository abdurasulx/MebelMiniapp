import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../api_client.dart';
import '../../locale_store.dart';
import '../../theme.dart';
import '../notifications_screen.dart';

/// Sotuvchi paneli: butun bozor katalogi (ichki narx/tannarxsiz), mijoz
/// nomidan buyurtma kiritish va o'z sotuvlari. Buyurtmani mijoz tasdiqlaydi,
/// firma qabul qiladi — sotuvchi ombor chiqimi qila olmaydi (backend ham tekshiradi).
class SellerCatalogScreen extends StatefulWidget {
  const SellerCatalogScreen({super.key});
  @override
  State<SellerCatalogScreen> createState() => _SellerCatalogScreenState();
}

class _SellerCatalogScreenState extends State<SellerCatalogScreen> {
  List<Map<String, dynamic>> _items = [];
  bool _loading = true;
  Object? _error;
  final _search = TextEditingController();

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final q = _search.text.trim();
      final path = q.isEmpty ? '/seller/catalog/' : '/seller/catalog/?search=${Uri.encodeQueryComponent(q)}';
      final data = await ApiClient.instance.get(path, (j) => j as List, auth: true);
      setState(() => _items = data.cast<Map<String, dynamic>>());
    } catch (e) {
      setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    return Scaffold(
      appBar: AppBar(title: Text(loc.t('seller_catalog_title')), actions: const [NotificationBellButton()]),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
          child: TextField(
            controller: _search,
            decoration: InputDecoration(
              prefixIcon: const Icon(Icons.search),
              hintText: loc.t('seller_search_hint'),
            ),
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _load(),
          ),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: _load,
            child: _loading && _items.isEmpty
                ? const Center(child: CircularProgressIndicator())
                : ListView(padding: const EdgeInsets.all(16), children: [
                    if (_error != null)
                      Text(friendlyError(_error!), style: const TextStyle(color: AppColors.error)),
                    for (final p in _items)
                      Card(
                        child: ListTile(
                          leading: p['image'] == null
                              ? const Icon(Icons.chair_alt_outlined)
                              : ClipRRect(
                                  borderRadius: BorderRadius.circular(6),
                                  child: Image.network(p['image'], width: 48, height: 48, fit: BoxFit.cover),
                                ),
                          title: Text('${p['name']}'),
                          subtitle: Text('${p['company_name']} · ${_stockText(loc, p)}'),
                          trailing: const Icon(Icons.add_shopping_cart_rounded),
                          onTap: () => Navigator.of(context).push(
                            MaterialPageRoute(builder: (_) => SellerSaleScreen(product: p)),
                          ),
                        ),
                      ),
                  ]),
          ),
        ),
      ]),
    );
  }

  String _stockText(LocaleStore loc, Map<String, dynamic> p) {
    final total = (p['variants'] as List).fold<int>(0, (s, v) => s + (v['in_stock'] as int? ?? 0));
    return total > 0 ? '${loc.t('seller_in_stock')}: $total' : loc.t('seller_made_to_order');
  }
}

class SellerSaleScreen extends StatefulWidget {
  final Map<String, dynamic> product;
  const SellerSaleScreen({super.key, required this.product});
  @override
  State<SellerSaleScreen> createState() => _SellerSaleScreenState();
}

class _SellerSaleScreenState extends State<SellerSaleScreen> {
  final _phone = TextEditingController();
  int _variant = 0;
  int _qty = 1;
  bool _pickup = false;
  bool _busy = false;
  String? _error;
  String? _done;

  Future<void> _submit() async {
    final loc = context.read<LocaleStore>();
    final v = (widget.product['variants'] as List)[_variant] as Map<String, dynamic>;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final body = <String, dynamic>{
        'customer_phone': _phone.text.trim(),
        'pickup': _pickup,
        'items': [
          {
            'variant': v['id'],
            'width': v['width'],
            'height': v['height'],
            'depth': v['depth'],
            'quantity': _qty,
          }
        ],
      };
      // Yetkazish manzili sifatida mijoz bilan kelishilgan nuqta kerak; sotuvchi
      // qurilmasi GPS'i mijoz manzili hisoblanmaydi — shuning uchun faqat
      // olib ketish bo'lmasa so'raladi va firma tasdiqlashdan oldin mijoz
      // ilovasida manzilni ko'radi. Hozircha manzil nuqtasi mijoz tasdig'idan keyin
      // firma bilan aniqlashtiriladi.
      await ApiClient.instance.post('/seller/orders/', (j) => j, body: body);
      if (mounted) setState(() => _done = loc.t('seller_sale_sent'));
    } catch (e) {
      setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final variants = (widget.product['variants'] as List).cast<Map<String, dynamic>>();
    return Scaffold(
      appBar: AppBar(title: Text('${widget.product['name']}')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Text('${widget.product['company_name']}', style: const TextStyle(color: AppColors.textSecondary)),
        const SizedBox(height: 12),
        if (variants.isEmpty) Text(loc.t('seller_no_variants')),
        if (variants.isNotEmpty)
          DropdownButtonFormField<int>(
            initialValue: _variant,
            decoration: InputDecoration(labelText: loc.t('seller_variant')),
            items: [
              for (var i = 0; i < variants.length; i++)
                DropdownMenuItem(
                  value: i,
                  child: Text('${variants[i]['name']} · ${variants[i]['width']}×${variants[i]['height']}×${variants[i]['depth']} m'),
                ),
            ],
            onChanged: (i) => setState(() => _variant = i ?? 0),
          ),
        const SizedBox(height: 12),
        Row(children: [
          Text(loc.t('seller_qty')),
          IconButton(onPressed: _qty > 1 ? () => setState(() => _qty--) : null, icon: const Icon(Icons.remove_circle_outline)),
          Text('$_qty', style: const TextStyle(fontSize: 18)),
          IconButton(onPressed: () => setState(() => _qty++), icon: const Icon(Icons.add_circle_outline)),
        ]),
        TextField(
          controller: _phone,
          keyboardType: TextInputType.phone,
          decoration: InputDecoration(labelText: loc.t('seller_customer_phone'), hintText: '+998 90 123 45 67'),
        ),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(loc.t('seller_pickup')),
          value: _pickup,
          onChanged: (v) => setState(() => _pickup = v),
        ),
        Text(loc.t('seller_confirm_note'), style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
        if (_error != null)
          Padding(padding: const EdgeInsets.only(top: 12), child: Text(_error!, style: const TextStyle(color: AppColors.error))),
        if (_done != null)
          Padding(padding: const EdgeInsets.only(top: 12), child: Text(_done!, style: const TextStyle(color: AppColors.success))),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: _busy || _done != null || variants.isEmpty ? null : _submit,
          child: _busy
              ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(loc.t('seller_submit')),
        ),
      ]),
    );
  }
}

class SellerOrdersScreen extends StatefulWidget {
  const SellerOrdersScreen({super.key});
  @override
  State<SellerOrdersScreen> createState() => _SellerOrdersScreenState();
}

class _SellerOrdersScreenState extends State<SellerOrdersScreen> {
  List<Map<String, dynamic>> _items = [];
  bool _loading = true;
  Object? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await ApiClient.instance.get('/seller/orders/', (j) => j as List, auth: true);
      setState(() => _items = data.cast<Map<String, dynamic>>());
    } catch (e) {
      setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    return Scaffold(
      appBar: AppBar(title: Text(loc.t('seller_orders_title'))),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading && _items.isEmpty
            ? const Center(child: CircularProgressIndicator())
            : ListView(padding: const EdgeInsets.all(16), children: [
                if (_error != null) Text(friendlyError(_error!), style: const TextStyle(color: AppColors.error)),
                if (!_loading && _items.isEmpty && _error == null)
                  Padding(padding: const EdgeInsets.only(top: 48), child: Center(child: Text(loc.t('seller_orders_empty')))),
                for (final o in _items)
                  Card(
                    child: ListTile(
                      title: Text('#${(o['id'] as String).substring(0, 8)} · ${o['status_display']}'),
                      subtitle: Text(
                        '${o['company_name']} · ${o['total_price']} so\'m'
                        '${o['customer_confirmed'] == false ? '\n${loc.t('seller_wait_customer')}' : ''}',
                      ),
                      isThreeLine: o['customer_confirmed'] == false,
                    ),
                  ),
              ]),
      ),
    );
  }
}

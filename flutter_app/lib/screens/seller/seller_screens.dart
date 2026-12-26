import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../api_client.dart';
import '../../installment_rates.dart';
import '../../locale_store.dart';
import '../../models.dart';
import '../../theme.dart';
import '../notifications_screen.dart';
import '../product_detail_screen.dart';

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
  bool _inStockOnly = false;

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
      final params = <String>[
        if (q.isNotEmpty) 'search=${Uri.encodeQueryComponent(q)}',
        if (_inStockOnly) 'in_stock=1',
      ];
      final path = '/seller/catalog/${params.isEmpty ? '' : '?${params.join('&')}'}';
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
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
          child: Align(
            alignment: Alignment.centerLeft,
            child: FilterChip(
              label: Text(loc.t('seller_in_stock_only')),
              selected: _inStockOnly,
              onSelected: (v) {
                setState(() => _inStockOnly = v);
                _load();
              },
            ),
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
                          leading: _SellerThumb(productId: '${p['id']}', initialUrl: p['image'] as String?),
                          title: Text('${p['name']}'),
                          subtitle: Text('${p['company_name']} · ${_stockText(loc, p)}'),
                          trailing: TextButton.icon(
                            onPressed: () => _openSale(p),
                            icon: const Icon(Icons.add_shopping_cart_rounded, size: 18),
                            label: Text(loc.t('seller_sell')),
                          ),
                          // Marketplace'dagi kabi to'liq mahsulot sahifasi (mijozga ko'rsatish uchun).
                          onTap: () => Navigator.of(context).push(
                            MaterialPageRoute(
                              builder: (_) => ProductDetailScreen(
                                productId: '${p['id']}',
                                sellerSale: (variantId, qty) => _openSale(p, variantId: variantId, qty: qty),
                              ),
                            ),
                          ),
                        ),
                      ),
                  ]),
          ),
        ),
      ]),
    );
  }

  void _openSale(Map<String, dynamic> p, {String? variantId, int qty = 1}) {
    Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => SellerSaleScreen(product: p, initialVariantId: variantId, initialQty: qty)),
    );
  }

  String _stockText(LocaleStore loc, Map<String, dynamic> p) {
    final total = (p['variants'] as List).fold<int>(0, (s, v) => s + (v['in_stock'] as int? ?? 0));
    return total > 0 ? '${loc.t('seller_in_stock')}: $total' : loc.t('seller_made_to_order');
  }
}

/// 1 dona narxi (standart o'lchamda, chegirma bilan) — backend `unit_price`; bo'lmasa
/// narx(m³) x en x bo'y x chuqurlik formulasi bilan taxminan.
double _variantPrice(Map<String, dynamic> v) {
  final u = double.tryParse('${v['unit_price']}');
  if (u != null) return u;
  double d(String k) => double.tryParse('${v[k]}') ?? 1;
  return d('base_price') * d('width') * d('height') * d('depth');
}

class SellerSaleScreen extends StatefulWidget {
  final Map<String, dynamic> product;
  final String? initialVariantId;
  final int initialQty;
  const SellerSaleScreen({super.key, required this.product, this.initialVariantId, this.initialQty = 1});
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
  // To'lov turi: naqd yoki nasiya (Uzum). Nasiyada taxminiy oylik to'lov ko'rsatiladi;
  // shartnomani mijozning o'zi o'z ilovasida imzolaydi.
  bool _installment = false;
  int _months = 6;
  InstallmentRates _rates = InstallmentRates.empty;

  @override
  void initState() {
    super.initState();
    final variants = (widget.product['variants'] as List).cast<Map<String, dynamic>>();
    final idx = variants.indexWhere((v) => v['id'] == widget.initialVariantId);
    _variant = idx >= 0 ? idx : 0;
    _qty = widget.initialQty.clamp(1, 99);
    InstallmentRates.load().then((r) {
      if (!mounted) return;
      setState(() {
        _rates = r;
        final first = r.uzum?.months.isNotEmpty == true ? r.uzum!.months.first : null;
        if (first != null && r.uzum!.terms[_months] == null) _months = first;
      });
    }).catchError((_) {});
  }

  double get _unitPrice {
    final variants = (widget.product['variants'] as List).cast<Map<String, dynamic>>();
    if (variants.isEmpty) return 0;
    return _variantPrice(variants[_variant]);
  }

  bool get _installmentOk => _rates.uzumAvailable && _rates.uzum!.terms[_months] != null;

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
        'payment_method': _installment ? 'installment' : 'cash',
        if (_installment) 'installment_provider': 'uzum',
        if (_installment) 'installment_months': _months,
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
                  child: Text('${variants[i]['name']} · ${formatSom('${_variantPrice(variants[i]).round()}')} ${loc.t('currency_som')} · ${loc.t('seller_in_stock')}: ${variants[i]['in_stock'] ?? 0}'),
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
        const SizedBox(height: 8),
        Text(loc.t('seller_payment'), style: const TextStyle(fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        SegmentedButton<bool>(
          segments: [
            ButtonSegment(value: false, label: Text(loc.t('seller_cash'))),
            ButtonSegment(value: true, label: Text(loc.t('seller_installment'))),
          ],
          selected: {_installment},
          onSelectionChanged: (v) => setState(() => _installment = v.first),
        ),
        const SizedBox(height: 8),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text(loc.t('seller_total'), style: const TextStyle(color: AppColors.textSecondary)),
          Text('${formatSom((_unitPrice * _qty).toStringAsFixed(0))} ${loc.t('currency_som')}',
              style: const TextStyle(fontWeight: FontWeight.w800)),
        ]),
        if (_installment) ...[
          if (_installmentOk) ...[
            const SizedBox(height: 8),
            Text(loc.t('seller_months')),
            const SizedBox(height: 6),
            SegmentedButton<int>(
              segments: [for (final m in _rates.uzum!.months) ButtonSegment(value: m, label: Text('$m'))],
              selected: {_months},
              onSelectionChanged: (v) => setState(() => _months = v.first),
            ),
            if (_rates.uzum!.quote(_unitPrice * _qty, _months) != null) ...[
              const SizedBox(height: 8),
              Builder(builder: (_) {
                final q = _rates.uzum!.quote(_unitPrice * _qty, _months)!;
                return Column(children: [
                  Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                    Text(loc.t('seller_est_total'), style: const TextStyle(color: AppColors.textSecondary)),
                    Text('${formatSom('${q.total}')} ${loc.t('currency_som')}',
                        style: const TextStyle(fontWeight: FontWeight.w800)),
                  ]),
                  Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                    Text(loc.t('seller_est_monthly'), style: const TextStyle(color: AppColors.textSecondary)),
                    Text('${formatSom('${q.monthly}')} ${loc.t('currency_som')}',
                        style: const TextStyle(fontWeight: FontWeight.w800)),
                  ]),
                ]);
              }),
            ],
          ] else
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(loc.t('seller_installment_unavailable'),
                  style: const TextStyle(color: AppColors.textSecondary)),
            ),
        ],
        const SizedBox(height: 8),
        Text(loc.t(_installment ? 'seller_confirm_note_inst' : 'seller_confirm_note'),
            style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
        if (_error != null)
          Padding(padding: const EdgeInsets.only(top: 12), child: Text(_error!, style: const TextStyle(color: AppColors.error))),
        if (_done != null)
          Padding(padding: const EdgeInsets.only(top: 12), child: Text(_done!, style: const TextStyle(color: AppColors.success))),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: _busy || _done != null || variants.isEmpty || (_installment && !_installmentOk) ? null : _submit,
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


/// Katalog javobidagi rasm bo'sh yoki yuklanmasa (server hali yangilanmagan, galereya bo'sh,
/// URL bloklangan) — mahsulotning to'liq sahifasidagi (`/products/<id>/`) asosiy rasmi
/// ishlatiladi (marketplace'dagi bilan bir xil manba).
class _SellerThumb extends StatefulWidget {
  final String productId;
  final String? initialUrl;
  const _SellerThumb({required this.productId, required this.initialUrl});

  static final Map<String, String> _cache = {};

  @override
  State<_SellerThumb> createState() => _SellerThumbState();
}

class _SellerThumbState extends State<_SellerThumb> {
  String? _url;

  @override
  void initState() {
    super.initState();
    _url = widget.initialUrl;
    if (_url == null) _fallback();
  }

  Future<void> _fallback() async {
    final hit = _SellerThumb._cache[widget.productId];
    if (hit != null) {
      if (mounted) setState(() => _url = hit);
      return;
    }
    try {
      final j = await ApiClient.instance.get('/products/${widget.productId}/', (j) => j as Map, auth: true);
      final u = j['image_url'] as String?;
      if (u != null) {
        _SellerThumb._cache[widget.productId] = u;
        if (mounted) setState(() => _url = u);
      }
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    const placeholder = Icon(Icons.chair_alt_outlined);
    if (_url == null) return const SizedBox(width: 48, height: 48, child: placeholder);
    return ClipRRect(
      borderRadius: BorderRadius.circular(6),
      child: Image.network(
        _url!,
        width: 48,
        height: 48,
        fit: BoxFit.cover,
        errorBuilder: (_, __, ___) {
          if (_url == widget.initialUrl) {
            WidgetsBinding.instance.addPostFrameCallback((_) => _fallback());
          }
          return const SizedBox(width: 48, height: 48, child: placeholder);
        },
      ),
    );
  }
}

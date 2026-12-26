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
  final _down = TextEditingController();
  int _variant = 0;
  int _qty = 1;
  bool _pickup = false;
  bool _busy = false;
  String? _error;
  String? _done;
  // To'lov turi: naqd yoki nasiya (Uzum/Anor). Shartnomani mijozning o'zi o'z ilovasida imzolaydi.
  bool _installment = false;
  String _provider = 'uzum';
  int _months = 6;
  InstallmentRates _rates = InstallmentRates.empty;

  List<Map<String, dynamic>> get _variants => (widget.product['variants'] as List).cast<Map<String, dynamic>>();

  @override
  void initState() {
    super.initState();
    final idx = _variants.indexWhere((v) => v['id'] == widget.initialVariantId);
    _variant = idx >= 0 ? idx : 0;
    _qty = widget.initialQty.clamp(1, 99);
    InstallmentRates.load().then((r) {
      if (!mounted) return;
      setState(() {
        _rates = r;
        _fixMonths();
      });
    }).catchError((_) {});
  }

  @override
  void dispose() {
    _phone.dispose();
    _down.dispose();
    super.dispose();
  }

  ProviderRates? get _rate => _rates.providers[_provider];
  List<int> get _monthsList => (_rate?.months.isNotEmpty ?? false) ? _rate!.months : _rates.allMonths;
  void _fixMonths() {
    if (_rate?.terms[_months] == null && _monthsList.isNotEmpty) _months = _monthsList.first;
  }

  double get _unitPrice => _variants.isEmpty ? 0 : _variantPrice(_variants[_variant]);
  double get _total => _unitPrice * _qty;
  double get _downValue {
    final v = double.tryParse(_down.text.replaceAll(RegExp(r'\D'), '')) ?? 0;
    return v.clamp(0, _total).toDouble();
  }

  double get _financed => (_total - _downValue).clamp(0, double.infinity).toDouble();
  bool get _providerUsable => _rate?.available == true && _rate?.terms[_months] != null;
  InstallmentQuote? get _quote => _rate?.quote(_financed, _months);
  bool get _canSubmit =>
      !_busy && _done == null && _variants.isNotEmpty && _phone.text.replaceAll(RegExp(r'\D'), '').length >= 9 &&
      (!_installment || (_providerUsable && _financed > 0 && _quote != null));

  String _som(num n, LocaleStore loc) => '${formatSom(n.round().toString())} ${loc.t('currency_som')}';

  Future<void> _submit() async {
    final loc = context.read<LocaleStore>();
    final v = _variants[_variant];
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final body = <String, dynamic>{
        'customer_phone': _phone.text.trim(),
        'pickup': _pickup,
        'items': [
          {'variant': v['id'], 'width': v['width'], 'height': v['height'], 'depth': v['depth'], 'quantity': _qty}
        ],
        'payment_method': _installment ? 'installment' : 'cash',
        if (_installment) 'installment_provider': _provider,
        if (_installment) 'installment_months': _months,
      };
      await ApiClient.instance.post('/seller/orders/', (j) => j, body: body);
      if (mounted) setState(() => _done = loc.t('seller_sale_sent'));
    } catch (e) {
      setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _card({required List<Widget> children}) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: AppColors.card,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: AppColors.border),
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: children),
      );

  Widget _seg(String title, bool active, VoidCallback onTap) => Expanded(
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(14),
          child: Container(
            height: 48,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: active ? AppColors.brand : AppColors.backgroundAlt,
              borderRadius: BorderRadius.circular(14),
            ),
            child: Text(title,
                style: TextStyle(fontWeight: FontWeight.w800, color: active ? Colors.white : AppColors.brand)),
          ),
        ),
      );

  Widget _row(String a, String b, {bool big = false}) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text(a, style: const TextStyle(color: AppColors.textSecondary)),
          Text(b,
              style: TextStyle(
                  fontWeight: FontWeight.w800, fontSize: big ? 17 : 14, color: big ? AppColors.brand : AppColors.textPrimary)),
        ]),
      );

  Widget _providerCard(String code, String name, LocaleStore loc) {
    final p = _rates.providers[code];
    final usable = p?.available == true;
    final selected = _provider == code && usable;
    final q = p?.quote(_financed, _months);
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Opacity(
        opacity: usable ? 1 : 0.6,
        child: InkWell(
          onTap: usable
              ? () => setState(() {
                    _provider = code;
                    _fixMonths();
                  })
              : null,
          borderRadius: BorderRadius.circular(14),
          child: Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: AppColors.card,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: selected ? AppColors.brand : AppColors.border, width: selected ? 1.6 : 1),
            ),
            child: Row(children: [
              Icon(selected ? Icons.radio_button_checked : Icons.radio_button_off,
                  color: usable ? AppColors.brand : AppColors.textSecondary),
              const SizedBox(width: 10),
              Expanded(child: Text(name, style: const TextStyle(fontWeight: FontWeight.w800))),
              if (!usable)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                  decoration: BoxDecoration(color: AppColors.border, borderRadius: BorderRadius.circular(20)),
                  child: Text(loc.t('seller_soon'), style: const TextStyle(fontSize: 11, color: AppColors.textSecondary)),
                )
              else if (q != null)
                Text('${formatSom('${q.monthly}')} × $_months', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
            ]),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final variants = _variants;
    final q = _quote;
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(title: Text(loc.t('seller_sell'))),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
          child: FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
            onPressed: _canSubmit ? _submit : null,
            child: _busy
                ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : Text(loc.t('seller_submit')),
          ),
        ),
      ),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        _card(children: [
          Text('${widget.product['name']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 17)),
          Text('${widget.product['company_name']}', style: const TextStyle(color: AppColors.textSecondary)),
          const SizedBox(height: 10),
          if (variants.isEmpty) Text(loc.t('seller_no_variants')),
          if (variants.isNotEmpty)
            DropdownButtonFormField<int>(
              initialValue: _variant,
              isExpanded: true,
              decoration: InputDecoration(labelText: loc.t('seller_variant')),
              items: [
                for (var i = 0; i < variants.length; i++)
                  DropdownMenuItem(
                    value: i,
                    child: Text(
                      '${variants[i]['name']} · ${_som(_variantPrice(variants[i]), loc)} · ${loc.t('seller_in_stock')}: ${variants[i]['in_stock'] ?? 0}',
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: (i) => setState(() => _variant = i ?? 0),
            ),
          Row(children: [
            Text(loc.t('seller_qty')),
            IconButton(onPressed: _qty > 1 ? () => setState(() => _qty--) : null, icon: const Icon(Icons.remove_circle_outline)),
            Text('$_qty', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            IconButton(onPressed: _qty < 99 ? () => setState(() => _qty++) : null, icon: const Icon(Icons.add_circle_outline)),
          ]),
        ]),
        const SizedBox(height: 14),
        _card(children: [
          Text(loc.t('seller_customer_phone'), style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          TextField(
            controller: _phone,
            keyboardType: TextInputType.phone,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(prefixIcon: Icon(Icons.phone_rounded), hintText: '+998 90 123 45 67'),
          ),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(loc.t('seller_pickup')),
            value: _pickup,
            onChanged: (v) => setState(() => _pickup = v),
          ),
        ]),
        const SizedBox(height: 14),
        _card(children: [
          Text(loc.t('seller_payment'), style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          Row(children: [
            _seg(loc.t('seller_cash'), !_installment, () => setState(() => _installment = false)),
            const SizedBox(width: 8),
            _seg(loc.t('seller_installment'), _installment, () => setState(() => _installment = true)),
          ]),
          const SizedBox(height: 10),
          _row(loc.t('seller_price'), _som(_total, loc), big: true),
        ]),
        if (_installment) ...[
          const SizedBox(height: 14),
          _card(children: [
            Text(loc.t('seller_provider'), style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            _providerCard('uzum', 'Uzum Nasiya', loc),
            _providerCard('anor', 'Anorbank', loc),
            const SizedBox(height: 4),
            Text(loc.t('seller_months'), style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final m in _monthsList)
                ChoiceChip(
                  label: Text('$m'),
                  selected: _months == m,
                  onSelected: (_) => setState(() => _months = m),
                ),
            ]),
          ]),
          const SizedBox(height: 14),
          _card(children: [
            Text(loc.t('seller_down_payment'), style: const TextStyle(fontWeight: FontWeight.w700)),
            Text(loc.t('seller_down_hint'), style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
            const SizedBox(height: 8),
            TextField(
              controller: _down,
              keyboardType: TextInputType.number,
              onChanged: (v) {
                final digits = v.replaceAll(RegExp(r'\D'), '');
                final f = digits.isEmpty ? '' : formatSom(digits);
                if (f != v) {
                  _down.value = TextEditingValue(text: f, selection: TextSelection.collapsed(offset: f.length));
                }
                setState(() {});
              },
              decoration: InputDecoration(hintText: '0', suffixText: loc.t('currency_som')),
            ),
            const SizedBox(height: 8),
            Row(children: [
              for (final pct in const [0, 10, 20, 30, 50]) ...[
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => setState(() {
                      _down.text = pct == 0 ? '' : formatSom((_total * pct / 100).round().toString());
                    }),
                    child: Text(pct == 0 ? '0' : '$pct%'),
                  ),
                ),
                if (pct != 50) const SizedBox(width: 6),
              ],
            ]),
          ]),
          const SizedBox(height: 14),
          _card(children: [
            Text(loc.t('seller_for_customer'), style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            if (_providerUsable && q != null) ...[
              _row(loc.t('seller_price'), _som(_total, loc)),
              _row(loc.t('seller_down_payment'), _som(_downValue, loc)),
              _row(loc.t('seller_financed'), _som(_financed, loc)),
              const Divider(),
              _row(loc.t('seller_monthly_pay'), '${_som(q.monthly, loc)} × $_months', big: true),
              _row(loc.t('seller_customer_total'), _som(_downValue + q.total, loc)),
              const SizedBox(height: 4),
              Text(loc.t('seller_estimate_note'), style: const TextStyle(fontSize: 11, color: AppColors.textSecondary)),
            ] else
              Text(loc.t('seller_installment_unavailable'), style: const TextStyle(color: AppColors.textSecondary)),
          ]),
        ],
        const SizedBox(height: 12),
        Text(loc.t(_installment ? 'seller_confirm_note_inst' : 'seller_confirm_note'),
            style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
        if (_error != null)
          Padding(padding: const EdgeInsets.only(top: 12), child: Text(_error!, style: const TextStyle(color: AppColors.error))),
        if (_done != null)
          Padding(padding: const EdgeInsets.only(top: 12), child: Text(_done!, style: const TextStyle(color: AppColors.success))),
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

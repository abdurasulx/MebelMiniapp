import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';
import '../api_client.dart';
import '../auth_store.dart';
import '../locale_store.dart';
import '../models.dart';
import '../theme.dart';
import '../widgets/price_block.dart';
import '../widgets/product_card.dart';
import '../widgets/shop_parts.dart';
import '../net_image.dart';

/// Firma do'kon sahifasi (marketplace uslubida) — mahsulot sahifasidan firma
/// nomiga bosilganda ochiladi: tavsif, ishonch darajasi, boshqa mahsulotlari
/// va mijoz sharhlari (web'dagi `Shop.jsx` bilan bir xil endpointlar).
class CompanyDetailScreen extends StatefulWidget {
  final String companySlug;
  const CompanyDetailScreen({super.key, required this.companySlug});

  @override
  State<CompanyDetailScreen> createState() => _CompanyDetailScreenState();
}

class _CompanyDetailScreenState extends State<CompanyDetailScreen> {
  Company? _company;
  List<Product> _products = [];
  bool _productsLoaded = false;
  bool _productsFailed = false;
  String _sort = 'default';
  String _cat = '';
  List<Review> _reviews = [];
  String? _error;
  int _rating = 5;
  final _commentController = TextEditingController();
  bool _submitBusy = false;
  String? _submitMessage;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final company = await ApiClient.instance.get(
        '/companies/${widget.companySlug}/',
        (j) => Company.fromJson(j),
        // Tizimga kirmagan bo'lsa ham token yo'q holda ishlaydi (qarang
        // ApiClient._send), lekin kirgan bo'lsa `can_review` (baho qoldirish
        // formasini ko'rsatish/yashirish) shu foydalanuvchiga to'g'ri
        // hisoblanishi uchun token yuborilishi kerak.
        auth: true,
        cache: true,
        onRefresh: (fresh) {
          if (mounted) setState(() => _company = fresh);
        },
      );
      final reviewsPage = await ApiClient.instance.get(
        '/reviews/?company=${widget.companySlug}',
        (j) => Paginated<Review>.fromJson(j, Review.fromJson),
        cache: true,
        onRefresh: (page) {
          if (mounted) setState(() => _reviews = page.results);
        },
      );
      setState(() {
        _company = company;
        _reviews = reviewsPage.results;
      });
      _loadProducts();
    } catch (e) {
      setState(() => _error = friendlyError(e));
    }
  }

  /// Saralash butun natijaga qo'llanishi uchun barcha sahifalar yuklanadi
  /// (do'konda mahsulotlar soni kichik; xavfsizlik uchun 10 sahifa chegarasi).
  Future<void> _loadProducts() async {
    setState(() => _productsFailed = false);
    try {
      final all = <Product>[];
      String? path = '/products/?company=${widget.companySlug}';
      for (var i = 0; path != null && i < 10; i++) {
        final page = await ApiClient.instance.get(
          path,
          (j) => Paginated<Product>.fromJson(j, Product.fromJson),
        );
        all.addAll(page.results);
        path = page.nextPath;
      }
      if (mounted) {
        setState(() {
          _products = all;
          _productsLoaded = true;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _productsFailed = true);
    }
  }

  List<Product> get _shownProducts {
    var list = _products
        .where((p) => _cat.isEmpty || p.categorySlug == _cat)
        .toList();
    if (_sort != 'default') {
      double? price(Product p) => p.displayPricing?.finalPrice;
      list.sort((a, b) {
        final x = price(a), y = price(b);
        if (x == null) return 1;
        if (y == null) return -1;
        return _sort == 'price_asc' ? x.compareTo(y) : y.compareTo(x);
      });
    }
    return list;
  }

  void _toast(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  /// UGC: sharhga shikoyat (Apple 1.2) — sabab tanlanadi, server 24 soat ichida ko'radi.
  Future<void> _reportReview(Review r, LocaleStore loc) async {
    if (!context.read<AuthStore>().isAuthenticated) {
      _toast(loc.t('cart_login_hint'));
      return;
    }
    const reasons = [
      ['spam', 'review_reason_spam'],
      ['abusive', 'review_reason_abusive'],
      ['inappropriate', 'review_reason_inappropriate'],
      ['false', 'review_reason_false'],
      ['other', 'review_reason_other'],
    ];
    final reason = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.all(16),
              child: Text(loc.t('review_report_title'),
                  style: const TextStyle(
                      fontSize: 16, fontWeight: FontWeight.w700)),
            ),
            for (final item in reasons)
              ListTile(
                title: Text(loc.t(item[1])),
                onTap: () => Navigator.of(ctx).pop(item[0]),
              ),
          ],
        ),
      ),
    );
    if (reason == null) return;
    try {
      await ApiClient.instance.post(
        '/reviews/${r.id}/report/',
        (j) => j,
        body: {'reason': reason},
      );
      _toast(loc.t('review_reported'));
    } catch (e) {
      _toast(friendlyError(e));
    }
  }

  Future<void> _blockAuthor(Review r, LocaleStore loc) async {
    if (!context.read<AuthStore>().isAuthenticated) {
      _toast(loc.t('cart_login_hint'));
      return;
    }
    final author = r.authorId;
    if (author == null) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(loc.t('review_block_user')),
        content: Text(loc.t('review_block_confirm')),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: Text(loc.t('common_close'))),
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(true),
              child: Text(loc.t('review_block_user'))),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await ApiClient.instance
          .post('/blocks/', (j) => j, body: {'user': author});
      if (mounted) {
        setState(() => _reviews.removeWhere((x) => x.authorId == author));
      }
      _toast(loc.t('review_blocked'));
    } catch (e) {
      _toast(friendlyError(e));
    }
  }

  Future<void> _submitReview() async {
    final company = _company;
    if (company == null) return;
    setState(() {
      _submitBusy = true;
      _submitMessage = null;
    });
    try {
      await ApiClient.instance.post(
        '/reviews/',
        (j) => j,
        body: {
          'company': company.id,
          'rating': _rating,
          'comment': _commentController.text,
        },
        auth: true,
      );
      setState(() =>
          _submitMessage = context.read<LocaleStore>().t('shop_review_thanks'));
      _commentController.clear();
      await _load();
    } catch (e) {
      setState(() => _submitMessage = friendlyError(e));
    } finally {
      setState(() => _submitBusy = false);
    }
  }

  Widget _stars(int rating, {double size = 15}) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: List.generate(
        5,
        (i) => Icon(
          i < rating ? Icons.star_rounded : Icons.star_outline_rounded,
          size: size,
          color: i < rating ? AppColors.star : AppColors.border,
        ),
      ),
    );
  }

  Widget _sectionTitle(String text) =>
      Text(text, style: AppText.sectionTitle.copyWith(fontSize: 16));

  @override
  Widget build(BuildContext context) {
    final isAuthenticated = context.watch<AuthStore>().isAuthenticated;
    final loc = context.watch<LocaleStore>();
    final company = _company;
    return Scaffold(
      appBar:
          AppBar(title: Text(company?.name ?? loc.t('shop_title_fallback'))),
      body: company == null
          ? Center(
              child: _error != null
                  ? Padding(
                      padding: const EdgeInsets.all(AppSpacing.xl),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.error_outline_rounded,
                              size: 40, color: AppColors.error),
                          const SizedBox(height: AppSpacing.md),
                          Text(_error!,
                              textAlign: TextAlign.center,
                              style:
                                  const TextStyle(color: AppColors.errorDark)),
                          const SizedBox(height: AppSpacing.md),
                          OutlinedButton(
                            onPressed: () {
                              setState(() => _error = null);
                              _load();
                            },
                            child: Text(loc.t('loc_retry')),
                          ),
                        ],
                      ),
                    )
                  : const CircularProgressIndicator(),
            )
          : ListView(
              padding: const EdgeInsets.all(AppSpacing.lg),
              children: [
                _Header(company: company),
                const SizedBox(height: AppSpacing.xl),
                ..._productsSection(loc),
                const SizedBox(height: AppSpacing.xl),
                _sectionTitle(
                  '${loc.t('shop_reviews_prefix')}${_reviews.length}${loc.t('shop_reviews_suffix')}',
                ),
                const SizedBox(height: AppSpacing.md),
                if (_reviews.isEmpty)
                  _emptyBlock(
                      Icons.rate_review_outlined, loc.t('shop_no_reviews'))
                else
                  ..._reviews.map(
                    (r) => Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                      child: Container(
                        padding: const EdgeInsets.all(AppSpacing.md),
                        decoration: BoxDecoration(
                          color: AppColors.card,
                          borderRadius: BorderRadius.circular(AppRadius.md),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    r.customerName?.isNotEmpty == true
                                        ? r.customerName!
                                        : loc.t('shop_anonymous_customer'),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                        fontSize: 14),
                                  ),
                                ),
                                _stars(r.rating),
                                PopupMenuButton<String>(
                                  icon: const Icon(Icons.more_horiz,
                                      size: 20, color: AppColors.textSecondary),
                                  padding: EdgeInsets.zero,
                                  onSelected: (v) => v == 'report'
                                      ? _reportReview(r, loc)
                                      : _blockAuthor(r, loc),
                                  itemBuilder: (_) => [
                                    PopupMenuItem(
                                      value: 'report',
                                      child: Text(loc.t('review_report')),
                                    ),
                                    PopupMenuItem(
                                      value: 'block',
                                      child: Text(loc.t('review_block_user')),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                            if (r.comment?.isNotEmpty == true) ...[
                              const SizedBox(height: 6),
                              Text(
                                r.comment!,
                                style: const TextStyle(
                                    fontSize: 13.5,
                                    color: AppColors.textSecondary,
                                    height: 1.4),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  ),
                if (isAuthenticated && company.canReview) ...[
                  const SizedBox(height: AppSpacing.xl),
                  _reviewForm(loc),
                ] else if (isAuthenticated) ...[
                  const SizedBox(height: AppSpacing.lg),
                  Text(loc.t('shop_review_locked'), style: AppText.caption),
                ],
                const SizedBox(height: AppSpacing.lg),
              ],
            ),
    );
  }

  List<Widget> _productsSection(LocaleStore loc) {
    final shown = _shownProducts;
    final cats = <String, String>{
      for (final p in _products)
        if (p.categorySlug != null) p.categorySlug!: p.categoryName ?? p.categorySlug!,
    };
    return [
      Row(
        children: [
          Expanded(
            child: _sectionTitle(
                '${loc.t('shop_products')} (${shown.length})'),
          ),
          PopupMenuButton<String>(
            tooltip: loc.t('shop_sort_default'),
            initialValue: _sort,
            onSelected: (v) => setState(() => _sort = v),
            itemBuilder: (_) => [
              PopupMenuItem(value: 'default', child: Text(loc.t('shop_sort_default'))),
              PopupMenuItem(value: 'price_asc', child: Text(loc.t('shop_sort_cheap'))),
              PopupMenuItem(value: 'price_desc', child: Text(loc.t('shop_sort_expensive'))),
            ],
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 48, minWidth: 48),
              child: const Icon(Icons.swap_vert_rounded),
            ),
          ),
        ],
      ),
      if (cats.length > 1) ...[
        SizedBox(
          height: 48,
          child: ListView(
            scrollDirection: Axis.horizontal,
            children: [
              for (final e in [MapEntry('', loc.t('shop_all')), ...cats.entries])
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(e.value),
                    selected: _cat == e.key,
                    onSelected: (_) => setState(() => _cat = e.key),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.sm),
      ],
      if (_productsFailed)
        _emptyBlock(Icons.cloud_off_rounded, loc.t('shop_load_failed'),
            actionLabel: loc.t('loc_retry'), onAction: _loadProducts)
      else if (!_productsLoaded)
        const Padding(
          padding: EdgeInsets.all(AppSpacing.xl),
          child: Center(child: CircularProgressIndicator()),
        )
      else if (_products.isEmpty)
        _emptyBlock(Icons.inventory_2_outlined, loc.t('shop_empty_store'))
      else if (shown.isEmpty)
        _emptyBlock(Icons.search_off_rounded, loc.t('shop_no_match'),
            actionLabel: loc.t('shop_clear_filter'),
            onAction: () => setState(() => _cat = ''))
      else
        Builder(builder: (context) {
          // Katta matn masshtabida bitta ustun: narx va nom kesilmaydi.
          final scale = MediaQuery.textScalerOf(context).scale(1);
          final width = MediaQuery.sizeOf(context).width;
          final oneColumn = scale >= 1.4 || width < 340;
          return GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            gridDelegate: oneColumn
                ? SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 1,
                    mainAxisSpacing: 14,
                    mainAxisExtent: 260 + 110 * scale,
                  )
                : SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: width >= 600 ? 3 : 2,
                    mainAxisSpacing: 14,
                    crossAxisSpacing: 14,
                    childAspectRatio: 0.62 / scale.clamp(1.0, 1.4),
                  ),
            itemCount: shown.length,
            itemBuilder: (context, i) =>
                ProductCard(product: shown[i], showCompany: false),
          );
        }),
    ];
  }

  Widget _emptyBlock(IconData icon, String text,
      {String? actionLabel, VoidCallback? onAction}) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(
          vertical: AppSpacing.xl, horizontal: AppSpacing.lg),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(AppRadius.md),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        children: [
          Icon(icon, size: 32, color: AppColors.textDisabled),
          const SizedBox(height: AppSpacing.sm),
          Text(text,
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.textSecondary)),
          if (actionLabel != null)
            TextButton(onPressed: onAction, child: Text(actionLabel)),
        ],
      ),
    );
  }

  Widget _reviewForm(LocaleStore loc) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(loc.t('shop_leave_review'),
              style: AppText.sectionTitle.copyWith(fontSize: 16)),
          const SizedBox(height: AppSpacing.md),
          Row(
            children: List.generate(
              5,
              (i) => GestureDetector(
                onTap: () => setState(() => _rating = i + 1),
                behavior: HitTestBehavior.opaque,
                child: Padding(
                  padding: const EdgeInsets.only(right: 4),
                  child: Icon(
                    i < _rating
                        ? Icons.star_rounded
                        : Icons.star_outline_rounded,
                    size: 34,
                    color: i < _rating ? AppColors.star : AppColors.border,
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          TextField(
            controller: _commentController,
            decoration: InputDecoration(labelText: loc.t('shop_comment_label')),
            maxLines: 3,
          ),
          const SizedBox(height: AppSpacing.md),
          if (_submitMessage != null) ...[
            Text(_submitMessage!, style: AppText.caption),
            const SizedBox(height: AppSpacing.sm),
          ],
          SizedBox(
            width: double.infinity,
            child: ElevatedButton(
              onPressed: _submitBusy ? null : _submitReview,
              child: _submitBusy
                  ? const SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(
                          strokeWidth: 2, color: AppColors.textDisabled),
                    )
                  : Text(loc.t('shop_leave_review')),
            ),
          ),
        ],
      ),
    );
  }
}

class _Header extends StatefulWidget {
  final Company company;
  const _Header({required this.company});

  @override
  State<_Header> createState() => _HeaderState();
}

class _HeaderState extends State<_Header> {
  bool _descOpen = false;

  Company get company => widget.company;

  /// Pastdan ochiladigan oyna: sarlavha, matn (qatorsiz cheklov), "Tushunarli".
  Future<void> _info(String title, String text, LocaleStore loc,
      {String? copyText}) {
    return showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (ctx) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title,
                  style: const TextStyle(
                      fontSize: 18, fontWeight: FontWeight.w800)),
              const SizedBox(height: 10),
              SelectableText(text, style: const TextStyle(fontSize: 15)),
              const SizedBox(height: 16),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  if (copyText != null)
                    OutlinedButton.icon(
                      icon: const Icon(Icons.copy_rounded, size: 16),
                      label: Text(loc.t('shop_copy')),
                      onPressed: () async {
                        await Clipboard.setData(ClipboardData(text: copyText));
                        if (ctx.mounted) Navigator.of(ctx).pop();
                        if (mounted) {
                          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                              content: Text(loc.t('shop_address_copied'))));
                        }
                      },
                    ),
                  ElevatedButton(
                    onPressed: () => Navigator.of(ctx).pop(),
                    child: Text(loc.t('shop_understood')),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// Butun qator bosiladi; matn mavjud kenglikka moslashadi (Expanded + 2 qator).
  Widget _row(IconData icon, String label, String value, VoidCallback? onTap) {
    final content = ConstrainedBox(
      constraints: const BoxConstraints(minHeight: 48),
      child: Row(
        children: [
          Icon(icon, size: 20, color: AppColors.textSecondary),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(label, style: AppText.caption),
                Text(value,
                    maxLines: 2,
                    softWrap: true,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 14)),
              ],
            ),
          ),
          if (onTap != null)
            const Icon(Icons.chevron_right, size: 18),
        ],
      ),
    );
    return onTap == null ? content : InkWell(onTap: onTap, child: content);
  }

  String _deliveryText(LocaleStore loc) {
    final d = company.delivery;
    if (d == null) return loc.t('shop_delivery_negotiable');
    final hasDays = d.minDays > 0 && d.maxDays > 0;
    final days = d.minDays == d.maxDays
        ? '${d.minDays}'
        : '${d.minDays}–${d.maxDays}';
    if (d.free) {
      return hasDays
          ? '${loc.t('shop_delivery_free')} · $days'
          : loc.t('shop_delivery_free');
    }
    if (d.price <= 0) return loc.t('shop_delivery_negotiable');
    final price = "${formatSom(d.price.toStringAsFixed(0))} so'm";
    return hasDays ? '$price · $days' : price;
  }

  bool get _deliveryHasDetail {
    final d = company.delivery;
    return d != null && (d.free || d.price > 0);
  }

  Widget _stat(String? value, String label) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 6),
        decoration: BoxDecoration(
          color: AppColors.backgroundAlt,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          children: [
            Text(value ?? '',
                textAlign: TextAlign.center,
                style: const TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w800,
                    color: AppColors.brand)),
            Text(label,
                textAlign: TextAlign.center, style: AppText.caption),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final tier = company.tier;
    final loc = context.watch<LocaleStore>();
    final isNew = company.isNewSeller ?? ((tier?.reviewCount ?? 0) == 0);
    final stats = <List<String?>>[
      if (company.productCount != null)
        ['${company.productCount}', loc.t('shop_stat_products')],
      if (company.joinedYear != null)
        ['${company.joinedYear}', loc.t('shop_stat_since')],
    ];
    final desc = company.description;
    return Container(
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Muqova + logotip (logotip muqovaning pastki chetini qisman yopadi).
          Stack(
            clipBehavior: Clip.none,
            children: [
              Container(
                height: 84,
                decoration: const BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [Color(0xFF0D4B33), Color(0xFF073B29)],
                  ),
                ),
              ),
              Positioned(
                left: 16,
                bottom: -36,
                child: Container(
                  width: 72,
                  height: 72,
                  decoration: BoxDecoration(
                    color: company.logoUrl != null
                        ? Colors.white
                        : const Color(0xFFDFF1E4),
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: Colors.white, width: 4),
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: company.logoUrl != null
                      ? netImage(company.logoUrl!,
                          fit: BoxFit.cover,
                          errorBuilder: (_, __, ___) => const Icon(
                              Icons.storefront_rounded,
                              color: AppColors.textDisabled))
                      : Center(
                          child: Text(
                            company.name.trim().isEmpty
                                ? '?'
                                : company.name
                                    .trim()
                                    .substring(0,
                                        company.name.trim().length < 2 ? 1 : 2)
                                    .toUpperCase(),
                            style: const TextStyle(
                                fontSize: 22,
                                fontWeight: FontWeight.w800,
                                color: AppColors.brand),
                          ),
                        ),
                ),
              ),
            ],
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 44, 16, 16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(company.name,
                        style: const TextStyle(
                            fontSize: 22, fontWeight: FontWeight.w800)),
                    if (company.isVerified)
                      InkWell(
                        onTap: () => _info(loc.t('shop_verified_title'),
                            loc.t('shop_verified_text'), loc),
                        child: const SizedBox(
                          width: 40,
                          height: 40,
                          child: Center(child: VerifiedBadge(compact: true)),
                        ),
                      ),
                  ],
                ),
                if (isNew)
                  Text(loc.t('shop_new_seller'),
                      style: const TextStyle(
                          fontSize: 13, color: AppColors.textSecondary))
                else if (tier?.rating != null)
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.star_rounded,
                          size: 16, color: AppColors.star),
                      const SizedBox(width: 3),
                      Text(
                        '${tier!.rating!.toStringAsFixed(1)} · ${tier.reviewCount} ${loc.t('shop_reviews_count')}',
                        style: const TextStyle(
                            fontSize: 13, color: AppColors.textSecondary),
                      ),
                    ],
                  ),
                const SizedBox(height: 10),
                if (desc?.isNotEmpty == true)
                  Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(desc!,
                            maxLines: _descOpen ? null : 3,
                            overflow: _descOpen ? null : TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.bodyMedium),
                        if (desc.length > 140)
                          TextButton(
                            style: TextButton.styleFrom(
                                padding: EdgeInsets.zero,
                                minimumSize: const Size(48, 36)),
                            onPressed: () =>
                                setState(() => _descOpen = !_descOpen),
                            child: Text(_descOpen
                                ? loc.t('shop_less')
                                : loc.t('shop_more')),
                          ),
                      ],
                    ),
                if (stats.isNotEmpty)
                  Row(
                    children: [
                      for (var i = 0; i < stats.length; i++) ...[
                        if (i > 0) const SizedBox(width: 8),
                        _stat(stats[i][0], stats[i][1]!),
                      ],
                    ],
                  ),
                ServiceAreasGrid(
                  areas: company.serviceAreas.isNotEmpty
                      ? company.serviceAreas
                      : [if (company.viloyatDisplay?.isNotEmpty == true) company.viloyatDisplay!],
                ),
                const SizedBox(height: 10),
                if (company.addressShort?.isNotEmpty == true)
                  _row(
                    Icons.location_on_outlined,
                    loc.t('shop_address_label'),
                    company.addressShort!,
                    () => _info(loc.t('shop_address_label'),
                        company.addressFull ?? company.addressShort!, loc,
                        copyText: company.addressFull ?? company.addressShort),
                  )
                else if (company.address?.isNotEmpty == true)
                  _row(
                    Icons.location_on_outlined,
                    loc.t('shop_address_label'),
                    company.address!,
                    () => _info(loc.t('shop_address_label'), company.address!,
                        loc,
                        copyText: company.address),
                  ),
                if (company.mapLat != null && company.mapLng != null)
                  ShopMap(lat: company.mapLat!, lng: company.mapLng!),
                _row(
                  Icons.local_shipping_outlined,
                  loc.t('shop_delivery_label'),
                  _deliveryText(loc),
                  _deliveryHasDetail
                      ? () => _info(loc.t('shop_delivery_label'),
                          '${_deliveryText(loc)}\n\n${loc.t('shop_delivery_note')}', loc)
                      : null,
                ),
                if (company.socialLinks.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  _SocialLinksRow(links: company.socialLinks),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

const _socialIcons = {
  'Instagram': Icons.alternate_email,
  'Telegram': Icons.send_rounded,
  'Facebook': Icons.link_rounded,
  'Veb-sayt': Icons.public_rounded,
};

/// Firma profilidagi ijtimoiy tarmoq/veb-sayt havolalari — bosilganda
/// tashqi brauzer/ilovada ochiladi (qarang Company.socialLinks).
class _SocialLinksRow extends StatelessWidget {
  final Map<String, String> links;
  const _SocialLinksRow({required this.links});

  Future<void> _open(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null) return;
    await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    return Row(
      children: links.entries
          .map(
            (e) => Padding(
              padding: const EdgeInsets.only(right: 8),
              child: InkWell(
                onTap: () => _open(e.value),
                borderRadius: BorderRadius.circular(16),
                child: Container(
                  width: 30,
                  height: 30,
                  decoration: const BoxDecoration(
                    color: AppColors.backgroundAlt,
                    shape: BoxShape.circle,
                  ),
                  child: Icon(_socialIcons[e.key] ?? Icons.link_rounded,
                      size: 15, color: AppColors.brand),
                ),
              ),
            ),
          )
          .toList(),
    );
  }
}

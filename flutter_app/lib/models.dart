import 'api_client.dart';
// Backend DRF javoblari snake_case — bu yerda shu ko'rinishda o'qiladi
// (iOS'dagi `convertFromSnakeCase`ga mos vazifa, lekin Dart'da qo'lda).

class TokenPair {
  final String access;
  final String refresh;
  TokenPair({required this.access, required this.refresh});
  factory TokenPair.fromJson(Map<String, dynamic> j) =>
      TokenPair(access: j['access'], refresh: j['refresh']);
  Map<String, dynamic> toJson() => {'access': access, 'refresh': refresh};
}

class CompanyRef {
  final String id;
  final String slug;
  final String name;
  CompanyRef({required this.id, required this.slug, required this.name});
  factory CompanyRef.fromJson(Map<String, dynamic> j) =>
      CompanyRef(id: j['id'], slug: j['slug'], name: j['name']);
}

class AppUser {
  final String id;
  final String email;
  final String? firstName;
  final String? lastName;
  final String? phone;
  final String role;
  final String? workerId;
  final CompanyRef? company;
  final List<String> positions;
  final bool phoneVerified;
  final bool hasGoogle;
  final bool hasTelegram;
  // Faol ish o'rnining to'lov turi (fixed/fixed_bonus/commission/hourly/
  // piecework) — Davomat (check-in/check-out) faqat "hourly" (soatbay)
  // xodimlar uchun ko'rsatiladi (qarang worker_home_screen.dart).
  final String? payType;

  /// Telefon/Telegram orqali kirganda tizim yaratgan ichki manzil (foydalanuvchiga ko'rsatilmaydi).
  bool get hasRealEmail =>
      email.isNotEmpty &&
      !email.endsWith('@telegram.local') &&
      !email.endsWith('@phone.local');

  AppUser({
    required this.id,
    required this.email,
    this.firstName,
    this.lastName,
    this.phone,
    required this.role,
    this.workerId,
    this.company,
    this.positions = const [],
    this.phoneVerified = true,
    this.hasGoogle = false,
    this.hasTelegram = false,
    this.payType,
  });

  factory AppUser.fromJson(Map<String, dynamic> j) => AppUser(
        id: j['id'],
        email: j['email'],
        firstName: j['first_name'],
        lastName: j['last_name'],
        phone: j['phone'],
        role: j['role'],
        workerId: j['worker_id'],
        company:
            j['company'] != null ? CompanyRef.fromJson(j['company']) : null,
        positions:
            (j['positions'] as List?)?.map((e) => friendlyError(e)).toList() ?? [],
        phoneVerified: j['phone_verified'] ?? true,
        hasGoogle: j['has_google'] ?? false,
        hasTelegram: j['has_telegram'] ?? false,
        payType: j['pay_type'],
      );
}

/// Backend hisoblagan narx bloki (`pricing`): frontend chegirmani O'ZI hisoblamaydi.
class PricingInfo {
  final double originalPrice;
  final double discountPercent;
  final double discountAmount;
  final double finalPrice;
  const PricingInfo({
    required this.originalPrice,
    required this.discountPercent,
    required this.discountAmount,
    required this.finalPrice,
  });
  bool get hasDiscount => discountAmount > 0 && finalPrice < originalPrice;

  factory PricingInfo.fromJson(Map<String, dynamic> j) => PricingInfo(
        originalPrice: (j['original_price'] as num?)?.toDouble() ?? 0,
        discountPercent: (j['discount_percent'] as num?)?.toDouble() ?? 0,
        discountAmount: (j['discount_amount'] as num?)?.toDouble() ?? 0,
        finalPrice: (j['final_price'] as num?)?.toDouble() ?? 0,
      );
}

/// Firmaning yetkazib berish shartlari (`delivery`); sozlanmagan bo'lsa backend `null` beradi.
class DeliveryInfo {
  final bool free;
  final double price;
  final int minDays;
  final int maxDays;
  const DeliveryInfo(
      {required this.free,
      required this.price,
      required this.minDays,
      required this.maxDays});

  factory DeliveryInfo.fromJson(Map<String, dynamic> j) => DeliveryInfo(
        free: j['free'] == true,
        price: (j['price'] as num?)?.toDouble() ?? 0,
        minDays: (j['min_days'] as num?)?.toInt() ?? 0,
        maxDays: (j['max_days'] as num?)?.toInt() ?? 0,
      );

  static DeliveryInfo? tryParse(dynamic j) =>
      j is Map<String, dynamic> ? DeliveryInfo.fromJson(j) : null;
}

class Variant {
  final String id;
  final String name;
  final String basePrice;
  final String width;
  final String height;
  final String depth;
  final String? colorHex;
  final String? textureUrl;
  // Odatda geometriya mahsulot darajasida bitta (Product.model3d) — har
  // rang uchun alohida model shart emas. Lekin ko'p materialli
  // mahsulotlarda firma ma'lum bir variant uchun alohida 3D fayl
  // yuklashi mumkin — shu holatda (`status == 'ready'`) Product.model3d
  // o'rniga shu ishlatiladi (qarang product_detail_screen.dart'dagi
  // `_activeModel3d`, web'dagi ProductDetail.jsx bilan bir xil naqsh).
  final Model3D? model3d;
  // Omborda tayyor turgan dona soni (qarang backend VariantSerializer.
  // get_available_quantity) — mijozga darhol berish mumkinligini bildiradi.
  final int availableQuantity;
  // Chegirma (backend `VariantSerializer`): faol bo'lsa kartada eski narx
  // chizilgan holda va foiz bilan ko'rsatiladi.
  final bool discountActive;
  final String? effectiveBasePrice;
  final double discountPercent;

  /// Backend `pricing` bloki (bo'lsa — yagona haqiqat manbai).
  final PricingInfo? pricing;

  /// PRO / AI Generated o'lcham belgisi — SERVER hisoblaydi ("pro", "ai_generated" yoki null).
  /// Foiz faqat sinov tasdiqlangach keladi; klient o'zi qo'shmaydi.
  final String? dimensionBadge;
  final double? accuracyPercent;
  final bool modelIsAi;

  Variant({
    required this.id,
    required this.name,
    required this.basePrice,
    this.width = '1',
    this.height = '1',
    this.depth = '1',
    this.colorHex,
    this.textureUrl,
    this.model3d,
    this.availableQuantity = 0,
    this.discountActive = false,
    this.effectiveBasePrice,
    this.discountPercent = 0,
    this.pricing,
    this.dimensionBadge,
    this.accuracyPercent,
    this.modelIsAi = false,
  });

  double get basePriceValue => double.tryParse(basePrice) ?? 0;

  /// Haqiqiy to'lanadigan narx: chegirma faol bo'lsa `effective_base_price`
  /// (backend buyurtmani shu bo'yicha hisoblaydi), aks holda asosiy narx.
  double get effectivePriceValue => effectivePricing.finalPrice;

  /// `pricing` bloki bo'lsa shu, aks holda eski maydonlardan yig'iladi (orqaga moslik).
  PricingInfo get effectivePricing {
    final p = pricing;
    if (p != null) return p;
    final base = basePriceValue;
    final fin = discountActive && effectiveBasePrice != null
        ? (double.tryParse(effectiveBasePrice!) ?? base)
        : base;
    return PricingInfo(
      originalPrice: base,
      discountPercent: discountPercent,
      discountAmount: base - fin,
      finalPrice: fin,
    );
  }

  double get widthValue => double.tryParse(width) ?? 1;
  double get heightValue => double.tryParse(height) ?? 1;
  double get depthValue => double.tryParse(depth) ?? 1;

  factory Variant.fromJson(Map<String, dynamic> j) => Variant(
        id: j['id'],
        name: j['name'],
        basePrice: j['base_price'].toString(),
        width: (j['width'] ?? 1).toString(),
        height: (j['height'] ?? 1).toString(),
        depth: (j['depth'] ?? 1).toString(),
        colorHex: j['color_hex'],
        textureUrl: j['texture_url'],
        model3d: j['model3d'] != null ? Model3D.fromJson(j['model3d']) : null,
        availableQuantity: (j['available_quantity'] as num?)?.toInt() ?? 0,
        discountActive: j['discount_active'] == true,
        effectiveBasePrice: j['effective_base_price']?.toString(),
        discountPercent: double.tryParse('${j['discount_percent'] ?? 0}') ?? 0,
        pricing: j['pricing'] is Map<String, dynamic>
            ? PricingInfo.fromJson(j['pricing'])
            : null,
        dimensionBadge: j['dimension_badge'] as String?,
        accuracyPercent: (j['accuracy_percent'] as num?)?.toDouble(),
        modelIsAi: j['model_is_ai'] == true,
      );
}

class ProductImage {
  final String id;
  final String? imageUrl;
  ProductImage({required this.id, this.imageUrl});
  factory ProductImage.fromJson(Map<String, dynamic> j) =>
      ProductImage(id: j['id'], imageUrl: j['image_url']);
}

class Model3D {
  final String? glbUrl;
  final String? usdzUrl;
  final String? status;
  // Model faylining o'zidan (geometriyadan) avtomatik hisoblangan haqiqiy
  // o'lcham (backend `apps/assets/geometry.py::extract_bbox`) — `Variant.width/
  // height/depth`dan farqli, bu qo'lda kiritiladigan/o'zgartiriladigan
  // maydon emas, doim 3D modelning o'ziga mos keladi.
  final String? bboxWidth;
  final String? bboxHeight;
  final String? bboxDepth;
  // Fayl VIDA AI'da generatsiya qilingan (eski backend ham yuboradi) — yangi
  // `dimension_badge` kelmaguncha AI belgisi shundan olinadi.
  final bool isAiGenerated;
  Model3D({
    this.glbUrl,
    this.usdzUrl,
    this.status,
    this.bboxWidth,
    this.bboxHeight,
    this.bboxDepth,
    this.isAiGenerated = false,
  });
  factory Model3D.fromJson(Map<String, dynamic> j) => Model3D(
        glbUrl: j['glb_url'],
        usdzUrl: j['usdz_url'],
        status: j['status'],
        bboxWidth: j['bbox_width']?.toString(),
        bboxHeight: j['bbox_height']?.toString(),
        bboxDepth: j['bbox_depth']?.toString(),
        isAiGenerated: j['is_ai_generated'] == true,
      );

  double? get bboxWidthValue =>
      bboxWidth != null ? double.tryParse(bboxWidth!) : null;
  double? get bboxHeightValue =>
      bboxHeight != null ? double.tryParse(bboxHeight!) : null;
  double? get bboxDepthValue =>
      bboxDepth != null ? double.tryParse(bboxDepth!) : null;
}

class CompanyTier {
  final String key;
  final String label;
  final String color;
  final int completedOrders;
  final double? rating;
  final int reviewCount;

  CompanyTier({
    required this.key,
    required this.label,
    required this.color,
    required this.completedOrders,
    this.rating,
    required this.reviewCount,
  });

  factory CompanyTier.fromJson(Map<String, dynamic> j) => CompanyTier(
        key: j['key'],
        label: j['label'],
        color: j['color'],
        completedOrders: j['completed_orders'] ?? 0,
        rating: (j['rating'] as num?)?.toDouble(),
        reviewCount: j['review_count'] ?? 0,
      );
}

class Company {
  final String id;
  final String name;
  final String slug;
  final String? description;
  final String? address;
  final String? logoUrl;
  final CompanyTier? tier;
  final String? instagramUrl;
  final String? telegramUrl;
  final String? facebookUrl;
  final String? websiteUrl;
  final double? latitude;
  final double? longitude;
  // Faqat shu firmadan YAKUNLANGAN buyurtmasi bor mijozga true (qarang
  // backend CompanySerializer.get_can_review) — "Baho qoldirish" formasi
  // shunga qarab ko'rsatiladi/yashiriladi (company_detail_screen.dart).
  final bool canReview;
  final bool isVerified;
  final DeliveryInfo? delivery;
  // Do'kon sahifasi uchun serverdan hisoblanib keladigan ommaviy maydonlar
  // (eski backend yubormasa null — UI shunda zaxira yo'lni tanlaydi).
  final int? productCount;
  final int? joinedYear;
  final bool? isNewSeller;
  final String? viloyatDisplay;
  final String? addressShort;
  final String? addressFull;
  // Xizmat hududi nomlari va (firma ruxsat bergan bo'lsa, ~110 m ga yaxlitlangan) do'kon nuqtasi.
  final List<String> serviceAreas;
  final double? mapLat;
  final double? mapLng;

  Company({
    required this.id,
    required this.name,
    required this.slug,
    this.description,
    this.address,
    this.logoUrl,
    this.tier,
    this.instagramUrl,
    this.telegramUrl,
    this.facebookUrl,
    this.websiteUrl,
    this.latitude,
    this.longitude,
    this.canReview = false,
    this.isVerified = false,
    this.delivery,
    this.productCount,
    this.joinedYear,
    this.isNewSeller,
    this.viloyatDisplay,
    this.addressShort,
    this.addressFull,
    this.serviceAreas = const [],
    this.mapLat,
    this.mapLng,
  });

  /// Google Maps'da shu nuqtani ochadigan havola — lat/lng bo'lmasa null.
  String? get mapUrl => (latitude != null && longitude != null)
      ? 'https://www.google.com/maps?q=$latitude,$longitude'
      : null;

  /// Do'kon sahifasida bosiladigan ikonkalar ro'yxati — bo'sh havolalar
  /// chiqarib tashlanadi.
  Map<String, String> get socialLinks => {
        if (instagramUrl != null && instagramUrl!.isNotEmpty)
          'Instagram': instagramUrl!,
        if (telegramUrl != null && telegramUrl!.isNotEmpty)
          'Telegram': telegramUrl!,
        if (facebookUrl != null && facebookUrl!.isNotEmpty)
          'Facebook': facebookUrl!,
        if (websiteUrl != null && websiteUrl!.isNotEmpty)
          'Veb-sayt': websiteUrl!,
      };

  factory Company.fromJson(Map<String, dynamic> j) => Company(
        id: j['id'],
        name: j['name'],
        slug: j['slug'],
        description: j['description'],
        address: j['address'],
        logoUrl: j['logo_url'],
        tier: j['tier'] != null ? CompanyTier.fromJson(j['tier']) : null,
        instagramUrl: j['instagram_url'],
        telegramUrl: j['telegram_url'],
        facebookUrl: j['facebook_url'],
        latitude: double.tryParse(j['latitude']?.toString() ?? ''),
        longitude: double.tryParse(j['longitude']?.toString() ?? ''),
        websiteUrl: j['website_url'],
        canReview: j['can_review'] ?? false,
        isVerified: j['is_verified'] == true,
        delivery: DeliveryInfo.tryParse(j['delivery']),
        productCount: (j['product_count'] as num?)?.toInt(),
        joinedYear: (j['joined_year'] as num?)?.toInt(),
        isNewSeller: j['is_new_seller'] as bool?,
        viloyatDisplay: j['viloyat_display'] as String?,
        addressShort: (j['public_address'] as Map?)?['short'] as String?,
        addressFull: (j['public_address'] as Map?)?['full'] as String?,
        serviceAreas: (j['service_areas'] as List?)?.map((e) => '$e').toList() ?? const [],
        mapLat: (((j['public_address'] as Map?)?['coordinates']) as Map?)?['lat'] is num
            ? ((((j['public_address'] as Map)['coordinates']) as Map)['lat'] as num).toDouble()
            : null,
        mapLng: (((j['public_address'] as Map?)?['coordinates']) as Map?)?['lng'] is num
            ? ((((j['public_address'] as Map)['coordinates']) as Map)['lng'] as num).toDouble()
            : null,
      );
}

class Review {
  final String id;
  final String? authorId;
  final String? customerName;
  final int rating;
  final String? comment;
  final String createdAt;

  Review({
    required this.id,
    this.authorId,
    this.customerName,
    required this.rating,
    this.comment,
    required this.createdAt,
  });

  factory Review.fromJson(Map<String, dynamic> j) => Review(
        id: j['id'],
        authorId: j['author_id'],
        customerName: j['customer_name'],
        rating: j['rating'],
        comment: j['comment'],
        createdAt: j['created_at'] ?? '',
      );
}

/// Server render qilgan bitta rakurs (hero/front/side/back/top) rasmlari.
class RenderShot {
  final String key;
  final String? url400;
  final String? url1600;
  const RenderShot({required this.key, this.url400, this.url1600});

  factory RenderShot.fromJson(Map<String, dynamic> j) {
    String? pick(String size) {
      final urls = j['urls'];
      if (urls is Map && urls[size] is Map)
        return urls[size]['webp'] as String?;
      return null;
    }

    return RenderShot(
        key: j['key'] ?? '', url400: pick('400'), url1600: pick('1600'));
  }
}

/// Bitta variantning render rasmlari (3D modeldan, serverda yaratilgan).
class RenderGroup {
  final String variantName;
  final String slug;
  final String? variantId;
  final List<RenderShot> shots;
  const RenderGroup({
    required this.variantName,
    required this.slug,
    required this.variantId,
    required this.shots,
  });

  factory RenderGroup.fromJson(Map<String, dynamic> j) => RenderGroup(
        variantName: j['variant'] ?? '',
        slug: j['slug'] ?? '',
        variantId: j['variant_id']?.toString(),
        shots: (j['shots'] as List? ?? [])
            .map((e) => RenderShot.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

String _slugify(String v) => v
    .toLowerCase()
    .replaceAll(RegExp(r'[^a-z0-9]+'), '-')
    .replaceAll(RegExp(r'^-+|-+$'), '');

class Product {
  final String id;
  final String company;
  final String companyName;
  final String? companySlug;
  final String? companyViloyat;
  final String? companyViloyatDisplay;
  final String? companyAddress;
  final String? categorySlug;
  final String? categoryName;
  final String nameUz;
  final String? description;
  final String? imageUrl;
  final List<ProductImage> images;

  /// 3D modeldan server render qilgan rasmlar (variantlar bo'yicha); render tayyor bo'lmasa bo'sh.
  final List<RenderGroup> renders;
  final bool isPublished;
  final String? colorTag;
  final List<Variant> variants;
  final Model3D? model3d;
  final bool isLiked;
  // Faqat "rasm bilan qidirish" natijalarida keladi (qarang search_service.dart).
  final double? similarityPercent;
  // Butun mahsulot bo'yicha (variantga bog'lanmaganlar ham) omborda
  // tayyor turgan dona soni — kartochkada "Tayyor: N dona" belgisi uchun
  // (qarang backend ProductSerializer.get_available_quantity).
  final int availableQuantity;
  // Backend hisoblagan (eng arzon variant) narx bloki, tasdiqlangan firma belgisi,
  // firma yetkazib berish shartlari va kategoriya rasmi (hammasi ixtiyoriy/null bo'lishi mumkin).
  final PricingInfo? pricing;
  final bool companyIsVerified;
  final DeliveryInfo? delivery;
  final String? categoryImageUrl;

  Product({
    required this.id,
    required this.company,
    required this.companyName,
    this.companySlug,
    this.companyViloyat,
    this.companyViloyatDisplay,
    this.companyAddress,
    this.categorySlug,
    this.categoryName,
    required this.nameUz,
    this.description,
    this.imageUrl,
    this.images = const [],
    required this.isPublished,
    this.colorTag,
    this.variants = const [],
    this.model3d,
    this.isLiked = false,
    this.similarityPercent,
    this.availableQuantity = 0,
    this.pricing,
    this.companyIsVerified = false,
    this.delivery,
    this.categoryImageUrl,
    this.renders = const [],
    this.dimensionBadge,
    this.accuracyPercent,
  });

  /// Karta uchun PRO/AI belgisi (server hisoblaydi): PRO faqat barcha variantlarga umumiy bo'lsa.
  final String? dimensionBadge;
  final double? accuracyPercent;

  /// Server belgisi; kelmasa (eski backend) AI-model belgisi eski `is_ai_generated`dan.
  String? get shownDimensionBadge =>
      dimensionBadge ?? (model3d?.isAiGenerated == true ? 'ai_generated' : null);

  /// Kartochka/sahifada ko'rsatiladigan narx: backend `pricing` (eng arzon variant),
  /// bo'lmasa birinchi variantniki.
  PricingInfo? get displayPricing =>
      pricing ?? (variants.isNotEmpty ? variants.first.effectivePricing : null);

  /// Kartochkada nomdan keyin ko'rsatiladigan qisqa xususiyat qatori —
  /// masalan "kulrang · 60×90×60 sm" (rang avtomatik aniqlangan). O'lcham
  /// endi variantning qo'lda kiritiladigan (hozir doim standart 1x1x1
  /// bo'lib qolgan) maydonidan emas — 3D model faylining o'zidan
  /// (geometriyadan) hisoblangan haqiqiy o'lchamdan (`bbox_*`) olinadi,
  /// model hali tayyor bo'lmasa variantning o'z qiymatiga tushamiz.
  String? get attributeSummary {
    final parts = <String>[];
    if (colorTag != null && colorTag!.isNotEmpty) parts.add(colorTag!);
    if (variants.isNotEmpty) {
      final v = variants.first;
      final activeModel = v.model3d ?? model3d;
      final wv = activeModel?.bboxWidthValue ?? v.widthValue;
      final hv = activeModel?.bboxHeightValue ?? v.heightValue;
      final dv = activeModel?.bboxDepthValue ?? v.depthValue;
      final w = (wv * 100).round();
      final h = (hv * 100).round();
      final d = (dv * 100).round();
      if (w > 1 && h > 1 && d > 1) parts.add('$w×$h×$d sm');
    }
    return parts.isEmpty ? null : parts.join(' · ');
  }

  /// Galereya: bosh rasm + qo'shimcha rasmlar, birortasi bo'lmasa bo'sh.
  List<String> get galleryUrls => [
        if (imageUrl != null) imageUrl!,
        ...images.map((i) => i.imageUrl).whereType<String>(),
      ];

  /// Tanlangan variantning galereyasi: avval server render (hero → front → side → back → top),
  /// so'ng sotuvchining haqiqiy fotolari; render bo'lmasa — eski galereya.
  List<String> galleryFor(Variant? v) {
    if (renders.isEmpty) return galleryUrls;
    RenderGroup? group;
    if (v != null) {
      for (final g in renders) {
        if (g.variantId == v.id) {
          group = g;
          break;
        }
      }
      group ??= renders.cast<RenderGroup?>().firstWhere(
            (g) => g!.slug == _slugify(v.name),
            orElse: () => null,
          );
    }
    group ??= renders.first;
    const order = ['hero', 'front', 'side', 'back', 'top'];
    final shots = [...group.shots]
      ..sort((a, b) => order.indexOf(a.key).compareTo(order.indexOf(b.key)));
    final urls = shots.map((s) => s.url1600).whereType<String>().toList();
    // Render hero `imageUrl`ga ham yoziladi — takrorlamaymiz; haqiqiy fotolar oxirida.
    final real = images.map((i) => i.imageUrl).whereType<String>();
    return [...urls, ...real];
  }

  /// Kartochka (Bosh sahifa/Katalog/Sevimlilar)da bitta rasm ko'rsatiladi —
  /// asosiy rasm bo'lmasa, galereyadagi birinchi rasm ishlatiladi.
  String? get cardImageUrl =>
      imageUrl ?? (images.isNotEmpty ? images.first.imageUrl : null);

  factory Product.fromJson(Map<String, dynamic> j) => Product(
        id: j['id'],
        company: j['company'],
        companyName: j['company_name'] ?? '',
        companySlug: j['company_slug'],
        companyViloyat: j['company_viloyat'],
        companyViloyatDisplay: j['company_viloyat_display'],
        companyAddress: j['company_address'],
        categorySlug: j['category_slug'],
        categoryName: j['category_name'],
        nameUz: j['name_uz'] ?? '',
        description: j['description'],
        imageUrl: j['image_url'],
        images: (j['images'] as List? ?? [])
            .map((e) => ProductImage.fromJson(e as Map<String, dynamic>))
            .toList(),
        isPublished: j['is_published'] ?? false,
        colorTag: j['color_tag'],
        variants: (j['variants'] as List? ?? [])
            .map((e) => Variant.fromJson(e as Map<String, dynamic>))
            .toList(),
        model3d: j['model3d'] != null ? Model3D.fromJson(j['model3d']) : null,
        isLiked: j['is_liked'] ?? false,
        similarityPercent: (j['similarity_percent'] as num?)?.toDouble(),
        availableQuantity: (j['available_quantity'] as num?)?.toInt() ?? 0,
        pricing: j['pricing'] is Map<String, dynamic>
            ? PricingInfo.fromJson(j['pricing'])
            : null,
        companyIsVerified: j['company_is_verified'] == true,
        delivery: DeliveryInfo.tryParse(j['delivery']),
        categoryImageUrl: j['category_image_url'],
        renders: (j['renders'] as List? ?? [])
            .map((e) => RenderGroup.fromJson(e as Map<String, dynamic>))
            .toList(),
        dimensionBadge: j['dimension_badge'] as String?,
        accuracyPercent: (j['accuracy_percent'] as num?)?.toDouble(),
      );
}

class Like {
  final String id;
  final String product;
  final Product productDetail;

  Like({required this.id, required this.product, required this.productDetail});

  factory Like.fromJson(Map<String, dynamic> j) => Like(
        id: j['id'],
        product: j['product'],
        productDetail: Product.fromJson(j['product_detail']),
      );
}

class OrderItemSummary {
  final String productName;
  final String variantName;
  final int quantity;
  final String subtotal;
  OrderItemSummary({
    required this.productName,
    required this.variantName,
    required this.quantity,
    required this.subtotal,
  });
  factory OrderItemSummary.fromJson(Map<String, dynamic> j) => OrderItemSummary(
        productName: j['product_name'] ?? '',
        variantName: j['variant_name'] ?? '',
        quantity: j['quantity'] ?? 1,
        subtotal: j['subtotal'].toString(),
      );
}

class WorkflowStepInstance {
  final String id;
  final String name;
  final String description;
  final String? stageDisplay;
  final String? roleDisplay;
  final String? employeeName;
  final String status;
  final String statusDisplay;
  final bool isAvailable;
  final String photoRequirement;
  final String commentRequirement;
  // "Usta sahifasi" (`/workflow-instances/`dan to'g'ridan-to'g'ri kelganda) —
  // Order ichidagi nested holatda bular kerak emas, shuning uchun ixtiyoriy.
  final String? order;
  final String? orderDisplay;
  final String? orderStatus;
  final String? deadline;
  final bool isManual;
  final List<WorkflowProgressUpdate> updates;
  final int openApplicationsCount;
  final String? myApplicationStatus;
  // Ish turi (WorkTypes katalogi) va xom ashyo — backendda avtomatik
  // narx/ombor hisobi uchun ishlatiladi, bu yerda faqat ko'rsatish uchun.
  final String? workTypeName;
  final String? workTypeUnitDisplay;
  final String? rawMaterialName;
  final String? rawMaterialUnit;
  final String? cuttingInstruction;
  final String? quantity;
  final bool materialConsumed;
  final String? approvedAt;
  final String? approvedByName;
  final String? cancelledAt;
  final String? cancelledByName;

  WorkflowStepInstance({
    required this.id,
    required this.name,
    this.description = '',
    this.stageDisplay,
    this.roleDisplay,
    this.employeeName,
    required this.status,
    required this.statusDisplay,
    required this.isAvailable,
    required this.photoRequirement,
    this.commentRequirement = 'optional',
    this.order,
    this.orderDisplay,
    this.orderStatus,
    this.deadline,
    this.isManual = false,
    this.updates = const [],
    this.openApplicationsCount = 0,
    this.myApplicationStatus,
    this.workTypeName,
    this.workTypeUnitDisplay,
    this.rawMaterialName,
    this.rawMaterialUnit,
    this.cuttingInstruction,
    this.quantity,
    this.materialConsumed = false,
    this.approvedAt,
    this.approvedByName,
    this.cancelledAt,
    this.cancelledByName,
  });

  // "Bajarildi", "Tasdiqlangan" va "Bekor qilindi" — barchasi yakuniy
  // holatlar, ular bo'yicha muddat o'tganini ko'rsatish ma'nosiz.
  bool get isOverdue {
    if (deadline == null || _terminalStatuses.contains(status)) return false;
    final d = DateTime.tryParse(deadline!);
    return d != null && d.isBefore(DateTime.now());
  }

  factory WorkflowStepInstance.fromJson(Map<String, dynamic> j) =>
      WorkflowStepInstance(
        id: j['id'],
        name: j['name'],
        description: j['description'] ?? '',
        stageDisplay: j['stage_display'],
        roleDisplay: j['role_display'],
        employeeName: j['employee_name'],
        status: j['status'],
        statusDisplay: j['status_display'],
        isAvailable: j['is_available'] ?? false,
        photoRequirement: j['photo_requirement'] ?? 'optional',
        commentRequirement: j['comment_requirement'] ?? 'optional',
        order: j['order'],
        orderDisplay: j['order_display'],
        orderStatus: j['order_status'],
        deadline: j['deadline'],
        isManual: j['is_manual'] ?? false,
        updates: (j['updates'] as List? ?? [])
            .map((e) =>
                WorkflowProgressUpdate.fromJson(e as Map<String, dynamic>))
            .toList(),
        openApplicationsCount: j['open_applications_count'] ?? 0,
        myApplicationStatus: j['my_application_status'],
        workTypeName: j['work_type_name'],
        workTypeUnitDisplay: j['work_type_unit_display'],
        rawMaterialName: j['raw_material_name'],
        rawMaterialUnit: j['raw_material_unit'],
        cuttingInstruction: j['cutting_instruction'],
        quantity: j['quantity']?.toString(),
        materialConsumed: j['material_consumed'] ?? false,
        approvedAt: j['approved_at'],
        approvedByName: j['approved_by_name'],
        cancelledAt: j['cancelled_at'],
        cancelledByName: j['cancelled_by_name'],
      );
}

const _terminalStatuses = {'completed', 'approved', 'cancelled'};

/// Bosqich bo'yicha usta qo'shgan yangilanish (rasm + izoh) — mijoz
/// tomonida faqat o'qish uchun (web'dagi WorkflowPanel bilan bir xil).
class WorkflowProgressUpdate {
  final String id;
  final String? imageUrl;
  final String comment;
  final String? employeeName;
  final bool isCompletion;
  final String createdAt;

  WorkflowProgressUpdate({
    required this.id,
    this.imageUrl,
    this.comment = '',
    this.employeeName,
    this.isCompletion = false,
    required this.createdAt,
  });

  factory WorkflowProgressUpdate.fromJson(Map<String, dynamic> j) =>
      WorkflowProgressUpdate(
        id: j['id'],
        imageUrl: j['image_url'],
        comment: j['comment'] ?? '',
        employeeName: j['employee_name'],
        isCompletion: j['is_completion'] ?? false,
        createdAt: j['created_at'] ?? '',
      );
}

/// Xodimning oylik ish haqi hisob-kitobi — web'dagi `MyPayslips`
/// (FirmaPayroll.jsx) bilan bir xil maydonlar, faqat o'ziniki
/// (`GET /payslips/` xodim uchun avtomatik shu bilan cheklangan).
class Payslip {
  final String id;
  final String period;
  final String payType;
  final String payTypeDisplay;
  final String baseSalary;
  final int tasksCompleted;
  final String bonusPerTask;
  final String bonusAmount;
  final String commissionSales;
  final String commissionAmount;
  final String workedHours;
  final String completedTasksAmount;
  final String hourlyAmount;
  final String workflowEarnings;
  final bool kpiMet;
  final String kpiBonusAmount;
  final String totalAmount;
  final bool isPaid;
  // Haqiqiy to'langan/qolgan summa — `isPaid` faqat "to'liq yopildi" degan
  // ikkilik belgi (qarang backend Payslip.paid_total/outstanding_amount).
  final String paidTotal;
  final String outstandingAmount;

  Payslip({
    required this.id,
    required this.period,
    required this.payType,
    required this.payTypeDisplay,
    required this.baseSalary,
    required this.tasksCompleted,
    required this.bonusPerTask,
    required this.bonusAmount,
    required this.commissionSales,
    required this.commissionAmount,
    required this.workedHours,
    required this.completedTasksAmount,
    required this.hourlyAmount,
    required this.workflowEarnings,
    required this.kpiMet,
    required this.kpiBonusAmount,
    required this.totalAmount,
    required this.isPaid,
    this.paidTotal = '0',
    this.outstandingAmount = '0',
  });

  factory Payslip.fromJson(Map<String, dynamic> j) => Payslip(
        id: j['id'],
        period: j['period'],
        payType: j['pay_type'] ?? '',
        payTypeDisplay: j['pay_type_display'] ?? '',
        baseSalary: j['base_salary']?.toString() ?? '0',
        tasksCompleted: j['tasks_completed'] ?? 0,
        bonusPerTask: j['bonus_per_task']?.toString() ?? '0',
        bonusAmount: j['bonus_amount']?.toString() ?? '0',
        commissionSales: j['commission_sales']?.toString() ?? '0',
        commissionAmount: j['commission_amount']?.toString() ?? '0',
        workedHours: j['worked_hours']?.toString() ?? '0',
        completedTasksAmount: j['completed_tasks_amount']?.toString() ?? '0',
        hourlyAmount: j['hourly_amount']?.toString() ?? '0',
        workflowEarnings: j['workflow_earnings']?.toString() ?? '0',
        kpiMet: j['kpi_met'] ?? false,
        kpiBonusAmount: j['kpi_bonus_amount']?.toString() ?? '0',
        totalAmount: j['total_amount']?.toString() ?? '0',
        isPaid: j['is_paid'] ?? false,
        paidTotal: j['paid_total']?.toString() ?? '0',
        outstandingAmount: j['outstanding_amount']?.toString() ?? '0',
      );
}

/// Xodimga HAQIQIY to'langan pul harakati (avans/yakuniy) — Payslip.totalAmount
/// HISOBLANGAN summadan farqli, bu haqiqiy kassa tarixi (qarang backend
/// PayslipPayment, worker_payslips_screen.dart::_PaymentHistory).
class PayslipPayment {
  final String id;
  final String kind;
  final String kindDisplay;
  final String amount;
  final String paidAt;
  final String note;
  final String? recordedByName;

  PayslipPayment({
    required this.id,
    required this.kind,
    required this.kindDisplay,
    required this.amount,
    required this.paidAt,
    required this.note,
    this.recordedByName,
  });

  factory PayslipPayment.fromJson(Map<String, dynamic> j) => PayslipPayment(
        id: j['id'],
        kind: j['kind'] ?? '',
        kindDisplay: j['kind_display'] ?? '',
        amount: j['amount']?.toString() ?? '0',
        paidAt: j['paid_at'] ?? '',
        note: j['note'] ?? '',
        recordedByName: j['recorded_by_name'],
      );
}

class Order {
  final String id;
  final String companyName;
  final String status;
  final String statusDisplay;
  final String totalPrice;
  final String phone;
  final String address;
  final List<OrderItemSummary> items;
  final List<WorkflowStepInstance> workflowSteps;
  final int? progressPercent;
  // Sotuvchi kiritgan buyurtmani mijoz tasdiqlamaguncha firma qabul qila olmaydi.
  final bool customerConfirmed;
  final String source;
  final bool isPickup;

  Order({
    required this.id,
    required this.companyName,
    required this.status,
    required this.statusDisplay,
    required this.totalPrice,
    required this.phone,
    required this.address,
    this.items = const [],
    this.workflowSteps = const [],
    this.progressPercent,
    this.customerConfirmed = true,
    this.source = 'online',
    this.isPickup = false,
  });

  factory Order.fromJson(Map<String, dynamic> j) => Order(
        id: j['id'],
        companyName: j['company_name'] ?? '',
        status: j['status'] ?? '',
        statusDisplay: j['status_display'] ?? '',
        totalPrice: j['total_price'].toString(),
        phone: j['phone'] ?? '',
        address: j['address'] ?? '',
        items: (j['items'] as List? ?? [])
            .map((e) => OrderItemSummary.fromJson(e as Map<String, dynamic>))
            .toList(),
        workflowSteps: (j['workflow_steps'] as List? ?? [])
            .map(
                (e) => WorkflowStepInstance.fromJson(e as Map<String, dynamic>))
            .toList(),
        progressPercent: j['progress_percent'],
        customerConfirmed: j['customer_confirmed'] ?? true,
        source: j['source'] ?? 'online',
        isPickup: j['is_pickup'] ?? false,
      );
}

// kompaniya tomonidagi keyingi mumkin status o'tishlari (web orderStatus.js bilan bir xil)
const Map<String, List<String>> nextOrderStatus = {
  'new': ['accepted', 'cancelled'],
  'accepted': ['in_production', 'cancelled'],
  'in_production': ['ready'],
  'ready': ['delivering', 'completed'],
  'delivering': ['completed'],
};

const Map<String, String> orderStatusLabel = {
  'new': 'Kutilmoqda',
  'accepted': 'Qabul qilindi',
  'in_production': 'Ishlab chiqarilmoqda',
  'ready': 'Tayyor',
  'delivering': 'Yetkazilmoqda',
  'completed': 'Yakunlandi',
  'cancelled': 'Bekor qilindi',
};

class EmployeeInvitation {
  final String id;
  final String companyName;
  final List<String> positions;
  final String status;
  final String statusDisplay;

  EmployeeInvitation({
    required this.id,
    required this.companyName,
    required this.positions,
    required this.status,
    required this.statusDisplay,
  });

  factory EmployeeInvitation.fromJson(Map<String, dynamic> j) =>
      EmployeeInvitation(
        id: j['id'],
        companyName: j['company_name'] ?? '',
        positions:
            (j['positions'] as List? ?? []).map((e) => friendlyError(e)).toList(),
        status: j['status'],
        statusDisplay: j['status_display'],
      );
}

class CareerEntry {
  final String companyName;
  final List<String> positions;
  final bool isActive;

  CareerEntry({
    required this.companyName,
    required this.positions,
    required this.isActive,
  });

  factory CareerEntry.fromJson(Map<String, dynamic> j) => CareerEntry(
        companyName: j['company_name'] ?? '',
        positions:
            (j['positions'] as List? ?? []).map((e) => friendlyError(e)).toList(),
        isActive: j['is_active'] ?? false,
      );
}

class Paginated<T> {
  final int count;
  final List<T> results;
  final String? next;
  Paginated({required this.count, required this.results, this.next});

  /// DRF `next` to'liq URL beradi; ApiClient nisbiy yo'l kutadi (`/products/?page=2`).
  String? get nextPath {
    final n = next;
    if (n == null || n.isEmpty) return null;
    final i = n.indexOf('/api/v1');
    return i >= 0 ? n.substring(i + '/api/v1'.length) : n;
  }

  factory Paginated.fromJson(
    Map<String, dynamic> j,
    T Function(Map<String, dynamic>) fromJson,
  ) {
    return Paginated(
      next: j['next'] as String?,
      count: j['count'] ?? 0,
      results: (j['results'] as List? ?? [])
          .map((e) => fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

/// Ilova-ichi xabarnoma — mijozga buyurtma holati, xodimga vazifa
/// tayinlash/tayyorlik xabarlari (qarang backend apps.notifications).
/// Dart'ning o'z `Notification` bazaviy klassi bilan chalkashmasligi
/// uchun `AppNotification` deb nomlangan.
class AppNotification {
  final String id;
  final String notifType;
  final String notifTypeDisplay;
  final String title;
  final String body;
  final bool isRead;
  final String createdAt;
  // Bosilganda qayerga o'tishni aniqlash uchun (qarang
  // notifications_screen.dart::_open) — `order_status` uchun `orderId`,
  // `task_*` turlari uchun `workflowInstanceId` to'ldiriladi (backend
  // NotificationSerializer, boshqalarida null qoladi).
  final String? orderId;
  final String? workflowInstanceId;

  AppNotification({
    required this.id,
    required this.notifType,
    required this.notifTypeDisplay,
    required this.title,
    required this.body,
    required this.isRead,
    required this.createdAt,
    this.orderId,
    this.workflowInstanceId,
  });

  factory AppNotification.fromJson(Map<String, dynamic> j) => AppNotification(
        id: j['id'],
        notifType: j['notif_type'] ?? '',
        notifTypeDisplay: j['notif_type_display'] ?? '',
        title: j['title'] ?? '',
        body: j['body'] ?? '',
        isRead: j['is_read'] ?? false,
        createdAt: j['created_at'] ?? '',
        orderId: j['order'],
        workflowInstanceId: j['workflow_instance'],
      );
}

/// Ombor (xom ashyo yoki tayyor mahsulot) — faqat ko'rish uchun (mobil'da
/// hozircha faqat o'qish, boshqaruv veb-portalda).
class Warehouse {
  final String id;
  final String name;
  final String kind;
  final String kindDisplay;
  final String address;

  Warehouse({
    required this.id,
    required this.name,
    required this.kind,
    required this.kindDisplay,
    required this.address,
  });

  factory Warehouse.fromJson(Map<String, dynamic> j) => Warehouse(
        id: j['id'],
        name: j['name'],
        kind: j['kind'],
        kindDisplay: j['kind_display'] ?? '',
        address: j['address'] ?? '',
      );
}

class MaterialStock {
  final String id;
  final String materialName;
  final String materialUnit;
  final String quantity;
  final String materialUnitCost;

  MaterialStock({
    required this.id,
    required this.materialName,
    required this.materialUnit,
    required this.quantity,
    required this.materialUnitCost,
  });

  factory MaterialStock.fromJson(Map<String, dynamic> j) => MaterialStock(
        id: j['id'],
        materialName: j['material_name'] ?? '',
        materialUnit: j['material_unit'] ?? '',
        quantity: j['quantity']?.toString() ?? '0',
        materialUnitCost: j['material_unit_cost']?.toString() ?? '0',
      );
}

/// Qayta ishlatsa bo'ladigan bo'lak — `width` bo'lsa VARAQ (eni x bo'yi),
/// bo'lmasa CHIZIQLI (faqat uzunlik) qoldiq.
class MaterialRemnantItem {
  final String id;
  final String materialName;
  final String materialUnit;
  final String length;
  final String? width;
  final int quantity;

  MaterialRemnantItem({
    required this.id,
    required this.materialName,
    required this.materialUnit,
    required this.length,
    this.width,
    required this.quantity,
  });

  factory MaterialRemnantItem.fromJson(Map<String, dynamic> j) =>
      MaterialRemnantItem(
        id: j['id'],
        materialName: j['material_name'] ?? '',
        materialUnit: j['material_unit'] ?? '',
        length: j['length']?.toString() ?? '0',
        width: j['width']?.toString(),
        quantity: j['quantity'] ?? 0,
      );
}

/// "1500000.00" -> "1 500 000"
String formatSom(String raw) {
  final value = double.tryParse(raw);
  if (value == null) return raw;
  final s = value.round().toString();
  final buffer = StringBuffer();
  for (int i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) buffer.write(' ');
    buffer.write(s[i]);
  }
  return buffer.toString();
}

/// Vitrina (demo) mahsuloti — firmasiz, faqat ko'rish uchun (`/showcase/products/`).
/// `name`/`description` so'ralgan til (`?lang=`) bo'yicha backend tomonidan tayyorlanadi.
class ShowcaseProduct {
  final String id;
  final String name;
  final String description;
  final String? imageUrl;
  final List<String> images;
  final double? priceFrom;
  const ShowcaseProduct({
    required this.id,
    required this.name,
    required this.description,
    required this.imageUrl,
    required this.images,
    required this.priceFrom,
  });

  /// Bosh rasm + qo'shimcha rasmlar (takrorsiz).
  List<String> get gallery {
    final all = <String>[if (imageUrl != null) imageUrl!, ...images];
    return all.toSet().toList();
  }

  factory ShowcaseProduct.fromJson(Map<String, dynamic> j) => ShowcaseProduct(
        id: j['id'].toString(),
        name: (j['name'] as String?) ?? '',
        description: (j['description'] as String?) ?? '',
        imageUrl: j['image_url'] as String?,
        images:
            ((j['images'] as List?) ?? const []).whereType<String>().toList(),
        priceFrom: j['price_from'] == null
            ? null
            : double.tryParse(j['price_from'].toString()),
      );
}

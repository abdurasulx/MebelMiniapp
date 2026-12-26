import 'dart:async';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';
import '../../api_client.dart';
import '../../ar_engine/catalog.dart';
import '../../ar_engine/contour_engine.dart';
import '../../ar_engine/surface_engine.dart';
import '../../ar_engine/wallpaper_engine.dart';
import '../../locale_store.dart';
import '../../theme.dart';

/// AR Studio PRO — Android (1-qadam): aniq o'lchamli 2D rejalashtirish. iOS'dagi AR rejim bilan BIR XIL Surface Engine
/// va BIR XIL "qatorni oldindan ko'rish" (ghost) oqimi: devorda boshlanish nuqtasini belgilash -> strelkalar (10 mm) ->
/// Qo'yish / Bekor / Ortga. ARCore kamerasi keyingi qadamda shu ekran mantig'iga ulanadi (docs/VIDA_Ghost.md).
class TilePlannerScreen extends StatefulWidget {
  const TilePlannerScreen({super.key});
  @override
  State<TilePlannerScreen> createState() => _TilePlannerScreenState();
}

enum _Dir { vertical, horizontal, full }

class _Hole {
  Rect2 rect;
  final bool door;
  _Hole(this.rect, this.door);
}

/// Tasdiqlangan qatlam: ghost geometriyasi aynan shu holatda muzlatiladi.
class _Placed {
  final String title;
  final TileLayout? tiles;
  final WallpaperLayout? wall;
  final TileSpec tile;
  final ARCatalogMaterial? material;
  final Color tileColor, groutColor, wallBase, wallAccent;
  final double rollW, repeat, originX;
  final P2 start;
  final _Dir direction;
  final int orderQty;
  _Placed(
      this.title,
      this.tiles,
      this.wall,
      this.tile,
      this.material,
      this.tileColor,
      this.groutColor,
      this.wallBase,
      this.wallAccent,
      this.rollW,
      this.repeat,
      this.originX,
      this.start,
      this.direction,
      this.orderQty);
  double get areaM2 => (wall?.netAreaMM2 ?? tiles?.netAreaMM2 ?? 0) / 1e6;
}

class _TilePlannerScreenState extends State<TilePlannerScreen> {
  static const _presets = [
    (300, 600),
    (600, 600),
    (300, 300),
    (200, 200),
    (100, 300),
    (600, 1200)
  ];
  static const _tileColors = [
    Color(0xFFF2F2EE),
    Color(0xFFDBCCAD),
    Color(0xFF9EA1A3),
    Color(0xFF8C613D),
    Color(0xFF2E6B52),
  ];
  static const _groutColors = [
    Color(0xFFF5F5F5),
    Color(0xFFC7C7C7),
    Color(0xFF383838),
    Color(0xFFCCBD9E)
  ];

  final _catalog = ARCatalogStore();
  final _textures = <String, ui.Image>{};
  bool wallpaperMode = false;
  ARCatalogMaterial? selected;
  double rollW = 1060, rollLen = 10050, repeatMM = 0;
  WallpaperMatch match = WallpaperMatch.free;

  double surfaceW = 3000, surfaceH = 2400;
  double tileW = 300, tileH = 600, grout = 3;
  int rotation = 0, tileColor = 0, groutColor = 1, packQty = 1;
  double waste = 10;
  _Dir direction = _Dir.vertical;
  final holes = <_Hole>[];

  // ---- Loyihalar (saqlash / ochish / smeta) ----
  final _projectName = TextEditingController();
  List<Map<String, dynamic>> projects = [];
  String? projectNote;

  /// Kalitlar snake_case — iOS bilan bir xil JSON (`SavedLayer`, `ProjectData`).
  Map<String, dynamic> _savedLayer(_Placed p) => {
        'mode': p.wall != null ? 'wallpaper' : 'tile',
        'material_id': p.material?.id,
        'tile_w': p.tile.widthMM,
        'tile_h': p.tile.heightMM,
        'rotation': p.tile.rotation,
        'grout_mm': p.tile.groutMM,
        'direction': p.direction.name,
        'start_x': p.start.x,
        'start_y': p.start.y,
        'roll_w': p.rollW,
        'roll_len': rollLen,
        'repeat_mm': p.repeat == p.rollW && repeatMM == 0 ? 0 : p.repeat,
        'match': match.name,
        'glossy': p.material?.finish == 'glossy',
        'tile_color_id': '',
        'grout_color_id': '',
        'waste': waste,
        'pack_qty': packQty,
      };

  Map<String, dynamic> _projectData() => {
        'layers': [for (final p in placed) _savedLayer(p)],
        'surface': [
          for (final p in _surface) [p.x, p.y]
        ],
        'holes': [
          for (final h in holes)
            [h.rect.x0, h.rect.y0, h.rect.x1, h.rect.y1, h.door ? 1 : 0]
        ],
      };

  Map<String, dynamic> _projectEstimate() {
    final lines = [
      for (final p in placed)
        {
          'title': p.title,
          'area_m2': double.parse(p.areaM2.toStringAsFixed(2)),
          'qty': p.orderQty,
          'unit': p.wall != null ? 'rolls' : 'pcs',
          if ((p.material?.priceUnit ?? 0) > 0)
            'cost': p.orderQty * p.material!.priceUnit,
        }
    ];
    final costs = [
      for (final l in lines)
        if (l['cost'] != null) l['cost'] as int
    ];
    return {
      'net_area_m2': double.parse(
          placed.fold<double>(0, (s, p) => s + p.areaM2).toStringAsFixed(2)),
      'lines': lines,
      if (costs.isNotEmpty) 'total_cost': costs.fold<int>(0, (a, b) => a + b),
    };
  }

  String _shareText(LocaleStore loc) {
    final e = _projectEstimate();
    final b = StringBuffer('${loc.t('tls_estimate_title')}\n');
    for (final l in e['lines'] as List) {
      b.write(
          '• ${l['title']}: ${l['area_m2']} m² — ${l['qty']} ${l['unit'] == 'rolls' ? loc.t('tls_rolls') : loc.t('tls_pcs')}');
      if (l['cost'] != null) b.write(' (≈ ${l['cost']} UZS)');
      b.writeln();
    }
    b.write('${loc.t('tls_net_area')}: ${e['net_area_m2']} m²');
    if (e['total_cost'] != null)
      b.write('\n${loc.t('tls_cost')}: ${e['total_cost']} UZS');
    return b.toString();
  }

  Future<void> _loadProjects() async {
    try {
      final data = await ApiClient.instance
          .get('/ar/projects/', (j) => j as List, auth: true);
      if (mounted)
        setState(() => projects =
            data.map((e) => Map<String, dynamic>.from(e as Map)).toList());
    } catch (_) {}
  }

  Future<void> _saveProject(LocaleStore loc) async {
    if (placed.isEmpty) return;
    final name = _projectName.text.trim().isEmpty
        ? loc.t('tls_estimate_title')
        : _projectName.text.trim();
    try {
      await ApiClient.instance.post('/ar/projects/', (j) => j, body: {
        'name': name,
        'kind': placed.last.wall != null ? 'wallpaper' : 'tile',
        if (placed.last.material != null) 'material': placed.last.material!.id,
        'data': _projectData(),
        'estimate': _projectEstimate(),
      });
      _projectName.clear();
      setState(() => projectNote = loc.t('tls_saved'));
      _loadProjects();
    } catch (e) {
      setState(() => projectNote = friendlyError(e));
    }
  }

  Future<void> _projectToCart(Map<String, dynamic> p, LocaleStore loc) async {
    try {
      final r = await ApiClient.instance.post(
          '/ar/projects/${p['id']}/add-to-cart/',
          (j) => Map<String, dynamic>.from(j as Map));
      final added = (r['added'] as List).isNotEmpty;
      final skipped = (r['skipped'] as List).isNotEmpty;
      setState(() => projectNote = added
          ? '${loc.t('tls_cart_added')}${skipped ? ' · ${loc.t('tls_cart_skipped')}' : ''}'
          : loc.t('tls_cart_skipped'));
    } catch (e) {
      setState(() => projectNote = friendlyError(e));
    }
  }

  Future<void> _deleteProject(Map<String, dynamic> p) async {
    try {
      await ApiClient.instance.delete('/ar/projects/${p['id']}/', (j) => j);
      setState(() => projects.removeWhere((x) => x['id'] == p['id']));
    } catch (_) {}
  }

  /// Android'da yuza qo'lda o'lchamli — loyiha to'liq tiklanadi (devor, teshiklar, qatlamlar).
  void _openProject(Map<String, dynamic> p) {
    final data = Map<String, dynamic>.from(p['data'] as Map);
    final surface = (data['surface'] as List).cast<List>();
    double d(Object? v) => (v as num).toDouble();
    setState(() {
      surfaceW = surface.map((e) => d(e[0])).reduce((a, b) => a > b ? a : b);
      surfaceH = surface.map((e) => d(e[1])).reduce((a, b) => a > b ? a : b);
      final isRect = surface.length == 4 &&
          surface.every((e) =>
              (d(e[0]) == 0 || d(e[0]) == surfaceW) &&
              (d(e[1]) == 0 || d(e[1]) == surfaceH));
      contour
        ..clear()
        ..addAll(isRect
            ? const []
            : [for (final e in surface) P2(d(e[0]), d(e[1]))]);
      contourConfirmed = !isRect;
      contourClosed = !isRect;
      marking = false;
      holes
        ..clear()
        ..addAll([
          for (final h in (data['holes'] as List).cast<List>())
            _Hole(Rect2(d(h[0]), d(h[1]), d(h[2]), d(h[3])),
                h.length > 4 && h[4] == 1),
        ]);
      placed.clear();
      start = null;
      for (final raw in (data['layers'] as List).cast<Map>()) {
        final l = Map<String, dynamic>.from(raw);
        final mats = _catalog.materials.where((m) => m.id == l['material_id']);
        selected = mats.isEmpty ? null : mats.first;
        wallpaperMode = l['mode'] == 'wallpaper';
        tileW = d(l['tile_w']);
        tileH = d(l['tile_h']);
        rotation = (l['rotation'] as num).toInt();
        grout = d(l['grout_mm']);
        rollW = d(l['roll_w']);
        rollLen = d(l['roll_len']);
        repeatMM = d(l['repeat_mm']);
        match = {
              'straight': WallpaperMatch.straight,
              'offset': WallpaperMatch.offset
            }[l['match']] ??
            WallpaperMatch.free;
        direction = _Dir.values.firstWhere((x) => x.name == l['direction'],
            orElse: () => _Dir.vertical);
        start = P2(d(l['start_x']), d(l['start_y']));
        if (selected != null) _loadTexture(selected!);
        _putCore();
      }
      start = null;
    });
  }

  P2? start; // boshlanish nuqtasi = birinchi plitka markazi (mm)
  final placed = <_Placed>[];
  bool rejected = false;
  Timer? _repeat, _rejectTimer;

  @override
  void initState() {
    super.initState();
    _catalog.addListener(() => mounted ? setState(() {}) : null);
    _catalog.load();
    _loadProjects();
  }

  @override
  void dispose() {
    _repeat?.cancel();
    _rejectTimer?.cancel();
    _catalog.dispose();
    _projectName.dispose();
    super.dispose();
  }

  // ---- Devor konturi (nuqtalar bilan belgilash; docs/VIDA_AR_Surface_Mapping.md) ----
  bool marking = false;
  final contour = <P2>[];
  bool contourClosed = false;
  bool contourConfirmed = false;

  ContourIssue? get _contourIssue =>
      contour.length >= 3 ? ContourEngine.validate(contour) : null;
  Set<int> get _badEdges {
    final i = _contourIssue;
    if (i == null) return {};
    if (i.kind == ContourIssueKind.selfIntersecting) return {i.a, i.b};
    if (i.kind == ContourIssueKind.zeroLength) return {i.a};
    return {};
  }

  bool get _canCloseContour => marking && !contourClosed && contour.length >= 3;
  bool get _canConfirmContour =>
      contourClosed && ContourEngine.validate(contour) == null;

  void _toggleMarking() => setState(() {
        marking = !marking;
        if (marking) {
          contour.clear();
          contourClosed = false;
          contourConfirmed = false;
          start = null;
        }
      });

  void _markTap(P2 p, double canvasW) {
    if (contourClosed) return;
    // Birinchi nuqtaga qayta tegish — konturni yopish (kamida 3 ta nuqta); avtomatik yopilmaydi.
    if (contour.length >= 3 &&
        (contour.first.x - p.x).abs() < surfaceW * 0.03 &&
        (contour.first.y - p.y).abs() < surfaceW * 0.03) {
      setState(() => contourClosed = true);
      return;
    }
    setState(() => contour.add(p));
  }

  void _confirmContour() {
    if (!_canConfirmContour) return;
    setState(() {
      surfaceW = contour.map((e) => e.x).reduce(math.max);
      surfaceH = contour.map((e) => e.y).reduce(math.max);
      contourConfirmed = true;
      marking = false;
      placed.clear();
      start = null;
    });
  }

  void _resetContour() => setState(() {
        marking = false;
        contour.clear();
        contourClosed = false;
        contourConfirmed = false;
        start = null;
      });

  String _contourHint(LocaleStore loc) {
    if (contourClosed) {
      switch (_contourIssue?.kind) {
        case ContourIssueKind.selfIntersecting:
          return loc.t('tls_issue_cross');
        case ContourIssueKind.duplicate:
          return loc.t('tls_issue_dup');
        case ContourIssueKind.zeroLength:
          return loc.t('tls_issue_zero');
        case ContourIssueKind.collinear:
          return loc.t('tls_issue_collinear');
        case ContourIssueKind.tooFew:
          return loc.t('tls_issue_few');
        case null:
          return loc.t('tls_mark_closed');
      }
    }
    return contour.isEmpty
        ? loc.t('tls_mark_first')
        : '${loc.t('tls_mark_next')} ${contour.length}';
  }

  List<P2> get _surface => contourConfirmed && contour.length >= 3
      ? contour
      : [P2(0, 0), P2(surfaceW, 0), P2(surfaceW, surfaceH), P2(0, surfaceH)];
  TileSpec get _tile =>
      TileSpec(tileW, tileH, rotation: rotation, groutMM: grout);

  // ---- Geometriya (ghost va yakuniy qatlam BIR XIL funksiyadan) ----
  bool _valid(P2 p) =>
      SurfaceEngine.contains(_surface, p) &&
      !holes.any((h) =>
          p.x >= h.rect.x0 &&
          p.x <= h.rect.x1 &&
          p.y >= h.rect.y0 &&
          p.y <= h.rect.y1);

  double get _wallOriginX => (start?.x ?? 0) - rollW / 2;

  TileLayout? get _tileLayout {
    final st = start;
    if (st == null || wallpaperMode) return null;
    final t = _tile;
    final cov = switch (direction) {
      _Dir.vertical =>
        const TileCoverage.rowsVertical(1), // i = 0, barcha j (manfiylar ham)
      _Dir.horizontal =>
        const TileCoverage.rowsHorizontal(1), // j = 0, barcha i (manfiylar ham)
      _Dir.full => const TileCoverage.full(),
    };
    return SurfaceEngine.layout(
      surface: _surface,
      holes: [for (final h in holes) h.rect],
      tile: t,
      origin: P2(st.x - t.footprintW / 2, st.y - t.footprintH / 2),
      coverage: cov,
    );
  }

  WallpaperLayout? get _wallLayout {
    if (start == null || !wallpaperMode) return null;
    final region = direction == _Dir.vertical
        ? Rect2(_wallOriginX, -1, _wallOriginX + rollW, surfaceH + 1).polygon
        : null;
    return WallpaperEngine.layout(
      surface: _surface,
      holes: [for (final h in holes) h.rect],
      spec: WallpaperSpec(rollW, rollLen, repeatMM: repeatMM, match: match),
      originX: _wallOriginX,
      region: region,
    );
  }

  bool get _canPut {
    if (start == null) return false;
    return wallpaperMode
        ? (_wallLayout?.pieces.isNotEmpty ?? false)
        : (_tileLayout?.pieces.isNotEmpty ?? false);
  }

  // ---- Ghost oqimi ----
  void _setStart(P2 p) {
    if (!_valid(p)) {
      setState(() => rejected = true);
      _rejectTimer?.cancel();
      _rejectTimer = Timer(const Duration(milliseconds: 1800),
          () => mounted ? setState(() => rejected = false) : null);
      return;
    }
    setState(() {
      start = p;
      rejected = false;
    });
  }

  void _nudgeStart(double dx, double dy) {
    final s = start;
    if (s == null) return;
    final n = P2(s.x + dx, s.y + dy);
    if (_valid(n)) setState(() => start = n);
  }

  void _put() => setState(_putCore);

  void _putCore() {
    if (!_canPut) return;
    final tl = _tileLayout, wl = _wallLayout;
    final qty = wl != null
        ? wl.rolls
        : SurfaceEngine.estimate(tl!, _tile,
                wastePercent: waste, packQty: packQty)
            .orderTiles;
    placed.add(_Placed(
      selected?.name ?? (wallpaperMode ? 'Oboy' : 'Plitka'),
      tl,
      wl,
      _tile,
      selected,
      (!wallpaperMode && selected != null)
          ? selected!.base
          : _tileColors[tileColor],
      _groutColors[groutColor],
      selected?.base ?? const Color(0xFFE4D9C3),
      selected?.accent ?? const Color(0xFFD6C9AE),
      rollW,
      repeatMM > 0 ? repeatMM : rollW,
      _wallOriginX,
      start!,
      direction,
      qty,
    ));
    start = null;
  }

  void _resetGhost() => setState(() => start = null);
  void _undo() =>
      setState(() => placed.isNotEmpty ? placed.removeLast() : null);

  Future<void> _loadTexture(ARCatalogMaterial m) async {
    final name = m.texture;
    if (name == null || _textures.containsKey(name)) return;
    try {
      final data = await rootBundle.load('assets/ar_textures/$name.jpg');
      final img = await decodeImageFromList(data.buffer.asUint8List());
      if (mounted) setState(() => _textures[name] = img);
    } catch (_) {}
  }

  void _apply(ARCatalogMaterial m) {
    selected = m;
    start = null;
    if (m.isTile) {
      wallpaperMode = false;
      tileW = m.width;
      tileH = m.height;
      if (m.groutDefault > 0) grout = m.groutDefault;
      if (m.packQty > 0) packQty = m.packQty;
    } else {
      wallpaperMode = true;
      rollW = m.width;
      rollLen = m.rollLength;
      repeatMM = m.repeat;
      match = {
            'straight': WallpaperMatch.straight,
            'offset': WallpaperMatch.offset
          }[m.matchType] ??
          WallpaperMatch.free;
    }
    setState(() {});
    _loadTexture(m);
  }

  void _addHole(bool door) {
    final cx = surfaceW / 2;
    holes.add(_Hole(
      door
          ? Rect2(cx - 450, 0, cx + 450, 2100 < surfaceH ? 2100 : surfaceH)
          : Rect2(cx - 600, 900, cx + 600, 2100 < surfaceH ? 2100 : surfaceH),
      door,
    ));
    setState(() {});
  }

  void _moveHole(_Hole h, double dx, double dy) => setState(() => h.rect =
      Rect2(h.rect.x0 + dx, h.rect.y0 + dy, h.rect.x1 + dx, h.rect.y1 + dy));

  // ---- UI qismlari ----
  Widget _num(String label, double value, ValueChanged<double> onChanged) =>
      Expanded(
        child: Padding(
          padding: const EdgeInsets.only(right: 8),
          child: TextFormField(
            initialValue: value.round().toString(),
            keyboardType: TextInputType.number,
            decoration: InputDecoration(labelText: label, isDense: true),
            onChanged: (v) {
              final d = double.tryParse(v);
              if (d != null && d > 0) setState(() => onChanged(d));
            },
          ),
        ),
      );

  Widget _swatches(
          List<Color> colors, int selectedIndex, ValueChanged<int> onTap) =>
      Row(children: [
        for (var i = 0; i < colors.length; i++)
          Padding(
            padding: const EdgeInsets.only(right: 10),
            child: GestureDetector(
              onTap: () => setState(() => onTap(i)),
              child: Container(
                width: 34,
                height: 34,
                decoration: BoxDecoration(
                  color: colors[i],
                  shape: BoxShape.circle,
                  border: Border.all(
                      color: i == selectedIndex
                          ? AppColors.brand
                          : AppColors.border,
                      width: i == selectedIndex ? 3 : 1),
                ),
              ),
            ),
          ),
      ]);

  Widget _title(String t) => Padding(
        padding: const EdgeInsets.only(top: 14, bottom: 6),
        child: Text(t, style: const TextStyle(fontWeight: FontWeight.w800)),
      );

  Widget _nudge(String l, VoidCallback f) => Padding(
        padding: const EdgeInsets.only(right: 6),
        child: OutlinedButton(
          style: OutlinedButton.styleFrom(
              minimumSize: const Size(40, 36), padding: EdgeInsets.zero),
          onPressed: () => setState(f),
          child: Text(l),
        ),
      );

  /// Strelka: bosilganda bir marta, uzoq bosilganda takrorlanadi.
  Widget _arrow(Key key, IconData icon, double dx, double dy) => Listener(
        key: key,
        onPointerDown: (_) {
          _nudgeStart(dx, dy);
          _repeat?.cancel();
          _repeat = Timer(const Duration(milliseconds: 400), () {
            _repeat = Timer.periodic(
                const Duration(milliseconds: 70), (_) => _nudgeStart(dx, dy));
          });
        },
        onPointerUp: (_) => _repeat?.cancel(),
        onPointerCancel: (_) => _repeat?.cancel(),
        child: Container(
          width: 46,
          height: 48,
          margin: const EdgeInsets.all(2),
          decoration: BoxDecoration(
              color: AppColors.card,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: AppColors.border)),
          child: Icon(icon),
        ),
      );

  Widget _catalogRow(LocaleStore loc) {
    final items = wallpaperMode ? _catalog.wallpapers : _catalog.tiles;
    if (items.isEmpty) {
      return Text(_catalog.loading ? '…' : loc.t('tls_catalog_empty'),
          style: const TextStyle(fontSize: 12, color: AppColors.textSecondary));
    }
    return SizedBox(
      height: 112,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: items.length,
        separatorBuilder: (_, __) => const SizedBox(width: 10),
        itemBuilder: (_, i) {
          final m = items[i];
          final on = selected?.id == m.id;
          return GestureDetector(
            onTap: () => _apply(m),
            child: Container(
              width: 104,
              padding: const EdgeInsets.all(6),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(12),
                border: Border.all(
                    color: on ? AppColors.brand : AppColors.border,
                    width: on ? 3 : 1),
              ),
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      height: 54,
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(8),
                        gradient: LinearGradient(colors: [
                          m.base,
                          m.accent.withValues(alpha: 0.55),
                          m.base
                        ]),
                        image: m.texture == null
                            ? null
                            : DecorationImage(
                                image: AssetImage(
                                    'assets/ar_textures/${m.texture}.jpg'),
                                fit: BoxFit.cover),
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(m.name,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                            fontSize: 10.5, fontWeight: FontWeight.w700)),
                    Text(m.sizeLabel,
                        style: const TextStyle(
                            fontSize: 9.5, color: AppColors.textSecondary)),
                  ]),
            ),
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final tl = _tileLayout, wl = _wallLayout;
    final est = tl == null
        ? null
        : SurfaceEngine.estimate(tl, _tile,
            wastePercent: waste, packQty: packQty);
    return Scaffold(
      appBar: AppBar(title: Text(loc.t('tls_title'))),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        SegmentedButton<bool>(
          segments: [
            ButtonSegment(value: false, label: Text(loc.t('tls_mode_tile'))),
            ButtonSegment(
                value: true, label: Text(loc.t('tls_mode_wallpaper'))),
          ],
          selected: {wallpaperMode},
          onSelectionChanged: (v) => setState(() {
            wallpaperMode = v.first;
            selected = null;
            start = null;
          }),
        ),
        const SizedBox(height: 8),
        Text(loc.t('tls_catalog_test'),
            style: const TextStyle(
                fontSize: 11.5, color: AppColors.textSecondary)),
        const SizedBox(height: 6),
        _catalogRow(loc),
        const SizedBox(height: 12),
        SegmentedButton<_Dir>(
          segments: [
            ButtonSegment(
                value: _Dir.vertical,
                label:
                    Text(loc.t('tls_dir_v'), overflow: TextOverflow.ellipsis)),
            ButtonSegment(
                value: _Dir.horizontal,
                label:
                    Text(loc.t('tls_dir_h'), overflow: TextOverflow.ellipsis)),
            ButtonSegment(
                value: _Dir.full,
                label: Text(loc.t('tls_cov_full'),
                    overflow: TextOverflow.ellipsis)),
          ],
          selected: {direction},
          onSelectionChanged: (v) => setState(() => direction = v.first),
        ),
        const SizedBox(height: 8),
        Wrap(spacing: 8, children: [
          OutlinedButton.icon(
            key: const Key('mark-toggle'),
            onPressed: _toggleMarking,
            icon: const Icon(Icons.scatter_plot_outlined, size: 18),
            label: Text(marking ? loc.t('tls_cancel') : loc.t('tls_mark_edit'),
                overflow: TextOverflow.ellipsis),
          ),
          if (marking && contour.isNotEmpty)
            OutlinedButton(
                key: const Key('mark-undo'),
                onPressed: () => setState(() {
                      contourClosed = false;
                      contour.removeLast();
                    }),
                child: Text(loc.t('tls_mark_undo'),
                    overflow: TextOverflow.ellipsis)),
          if (_canCloseContour)
            OutlinedButton(
                key: const Key('mark-close'),
                onPressed: () => setState(() => contourClosed = true),
                child: Text(loc.t('tls_mark_close'),
                    overflow: TextOverflow.ellipsis)),
          if (marking && contourClosed)
            FilledButton(
                key: const Key('mark-confirm'),
                onPressed: _canConfirmContour ? _confirmContour : null,
                child: Text(loc.t('tls_mark_confirm'),
                    overflow: TextOverflow.ellipsis)),
          if (contourConfirmed)
            TextButton(
                key: const Key('mark-reset'),
                onPressed: _resetContour,
                child: Text(loc.t('tls_change_surface'))),
        ]),
        const SizedBox(height: 6),
        Text(
          marking
              ? _contourHint(loc)
              : rejected
                  ? loc.t('tls_hint_invalid')
                  : (start == null
                      ? loc.t('tls_hint_start')
                      : loc.t('tls_hint_ghost')),
          key: const Key('hint'),
          style: TextStyle(
              fontSize: 12.5,
              color: rejected ? Colors.orange : AppColors.brand,
              fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 6),
        LayoutBuilder(builder: (context, c) {
          return GestureDetector(
            onTapDown: (d) {
              final k = c.maxWidth / surfaceW;
              final p = P2(d.localPosition.dx / k,
                  (c.maxWidth * surfaceH / surfaceW - d.localPosition.dy) / k);
              if (marking) {
                _markTap(p, c.maxWidth);
              } else {
                _setStart(p);
              }
            },
            child: AspectRatio(
              key: const Key('ghost-canvas'),
              aspectRatio: surfaceW / surfaceH,
              child: Container(
                decoration: BoxDecoration(
                    border: Border.all(color: AppColors.border),
                    color: AppColors.card),
                child: CustomPaint(
                  painter: _LayoutPainter(
                    placed: List.of(placed),
                    ghostTiles: tl,
                    ghostWall: wl,
                    start: start,
                    direction: direction,
                    surfaceW: surfaceW,
                    surfaceH: surfaceH,
                    holes: [for (final h in holes) h.rect],
                    textures: _textures,
                    tileOf: _tile,
                    wallPoly: contourConfirmed ? contour : null,
                    markPoints: marking ? List.of(contour) : const [],
                    markClosed: contourClosed,
                    badEdges: marking && contourClosed ? _badEdges : const {},
                  ),
                ),
              ),
            ),
          );
        }),
        const SizedBox(height: 8),
        Row(crossAxisAlignment: CrossAxisAlignment.center, children: [
          if (start != null)
            Column(children: [
              _arrow(const Key('arrow-up'), Icons.arrow_upward, 0, 10),
              Row(children: [
                _arrow(const Key('arrow-left'), Icons.arrow_back, -10, 0),
                _arrow(const Key('arrow-down'), Icons.arrow_downward, 0, -10),
                _arrow(const Key('arrow-right'), Icons.arrow_forward, 10, 0),
              ]),
            ]),
          const Spacer(),
          Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
            if (start != null) ...[
              FilledButton(
                  key: const Key('put'),
                  onPressed: _canPut ? _put : null,
                  child: Text(loc.t('tls_put'))),
              TextButton(
                  key: const Key('cancel'),
                  onPressed: _resetGhost,
                  child: Text(loc.t('tls_cancel'))),
            ],
            if (placed.isNotEmpty)
              TextButton.icon(
                  key: const Key('undo'),
                  onPressed: _undo,
                  icon: const Icon(Icons.undo),
                  label: Text(loc.t('tls_undo'))),
          ]),
        ]),
        const SizedBox(height: 8),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Row(children: [
              if (wl != null) ...[
                Expanded(
                    child: _stat(loc.t('tls_net_area'),
                        '${(wl.netAreaMM2 / 1e6).toStringAsFixed(2)} m²')),
                Expanded(child: _stat(loc.t('tls_strips'), '${wl.stripCount}')),
                Expanded(child: _stat(loc.t('tls_rolls'), '${wl.rolls}')),
              ] else if (tl != null && est != null) ...[
                Expanded(
                    child: _stat(loc.t('tls_net_area'),
                        '${est.netAreaM2.toStringAsFixed(2)} m²')),
                Expanded(
                    child: _stat(loc.t('tls_tiles_total'), '${tl.totalTiles}')),
                Expanded(child: _stat(loc.t('tls_packs'), '${est.packs}')),
                Expanded(
                    child: _stat(loc.t('tls_order'),
                        '${est.orderTiles} ${loc.t('tls_pcs')}')),
              ] else ...[
                Expanded(
                    child: _stat(loc.t('tls_net_area'),
                        '${placed.fold<double>(0, (s, p) => s + p.areaM2).toStringAsFixed(2)} m²')),
                Expanded(child: _stat(loc.t('tls_layers'), '${placed.length}')),
              ],
            ]),
          ),
        ),
        if (!contourConfirmed) _title(loc.t('tls_surface_size')),
        if (!contourConfirmed)
          Row(children: [
            _num(loc.t('tls_width'), surfaceW, (v) {
              surfaceW = v;
              start = null;
            }),
            _num(loc.t('tls_height'), surfaceH, (v) {
              surfaceH = v;
              start = null;
            }),
          ]),
        if (wallpaperMode) ...[
          _title(loc.t('tls_roll_size')),
          Row(children: [
            _num(loc.t('tls_width'), rollW, (v) => rollW = v),
            _num(loc.t('tls_height'), rollLen, (v) => rollLen = v),
          ]),
          _title(loc.t('tls_match')),
          SegmentedButton<WallpaperMatch>(
            segments: [
              ButtonSegment(
                  value: WallpaperMatch.free,
                  label: Text(loc.t('tls_match_free'),
                      overflow: TextOverflow.ellipsis)),
              ButtonSegment(
                  value: WallpaperMatch.straight,
                  label: Text(loc.t('tls_match_straight'),
                      overflow: TextOverflow.ellipsis)),
              ButtonSegment(
                  value: WallpaperMatch.offset,
                  label: Text(loc.t('tls_match_offset'),
                      overflow: TextOverflow.ellipsis)),
            ],
            selected: {match},
            onSelectionChanged: (v) => setState(() => match = v.first),
          ),
          if (match != WallpaperMatch.free) ...[
            const SizedBox(height: 8),
            Row(children: [
              _num(loc.t('tls_repeat'), repeatMM, (v) => repeatMM = v)
            ]),
          ],
          if (wl != null && wl.oversize)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(loc.t('tls_oversize'),
                  style: const TextStyle(color: Colors.orange, fontSize: 12)),
            ),
        ] else ...[
          _title(loc.t('tls_size')),
          Wrap(spacing: 8, children: [
            for (final p in _presets)
              ChoiceChip(
                label: Text('${p.$1}×${p.$2}'),
                selected: tileW == p.$1 && tileH == p.$2,
                onSelected: (_) => setState(() {
                  tileW = p.$1.toDouble();
                  tileH = p.$2.toDouble();
                  selected = null;
                }),
              ),
          ]),
          const SizedBox(height: 8),
          Row(children: [
            _num(loc.t('tls_width'), tileW, (v) => tileW = v),
            _num(loc.t('tls_height'), tileH, (v) => tileH = v),
          ]),
          _title(loc.t('tls_rotation')),
          SegmentedButton<int>(
            segments: const [
              ButtonSegment(value: 0, label: Text('0°')),
              ButtonSegment(value: 90, label: Text('90°'))
            ],
            selected: {rotation},
            onSelectionChanged: (v) => setState(() => rotation = v.first),
          ),
          _title('${loc.t('tls_grout')}: ${grout.round()}'),
          Slider(
              value: grout,
              min: 1,
              max: 10,
              divisions: 9,
              onChanged: (v) => setState(() => grout = v)),
          _title(loc.t('tls_grout_color')),
          _swatches(_groutColors, groutColor, (i) => groutColor = i),
          _title(loc.t('tls_color')),
          _swatches(_tileColors, tileColor, (i) {
            tileColor = i;
            selected = null;
          }),
        ],
        _title(loc.t('tls_holes')),
        Row(children: [
          FilledButton(
              onPressed: () => _addHole(true),
              child: Text(loc.t('tls_add_door'))),
          const SizedBox(width: 8),
          FilledButton(
              onPressed: () => _addHole(false),
              child: Text(loc.t('tls_add_window'))),
        ]),
        for (final h in holes)
          Card(
            child: ListTile(
              title: Text(
                  '${h.door ? '🚪' : '🪟'} ${h.rect.width.round()}×${h.rect.height.round()}'),
              subtitle: Row(children: [
                _nudge('◀', () => _moveHole(h, -100, 0)),
                _nudge('▶', () => _moveHole(h, 100, 0)),
                _nudge('▼', () => _moveHole(h, 0, -100)),
                _nudge('▲', () => _moveHole(h, 0, 100)),
              ]),
              trailing: IconButton(
                  icon: const Icon(Icons.delete_outline),
                  onPressed: () => setState(() => holes.remove(h))),
            ),
          ),
        _title(loc.t('tls_projects')),
        if (placed.isNotEmpty) ...[
          TextField(
              key: const Key('project-name'),
              controller: _projectName,
              decoration: InputDecoration(
                  labelText: loc.t('tls_project_name'), isDense: true)),
          const SizedBox(height: 6),
          Row(children: [
            FilledButton(
                key: const Key('project-save'),
                onPressed: () => _saveProject(loc),
                child: Text(loc.t('tls_save'))),
            const SizedBox(width: 8),
            Flexible(
                child: OutlinedButton.icon(
              key: const Key('project-share'),
              onPressed: () =>
                  SharePlus.instance.share(ShareParams(text: _shareText(loc))),
              icon: const Icon(Icons.ios_share, size: 18),
              label: Text(loc.t('tls_share'), overflow: TextOverflow.ellipsis),
            )),
          ]),
        ],
        if (projectNote != null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(projectNote!,
                style: const TextStyle(
                    fontSize: 12, color: AppColors.textSecondary)),
          ),
        if (projects.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(loc.t('tls_projects_empty'),
                style: const TextStyle(
                    fontSize: 12, color: AppColors.textSecondary)),
          ),
        for (final p in projects)
          Card(
            child: ListTile(
              title: Text('${p['name']}'),
              subtitle:
                  Text('${(p['estimate'] as Map?)?['net_area_m2'] ?? 0} m²'),
              onTap: () => _openProject(p),
              leading: IconButton(
                  key: Key('cart-${p['id']}'),
                  icon: const Icon(Icons.add_shopping_cart),
                  onPressed: () =>
                      _projectToCart(p, context.read<LocaleStore>())),
              trailing: IconButton(
                  icon: const Icon(Icons.delete_outline),
                  onPressed: () => _deleteProject(p)),
            ),
          ),
        _title(loc.t('tls_calc')),
        if (placed.isNotEmpty) ...[
          for (final p in placed)
            _calcRow(p.title, '${p.areaM2.toStringAsFixed(2)} m²'),
          const Divider(),
        ],
        if (wl != null) ...[
          _calcRow(loc.t('tls_strips'), '${wl.stripCount}'),
          _calcRow(loc.t('tls_rolls'), '${wl.rolls}', bold: true),
        ] else if (tl != null && est != null) ...[
          _calcRow(loc.t('tls_tiles_full'), '${tl.fullTiles}'),
          _calcRow(loc.t('tls_tiles_cut'), '${tl.cutTiles}'),
          _calcRow(loc.t('tls_tiles_total'), '${est.baseTiles}'),
          Row(children: [
            Text('${loc.t('tls_waste')}: ${waste.round()}'),
            Expanded(
                child: Slider(
                    value: waste,
                    min: 0,
                    max: 30,
                    divisions: 30,
                    onChanged: (v) => setState(() => waste = v))),
          ]),
          Row(children: [
            Text('${loc.t('tls_pack_qty')}: $packQty'),
            IconButton(
                onPressed: packQty > 1 ? () => setState(() => packQty--) : null,
                icon: const Icon(Icons.remove_circle_outline)),
            IconButton(
                onPressed: () => setState(() => packQty++),
                icon: const Icon(Icons.add_circle_outline)),
          ]),
          _calcRow(loc.t('tls_packs'), '${est.packs}'),
          _calcRow(loc.t('tls_order'), '${est.orderTiles} ${loc.t('tls_pcs')}',
              bold: true),
        ],
        const SizedBox(height: 8),
        Text(loc.t('tls_note'),
            style:
                const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
        const SizedBox(height: 24),
      ]),
    );
  }

  Widget _stat(String t, String v) => Column(children: [
        Text(v,
            style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
        Text(t,
            maxLines: 2,
            textAlign: TextAlign.center,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
                fontSize: 10.5, color: AppColors.textSecondary)),
      ]);

  Widget _calcRow(String a, String b, {bool bold = false}) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child:
            Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Flexible(
              child: Text(a,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: AppColors.textSecondary))),
          Text(b,
              style: TextStyle(
                  fontWeight: bold ? FontWeight.w900 : FontWeight.w700,
                  fontSize: bold ? 18 : 14,
                  color: bold ? AppColors.brand : AppColors.textPrimary)),
        ]),
      );
}

class _LayoutPainter extends CustomPainter {
  final List<_Placed> placed;
  final TileLayout? ghostTiles;
  final WallpaperLayout? ghostWall;
  final P2? start;
  final _Dir direction;
  final double surfaceW, surfaceH;
  final List<Rect2> holes;
  final Map<String, ui.Image> textures;
  final TileSpec tileOf;
  final List<P2>? wallPoly;
  final List<P2> markPoints;
  final bool markClosed;
  final Set<int> badEdges;
  _LayoutPainter({
    this.wallPoly,
    this.markPoints = const [],
    this.markClosed = false,
    this.badEdges = const {},
    required this.placed,
    required this.ghostTiles,
    required this.ghostWall,
    required this.start,
    required this.direction,
    required this.surfaceW,
    required this.surfaceH,
    required this.holes,
    required this.textures,
    required this.tileOf,
  });

  static const _line = Color(0xFF006F62);
  static const _fill = Color(0x5786FFD5); // #86FFD5, ~34%
  static const _lime = Color(0x8CD4F06B);

  @override
  void paint(Canvas canvas, Size size) {
    final k = size.width / surfaceW; // mm -> piksel (metrik masshtab)
    Offset o(P2 p) => Offset(p.x * k, size.height - p.y * k);
    Path poly(List<P2> pts) {
      final path = Path()..moveTo(o(pts.first).dx, o(pts.first).dy);
      for (final p in pts.skip(1)) {
        path.lineTo(o(p).dx, o(p).dy);
      }
      return path..close();
    }

    // Botiq/ko'pburchak devor: ichki fon va chegara
    if (wallPoly != null) {
      canvas.drawPath(
          poly(wallPoly!), Paint()..color = const Color(0xFFFAF7EF));
    }
    // Devor teshiklari ustiga hech narsa chizilmaydi (geometriya teshikni allaqachon ayirgan).
    for (final l in placed) {
      if (l.wall != null) {
        for (final p in l.wall!.pieces) {
          final path = poly(p.polygon);
          final tex = l.material?.texture == null
              ? null
              : textures[l.material!.texture];
          if (tex != null) {
            final minX =
                p.polygon.map((e) => e.x).reduce((a, b) => a < b ? a : b);
            final stripX =
                ((minX + 1e-6 - l.originX) / l.rollW).floorToDouble() *
                        l.rollW +
                    l.originX;
            canvas.save();
            canvas.clipPath(path);
            final dst = Rect.fromLTWH(
                stripX * k,
                size.height - (surfaceH + p.phaseMM) * k,
                l.rollW * k,
                l.repeat * k);
            // Naqsh qadamida takrorlanadi (vertikal) — butun devor balandligini qoplaydi.
            final reps = (surfaceH / l.repeat).ceil() + 2;
            for (var r = -1; r < reps; r++) {
              canvas.drawImageRect(
                  tex,
                  Rect.fromLTWH(
                      0, 0, tex.width.toDouble(), tex.height.toDouble()),
                  dst.shift(Offset(0, -r * l.repeat * k)),
                  Paint());
            }
            canvas.restore();
          } else {
            canvas.drawPath(
                path,
                Paint()
                  ..color = p.strip.isOdd
                      ? Color.lerp(l.wallBase, l.wallAccent, 0.35)!
                      : l.wallBase);
            canvas.drawPath(
                path,
                Paint()
                  ..color = l.wallAccent
                  ..style = PaintingStyle.stroke
                  ..strokeWidth = 1);
          }
        }
      } else if (l.tiles != null) {
        final t = l.tile;
        final lay = l.tiles!;
        final groutPaint = Paint()..color = l.groutColor;
        for (final g in lay.groutPolygons) {
          canvas.drawPath(poly(g), groutPaint);
        }
        final tex =
            l.material?.texture == null ? null : textures[l.material!.texture];
        for (final p in lay.pieces) {
          final path = poly(p.polygon);
          if (tex != null) {
            // Foto tekstura: tekstura bo'lagi plitka nisbatiga mos (1:2), UV katakka nisbatan — qirqilganda cho'zilmaydi.
            final ox = lay.origin.x + p.col * t.pitchX,
                oy = lay.origin.y + p.row * t.pitchY;
            final full = l.material?.uvFull ?? false; // rasm allaqachon namuna bo'lagi
            final cw = !full && t.footprintW < t.footprintH
                ? tex.width * t.footprintW / t.footprintH
                : tex.width.toDouble();
            final ch = !full && t.footprintH < t.footprintW
                ? tex.height * t.footprintH / t.footprintW
                : tex.height.toDouble();
            canvas.save();
            canvas.clipPath(path);
            canvas.drawImageRect(
                tex,
                Rect.fromLTWH(0, 0, cw, ch),
                Rect.fromLTWH(ox * k, size.height - (oy + t.footprintH) * k,
                    t.footprintW * k, t.footprintH * k),
                Paint());
            canvas.restore();
          } else {
            final shade = ((p.col * 73856093) ^ (p.row * 19349663)).abs() % 3;
            final f = [1.0, 0.965, 1.03][shade];
            final c = Color.fromARGB(
                255,
                (l.tileColor.r * 255 * f).clamp(0, 255).round(),
                (l.tileColor.g * 255 * f).clamp(0, 255).round(),
                (l.tileColor.b * 255 * f).clamp(0, 255).round());
            canvas.drawPath(path, Paint()..color = c);
          }
        }
      }
    }

    // ---- Ghost: yarim shaffof kontur + markaz chizig'i + chok belgilari + boshlang'ich katak ----
    final st = start;
    if (st != null) {
      final cells = <List<P2>>[
        if (ghostWall != null)
          for (final p in ghostWall!.pieces) p.polygon,
        if (ghostTiles != null)
          for (final p in ghostTiles!.pieces) p.polygon,
      ];
      List<P2>? startCell;
      if (ghostTiles != null) {
        final zero =
            ghostTiles!.pieces.where((p) => p.col == 0 && p.row == 0).toList();
        if (zero.isNotEmpty) {
          startCell = zero
              .firstWhere((p) => SurfaceEngine.contains(p.polygon, st),
                  orElse: () => zero.first)
              .polygon;
        }
      } else {
        for (final c in cells) {
          if (SurfaceEngine.contains(c, st)) startCell = c;
        }
      }
      for (final c in cells) {
        canvas.drawPath(poly(c), Paint()..color = _fill);
        canvas.drawPath(
            poly(c),
            Paint()
              ..color = _line
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1.5);
      }
      if (startCell != null) {
        canvas.drawPath(poly(startCell), Paint()..color = _lime);
        canvas.drawPath(
            poly(startCell),
            Paint()
              ..color = _line
              ..style = PaintingStyle.stroke
              ..strokeWidth = 3);
      }
      final cl = Paint()
        ..color = _line
        ..strokeWidth = 1.5;
      if (direction != _Dir.horizontal)
        canvas.drawLine(o(P2(st.x, 0)), o(P2(st.x, surfaceH)), cl);
      if (direction != _Dir.vertical)
        canvas.drawLine(o(P2(0, st.y)), o(P2(surfaceW, st.y)), cl);
      canvas.drawCircle(o(st), 6, Paint()..color = _line);
    }

    if (wallPoly != null) {
      canvas.drawPath(
          poly(wallPoly!),
          Paint()
            ..color = const Color(0xFF2EBF6B)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2);
    }
    if (markPoints.isNotEmpty) {
      final n = markPoints.length;
      final edges = markClosed ? n : n - 1;
      for (var i = 0; i < edges; i++) {
        canvas.drawLine(
            o(markPoints[i]),
            o(markPoints[(i + 1) % n]),
            Paint()
              ..color =
                  badEdges.contains(i) ? Colors.red : const Color(0xFF2EBF6B)
              ..strokeWidth = 3);
      }
      for (var i = 0; i < n; i++) {
        canvas.drawCircle(
            o(markPoints[i]), 7, Paint()..color = const Color(0xFFD4F06B));
        final tp = TextPainter(
            text: TextSpan(
                text: '${i + 1}',
                style: const TextStyle(
                    color: Colors.black,
                    fontSize: 10,
                    fontWeight: FontWeight.w800)),
            textDirection: TextDirection.ltr)
          ..layout();
        tp.paint(
            canvas, o(markPoints[i]) - Offset(tp.width / 2, tp.height / 2));
      }
    }
    final holePaint = Paint()..color = const Color(0x33000000);
    final holeBorder = Paint()
      ..color = AppColors.brand
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2;
    for (final h in holes) {
      canvas.drawPath(poly(h.polygon), holePaint);
      canvas.drawPath(poly(h.polygon), holeBorder);
    }
  }

  @override
  bool shouldRepaint(covariant _LayoutPainter old) => true;
}

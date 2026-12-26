import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../ar_engine/catalog.dart';
import '../../ar_engine/surface_engine.dart';
import '../../ar_engine/wallpaper_engine.dart';
import '../../locale_store.dart';
import '../../theme.dart';

/// AR Studio PRO — plitka rejimi (Android, 1-qadam): aniq o'lchamlar bilan rejalashtirish.
/// iOS'dagi AR rejim bilan BIR XIL Surface Engine (grid, chok, qator, teshik, hisob) ishlaydi; kamera/ARCore
/// orqali yuzani aniqlash keyingi qadamda (native modul) shu ekranga ulanadi. Hujjat §10: "qo'lda aniq o'lcham kiritish".
class TilePlannerScreen extends StatefulWidget {
  const TilePlannerScreen({super.key});
  @override
  State<TilePlannerScreen> createState() => _TilePlannerScreenState();
}

enum _Cov { full, rowH, rowV, rows }

class _Hole {
  Rect2 rect;
  final bool door;
  _Hole(this.rect, this.door);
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
  bool wallpaperMode = false;
  ARCatalogMaterial? selected;
  double rollW = 1060, rollLen = 10050, repeatMM = 0;
  WallpaperMatch match = WallpaperMatch.free;

  @override
  void initState() {
    super.initState();
    _catalog.addListener(() => mounted ? setState(() {}) : null);
    _catalog.load();
  }

  @override
  void dispose() {
    _catalog.dispose();
    super.dispose();
  }

  void _apply(ARCatalogMaterial m) {
    selected = m;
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
  }

  WallpaperLayout get _wallLayout => WallpaperEngine.layout(
        surface: _surface,
        holes: [for (final h in holes) h.rect],
        spec: WallpaperSpec(rollW, rollLen, repeatMM: repeatMM, match: match),
        originX: (centered ? surfaceW / 2 - rollW / 2 : 0) + shiftX,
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

  double surfaceW = 3000, surfaceH = 2400;
  double tileW = 300, tileH = 600, grout = 3;
  int rotation = 0, rowCount = 2, tileColor = 0, groutColor = 1, packQty = 1;
  double waste = 10, shiftX = 0, shiftY = 0;
  bool centered = true;
  _Cov coverage = _Cov.full;
  final holes = <_Hole>[];

  List<P2> get _surface =>
      [P2(0, 0), P2(surfaceW, 0), P2(surfaceW, surfaceH), P2(0, surfaceH)];
  TileSpec get _tile =>
      TileSpec(tileW, tileH, rotation: rotation, groutMM: grout);

  TileLayout get _layout {
    final t = _tile;
    final cov = switch (coverage) {
      _Cov.full => const TileCoverage.full(),
      _Cov.rowH => const TileCoverage.rowsHorizontal(1),
      _Cov.rowV => const TileCoverage.rowsVertical(1),
      _Cov.rows => TileCoverage.rowsHorizontal(rowCount),
    };
    final origin =
        P2((centered ? surfaceW / 2 - t.footprintW / 2 : 0) + shiftX, shiftY);
    return SurfaceEngine.layout(
        surface: _surface,
        holes: [for (final h in holes) h.rect],
        tile: t,
        origin: origin,
        coverage: cov);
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

  Widget _swatches(List<Color> colors, int selected, ValueChanged<int> onTap) =>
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
                      color: i == selected ? AppColors.brand : AppColors.border,
                      width: i == selected ? 3 : 1),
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

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final layout = wallpaperMode
        ? SurfaceEngine.layout(surface: _surface, tile: _tile)
        : _layout;
    final est = SurfaceEngine.estimate(layout, _tile,
        wastePercent: waste, packQty: packQty);
    final wall = wallpaperMode ? _wallLayout : null;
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
          }),
        ),
        const SizedBox(height: 8),
        Text(loc.t('tls_catalog_test'),
            style: const TextStyle(
                fontSize: 11.5, color: AppColors.textSecondary)),
        const SizedBox(height: 6),
        _catalogRow(loc),
        const SizedBox(height: 12),
        AspectRatio(
          aspectRatio: surfaceW / surfaceH,
          child: Container(
            decoration: BoxDecoration(
                border: Border.all(color: AppColors.border),
                color: AppColors.card),
            child: CustomPaint(
              painter: _LayoutPainter(
                layout: layout,
                surfaceW: surfaceW,
                surfaceH: surfaceH,
                holes: [for (final h in holes) h.rect],
                tile: _tile,
                tileColor: (!wallpaperMode && selected != null)
                    ? selected!.base
                    : _tileColors[tileColor],
                groutColor: _groutColors[groutColor],
                wall: wallpaperMode ? _wallLayout : null,
                wallBase: selected?.base ?? const Color(0xFFE4D9C3),
                wallAccent: selected?.accent ?? const Color(0xFFD6C9AE),
              ),
            ),
          ),
        ),
        const SizedBox(height: 8),
        if (wall != null)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(children: [
                Expanded(
                    child: _stat(loc.t('tls_net_area'),
                        '${(wall.netAreaMM2 / 1e6).toStringAsFixed(2)} m²')),
                Expanded(
                    child: _stat(loc.t('tls_strips'), '${wall.stripCount}')),
                Expanded(child: _stat(loc.t('tls_rolls'), '${wall.rolls}')),
              ]),
            ),
          )
        else
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(children: [
                Expanded(
                    child: _stat(loc.t('tls_net_area'),
                        '${est.netAreaM2.toStringAsFixed(2)} m²')),
                Expanded(
                    child: _stat(
                        loc.t('tls_tiles_total'), '${layout.totalTiles}')),
                Expanded(child: _stat(loc.t('tls_packs'), '${est.packs}')),
                Expanded(
                    child: _stat(loc.t('tls_order'),
                        '${est.orderTiles} ${loc.t('tls_pcs')}')),
              ]),
            ),
          ),
        _title(loc.t('tls_surface_size')),
        Row(children: [
          _num(loc.t('tls_width'), surfaceW, (v) => surfaceW = v),
          _num(loc.t('tls_height'), surfaceH, (v) => surfaceH = v),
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
          if (wall != null && wall.oversize)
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
          _swatches(_tileColors, tileColor, (i) => tileColor = i),
        ],
        if (!wallpaperMode) ...[
          _title(loc.t('tls_coverage')),
          DropdownButtonFormField<_Cov>(
            initialValue: coverage,
            isExpanded: true,
            decoration: const InputDecoration(isDense: true),
            items: [
              DropdownMenuItem(
                  value: _Cov.full, child: Text(loc.t('tls_cov_full'))),
              DropdownMenuItem(
                  value: _Cov.rowH, child: Text(loc.t('tls_cov_row_h'))),
              DropdownMenuItem(
                  value: _Cov.rowV, child: Text(loc.t('tls_cov_row_v'))),
              DropdownMenuItem(
                  value: _Cov.rows, child: Text(loc.t('tls_cov_rows'))),
            ],
            onChanged: (v) => setState(() => coverage = v ?? _Cov.full),
          ),
          if (coverage == _Cov.rows)
            Row(children: [
              Text('${loc.t('tls_rows')}: $rowCount'),
              IconButton(
                  onPressed:
                      rowCount > 1 ? () => setState(() => rowCount--) : null,
                  icon: const Icon(Icons.remove_circle_outline)),
              IconButton(
                  onPressed: () => setState(() => rowCount++),
                  icon: const Icon(Icons.add_circle_outline)),
            ]),
        ],
        _title(loc.t('tls_start')),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(loc.t('tls_center')),
          value: centered,
          onChanged: (v) => setState(() => centered = v),
        ),
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
          _nudge('◀', () => shiftX -= 10),
          _nudge('▶', () => shiftX += 10),
          _nudge('▼', () => shiftY -= 10),
          _nudge('▲', () => shiftY += 10),
          Padding(
              padding: const EdgeInsets.only(right: 8),
              child: Text('${shiftX.round()} / ${shiftY.round()}')),
          _nudge('0', () {
            shiftX = 0;
            shiftY = 0;
          }),
        ]),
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
        _title(loc.t('tls_calc')),
        if (wall != null) ...[
          _calcRow(loc.t('tls_strips'), '${wall.stripCount}'),
          _calcRow(loc.t('tls_rolls'), '${wall.rolls}', bold: true),
        ] else ...[
          _calcRow(loc.t('tls_tiles_full'), '${layout.fullTiles}'),
          _calcRow(loc.t('tls_tiles_cut'), '${layout.cutTiles}'),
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
          Text(a, style: const TextStyle(color: AppColors.textSecondary)),
          Text(b,
              style: TextStyle(
                  fontWeight: bold ? FontWeight.w900 : FontWeight.w700,
                  fontSize: bold ? 18 : 14,
                  color: bold ? AppColors.brand : AppColors.textPrimary)),
        ]),
      );
}

class _LayoutPainter extends CustomPainter {
  final TileLayout layout;
  final double surfaceW, surfaceH;
  final List<Rect2> holes;
  final TileSpec tile;
  final Color tileColor, groutColor;
  final WallpaperLayout? wall;
  final Color wallBase, wallAccent;
  _LayoutPainter({
    this.wall,
    this.wallBase = const Color(0xFFE4D9C3),
    this.wallAccent = const Color(0xFFD6C9AE),
    required this.layout,
    required this.surfaceW,
    required this.surfaceH,
    required this.holes,
    required this.tile,
    required this.tileColor,
    required this.groutColor,
  });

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

    if (wall != null) {
      for (final p in wall!.pieces) {
        final path = poly(p.polygon);
        canvas.drawPath(
            path,
            Paint()
              ..color = p.strip.isOdd
                  ? Color.lerp(wallBase, wallAccent, 0.35)!
                  : wallBase);
        canvas.drawPath(
            path,
            Paint()
              ..color = wallAccent
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1);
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
      return;
    }
    final groutPaint = Paint()..color = groutColor;
    for (final g in layout.groutPolygons) {
      canvas.drawPath(poly(g), groutPaint);
    }
    for (final p in layout.pieces) {
      final shade = ((p.col * 73856093) ^ (p.row * 19349663)).abs() % 3;
      final f = [1.0, 0.965, 1.03][shade];
      final c = Color.fromARGB(
          255,
          (tileColor.r * 255 * f).clamp(0, 255).round(),
          (tileColor.g * 255 * f).clamp(0, 255).round(),
          (tileColor.b * 255 * f).clamp(0, 255).round());
      canvas.drawPath(poly(p.polygon), Paint()..color = c);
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

import SwiftUI

/// AR Studio PRO — plitka rejimi ekrani. Faqat `ARStudioStore.has("tile")` bo'lsa ochiladi (backend ham PRO'ni tekshiradi).
struct TileStudioView: View {
    @EnvironmentObject private var locale: LocaleStore
    @Environment(\.dismiss) private var dismiss
    @StateObject private var model = TileStudioModel()
    @StateObject private var catalog = ARCatalogStore()
    @StateObject private var projects = ARProjectStore()
    @State private var showSheet = false
    @State private var rejected = false
    @State private var showRuler = false
    @State private var rulerW = ""
    @State private var rulerH = ""
    @State private var rulerBad = false

    var body: some View {
        ZStack {
            TileARContainer(model: model).ignoresSafeArea()
            if model.phase == .marking { markingOverlay.ignoresSafeArea().allowsHitTesting(false) }
            if model.phase != .confirmed && !(model.phase == .marking && model.closed) {
                Image(systemName: "plus").font(.system(size: 34, weight: .thin))
                    .foregroundStyle(model.reticleReady ? Color.brand : Color.white.opacity(0.7))
                    .shadow(radius: 2).allowsHitTesting(false)
            }

            VStack(spacing: 8) {
                HStack {
                    Button { dismiss() } label: {
                        Image(systemName: "xmark").font(.headline)
                            .frame(width: 44, height: 44)
                            .background(.ultraThinMaterial, in: Circle())
                    }
                    Spacer()
                    if model.phase == .confirmed {
                        Button { model.editBoundary() } label: {
                            Label(locale.t("tls_mark_edit"), systemImage: "pencil.and.outline")
                                .font(.footnote.bold())
                                .padding(.horizontal, 12).frame(height: 44)
                                .background(.ultraThinMaterial, in: Capsule())
                        }
                        Button { model.resetSurface() } label: {
                            Label(locale.t("tls_change_surface"), systemImage: "arrow.triangle.2.circlepath")
                                .font(.footnote.bold())
                                .padding(.horizontal, 12).frame(height: 44)
                                .background(.ultraThinMaterial, in: Capsule())
                        }
                    }
                }
                if model.trackingLimited {
                    banner(locale.t("tls_tracking_lost"), system: "exclamationmark.triangle.fill", tint: .orange)
                } else if rejected {
                    banner(locale.t("tls_hint_invalid"), system: "xmark.circle.fill", tint: .orange)
                } else if model.phase == .scanning {
                    banner(model.reticleReady ? locale.t("tls_mark_first") : locale.t("tls_mark_scan"),
                           system: model.reticleReady ? "scope" : "viewfinder", tint: Color.brand)
                } else if model.phase == .marking {
                    banner(markingHint, system: markingIcon, tint: model.blockReason != nil || model.contourIssue != nil ? .orange : Color.brand)
                } else if model.start == nil {
                    banner(locale.t("tls_hint_start"), system: "scope", tint: Color.brand)
                } else {
                    banner(locale.t("tls_hint_ghost"), system: "arrow.up.and.down.and.arrow.left.and.right", tint: Color.brand)
                }
                Spacer()
                if model.phase == .scanning || model.phase == .marking { markingControls }
                if model.phase == .confirmed {
                    placementControls
                    summaryBar
                }
            }
            .padding(12)
        }
        .sheet(isPresented: $showSheet) {
            TileSettingsSheet(model: model, catalog: catalog, projects: projects).environmentObject(locale)
                .presentationDetents([.fraction(0.45), .large])
                .presentationBackgroundInteraction(.enabled(upThrough: .fraction(0.45)))
        }
        .task {
            await catalog.load()
            model.catalogLookup = Dictionary(uniqueKeysWithValues: catalog.materials.map { ($0.id, $0) })
            await projects.load()
        }
        .onChange(of: model.rejectToken) { _, _ in
            rejected = true
            Task { try? await Task.sleep(nanoseconds: 1_800_000_000); rejected = false }
        }
        .statusBarHidden()
    }

    private func banner(_ text: String, system: String, tint: Color) -> some View {
        Label(text, systemImage: system)
            .font(.footnote.weight(.semibold))
            .multilineTextAlignment(.leading)
            .padding(.horizontal, 14).padding(.vertical, 10)
            .background(.ultraThinMaterial, in: Capsule())
            .foregroundStyle(tint == .orange ? Color.orange : Color.primary)
    }

    // MARK: Nuqta belgilash

    private var markingHint: String {
        if model.blockReason != nil { return locale.t("tls_block_view") }
        if model.closed {
            switch model.contourIssue {
            case .selfIntersecting: return locale.t("tls_issue_cross")
            case .duplicate: return locale.t("tls_issue_dup")
            case .zeroLength: return locale.t("tls_issue_zero")
            case .collinear: return locale.t("tls_issue_collinear")
            case .tooFew: return locale.t("tls_issue_few")
            case .none: return locale.t("tls_mark_closed")
            }
        }
        if model.selectedPoint != nil { return locale.t("tls_mark_selected") }
        return "\(locale.t("tls_mark_next")) \(model.points.count)"
    }
    private var markingIcon: String {
        if model.blockReason != nil || (model.closed && model.contourIssue != nil) { return "exclamationmark.triangle.fill" }
        return model.closed ? "checkmark.circle.fill" : "scope"
    }

    private func pill(_ text: String, system: String, prominent: Bool = false, disabled: Bool = false, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Label(text, systemImage: system).font(.footnote.bold())
                .padding(.horizontal, 12).frame(minHeight: 44)
                .background(prominent && !disabled ? AnyShapeStyle(Color.brand) : AnyShapeStyle(.ultraThinMaterial), in: Capsule())
                .foregroundStyle(prominent && !disabled ? Color.white : Color.primary)
                .opacity(disabled ? 0.45 : 1)
        }.disabled(disabled)
    }

    private var markingControls: some View {
        VStack(spacing: 8) {
            if model.phase == .marking {
                HStack(spacing: 8) {
                    pill(locale.t("tls_mark_undo"), system: "arrow.uturn.backward") { model.undoPoint() }
                    if model.points.count >= 2 { pill(locale.t("tls_mark_insert"), system: "plus.circle") { model.insertMidpoint() } }
                    if model.points.count >= 1 { pill(locale.t("tls_mark_move"), system: "arrow.up.and.down.and.arrow.left.and.right",
                                                      disabled: model.selectedPoint != nil) { model.selectPoint(model.points.count - 1) } }
                }
            }
            HStack(spacing: 8) {
                if !(model.phase == .marking && model.closed) {
                    pill(locale.t("tls_mark_add"), system: "scope", prominent: true,
                         disabled: !model.reticleReady || model.trackingLimited) { model.addAtReticle?() }
                }
                if model.phase == .marking && model.canClose {
                    pill(locale.t("tls_mark_close"), system: "point.topleft.down.curvedto.point.bottomright.up") { model.closeContour() }
                }
                if model.phase == .marking && model.closed {
                    pill(locale.t("tls_ruler"), system: "ruler") { showRuler = true }
                    pill(locale.t("tls_mark_confirm"), system: "checkmark", prominent: true, disabled: !model.canConfirm) { model.confirmArea() }
                }
            }
        }
        .alert(locale.t("tls_ruler"), isPresented: $showRuler) {
            TextField(locale.t("tls_width"), text: $rulerW).keyboardType(.numberPad)
            TextField(locale.t("tls_height"), text: $rulerH).keyboardType(.numberPad)
            Button(locale.t("tls_ruler_apply")) {
                rulerBad = !model.applyRectDimensions(width: Double(rulerW) ?? 0, height: Double(rulerH) ?? 0)
            }
            Button(locale.t("tls_cancel"), role: .cancel) {}
        } message: { if rulerBad { Text(locale.t("tls_ruler_bad")) } }
    }

    /// Raqam badge'lari, qirra uzunliklari va kichik sxema (kadrdan chiqqan nuqtalar ham ko'rinadi).
    private var markingOverlay: some View {
        ZStack {
            ForEach(Array(model.screenPoints.enumerated()), id: \.offset) { i, sp in
                if let sp {
                    Text("\(i + 1)").font(.caption2.bold()).foregroundStyle(.white)
                        .frame(width: 20, height: 20)
                        .background(model.selectedPoint == i ? Color.yellow : Color.brand, in: Circle())
                        .position(x: sp.x, y: sp.y - 22)
                }
            }
            ForEach(0..<edgeLabelCount, id: \.self) { i in
                // screenPoints kadr bo'yicha yangilanadi — nuqta qo'shilgan paytda points'dan qisqa bo'lishi mumkin (indeks xavfsiz).
                if let a = screenPoint(i), let b = screenPoint((i + 1) % max(model.points.count, 1)) {
                    Text(lengthText(model.edgeLength(i)))
                        .font(.caption2.bold()).padding(.horizontal, 6).padding(.vertical, 2)
                        .background(model.badEdges.contains(i) ? Color.red : Color.black.opacity(0.65), in: Capsule())
                        .foregroundStyle(.white)
                        .position(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2)
                }
            }
            VStack { Spacer(); HStack { Spacer(); miniMap.padding(.trailing, 12).padding(.bottom, 150) } }
        }
    }

    private func screenPoint(_ i: Int) -> CGPoint? {
        guard i >= 0, i < model.screenPoints.count else { return nil }
        return model.screenPoints[i]
    }

    private var edgeLabelCount: Int { model.closed ? model.points.count : max(model.points.count - 1, 0) }
    private func lengthText(_ mm: Double) -> String { String(format: "%.2f m", mm / 1000) }

    private var miniMap: some View {
        Canvas { ctx, size in
            let pts = model.points
            guard pts.count >= 1 else { return }
            let xs = pts.map(\.x), ys = pts.map(\.y)
            let w = max((xs.max() ?? 1) - (xs.min() ?? 0), 1), h = max((ys.max() ?? 1) - (ys.min() ?? 0), 1)
            let k = min((size.width - 16) / w, (size.height - 16) / h)
            func pt(_ p: P2) -> CGPoint { CGPoint(x: 8 + (p.x - (xs.min() ?? 0)) * k, y: size.height - 8 - (p.y - (ys.min() ?? 0)) * k) }
            var path = Path()
            for (i, p) in pts.enumerated() { i == 0 ? path.move(to: pt(p)) : path.addLine(to: pt(p)) }
            if model.closed { path.closeSubpath() }
            ctx.stroke(path, with: .color(Color.brand), lineWidth: 2)
            for (i, p) in pts.enumerated() {
                let c = pt(p)
                ctx.fill(Path(ellipseIn: CGRect(x: c.x - 4, y: c.y - 4, width: 8, height: 8)), with: .color(model.selectedPoint == i ? .yellow : .white))
            }
        }
        .frame(width: 96, height: 96)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 10))
    }

    // MARK: Ghost boshqaruvi

    private var placementControls: some View {
        VStack(spacing: 8) {
            Picker("", selection: $model.direction) {
                Text(locale.t("tls_dir_v")).tag(TileStudioModel.Direction.vertical)
                Text(locale.t("tls_dir_h")).tag(TileStudioModel.Direction.horizontal)
                Text(locale.t("tls_cov_full")).tag(TileStudioModel.Direction.full)
            }
            .pickerStyle(.segmented)
            .padding(6).background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 12))
            HStack(alignment: .center, spacing: 10) {
                if model.start != nil {
                    VStack(spacing: 4) {
                        RepeatButton(system: "arrow.up") { model.nudge(dx: 0, dy: 10) }
                        HStack(spacing: 4) {
                            RepeatButton(system: "arrow.left") { model.nudge(dx: -10, dy: 0) }
                            RepeatButton(system: "arrow.down") { model.nudge(dx: 0, dy: -10) }
                            RepeatButton(system: "arrow.right") { model.nudge(dx: 10, dy: 0) }
                        }
                    }
                }
                Spacer(minLength: 0)
                VStack(spacing: 6) {
                    if model.start != nil {
                        Button { model.commit() } label: {
                            Text(locale.t("tls_put")).font(.subheadline.bold()).frame(minWidth: 110, minHeight: 44)
                                .background(model.canCommit ? Color.brand : Color.gray.opacity(0.4), in: Capsule())
                                .foregroundStyle(.white)
                        }.disabled(!model.canCommit)
                        Button { model.cancelPending() } label: {
                            Text(locale.t("tls_cancel")).font(.footnote.bold()).frame(minWidth: 110, minHeight: 36)
                                .background(.ultraThinMaterial, in: Capsule())
                        }
                    }
                    if !model.layers.isEmpty {
                        Button { model.undoLayer() } label: {
                            Label(locale.t("tls_undo"), systemImage: "arrow.uturn.backward").font(.footnote.bold())
                                .frame(minWidth: 110, minHeight: 36).background(.ultraThinMaterial, in: Capsule())
                        }
                    }
                }
            }
        }
    }

    private var summaryBar: some View {
        Button { showSheet = true } label: {
            VStack(spacing: 6) {
                if model.start == nil, !model.layers.isEmpty {
                    HStack(spacing: 14) {
                        stat(locale.t("tls_net_area"), String(format: "%.2f m²", model.layers.reduce(0) { $0 + $1.netAreaM2 }))
                        stat(locale.t("tls_layers"), "\(model.layers.count)")
                    }
                } else if model.start == nil {
                    EmptyView()
                } else if model.mode == .wallpaper, let w = model.wallLayout {
                    HStack(spacing: 14) {
                        stat(locale.t("tls_net_area"), String(format: "%.2f m²", w.netAreaMM2 / 1_000_000))
                        stat(locale.t("tls_strips"), "\(w.stripCount)")
                        stat(locale.t("tls_rolls"), "\(w.rolls)")
                    }
                } else if let e = model.estimate {
                    HStack(spacing: 14) {
                        stat(locale.t("tls_net_area"), String(format: "%.2f m²", e.netAreaM2))
                        stat(locale.t("tls_tiles_total"), "\(model.layout.totalTiles)")
                        stat(locale.t("tls_packs"), "\(e.packs)")
                    }
                }
                Label(locale.t("tls_calc"), systemImage: "slider.horizontal.3")
                    .font(.footnote.bold()).foregroundStyle(Color.brand)
            }
            .frame(maxWidth: .infinity).padding(14)
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        }
        .buttonStyle(.plain)
    }

    private func stat(_ title: String, _ value: String) -> some View {
        VStack(spacing: 2) {
            Text(value).font(.headline).foregroundStyle(Color.textPrimary)
            Text(title).font(.caption2).foregroundStyle(Color.textSecondary)
        }
        .frame(maxWidth: .infinity)
    }
}

// MARK: - Sozlamalar varag'i

private struct TileSettingsSheet: View {
    @ObservedObject var model: TileStudioModel
    @ObservedObject var catalog: ARCatalogStore
    @ObservedObject var projects: ARProjectStore
    @State private var projectName = ""
    @State private var saveNote: String?
    @EnvironmentObject private var locale: LocaleStore
    @Environment(\.dismiss) private var dismiss
    @State private var tab = Tab.catalog

    enum Tab: CaseIterable { case catalog, material, openings, calc, projects }

    private func title(_ t: Tab) -> String {
        switch t {
        case .catalog: return locale.t("tls_catalog")
        case .projects: return locale.t("tls_projects")
        case .material: return locale.t("tls_size").components(separatedBy: " (").first ?? "—"
        case .openings: return locale.t("tls_holes").components(separatedBy: " (").first ?? "—"
        case .calc: return locale.t("tls_calc")
        }
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                Picker("", selection: $model.mode) {
                    Text(locale.t("tls_mode_tile")).tag(TileStudioModel.Mode.tile)
                    Text(locale.t("tls_mode_wallpaper")).tag(TileStudioModel.Mode.wallpaper)
                }
                .pickerStyle(.segmented).padding(.horizontal).padding(.top, 8)
                Picker("", selection: $tab) {
                    ForEach(Tab.allCases, id: \.self) { Text(title($0)).tag($0) }
                }
                .pickerStyle(.segmented).padding(.horizontal).padding(.top, 8)
                ScrollView {
                    VStack(alignment: .leading, spacing: 16) {
                        switch tab {
                        case .catalog: catalogTab
                        case .projects: projectsTab
                        case .material: model.mode == .wallpaper ? AnyView(wallpaperTab) : AnyView(materialTab)
                        case .openings: openingsTab
                        case .calc: model.mode == .wallpaper ? AnyView(wallCalcTab) : AnyView(calcTab)
                        }
                    }
                    .padding()
                }
            }
            .navigationTitle(locale.t("tls_title"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button(locale.t("tls_done")) { dismiss() } } }
        }
    }

    // MARK: Loyihalar
    private var projectsTab: some View {
        VStack(alignment: .leading, spacing: 14) {
            if !model.layers.isEmpty {
                section(locale.t("tls_project_name")) {
                    TextField(locale.t("tls_project_name"), text: $projectName)
                        .padding(10).background(Color.appBackgroundAlt, in: RoundedRectangle(cornerRadius: 10))
                    HStack {
                        Button(locale.t("tls_save")) {
                            let name = projectName.trimmingCharacters(in: .whitespaces)
                            Task {
                                let ok = await projects.save(name: name.isEmpty ? locale.t("tls_estimate_title") : name,
                                                             data: model.projectData(), estimate: model.projectEstimate(),
                                                             materialId: model.layers.last?.saved.materialId)
                                saveNote = ok ? locale.t("tls_saved") : projects.errorText
                                if ok { projectName = "" }
                            }
                        }.buttonStyle(.borderedProminent).tint(Color.brand)
                        ShareLink(item: model.shareText(title: locale.t("tls_estimate_title"), areaLabel: locale.t("tls_net_area"),
                                                        costLabel: locale.t("tls_cost"), pcs: locale.t("tls_pcs"), rolls: locale.t("tls_rolls"))) {
                            Label(locale.t("tls_share"), systemImage: "square.and.arrow.up")
                        }
                    }
                    if let n = saveNote { Text(n).font(.footnote).foregroundStyle(Color.textSecondary) }
                }
            }
            if projects.projects.isEmpty {
                Text(locale.t("tls_projects_empty")).font(.footnote).foregroundStyle(Color.textSecondary)
            }
            ForEach(projects.projects) { p in
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(p.name).font(.subheadline.bold())
                        Text(String(format: "%.2f m² · %d", p.estimate.netAreaM2, p.data.layers.count))
                            .font(.caption).foregroundStyle(Color.textSecondary)
                    }
                    Spacer()
                    Button { Task {
                        if let r = await projects.addToCart(p) {
                            saveNote = r.added.isEmpty ? locale.t("tls_cart_skipped") : locale.t("tls_cart_added")
                                + (r.skipped.isEmpty ? "" : " · " + locale.t("tls_cart_skipped"))
                        } else { saveNote = projects.errorText }
                    } } label: { Image(systemName: "cart.badge.plus") }.buttonStyle(.bordered)
                    Button(locale.t("tls_load")) {
                        model.openProject(p.data)
                        saveNote = locale.t("tls_rescan_hint")
                        dismiss()
                    }.buttonStyle(.bordered)
                    Button(role: .destructive) { Task { await projects.delete(p) } } label: { Image(systemName: "trash") }
                }
                .padding(12).background(Color.appBackgroundAlt, in: RoundedRectangle(cornerRadius: 12))
            }
        }
    }

    // MARK: Katalog
    private var catalogTab: some View {
        let items = model.mode == .wallpaper ? catalog.wallpapers() : catalog.tiles()
        let selected = model.mode == .wallpaper ? model.wallMaterial?.id : model.tileMaterial?.id
        return VStack(alignment: .leading, spacing: 12) {
            if items.isEmpty {
                Text(catalog.isLoading ? "…" : locale.t("tls_catalog_empty")).font(.footnote).foregroundStyle(Color.textSecondary)
            } else {
                Text(locale.t("tls_catalog_test")).font(.footnote).foregroundStyle(Color.textSecondary)
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 104), spacing: 10)], spacing: 10) {
                    ForEach(items) { m in
                        Button { model.apply(m) } label: {
                            VStack(alignment: .leading, spacing: 4) {
                                RoundedRectangle(cornerRadius: 10).fill(Color(m.baseColor))
                                    .overlay(textureThumb(m).clipShape(RoundedRectangle(cornerRadius: 10)))
                                    .frame(height: 72)
                                Text(m.name).font(.caption.bold()).foregroundStyle(Color.textPrimary).lineLimit(2).multilineTextAlignment(.leading)
                                Text(m.sizeLabel).font(.caption2).foregroundStyle(Color.textSecondary)
                            }
                            .padding(6)
                            .background(RoundedRectangle(cornerRadius: 12).stroke(selected == m.id ? Color.brand : Color.appBorder, lineWidth: selected == m.id ? 3 : 1))
                        }.buttonStyle(.plain)
                    }
                }
            }
        }
    }

    @ViewBuilder private func textureThumb(_ m: ARCatalogMaterial) -> some View {
        if let cg = ProceduralTexture.image(for: m, size: 160) {
            Image(decorative: cg, scale: 1).resizable().scaledToFill()
        }
    }

    // MARK: Oboy
    private var wallpaperTab: some View {
        VStack(alignment: .leading, spacing: 16) {
            section(locale.t("tls_roll_size")) {
                HStack {
                    numberField(locale.t("tls_width"), $model.rollW)
                    numberField(locale.t("tls_height"), $model.rollLen)
                }
            }
            section(locale.t("tls_match")) {
                Picker("", selection: $model.match) {
                    Text(locale.t("tls_match_free")).tag(WallpaperMatch.free)
                    Text(locale.t("tls_match_straight")).tag(WallpaperMatch.straight)
                    Text(locale.t("tls_match_offset")).tag(WallpaperMatch.offset)
                }.pickerStyle(.segmented)
                if model.match != .free { numberField(locale.t("tls_repeat"), $model.repeatMM) }
            }
        }
    }

    private var layersList: some View {
        VStack(alignment: .leading, spacing: 6) {
            if !model.layers.isEmpty {
                Text(locale.t("tls_layers")).font(.subheadline.bold())
                ForEach(model.layers) { l in
                    row(l.title, String(format: "%.2f m² · %@", l.netAreaM2, l.summary))
                }
                Divider()
            }
        }
    }

    private var wallCalcTab: some View {
        VStack(alignment: .leading, spacing: 12) {
            layersList
            if let w = model.wallLayout {
                row(locale.t("tls_net_area"), String(format: "%.2f m²", w.netAreaMM2 / 1_000_000))
                row(locale.t("tls_strips"), "\(w.stripCount)")
                row(locale.t("tls_rolls"), "\(w.rolls)", bold: true)
                if w.oversize { Label(locale.t("tls_oversize"), systemImage: "exclamationmark.triangle.fill").font(.footnote).foregroundStyle(.orange) }
            }
            Text(locale.t("tls_note")).font(.footnote).foregroundStyle(Color.textSecondary)
        }
    }

    // MARK: Material
    private var materialTab: some View {
        VStack(alignment: .leading, spacing: 16) {
            section(locale.t("tls_size")) {
                chips {
                    ForEach(Array(TileStudioModel.presets.enumerated()), id: \.offset) { _, p in
                        chip("\(Int(p.w))×\(Int(p.h))", active: model.tileW == p.w && model.tileH == p.h) { model.selectPreset(p.w, p.h) }
                    }
                }
                HStack {
                    numberField(locale.t("tls_width"), $model.tileW)
                    numberField(locale.t("tls_height"), $model.tileH)
                }
            }
            section(locale.t("tls_rotation")) {
                Picker("", selection: $model.rotation) {
                    Text("0°").tag(0); Text("90°").tag(90)
                }.pickerStyle(.segmented)
            }
            section("\(locale.t("tls_grout")): \(Int(model.groutMM))") {
                Slider(value: $model.groutMM, in: 1...10, step: 1).tint(Color.brand)
            }
            section(locale.t("tls_grout_color")) {
                swatches(TileStudioModel.groutColors, selected: $model.groutColorID)
            }
            section(locale.t("tls_color")) {
                swatches(TileStudioModel.tileColors, selected: $model.tileColorID)
            }
            section(locale.t("tls_finish")) {
                Picker("", selection: $model.glossy) {
                    Text(locale.t("tls_matte")).tag(false); Text(locale.t("tls_glossy")).tag(true)
                }.pickerStyle(.segmented)
            }
        }
    }

    // MARK: Teshiklar
    private var openingsTab: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Button(locale.t("tls_add_door")) { model.addHole(door: true) }.buttonStyle(.borderedProminent).tint(Color.brand)
                Button(locale.t("tls_add_window")) { model.addHole(door: false) }.buttonStyle(.borderedProminent).tint(Color.brand)
            }
            ForEach(model.holes) { h in
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text("\(h.name == "door" ? "🚪" : "🪟") \(Int(h.rect.width))×\(Int(h.rect.height))").font(.subheadline.bold())
                        Spacer()
                        Button(role: .destructive) { model.removeHole(h.id) } label: { Image(systemName: "trash") }
                    }
                    HStack(spacing: 8) {
                        nudge("◀︎") { model.moveHole(h.id, dx: -100, dy: 0) }
                        nudge("▶︎") { model.moveHole(h.id, dx: 100, dy: 0) }
                        nudge("▼") { model.moveHole(h.id, dx: 0, dy: -100) }
                        nudge("▲") { model.moveHole(h.id, dx: 0, dy: 100) }
                        Text("100 mm").font(.caption).foregroundStyle(Color.textSecondary)
                    }
                }
                .padding(12).background(Color.appBackgroundAlt, in: RoundedRectangle(cornerRadius: 12))
            }
        }
    }

    // MARK: Hisob
    private var calcTab: some View {
        VStack(alignment: .leading, spacing: 12) {
            layersList
            if let e = model.estimate {
                row(locale.t("tls_net_area"), String(format: "%.2f m²", e.netAreaM2))
                row(locale.t("tls_tiles_full"), "\(model.layout.fullTiles)")
                row(locale.t("tls_tiles_cut"), "\(model.layout.cutTiles)")
                row(locale.t("tls_tiles_total"), "\(e.baseTiles)")
                Divider()
                Stepper("\(locale.t("tls_waste")): \(Int(model.wastePercent))", value: $model.wastePercent, in: 0...30, step: 1)
                    .onChange(of: model.wastePercent) { _, _ in model.recomputeEstimate() }
                Stepper("\(locale.t("tls_pack_qty")): \(model.packQty)", value: $model.packQty, in: 1...100)
                    .onChange(of: model.packQty) { _, _ in model.recomputeEstimate() }
                row(locale.t("tls_packs"), "\(e.packs)")
                row(locale.t("tls_order"), "\(e.orderTiles) \(locale.t("tls_pcs"))", bold: true)
            }
            Text(locale.t("tls_note")).font(.footnote).foregroundStyle(Color.textSecondary)
        }
    }

    // MARK: Komponentlar
    private func section<C: View>(_ title: String, @ViewBuilder _ content: () -> C) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.subheadline.bold())
            content()
        }
    }

    private func chips<C: View>(@ViewBuilder _ content: () -> C) -> some View {
        ScrollView(.horizontal, showsIndicators: false) { HStack(spacing: 8, content: content) }
    }

    private func chip(_ text: String, active: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(text).font(.subheadline.bold())
                .padding(.horizontal, 14).frame(minHeight: 40)
                .background(active ? Color.brand : Color.appBackgroundAlt)
                .foregroundStyle(active ? Color.white : Color.brand)
                .clipShape(Capsule())
        }.buttonStyle(.plain)
    }

    private func nudge(_ label: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(label).font(.subheadline.bold()).frame(width: 40, height: 36)
                .background(Color.appBackgroundAlt, in: RoundedRectangle(cornerRadius: 10))
                .foregroundStyle(Color.brand)
        }.buttonStyle(.plain)
    }

    private func swatches(_ items: [TileStudioModel.Swatch], selected: Binding<String>) -> some View {
        HStack(spacing: 12) {
            ForEach(items) { s in
                Button { selected.wrappedValue = s.id } label: {
                    Circle().fill(Color(s.color)).frame(width: 36, height: 36)
                        .overlay(Circle().stroke(selected.wrappedValue == s.id ? Color.brand : Color.appBorder,
                                                 lineWidth: selected.wrappedValue == s.id ? 3 : 1))
                }.buttonStyle(.plain)
            }
        }
    }

    private func numberField(_ title: String, _ value: Binding<Double>) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title).font(.caption).foregroundStyle(Color.textSecondary)
            TextField("0", value: value, format: .number.precision(.fractionLength(0)))
                .keyboardType(.numberPad)
                .padding(10).background(Color.appBackgroundAlt, in: RoundedRectangle(cornerRadius: 10))
        }
    }

    private func row(_ a: String, _ b: String, bold: Bool = false) -> some View {
        HStack {
            Text(a).foregroundStyle(Color.textSecondary)
            Spacer()
            Text(b).fontWeight(bold ? .heavy : .semibold).foregroundStyle(bold ? Color.brand : Color.textPrimary)
        }.font(bold ? .title3 : .subheadline)
    }
}


/// Strelka tugmasi: bosilganda bir marta, uzoq bosilganda takrorlanadi.
private struct RepeatButton: View {
    let system: String
    let action: () -> Void
    @State private var timer: Timer?
    @State private var pressed = false

    var body: some View {
        Image(systemName: system).font(.headline)
            .frame(width: 52, height: 48)
            .background(pressed ? Color.brand.opacity(0.35) : Color.clear, in: RoundedRectangle(cornerRadius: 12))
            .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 12))
            .gesture(DragGesture(minimumDistance: 0)
                .onChanged { _ in
                    guard !pressed else { return }
                    pressed = true
                    action()
                    timer = Timer.scheduledTimer(withTimeInterval: 0.4, repeats: false) { _ in
                        timer = Timer.scheduledTimer(withTimeInterval: 0.07, repeats: true) { _ in action() }
                    }
                }
                .onEnded { _ in
                    pressed = false
                    timer?.invalidate(); timer = nil
                })
    }
}

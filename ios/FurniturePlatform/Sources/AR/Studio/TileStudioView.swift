import SwiftUI

/// AR Studio PRO — plitka rejimi ekrani. Faqat `ARStudioStore.has("tile")` bo'lsa ochiladi (backend ham PRO'ni tekshiradi).
struct TileStudioView: View {
    @EnvironmentObject private var locale: LocaleStore
    @Environment(\.dismiss) private var dismiss
    @StateObject private var model = TileStudioModel()
    @State private var showSheet = false

    var body: some View {
        ZStack {
            TileARContainer(model: model).ignoresSafeArea()

            VStack(spacing: 8) {
                HStack {
                    Button { dismiss() } label: {
                        Image(systemName: "xmark").font(.headline)
                            .frame(width: 44, height: 44)
                            .background(.ultraThinMaterial, in: Circle())
                    }
                    Spacer()
                    if model.phase == .confirmed {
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
                } else {
                    banner(model.phase == .scanning ? locale.t("tls_hint_scan") : locale.t("tls_hint_done"),
                           system: model.phase == .scanning ? "viewfinder" : "checkmark.circle.fill", tint: Color.brand)
                }
                Spacer()
                if model.phase == .confirmed { summaryBar }
            }
            .padding(12)
        }
        .sheet(isPresented: $showSheet) {
            TileSettingsSheet(model: model).environmentObject(locale)
                .presentationDetents([.fraction(0.45), .large])
                .presentationBackgroundInteraction(.enabled(upThrough: .fraction(0.45)))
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

    private var summaryBar: some View {
        Button { showSheet = true } label: {
            VStack(spacing: 6) {
                if let e = model.estimate {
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
    @EnvironmentObject private var locale: LocaleStore
    @Environment(\.dismiss) private var dismiss
    @State private var tab = Tab.material

    enum Tab: CaseIterable { case material, layout, openings, calc }

    private func title(_ t: Tab) -> String {
        switch t {
        case .material: return locale.t("tls_size").components(separatedBy: " (").first ?? "—"
        case .layout: return locale.t("tls_coverage")
        case .openings: return locale.t("tls_holes").components(separatedBy: " (").first ?? "—"
        case .calc: return locale.t("tls_calc")
        }
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                Picker("", selection: $tab) {
                    ForEach(Tab.allCases, id: \.self) { Text(title($0)).tag($0) }
                }
                .pickerStyle(.segmented).padding(.horizontal).padding(.top, 8)
                ScrollView {
                    VStack(alignment: .leading, spacing: 16) {
                        switch tab {
                        case .material: materialTab
                        case .layout: layoutTab
                        case .openings: openingsTab
                        case .calc: calcTab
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

    // MARK: Joylashuv
    private var layoutTab: some View {
        VStack(alignment: .leading, spacing: 16) {
            section(locale.t("tls_coverage")) {
                Picker("", selection: $model.coverage) {
                    Text(locale.t("tls_cov_full")).tag(TileStudioModel.CoverageChoice.full)
                    Text(locale.t("tls_cov_row_h")).tag(TileStudioModel.CoverageChoice.rowH)
                    Text(locale.t("tls_cov_row_v")).tag(TileStudioModel.CoverageChoice.rowV)
                    Text(locale.t("tls_cov_rows")).tag(TileStudioModel.CoverageChoice.rows)
                }
                .pickerStyle(.menu).tint(Color.brand)
                if model.coverage == .rows {
                    Stepper("\(locale.t("tls_rows")): \(model.rowCount)", value: $model.rowCount, in: 1...50)
                }
            }
            if model.coverage == .full {
                section(locale.t("tls_zone")) {
                    Picker("", selection: $model.zoneManual) {
                        Text(locale.t("tls_cov_full")).tag(false)
                        Text(locale.t("tls_zone_manual")).tag(true)
                    }.pickerStyle(.segmented)
                    if model.zoneManual {
                        HStack {
                            numberField(locale.t("tls_width"), $model.zoneW)
                            numberField(locale.t("tls_height"), $model.zoneH)
                        }
                    }
                }
            }
            section(locale.t("tls_start")) {
                Toggle(locale.t("tls_center"), isOn: $model.centered).tint(Color.brand)
                Text(locale.t("tls_shift")).font(.footnote).foregroundStyle(Color.textSecondary)
                HStack(spacing: 8) {
                    nudge("◀︎") { model.shiftX -= 10 }
                    nudge("▶︎") { model.shiftX += 10 }
                    nudge("▼") { model.shiftY -= 10 }
                    nudge("▲") { model.shiftY += 10 }
                    Text("\(Int(model.shiftX)) / \(Int(model.shiftY))").font(.footnote.monospacedDigit())
                        .foregroundStyle(Color.textSecondary).frame(minWidth: 70)
                    nudge("0") { model.shiftX = 0; model.shiftY = 0 }
                }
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

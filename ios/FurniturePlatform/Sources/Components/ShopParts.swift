import MapKit
import SwiftUI

/// Xizmat hududi: bir tekis 3 ustunli katak. 3 tagacha — hammasi; ko'p bo'lsa dastlabki 2 ta + "+N";
/// "+N" bosilsa hammasi 3 ustunli setkada ochiladi (12 ta — 3 × 4).
struct ServiceAreasGrid: View {
    let areas: [String]
    @EnvironmentObject private var locale: LocaleStore
    @State private var open = false

    private var collapsible: Bool { areas.count > 3 }
    private var shown: [String] { (!collapsible || open) ? areas : Array(areas.prefix(2)) }
    private let columns = Array(repeating: GridItem(.flexible(), spacing: 8), count: 3)

    private func cell(_ text: String, strong: Bool = false) -> some View {
        Text(text)
            .font(.system(size: 13.5, weight: strong ? .heavy : .semibold))
            .foregroundStyle(strong ? Color.white : Color.brand)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity, minHeight: 44)
            .padding(.horizontal, 4)
            .background(strong ? Color.brand : Color.appBackgroundAlt)
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
    }

    var body: some View {
        if !areas.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                Text(locale.t("shop_stat_region")).font(.caption).foregroundStyle(Color.textSecondary)
                LazyVGrid(columns: columns, spacing: 8) {
                    ForEach(shown, id: \.self) { cell($0) }
                    if collapsible && !open {
                        Button { open = true } label: { cell("+\(areas.count - 2)", strong: true) }
                            .buttonStyle(.plain)
                            .accessibilityLabel(locale.t("shop_stat_region"))
                    }
                }
                if collapsible && open {
                    Button(locale.t("shop_less")) { open = false }.font(.footnote).bold()
                }
            }
        }
    }
}

/// Do'kon joylashuvi: kenglik ekranga moslashadi, balandlik ≤ 500 m (250 pt ≈ 450 m).
/// Koordinata serverda ~110 m ga yaxlitlangan.
struct ShopMapView: View {
    let lat: Double
    let lng: Double
    @EnvironmentObject private var locale: LocaleStore
    private let height: CGFloat = 250
    private let heightMeters: Double = 450

    var body: some View {
        let center = CLLocationCoordinate2D(latitude: lat, longitude: lng)
        VStack(alignment: .leading, spacing: 4) {
            GeometryReader { geo in
                // metr/pt bir xil: kenglik ekranga qarab kengayadi, balandlik 450 m da qoladi
                let mPerPt = heightMeters / Double(height)
                let region = MKCoordinateRegion(
                    center: center,
                    latitudinalMeters: heightMeters,
                    longitudinalMeters: mPerPt * Double(max(geo.size.width, 1))
                )
                Map(initialPosition: .region(region), bounds: MapCameraBounds(minimumDistance: 300, maximumDistance: 700),
                    interactionModes: [.pan, .zoom]) {
                    Marker("", coordinate: center).tint(Color.brand)
                }
            }
            .frame(height: height)
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            if let url = URL(string: "https://www.google.com/maps?q=\(lat),\(lng)") {
                Link(locale.t("shop_view_on_map"), destination: url)
                    .font(.caption).underline()
                    .frame(minHeight: 44, alignment: .leading)
            }
        }
    }
}

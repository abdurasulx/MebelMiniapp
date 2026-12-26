import Foundation

/// Qatlamni qayta tiklash uchun yetarli sozlamalar (server `data.layers`). Kalitlar snake_case (Android bilan bir xil).
struct SavedLayer: Codable, Equatable {
    var mode: String
    var materialId: String?
    var tileW: Double, tileH: Double, rotation: Int, groutMm: Double
    var direction: String
    var startX: Double, startY: Double
    var rollW: Double, rollLen: Double, repeatMm: Double, match: String
    var glossy: Bool
    var tileColorId: String, groutColorId: String
    var waste: Double, packQty: Int
}

struct ProjectData: Codable, Equatable {
    var layers: [SavedLayer]
    var surface: [[Double]]
    var holes: [[Double]]          // [x0, y0, x1, y1, door(1)/window(0)]
}

struct ProjectEstimate: Codable, Equatable {
    struct Line: Codable, Equatable {
        var title: String
        var areaM2: Double
        var qty: Int
        var unit: String            // "pcs" | "rolls"
        var cost: Int?
    }
    var netAreaM2: Double
    var lines: [Line]
    var totalCost: Int?
}

struct ARProject: Decodable, Identifiable {
    let id: String
    let name: String
    let kind: String
    let data: ProjectData
    let estimate: ProjectEstimate
    let updatedAt: String?
}

private struct ProjectBody: Encodable {
    let name: String
    let kind: String
    let material: String?
    let data: ProjectData
    let estimate: ProjectEstimate
}

/// Saqlangan AR loyihalar (`/ar/projects/`, PRO).
@MainActor
final class ARProjectStore: ObservableObject {
    @Published private(set) var projects: [ARProject] = []
    @Published private(set) var isLoading = false
    @Published var errorText: String?

    func load() async {
        isLoading = true
        defer { isLoading = false }
        if let list: [ARProject] = try? await APIClient.shared.get("/ar/projects/", auth: true) { projects = list }
    }

    func save(name: String, data: ProjectData, estimate: ProjectEstimate, materialId: String?) async -> Bool {
        let kind = data.layers.last?.mode ?? "tile"
        do {
            let created: ARProject = try await APIClient.shared.post(
                "/ar/projects/", body: ProjectBody(name: name, kind: kind, material: materialId, data: data, estimate: estimate), auth: true)
            projects.insert(created, at: 0)
            return true
        } catch {
            errorText = error.userMessage
            return false
        }
    }

    struct CartResult: Decodable { let added: [CartLine]; let skipped: [String]
        struct CartLine: Decodable { let title: String; let quantity: Int } }

    /// Smetadagi VIDA Market mahsulotlarini savatga qo'shadi; do'konda yo'q (sinov) materiallar `skipped` bo'ladi.
    func addToCart(_ p: ARProject) async -> CartResult? {
        do { return try await APIClient.shared.post("/ar/projects/\(p.id)/add-to-cart/", auth: true) }
        catch { errorText = error.userMessage; return nil }
    }

    func delete(_ p: ARProject) async {
        if (try? await APIClient.shared.delete("/ar/projects/\(p.id)/")) != nil { projects.removeAll { $0.id == p.id } }
    }
}

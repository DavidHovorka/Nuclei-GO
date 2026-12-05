import HotspotCore
import HotspotSupport
import ImageIO
import SwiftUI
import UIKit

@MainActor
struct ControlPointCard: View {
    let point: ControlPoint
    let detail: ControlPointDetail?
    let residual: ControlPointResidual?
    let distance: Double?
    let sampling: Bool
    let sampleDisabled: Bool
    let excludeDisabled: Bool
    let sample: () -> Void
    let exclude: () -> Void
    @State private var image: UIImage?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top, spacing: 12) {
                if let image {
                    Image(uiImage: image)
                        .resizable().scaledToFit()
                        .frame(width: 104, height: 104)
                        .overlay {
                            Image(systemName: "plus")
                                .font(.system(size: 30, weight: .medium))
                                .foregroundStyle(.white)
                                .shadow(color: .black, radius: 1)
                        }
                        .accessibilityLabel("Orthophoto crop with control point at the crosshair")
                }
                VStack(alignment: .leading, spacing: 4) {
                    Text(point.id).font(.headline).textSelection(.enabled)
                    Text(String(format: "σ %.2f m", point.sigma)).font(.caption)
                    if let distance { Text(String(format: "About %.0f m away (GPS)", distance)).font(.caption) }
                    if let note = point.note ?? detail?.note { Text(note).font(.caption) }
                    if let source = detail?.source { Text("Source: \(source)").font(.caption).foregroundStyle(.secondary) }
                    if let url = detail?.descriptionURL { Link("Point description", destination: url).font(.caption) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            if let residual {
                Label(residualText(residual), systemImage: residual.excluded ? "minus.circle" : residual.suspicious ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                    .font(.caption)
                    .foregroundStyle(residual.excluded ? Color.secondary : residual.suspicious ? Color.orange : Color.green)
            } else {
                Label("Not sampled", systemImage: "circle").font(.caption).foregroundStyle(.secondary)
            }
            HStack {
                Button(sampling ? "Sampling…" : residual?.excluded == true ? "Sample again" : "Sample") { sample() }
                    .buttonStyle(.borderedProminent)
                    .disabled(sampleDisabled)
                    .accessibilityLabel("Sample \(point.id)")
                if let residual, !residual.excluded {
                    Button("Exclude and refit", role: .destructive) { exclude() }
                        .buttonStyle(.bordered)
                        .disabled(excludeDisabled)
                        .accessibilityLabel("Exclude \(point.id) and refit")
                }
            }
        }
        .padding(.vertical, 8)
        .onChange(of: detail?.png, initial: true) { _, data in
            image = nil
            guard let data, let source = CGImageSourceCreateWithData(data as CFData, nil),
                  let thumbnail = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                    kCGImageSourceCreateThumbnailFromImageAlways: true,
                    kCGImageSourceThumbnailMaxPixelSize: 320,
                    kCGImageSourceCreateThumbnailWithTransform: true
                  ] as CFDictionary) else { return }
            image = UIImage(cgImage: thumbnail)
        }
    }

    private func residualText(_ value: ControlPointResidual) -> String {
        let measurement = String(format: "Residual %.1f cm", value.metres * 100)
        if value.excluded { return "Excluded. " + measurement }
        if value.suspicious { return "Suspicious (> 3σ). " + measurement }
        return "Sampled. " + measurement
    }
}

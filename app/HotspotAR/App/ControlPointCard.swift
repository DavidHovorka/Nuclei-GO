import HotspotCore
import HotspotSupport
import ImageIO
import SwiftUI
import UIKit

@MainActor
struct ControlPointCard: View {
    /// Human label ("Survey mark A"); technical metadata is recorded in Diagnostics.
    let name: String
    let detail: ControlPointDetail?
    let residual: ControlPointResidual?
    let distance: Double?
    let recommended: Bool
    let selected: Bool
    let origin: ControlPointOrigin
    let bearing: Bool
    let sighted: Bool
    let coarseBearing: Bool
    let sampling: Bool
    let sampleDisabled: Bool
    let excludeDisabled: Bool
    let undoDisabled: Bool
    let sample: () -> Void
    let exclude: () -> Void
    let undo: () -> Void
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
                    HStack(spacing: 6) {
                        Text(name).font(.headline)
                            .foregroundStyle(selected ? Color.accentColor : Color.primary)
                        if recommended {
                            Image(systemName: "star.fill").foregroundStyle(.orange)
                                .accessibilityLabel("Doporučený bod")
                        }
                    }
                    if origin == .synthetic {
                        Label("Ukázkový bod", systemImage: "exclamationmark.triangle")
                            .font(.caption).foregroundStyle(.orange)
                    } else if origin == .openStreetMap {
                        Text("Ověř bod v terénu").font(.caption).foregroundStyle(.orange)
                    }
                    if residual == nil, let distance, distance > GroundSampling.recommendedRange, !bearing {
                        Label("Blízké měření země", systemImage: "figure.walk")
                            .font(.caption.weight(.semibold)).foregroundStyle(.orange)
                    }
                    if let url = detail?.descriptionURL { Link("Místopis", destination: url).font(.caption) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            if let residual {
                Label(residual.excluded ? "Vynechán" : residual.needsRedo ? "Zaměř znovu" : residual.suspicious ? "Ověř zaměření" : "Zaměřeno", systemImage: residual.excluded ? "minus.circle" : residual.suspicious ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                    .font(.caption)
                    .foregroundStyle(residual.excluded ? Color.secondary : residual.suspicious ? Color.orange : Color.green)
            }
            if sighted {
                Label(coarseBearing ? "Uložen hrubý směr" : "Směr uložen", systemImage: "scope")
                    .font(.caption).foregroundStyle(coarseBearing ? Color.orange : Color.green)
            }
            HStack {
                Button(sampling ? "Měřím…" : bearing ? "Zamiř" : "Zaměřit") { sample() }
                    .buttonStyle(.borderedProminent)
                    .disabled(sampleDisabled)
                    .accessibilityLabel("\(bearing ? "Zamiř" : "Zaměřit") \(name)")
                if let residual, !residual.excluded {
                    Button(role: .destructive) { exclude() } label: { Image(systemName: "minus.circle") }
                        .buttonStyle(.bordered)
                        .disabled(excludeDisabled)
                        .accessibilityLabel("Vynechat \(name) a přepočítat")
                }
                if residual != nil {
                    Button { undo() } label: { Image(systemName: "arrow.uturn.backward") }
                        .buttonStyle(.bordered)
                        .disabled(undoDisabled)
                        .accessibilityLabel("Zrušit zaměření \(name)")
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
}

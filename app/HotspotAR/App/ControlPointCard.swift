import Foundation
import HotspotCore
import HotspotSupport
import ImageIO
import SwiftUI
import UIKit

struct PointRecaptureFeedback: Equatable {
    let id = UUID()
    let shiftMetres: Double
    let shownUntil = ProcessInfo.processInfo.systemUptime + 4
}

@MainActor
struct ControlPointCard: View {
    /// Human label ("Survey mark A"); technical metadata is recorded in Diagnostics.
    let name: String
    let detail: ControlPointDetail?
    let residual: ControlPointResidual?
    let recapture: PointRecaptureFeedback?
    let checkPoint: Bool
    let verificationAllowed: Bool
    let verifications: [CheckPointVerification]
    let distance: Double?
    let recommended: Bool
    let selected: Bool
    let origin: ControlPointOrigin
    /// From here a bearing suits this point better than a ground sample (a hint only, both actions stay).
    let suggestBearing: Bool
    let sighted: Bool
    let coarseBearing: Bool
    let sampling: Bool
    let sampleDisabled: Bool
    let excludeDisabled: Bool
    let undoDisabled: Bool
    let bearingDisabled: Bool
    let sample: () -> Void
    let exclude: () -> Void
    let undo: () -> Void
    let sightBearing: () -> Void
    let undoBearing: () -> Void
    @State private var image: UIImage?
    @State private var showRecapture = false

    private var actionTitle: String { checkPoint ? "Ověřit" : residual == nil ? "Zaměřit" : "Zaměřit znovu" }

    private func verificationLine(_ value: CheckPointVerification) -> String {
        let locale = Locale(identifier: "cs_CZ")
        let error: String = String(format: "%.2f", locale: locale, value.errorMetres)
        let walked: String = String(format: "%.0f", locale: locale, value.walkedSinceCalibrationMetres)
        var line: String = "Kontrolní bod: \(error) m, chůze \(walked) m"
        if let baseline = value.baselineMetres {
            let span: String = String(format: "%.0f", locale: locale, baseline)
            line += ", základna \(span) m"
        }
        return line
    }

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
                    if residual == nil, !sighted, !checkPoint, suggestBearing {
                        Text(PointCaptureMode.bearingHint)
                            .font(.caption.weight(.semibold)).foregroundStyle(.orange)
                    } else if residual == nil, let distance, distance > GroundSampling.recommendedRange {
                        Label("Blízké měření země", systemImage: "figure.walk")
                            .font(.caption.weight(.semibold)).foregroundStyle(.orange)
                    }
                    if let url = detail?.descriptionURL { Link("Místopis", destination: url).font(.caption) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            if let residual {
                Label(residual.excluded ? "Vynechán" : residual.needsRedo ? "Zaměř znovu" : residual.suspicious ? "Ověř zaměření" : "Zaměřeno (poloha)", systemImage: residual.excluded ? "minus.circle" : residual.suspicious ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                    .font(.caption)
                    .foregroundStyle(residual.excluded ? Color.secondary : residual.suspicious ? Color.orange : Color.green)
            }
            if showRecapture, let recapture {
                let shift: String = String(format: "%.1f", locale: Locale(identifier: "cs_CZ"), recapture.shiftMetres)
                Text("Posun \(shift) m").font(.caption.weight(.semibold)).monospacedDigit()
            }
            // A ground sample replaces a bearing of the same point, so a card never shows both states.
            if sighted && residual == nil {
                Label(coarseBearing ? "Uložen hrubý směr" : "Směr uložen", systemImage: "scope")
                    .font(.caption).foregroundStyle(coarseBearing ? Color.orange : Color.green)
                Text("Zaměřit uloží polohu místo směru.").font(.caption).foregroundStyle(.secondary)
            }
            if checkPoint {
                if !verificationAllowed {
                    Text("Nejdřív zkalibruj dvěma body.").font(.caption)
                }
                ForEach(verifications.indices, id: \.self) { index in
                    Text(verificationLine(verifications[index])).font(.caption).monospacedDigit()
                }
            }
            HStack(spacing: 8) {
                Button(sampling ? "Měřím…" : actionTitle) { sample() }
                    .buttonStyle(.borderedProminent)
                    .lineLimit(2)
                    .disabled(sampleDisabled)
                    .accessibilityLabel("\(actionTitle) \(name)")
                // A check point stays independent of the fit, so it never takes a bearing.
                if residual == nil, !checkPoint {
                    if sighted {
                        Button("Vrátit směr") { undoBearing() }
                            .buttonStyle(.bordered)
                            .disabled(bearingDisabled)
                            .accessibilityLabel("Vrátit uložený směr \(name)")
                    } else {
                        Button("Zamiř směr") { sightBearing() }
                            .buttonStyle(.bordered)
                            .disabled(bearingDisabled)
                            .accessibilityLabel("Zamiř směr na \(name)")
                    }
                }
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
        .task(id: recapture?.id) {
            let remaining: Double = (recapture?.shownUntil ?? 0) - ProcessInfo.processInfo.systemUptime
            showRecapture = remaining > 0
            guard remaining > 0 else { return }
            do { try await Task.sleep(for: .seconds(remaining)) } catch { return }
            showRecapture = false
        }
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

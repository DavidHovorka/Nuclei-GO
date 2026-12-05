import ARKit
import CoreImage
import HotspotCore
import SwiftUI
import UIKit

/// Owns a copied bitmap and value types only. ARFrame and capturedImage never escape capture().
struct FrozenBearingFrame: Identifiable {
    let id = UUID()
    let pointID: String
    let worldID: UUID
    let image: UIImage
    let geometry: FrozenBearingGeometry
    let station: ARPlanar
    let pointsPerImagePixel: Double

    @MainActor
    static func capture(controller: ARSessionController, pointID: String, worldID: UUID) -> FrozenBearingFrame? {
        let view = controller.view
        guard let orientation = view.window?.windowScene?.interfaceOrientation,
              orientation != .unknown, view.bounds.width > 0, view.bounds.height > 0,
              let frame = view.session.currentFrame,
              case .normal = frame.camera.trackingState,
              abs(ProcessInfo.processInfo.systemUptime - frame.timestamp) < 1 else { return nil }
        let size = view.bounds.size
        let imageSize = frame.camera.imageResolution
        let display = frame.displayTransform(for: orientation, viewportSize: size)
        let inverse = display.inverted()
        let intrinsics = frame.camera.intrinsics
        let pose = frame.camera.transform
        func vector(_ value: SIMD4<Float>) -> SIMD3<Double> {
            SIMD3(Double(value.x), Double(value.y), Double(value.z))
        }
        let geometry = FrozenBearingGeometry(
            width: Double(imageSize.width), height: Double(imageSize.height),
            fx: Double(intrinsics.columns.0.x), fy: Double(intrinsics.columns.1.y),
            cx: Double(intrinsics.columns.2.x), cy: Double(intrinsics.columns.2.y),
            right: vector(pose.columns.0), up: vector(pose.columns.1), back: vector(pose.columns.2),
            displayToImage: BearingDisplayTransform(a: Double(inverse.a), b: Double(inverse.b), c: Double(inverse.c),
                                                    d: Double(inverse.d), tx: Double(inverse.tx), ty: Double(inverse.ty)))
        let source = CIImage(cvPixelBuffer: frame.capturedImage)
        // Software rendering avoids retaining camera-backed Metal textures after this method returns.
        let context = CIContext(options: [.useSoftwareRenderer: true, .cacheIntermediates: false])
        guard let bitmap = context.createCGImage(source, from: source.extent) else { return nil }
        let sourceImage = UIImage(cgImage: bitmap)
        let imageToView = CGAffineTransform(
            a: display.a * size.width / imageSize.width,
            b: display.b * size.height / imageSize.width,
            c: display.c * size.width / imageSize.height,
            d: display.d * size.height / imageSize.height,
            tx: display.tx * size.width, ty: display.ty * size.height)
        let xScale = hypot(imageToView.a, imageToView.b)
        let yScale = hypot(imageToView.c, imageToView.d)
        let pixelScale = min(xScale, yScale)
        guard pixelScale > 0 else { return nil }
        let format = UIGraphicsImageRendererFormat()
        format.opaque = true
        format.scale = 1 / pixelScale
        let rendered = UIGraphicsImageRenderer(size: size, format: format).image { renderer in
            renderer.cgContext.concatenate(imageToView)
            sourceImage.draw(in: CGRect(origin: .zero, size: imageSize))
        }
        return FrozenBearingFrame(pointID: pointID, worldID: worldID, image: rendered, geometry: geometry,
                                  station: ARPlanar(arX: Double(pose.columns.3.x), arZ: Double(pose.columns.3.z)),
                                  pointsPerImagePixel: Double(pixelScale))
    }
}

@MainActor
struct PreciseBearingView: View {
    let frame: FrozenBearingFrame
    let name: String
    let cancel: () -> Void
    let retake: () -> Void
    let save: (FrozenBearingGeometry.Measurement, Double) -> Void
    @State private var selection: CGPoint?
    @State private var zoom = 1.0
    @State private var measurement: FrozenBearingGeometry.Measurement?

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 16) {
                Button("Zrušit", action: cancel).buttonStyle(.bordered)
                VStack(alignment: .leading, spacing: 4) {
                    Text(name).font(.headline)
                    Text("Zvětši snímek a klepni přesně na bod.").font(.subheadline)
                }
                Spacer()
                Text(zoom, format: .number.precision(.fractionLength(1)))
                    .monospacedDigit().accessibilityLabel("Zvětšení")
                Text("×")
                Button("Nový snímek", action: retake).buttonStyle(.bordered)
                Button("Uložit směr") {
                    if let measurement { save(measurement, zoom) }
                }
                .buttonStyle(.borderedProminent).disabled(measurement == nil)
            }
            .padding()
            FrozenBearingImage(frame: frame, selection: $selection, zoom: $zoom) { point, currentZoom in
                let result = frame.geometry.measurement(
                    displayX: Double(point.x), displayY: Double(point.y), zoom: currentZoom,
                    pointsPerImagePixel: frame.pointsPerImagePixel)
                measurement = result
            }
            Text("Snímek je zastavený. Tažením ho posuň. Nový snímek pořídíš tlačítkem nahoře.")
                .font(.footnote).padding(10)
        }
        .background(Color.black).foregroundStyle(.white)
        .preferredColorScheme(.dark)
        .interactiveDismissDisabled()
    }
}

/// UIScrollView handles focal-point pinch zoom and pan. Tap coordinates are converted into the unzoomed image.
@MainActor
private struct FrozenBearingImage: UIViewRepresentable {
    let frame: FrozenBearingFrame
    @Binding var selection: CGPoint?
    @Binding var zoom: Double
    let tapped: (CGPoint, Double) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> UIScrollView {
        let scroll = BearingScrollView()
        scroll.backgroundColor = .black
        scroll.accessibilityLabel = "Zastavený snímek pro přesné zamíření"
        scroll.minimumZoomScale = 0.1
        scroll.maximumZoomScale = 12
        scroll.delegate = context.coordinator
        let image = UIImageView(image: frame.image)
        image.frame = CGRect(origin: .zero, size: frame.image.size)
        image.isUserInteractionEnabled = true
        image.addGestureRecognizer(UITapGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.tap(_:))))
        scroll.addSubview(image)
        scroll.contentSize = image.bounds.size
        context.coordinator.image = image
        context.coordinator.scroll = scroll
        scroll.onLayout = { [weak coordinator = context.coordinator] in coordinator?.fitImage() }
        return scroll
    }

    func updateUIView(_ scroll: UIScrollView, context: Context) {
        context.coordinator.parent = self
    }

    @MainActor
    private final class BearingScrollView: UIScrollView {
        var onLayout: (() -> Void)?
        override func layoutSubviews() {
            super.layoutSubviews()
            onLayout?()
        }
    }

    @MainActor
    final class Coordinator: NSObject, UIScrollViewDelegate {
        var parent: FrozenBearingImage
        weak var image: UIImageView?
        weak var scroll: UIScrollView?
        var fitted = false
        private var marker: UIView?

        init(_ parent: FrozenBearingImage) { self.parent = parent }
        func viewForZooming(in scrollView: UIScrollView) -> UIView? { image }

        func fitImage() {
            guard !fitted, let scroll, let image, scroll.bounds.width > 0, scroll.bounds.height > 0 else { return }
            fitted = true
            let fit = min(scroll.bounds.width / image.bounds.width, scroll.bounds.height / image.bounds.height)
            scroll.minimumZoomScale = fit
            scroll.maximumZoomScale = fit * 12
            scroll.setZoomScale(fit, animated: false)
        }

        func scrollViewDidZoom(_ scrollView: UIScrollView) {
            // A tap is required after zooming, so the saved sigma always corresponds to the selected zoom.
            parent.selection = nil
            marker?.removeFromSuperview()
            parent.zoom = Double(scrollView.zoomScale)
            parent.tapped(CGPoint(x: -1, y: -1), Double(scrollView.zoomScale))
        }

        @objc func tap(_ gesture: UITapGestureRecognizer) {
            guard let image, let scroll else { return }
            let point = gesture.location(in: image)
            guard image.bounds.contains(point) else { return }
            let normalized = CGPoint(x: point.x / image.bounds.width, y: point.y / image.bounds.height)
            parent.selection = normalized
            parent.zoom = Double(scroll.zoomScale)
            parent.tapped(normalized, Double(scroll.zoomScale))
            marker?.removeFromSuperview()
            let side = 24 / scroll.zoomScale
            let target = UIView(frame: CGRect(x: point.x - side / 2, y: point.y - side / 2, width: side, height: side))
            target.layer.borderColor = UIColor.systemYellow.cgColor
            target.layer.borderWidth = 2 / scroll.zoomScale
            target.layer.cornerRadius = side / 2
            target.isUserInteractionEnabled = false
            image.addSubview(target)
            marker = target
        }
    }
}

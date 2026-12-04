import SwiftUI
import UniformTypeIdentifiers
import RealityKit

struct MeasurementDocument: FileDocument {
    static var readableContentTypes: [UTType] { [.json] }
    var data: Data
    init(data: Data) { self.data = data }
    init(configuration: ReadConfiguration) throws { data = configuration.file.regularFileContents ?? Data() }
    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: data)
    }
}

struct CameraView: UIViewRepresentable {
    let view: ARView
    func makeUIView(context: Context) -> ARView { view }
    func updateUIView(_ uiView: ARView, context: Context) {}
}

@MainActor
struct FieldView: View {
    @StateObject private var session = FieldSession()
    @Environment(\.scenePhase) private var scenePhase
    @State private var importing = false
    @State private var confirmReset = false
    @State private var confirmImport = false

    var body: some View {
        HStack(spacing: 0) {
            ZStack {
                CameraView(view: session.view)
                Image(systemName: "plus")
                    .font(.system(size: 38, weight: .light))
                    .foregroundStyle(.white)
                    .shadow(color: .black, radius: 2)
                    .accessibilityLabel("Measurement crosshair")
                VStack {
                    Text("Synthetic markers • accuracy experiment")
                        .padding(8).background(.regularMaterial).clipShape(RoundedRectangle(cornerRadius: 8))
                    Spacer()
                    Text("Orange: calibration   Cyan: independent check")
                        .padding(8).background(.regularMaterial).clipShape(RoundedRectangle(cornerRadius: 8))
                }.padding()
            }
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    Text("Field Accuracy").font(.title2.bold())
                    Text("Version \(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown")")
                        .font(.caption).foregroundStyle(.secondary)
                    Text("Use an ordinary safe test site. This prototype does not assess radiation or authorize entry.")
                        .font(.callout)
                    Button("Import measured layout") {
                        if session.records.isEmpty { importing = true }
                        else { confirmImport = true }
                    }
                    Text("Tracking: \(session.tracking)").font(.headline)
                    Text(session.status).font(.callout).accessibilityIdentifier("sessionStatus")
                    if let points = session.site?.points {
                        Picker("Ground marker", selection: $session.selectedID) {
                            ForEach(points) { point in
                                Text("\(point.id) • \(point.role.rawValue)\(session.capturedIDs.contains(point.id) ? " ✓" : "")")
                                    .tag(point.id)
                            }
                        }
                        .disabled(session.collecting)
                        if let point = session.selectedPoint {
                            Text(String(format: "Local position: %.2f, %.2f m", point.position.x, point.position.y))
                                .font(.caption.monospacedDigit())
                        }
                    }
                    Button("Capture five samples (\(session.sampleCount)/5)") { session.beginCapture() }
                        .buttonStyle(.borderedProminent)
                        .disabled(!session.canCapture || session.invalidated || session.collecting)
                    Button("Fit and freeze alignment") { session.calibrate() }
                        .disabled(!session.readyToFit || session.fit != nil)
                    if let fit = session.fit {
                        Text(String(format: "Fit RMS: %.3f m\nWorst fit residual: %.3f m\nScale diagnostic: %.5f\nBaseline: %.1f m",
                                    fit.rms, fit.maximumResidual, fit.scaleDiagnostic, fit.baseline))
                            .font(.callout.monospacedDigit())
                        Text(abs(fit.scaleDiagnostic - 1) > 0.01 || fit.maximumResidual > 0.3
                             ? "Large fit discrepancy. Check marker coordinates and depth measurements."
                             : "Fit computed. Independent checks are still required.")
                            .font(.callout).foregroundStyle(.orange)
                    }
                    Text(String(format: "AR path estimate: %.1f m", session.walkedMetres)).monospacedDigit()
                    Text("The path estimate comes from AR tracking; measure the route independently.").font(.caption)
                    Divider()
                    Text("Recent independent checks").font(.headline)
                    ForEach(Array(session.records.enumerated().filter { $0.element.role == .check }.suffix(12)), id: \.offset) { _, record in
                        Text(String(format: "%@ • %.3f m • %.0f s • %.1f m walked", record.pointID,
                                    record.horizontalErrorMetres ?? 0, record.elapsedSeconds, record.walkedMetres))
                            .font(.caption.monospacedDigit())
                    }
                    Text("\(session.records.count) measurements in memory").font(.caption)
                    Button("Export measurements…") { session.prepareExport() }
                        .disabled(session.records.isEmpty)
                    Text("Export includes local coordinates and marker IDs. Choose the destination yourself; cloud destinations may sync the file.")
                        .font(.caption)
                    Button("New run / recalibrate", role: .destructive) { confirmReset = true }
                }
                .padding()
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(width: 350)
            .background(Color(uiColor: .systemBackground))
        }
        .task { session.start() }
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { session.suspend() }
        }
        .confirmationDialog("Discard measurements and start a new run? Export first to keep this run.", isPresented: $confirmReset, titleVisibility: .visible) {
            Button("Discard and restart", role: .destructive) { session.reset() }
        }
        .confirmationDialog("Importing replaces this run. Export first to keep measurements.", isPresented: $confirmImport, titleVisibility: .visible) {
            Button("Choose replacement layout", role: .destructive) { importing = true }
        }
        .fileImporter(isPresented: $importing, allowedContentTypes: [.json]) { result in
            guard case .success(let url) = result else { return }
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            do {
                let handle = try FileHandle(forReadingFrom: url)
                defer { try? handle.close() }
                session.load(try handle.read(upToCount: 100_001) ?? Data())
            } catch { session.status = "The selected layout could not be read." }
        }
        .fileExporter(isPresented: $session.exporting,
                      document: MeasurementDocument(data: session.exportData),
                      contentType: .json, defaultFilename: "field-accuracy-run") { result in
            if case .failure = result { session.status = "Export did not complete. Measurements remain in memory." }
        }
    }
}

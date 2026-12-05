import SwiftUI

/// Field link settings inside "Data and setup": lets a developer at the Mac follow a field test live.
struct FieldLinkView: View {
    @ObservedObject var link = FieldLink.shared

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Toggle(isOn: $link.enabled) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Field link to Mac").font(.subheadline)
                    Text("Sends status, calibration values and a camera picture every 5 s to your Mac over Tailscale.")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            TextField("Mac address, e.g. 100.101.102.103:8765", text: $link.address)
                .textFieldStyle(.roundedBorder)
                .keyboardType(.URL)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .font(.callout.monospacedDigit())
            if link.enabled {
                Label(stateText, systemImage: link.state == "Connected" ? "checkmark.circle" : "antenna.radiowaves.left.and.right")
                    .font(.caption)
                    .foregroundStyle(link.state == "Connected" ? Color.green : Color.orange)
                if let error = link.lastError {
                    Text("\(error) Check that Tailscale is on on both devices and field_monitor.py runs on the Mac.")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            HStack {
                Button(link.fetching ? "Fetching…" : "Fetch files from Mac") { link.fetchFiles() }
                    .buttonStyle(.bordered)
                    .disabled(link.fetching || link.baseURL == nil)
                if link.fetching { ProgressView() }
            }
            if let status = link.fetchStatus {
                Text(status).font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private var stateText: String {
        guard let sent = link.lastSent, link.state == "Connected" else { return link.state }
        return "Connected, last sent \(sent.formatted(date: .omitted, time: .standard))"
    }
}

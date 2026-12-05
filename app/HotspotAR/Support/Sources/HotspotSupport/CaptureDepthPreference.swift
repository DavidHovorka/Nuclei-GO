import Foundation

/// The "LiDAR při zaměření" setting: on by default on a device with scene depth, and the user's own choice wins.
public enum CaptureDepthPreference {
    public static let key = "capture.useSceneDepth"

    /// Registers the default (not persisted) and returns the effective value. A value the user stored once is kept;
    /// an unsupported device is always off.
    public static func load(from defaults: UserDefaults, supported: Bool) -> Bool {
        defaults.register(defaults: [key: supported])
        return supported && defaults.bool(forKey: key)
    }

    /// Fields of the run start event: the setting and the device support.
    public static func diagnosticFields(enabled: Bool, supported: Bool) -> [String: String] {
        ["capture_depth_enabled": String(enabled), "capture_depth_supported": String(supported)]
    }
}

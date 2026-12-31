import AppKit

/// Which program gets what is typed. Nearly always the one in front. But a small helper program (here "Companion", a figure
/// with speech bubbles; any other can do the same with these two notifications) takes the keyboard while the program
/// in front stays there, and macOS tells nobody. So she says it herself, and passes ⌘D on when it is pressed in one of her windows.
public enum KeyboardOwner {
    public static let companion = "io.github.ikarugaikoi.companion"
    static let moved = Notification.Name("io.github.ikarugaikoi.ariel.keyboard")   // object "1": she has it, "0": she gave it back
    static let dictate = Notification.Name("io.github.ikarugaikoi.ariel.dictate")

    private static let lock = NSLock()
    private static var holder: NSRunningApplication?  // the Companion that has said so: one that crashed or was opened anew has it no longer

    static func companionSays(_ has: Bool, by id: String = companion) {
        let her = has ? NSRunningApplication.runningApplications(withBundleIdentifier: id).first : nil
        lock.withLock { holder = her }
    }

    /// Bundle id.
    public static func current() -> String? {
        owner(front: NSWorkspace.shared.frontmostApplication?.bundleIdentifier, companionHasIt: lock.withLock { holder }?.isTerminated == false)
    }

    static func owner(front: String?, companionHasIt: Bool) -> String? { companionHasIt ? companion : front }
}

/// Listens to Companion. Delivered at once although Ariel is never the active program.
final class CompanionEars: NSObject {
    var onMoved: (() -> Void)?
    var onDictate: (() -> Void)?

    override init() {
        super.init()
        let center = DistributedNotificationCenter.default()
        center.addObserver(self, selector: #selector(moved(_:)), name: KeyboardOwner.moved, object: nil, suspensionBehavior: .deliverImmediately)
        center.addObserver(self, selector: #selector(dictate(_:)), name: KeyboardOwner.dictate, object: nil, suspensionBehavior: .deliverImmediately)
    }

    deinit { DistributedNotificationCenter.default().removeObserver(self) }

    @objc private func moved(_ note: Notification) {
        KeyboardOwner.companionSays(note.object as? String == "1")
        onMoved?()
    }

    @objc private func dictate(_ note: Notification) {
        KeyboardOwner.companionSays(true)  // Ariel may have started while she had the keyboard already
        onDictate?()
    }
}

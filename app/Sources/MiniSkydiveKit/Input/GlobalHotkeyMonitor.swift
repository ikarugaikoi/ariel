// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import Carbon.HIToolbox
import Foundation

/// The shortcuts, the keys for dictation, and Esc pressed by hand, once or twice.
public final class GlobalHotkeyMonitor {
    public var onToggleVoiceMute: (() -> Void)?
    public var onToggleFloatingBar: (() -> Void)?
    public var onToggleDrawMode: (() -> Void)?
    public var onEscapePressed: ((_ twice: Bool) -> Void)?
    public var onDictationKey: (() -> Void)?
    /// ⌘D in a program of `dictatesInto`: start or stop Ariel's own dictation there (bundle id, name).
    public var onDictate: ((String, String) -> Void)?
    /// The keyboard may belong to another program now.
    public var onKeyboardMoved: (() -> Void)?
    /// The user has gone into a program of `dictatesInto` (bundle id).
    public var onDictationNear: ((String) -> Void)?

    /// Everywhere else ⌘D keeps its meaning (duplicate, bookmark, Claude's own dictation), so it is taken only while one of these
    /// is in front.
    public static let dictatesInto: Set<String> = ["com.openai.codex"]
    private static let dictateID: UInt32 = 100
    private var dictateRef: EventHotKeyRef?
    private var frontObserver: NSObjectProtocol?
    private var companion: CompanionEars?

    private var eventHandlerRef: EventHandlerRef?
    private var hotKeyRefs: [EventHotKeyRef] = []
    private var keyMonitors: [Any] = []
    private var lastEscapeTime: TimeInterval = 0
    private var shortcuts: [GlobalHotkeyAction: GlobalShortcut] = [:]
    private var isRecording = false

    private static let signature: OSType = 0x4D53_4B59 // 'MSKY'

    public init() {}

    deinit {
        stop()
    }

    public func start(shortcuts: [GlobalHotkeyAction: GlobalShortcut] = [:]) {
        stop()
        self.shortcuts = shortcuts
        installCarbonHandler()
        if eventHandlerRef != nil { _ = registerShortcuts(shortcuts) }
        installEscapeMonitors()
        frontObserver = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { [weak self] note in
            let app = (note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication)?.bundleIdentifier
            self?.takeDictationKey(front: app)
            self?.onKeyboardMoved?()
            if let app, Self.dictatesInto.contains(app) { self?.onDictationNear?(app) }
        }
        let ears = CompanionEars()
        ears.onMoved = { [weak self] in self?.onKeyboardMoved?() }
        ears.onDictate = { [weak self] in
            guard let self, !self.isRecording else { return }
            self.onDictate?(KeyboardOwner.companion, "Companion")
        }
        companion = ears
        takeDictationKey(front: NSWorkspace.shared.frontmostApplication?.bundleIdentifier)
    }

    public func stop() {
        unregisterShortcuts()
        if let observer = frontObserver { NSWorkspace.shared.notificationCenter.removeObserver(observer) }
        frontObserver = nil
        companion = nil
        takeDictationKey(front: nil)
        if let handler = eventHandlerRef {
            RemoveEventHandler(handler)
            eventHandlerRef = nil
        }
        for mon in keyMonitors {
            NSEvent.removeMonitor(mon)
        }
        keyMonitors.removeAll()
        isRecording = false
        lastEscapeTime = 0
    }

    public func beginRecording() {
        isRecording = true
        unregisterShortcuts()
    }

    /// Rebind immediately. Restore the previous bindings if a changed shortcut is unavailable.
    public func applyShortcuts(_ updated: [GlobalHotkeyAction: GlobalShortcut]) -> Bool {
        isRecording = false
        guard eventHandlerRef != nil else { return false }
        unregisterShortcuts()
        let failed = registerShortcuts(updated)
        let changed = failed.contains { action in
            let old = shortcuts[action] ?? action.defaultShortcut
            let new = updated[action] ?? action.defaultShortcut
            return !old.matches(new)
        }
        if changed {
            unregisterShortcuts()
            _ = registerShortcuts(shortcuts)
            return false
        }
        shortcuts = updated
        return true
    }

    private func unregisterShortcuts() {
        for ref in hotKeyRefs { UnregisterEventHotKey(ref) }
        hotKeyRefs.removeAll()
    }

    private func takeDictationKey(front: String?) {
        let take = eventHandlerRef != nil && front.map(Self.dictatesInto.contains) == true
        if take, dictateRef == nil {
            let id = EventHotKeyID(signature: Self.signature, id: Self.dictateID)
            let status = RegisterEventHotKey(UInt32(kVK_ANSI_D), UInt32(cmdKey), id, GetApplicationEventTarget(), 0, &dictateRef)
            if status != noErr { msLog("Ariel: the dictation key is taken (%d)", status) }
        } else if !take, let ref = dictateRef {
            UnregisterEventHotKey(ref)
            dictateRef = nil
        }
    }

    private func installCarbonHandler() {
        var eventSpec = EventTypeSpec(
            eventClass: OSType(kEventClassKeyboard),
            eventKind: UInt32(kEventHotKeyPressed)
        )
        let selfPtr = Unmanaged.passUnretained(self).toOpaque()
        let status = InstallEventHandler(
            GetApplicationEventTarget(),
            { _, event, userData -> OSStatus in
                guard let userData, let event else { return noErr }
                let monitor = Unmanaged<GlobalHotkeyMonitor>.fromOpaque(userData).takeUnretainedValue()
                var hotKeyID = EventHotKeyID()
                let err = GetEventParameter(
                    event,
                    EventParamName(kEventParamDirectObject),
                    EventParamType(typeEventHotKeyID),
                    nil,
                    MemoryLayout<EventHotKeyID>.size,
                    nil,
                    &hotKeyID
                )
                guard err == noErr, hotKeyID.signature == GlobalHotkeyMonitor.signature else {
                    return OSStatus(eventNotHandledErr)
                }
                DispatchQueue.main.async {
                    guard !monitor.isRecording else { return }
                    if hotKeyID.id == GlobalHotkeyMonitor.dictateID {
                        // One of Companion's bubbles over a program of the list: the key was taken from her, the words are for her.
                        if KeyboardOwner.current() == KeyboardOwner.companion {
                            monitor.onDictate?(KeyboardOwner.companion, "Companion")
                            return
                        }
                        guard let app = NSWorkspace.shared.frontmostApplication, let id = app.bundleIdentifier,
                              GlobalHotkeyMonitor.dictatesInto.contains(id) else { return }
                        monitor.onDictate?(id, app.localizedName ?? id)
                        return
                    }
                    switch GlobalHotkeyAction(rawValue: hotKeyID.id) {
                    case .toggleVoice: monitor.onToggleVoiceMute?()
                    case .toggleBar: monitor.onToggleFloatingBar?()
                    case .toggleDraw: monitor.onToggleDrawMode?()
                    case .none: break
                    }
                }
                return noErr
            },
            1,
            &eventSpec,
            selfPtr,
            &eventHandlerRef
        )
        if status != noErr { eventHandlerRef = nil }
    }

    private func registerShortcuts(_ bindings: [GlobalHotkeyAction: GlobalShortcut]) -> [GlobalHotkeyAction] {
        GlobalHotkeyAction.allCases.filter { action in
            let shortcut = bindings[action] ?? action.defaultShortcut
            let id = EventHotKeyID(signature: Self.signature, id: action.rawValue)
            var ref: EventHotKeyRef?
            guard RegisterEventHotKey(shortcut.keyCode, shortcut.modifiers, id, GetApplicationEventTarget(), 0, &ref) == noErr,
                  let ref else { return true }
            hotKeyRefs.append(ref)
            return false
        }
    }

    private func installEscapeMonitors() {
        if let global = NSEvent.addGlobalMonitorForEvents(matching: .keyDown, handler: { [weak self] ev in
            self?.handleKeyDown(ev)
        }) {
            keyMonitors.append(global)
        }
        if let local = NSEvent.addLocalMonitorForEvents(matching: .keyDown, handler: { [weak self] ev in
            if let self, !self.isRecording { self.handleKeyDown(ev) }
            return ev
        }) {
            keyMonitors.append(local)
        }
    }

    private func handleKeyDown(_ event: NSEvent) {
        guard !event.isARepeat, event.cgEvent?.getIntegerValueField(.eventSourceUserData) != MiniSkydiveConstants.syntheticEventTag else { return }
        if DictationWatch.startsDictation(keyCode: event.keyCode, modifiers: event.modifierFlags, front: KeyboardOwner.current) {
            onDictationKey?()
            return
        }
        guard event.keyCode == MiniSkydiveConstants.escapeKeyCode else { return }
        let now = ProcessInfo.processInfo.systemUptime
        let isDouble = (now - lastEscapeTime) <= 0.45
        lastEscapeTime = isDouble ? 0 : now
        DispatchQueue.main.async { [weak self] in
            self?.onEscapePressed?(isDouble)
        }
    }
}

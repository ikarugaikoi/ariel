// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import ApplicationServices
import Carbon.HIToolbox

/// Moves the mouse and presses the keys, one step after the other. What is called off stops where it is.
public final class QuartzActionExecutor: @unchecked Sendable {
    static let stoppedError = "stopped"

    private let queue = DispatchQueue(label: "io.github.ikarugaikoi.ariel.hands", qos: .userInteractive)
    private let lock = NSLock()
    private var round = 0
    private let post: (CGEvent) -> Void
    private let obstacle: (Command) -> String?
    /// Lays something over the field of this program while so many characters are taken back and others typed; what it gives back
    /// takes that away, and is told whether it all went well.
    private let soften: (String, Int, String) -> ((Bool) -> Void)?

    public convenience init(veil: FieldVeil? = nil) {
        self.init(post: { $0.post(tap: .cghidEventTap) }, obstacle: Self.obstacle(for:), soften: { veil?.lay(over: $0, back: $1, text: $2) })
    }

    /// The tests look at the events instead of sending them out.
    init(post: @escaping (CGEvent) -> Void, obstacle: @escaping (Command) -> String? = { _ in nil }, soften: @escaping (String, Int, String) -> ((Bool) -> Void)? = { _, _, _ in nil }) {
        (self.post, self.obstacle, self.soften) = (post, obstacle, soften)
    }

    /// Whatever was asked for up to now, also the rest of what is half done.
    public func stop() { lock.withLock { round += 1 } }

    /// On the main thread, where the keyboard layout may be asked for. `done` gets what went wrong, or nil.
    public func perform(_ command: Command, then done: @escaping (String?) -> Void) {
        let mine = lock.withLock { round }
        var chord: Chord?
        if case .press(let keys) = command.action {
            chord = Chord(keys)
            if chord == nil { return done("unknown_key: \(keys.joined(separator: "+"))") }
        }
        queue.async {
            done(self.perform(command, chord) { self.lock.withLock { self.round } == mine ? self.obstacle(command) : Self.stoppedError })
        }
    }

    static func obstacle(for command: Command) -> String? {
        AXIsProcessTrusted() ? obstacle(for: command, owner: KeyboardOwner.current(), secret: IsSecureEventInputEnabled()) : "accessibility_not_granted"
    }

    /// `owner`: who has the keyboard.
    static func obstacle(for command: Command, owner: String?, secret: Bool) -> String? {
        if let app = command.lookedAt, app != owner, owner == KeyboardOwner.companion { return "键盘在 Companion 的框里，往那里只能用 ⌘D 听写。要写到别的窗口，先点一下那里的框" }
        guard let app = command.onlyIn else { return nil }
        return owner != app ? "front_changed" : secret ? "password_field" : nil
    }

    /// `why`: asked before each piece, so that a long text or a drag does not go on after the user has stopped it or gone elsewhere.
    private func perform(_ command: Command, _ chord: Chord?, unless why: () -> String?) -> String? {
        if let error = why() { return error }
        switch command.action {
        case .click(let at, let right, let times):
            mouse(.mouseMoved, at)
            usleep(12_000)
            for n in 1...times {
                if n > 1 { usleep(45_000) }
                mouse(right ? .rightMouseDown : .leftMouseDown, at, right: right, click: n)
                usleep(22_000)
                mouse(right ? .rightMouseUp : .leftMouseUp, at, right: right, click: n)
            }

        case .drag(let from, let to):
            mouse(.mouseMoved, from)
            usleep(15_000)
            mouse(.leftMouseDown, from)
            usleep(25_000)
            var at = from
            for step in 1...16 {
                if let error = why() {
                    mouse(.leftMouseUp, at)  // the button never stays down
                    return error
                }
                let t = CGFloat(step) / 16
                at = CGPoint(x: from.x + (to.x - from.x) * t, y: from.y + (to.y - from.y) * t)
                mouse(.leftMouseDragged, at)
                usleep(8_000)
            }
            mouse(.leftMouseUp, to)

        case .scroll(let at, let dx, let dy):
            mouse(.mouseMoved, at)
            usleep(10_000)
            // For macOS up and left are positive, for the brain down and right.
            guard let wheel = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2, wheel1: -dy, wheel2: -dx, wheel3: 0) else { break }
            wheel.flags = []  // with a key of the user's held down it would zoom
            send(wheel)

        case .retype(let back, let text):
            let lift = command.onlyIn.flatMap { soften($0, back, text) }
            var whole = false
            defer { lift?(whole) }
            for _ in 0..<back {
                if let error = why() { return error }
                key(CGKeyCode(kVK_Delete), hold: 1_500)
                usleep(1_500)
            }
            if back > 0 { usleep(8_000) }
            let error = type(text, unless: why)
            whole = error == nil
            return error

        case .type(let text):
            return type(text, unless: why)

        case .press:
            if let chord { key(chord.code, chord.flags, hold: 20_000) }
        }
        return nil
    }

    // MARK: Text

    private func type(_ text: String, unless why: () -> String?) -> String? {
        for piece in Self.pieces(of: text) {
            if let error = why() { return error }
            guard let down = Self.textEvent(piece, down: true), let up = Self.textEvent(piece, down: false) else { continue }
            send(down)
            usleep(6_000)
            send(up)
            usleep(10_000)
        }
        return nil
    }

    /// Programs take a long text reliably only in small pieces. Never cut inside a character: half of 😀 arrives as nothing or as
    /// two empty boxes.
    static func pieces(of text: String, most: Int = 16) -> [[UniChar]] {
        var out: [[UniChar]] = [[]]
        for character in text {
            // One character may be a whole family, longer than an event holds; then between its parts.
            for part in character.utf16.count > most ? character.unicodeScalars.map({ Array(String($0).utf16) }) : [Array(character.utf16)] {
                if out[out.count - 1].count + part.count > most { out.append([]) }
                out[out.count - 1] += part
            }
        }
        return out.filter { !$0.isEmpty }
    }

    /// The key that typed text comes with, J: the words are in the event itself, the key only has to be one.
    /// It used to be 0, the A, and the event took over whatever modifiers macOS had in mind. fn+A gives the
    /// keyboard to the Dock: a whole message went there, six times, after keys had been in use that carry the
    /// mark of fn (arrows, Page Down, F13). No shortcut of macOS has J, and no modifier is taken over any more.
    static let typingKey: CGKeyCode = 38

    static func textEvent(_ units: [UniChar], down: Bool) -> CGEvent? {
        guard let event = CGEvent(keyboardEventSource: nil, virtualKey: typingKey, keyDown: down) else { return nil }
        event.flags = []
        event.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
        return event
    }

    // MARK: Events

    private func send(_ event: CGEvent) {
        event.setIntegerValueField(.eventSourceUserData, value: MiniSkydiveConstants.syntheticEventTag)
        post(event)
    }

    private func key(_ code: CGKeyCode, _ flags: CGEventFlags = [], hold: UInt32) {
        guard let down = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: true),
              let up = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: false) else { return }
        let all = flags.union(Chord.marks(of: code))
        (down.flags, up.flags) = (all, all)
        send(down)
        usleep(hold)
        send(up)
    }

    private func mouse(_ type: CGEventType, _ at: CGPoint, right: Bool = false, click: Int = 1) {
        guard let event = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: at, mouseButton: right ? .right : .left) else { return }
        event.flags = []  // the user may be holding ⌘ or ⌃ in the other hand: this click is not theirs
        if click > 1 { event.setIntegerValueField(.mouseEventClickState, value: Int64(click)) }
        send(event)
    }
}

/// Some keys held and one pressed.
struct Chord: Equatable {
    var code: CGKeyCode
    var flags: CGEventFlags = []

    init?(_ keys: [String]) {
        var main: String?
        for name in keys {
            if let flag = Self.held[name] { flags.insert(flag) } else { main = name }
        }
        guard let main else { return nil }
        if let known = Self.named[main] {
            code = CGKeyCode(known)
        } else if main.count == 1, let (key, shift) = Self.key(for: main) {
            code = key
            if shift { flags.insert(.maskShift) }
        } else {
            return nil
        }
    }

    init(code: CGKeyCode, flags: CGEventFlags = []) { (self.code, self.flags) = (code, flags) }

    /// What a real keyboard says with these keys, whatever else is held. macOS has its own shortcuts written down with it: ⌃→ is
    /// ⌃ + fn + →, and without the fn nothing happened. Not taken from the event itself, which also has the keys the user holds.
    static func marks(of code: CGKeyCode) -> CGEventFlags {
        switch Int(code) {
        case kVK_LeftArrow, kVK_RightArrow, kVK_UpArrow, kVK_DownArrow: [.maskSecondaryFn, .maskNumericPad]
        case kVK_Home, kVK_End, kVK_PageUp, kVK_PageDown, kVK_ForwardDelete, kVK_F1, kVK_F2, kVK_F3, kVK_F4, kVK_F5, kVK_F6, kVK_F7, kVK_F8, kVK_F9, kVK_F10,
             kVK_F11, kVK_F12, kVK_F13, kVK_F14, kVK_F15, kVK_F16, kVK_F17, kVK_F18, kVK_F19, kVK_F20: .maskSecondaryFn
        default: []
        }
    }

    private static let held: [String: CGEventFlags] = [
        "cmd": .maskCommand, "command": .maskCommand, "meta": .maskCommand, "super": .maskCommand, "ctrl": .maskControl, "control": .maskControl,
        "alt": .maskAlternate, "opt": .maskAlternate, "option": .maskAlternate, "shift": .maskShift,
    ]
    private static let named: [String: Int] = [
        "enter": kVK_Return, "return": kVK_Return, "tab": kVK_Tab, "space": kVK_Space, "delete": kVK_Delete, "backspace": kVK_Delete, "forwarddelete": kVK_ForwardDelete,
        "escape": kVK_Escape, "esc": kVK_Escape, "left": kVK_LeftArrow, "right": kVK_RightArrow, "up": kVK_UpArrow, "down": kVK_DownArrow,
        "home": kVK_Home, "end": kVK_End, "pageup": kVK_PageUp, "page_up": kVK_PageUp, "pagedown": kVK_PageDown, "page_down": kVK_PageDown,
        "f1": kVK_F1, "f2": kVK_F2, "f3": kVK_F3, "f4": kVK_F4, "f5": kVK_F5, "f6": kVK_F6, "f7": kVK_F7, "f8": kVK_F8, "f9": kVK_F9, "f10": kVK_F10,
        "f11": kVK_F11, "f12": kVK_F12, "f13": kVK_F13, "f14": kVK_F14, "f15": kVK_F15, "f16": kVK_F16, "f17": kVK_F17, "f18": kVK_F18, "f19": kVK_F19, "f20": kVK_F20,
    ]

    /// The letters, the signs and the digits above them, with the two keys only Japanese keyboards have; not the keypad.
    private static let typewriter = Array(UInt16(kVK_ANSI_A)..<UInt16(kVK_F17)) + [UInt16(kVK_JIS_Yen), UInt16(kVK_JIS_Underscore)]

    /// Where a character is on the keyboard that is in use, and whether ⇧ belongs to it. "+" is ⇧; on a Japanese keyboard and ⇧= on an
    /// American one; a fixed table had no + at all, so ⌘+ did nothing.
    static func key(for character: String, on layout: TISInputSource? = nil, type: UInt32 = UInt32(LMGetKbdType())) -> (CGKeyCode, shift: Bool)? {
        let source = layout ?? TISCopyCurrentASCIICapableKeyboardLayoutInputSource().takeRetainedValue()
        guard let raw = TISGetInputSourceProperty(source, kTISPropertyUnicodeKeyLayoutData) else { return nil }
        let data = Unmanaged<CFData>.fromOpaque(raw).takeUnretainedValue() as Data
        return data.withUnsafeBytes { bytes in
            let keys = bytes.bindMemory(to: UCKeyboardLayout.self).baseAddress!
            for shift in [false, true] {
                for code in Self.typewriter {
                    var dead: UInt32 = 0, length = 0, units = [UniChar](repeating: 0, count: 4)
                    let status = UCKeyTranslate(keys, code, UInt16(kUCKeyActionDown), shift ? UInt32(shiftKey >> 8) : 0, type,
                                                OptionBits(kUCKeyTranslateNoDeadKeysMask), &dead, 4, &length, &units)
                    if status == noErr, length > 0, String(decoding: units.prefix(length), as: UTF16.self) == character { return (code, shift) }
                }
            }
            return nil
        }
    }
}

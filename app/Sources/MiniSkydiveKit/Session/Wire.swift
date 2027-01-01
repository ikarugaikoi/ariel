import CoreGraphics
import Foundation

/// One step for the mouse or the keyboard, as api/remote.py and api/dictation.py send it. Places are points of the whole desk.
public struct Command: Equatable, Sendable {
    public enum Action: Equatable, Sendable {
        case click(CGPoint, right: Bool = false, times: Int = 1)
        case drag(from: CGPoint, to: CGPoint)
        case scroll(CGPoint, dx: Int32, dy: Int32)
        case type(String)
        /// Takes back so many characters before the caret, then types: a dictated draft that turned out differently.
        case retype(back: Int, String)
        case press([String])
    }

    public let action: Action
    /// Only while this program has the keyboard: dictated words must not land in another window.
    public let onlyIn: String?

    /// The program whose field the brain has looked at. macOS names the one in front, also when a panel of Companion's has the keyboard.
    public let lookedAt: String?

    public init(_ action: Action, onlyIn: String? = nil, lookedAt: String? = nil) {
        (self.action, self.onlyIn, self.lookedAt) = (action, onlyIn, lookedAt)
    }

    init?(_ item: [String: Any]) {
        func number(_ key: String) -> Double? { (item[key] as? NSNumber)?.doubleValue }
        func place(_ x: String, _ y: String) -> CGPoint? {
            guard let x = number(x), let y = number(y) else { return nil }
            return CGPoint(x: x, y: y)
        }
        let at = place("x", "y"), text = item["text"] as? String
        let action: Action? = switch item["do"] as? String {
        case "click": at.map { .click($0) }
        case "double_click": at.map { .click($0, times: 2) }
        case "right_click": at.map { .click($0, right: true) }
        case "drag": place("x1", "y1").flatMap { from in place("x2", "y2").map { .drag(from: from, to: $0) } }
        case "scroll": at.map { .scroll($0, dx: Int32(clamping: Int(number("dx") ?? 0)), dy: Int32(clamping: Int(number("dy") ?? 0))) }
        case "type": text.map { .type($0) }
        case "retype": text.flatMap { text in (item["back"] as? Int).flatMap { (0...600).contains($0) ? .retype(back: $0, text) : nil } }
        case "press": (item["keys"] as? [String]).flatMap { $0.isEmpty ? nil : .press($0) }
        default: nil
        }
        guard let action else { return nil }
        self.init(action, onlyIn: item["only_in"] as? String, lookedAt: item["app"] as? String)
    }

    /// Where the pointer goes, for the user to see.
    var place: CGPoint? {
        switch action {
        case .click(let at, _, _), .drag(let at, _), .scroll(let at, _, _): at
        case .type, .retype, .press: nil
        }
    }

    var clicks: Bool {
        switch action {
        case .click, .drag: true
        case .scroll, .type, .retype, .press: false
        }
    }
}

/// What the user gets to see of what the brain says, and of the connection itself.
public enum SessionEvent: Equatable, Sendable {
    case connection(ConnectionStatus, String?)
    case working(Bool)
    case live(Bool)
    case hears(Bool)
    case level(Float)
    /// "" takes away what stands there: it was not the user.
    case transcript(String, final: Bool)
    case reply(String, asksForOK: Bool)
    /// The program the dictated words go into, nil when the dictation is over.
    case dictation(String?)
    case speechModel(String)
    case releaseKeyboard
    case task(TaskRecord)
    case pointer(CGPoint)
    /// Right before a click of Ariel's goes out: whatever of Ariel lies in its way has to let it through.
    case click(CGPoint)
    case display(CGDirectDisplayID)
    case trouble(code: String, String)

    /// nil: not for the user, or not known.
    init?(_ type: String, _ d: [String: Any]) {
        let text = d["text"] as? String ?? ""
        switch type {
        case "computer.label.updated": self = .working(d["label"] as? String == "Working")
        case "live.state": self = .live(d["on"] as? Bool == true)
        case "live.activity": self = .hears(d["active"] as? Bool == true)
        case "live.transcript": self = .transcript(text, final: d["final"] as? Bool != false)
        case "say" where !text.isEmpty: self = .reply(text, asksForOK: d["ask"] as? Bool == true)
        case "dictation.state": self = .dictation(d["on"] as? Bool == true ? d["name"] as? String ?? "" : nil)
        case "asr.selected":
            guard let id = d["profile"] as? String, !id.isEmpty else { return nil }
            self = .speechModel(id)
        case "focus.release": self = .releaseKeyboard
        case "cursor.move":
            guard let x = d["x"] as? NSNumber, let y = d["y"] as? NSNumber else { return nil }
            self = .pointer(CGPoint(x: x.doubleValue, y: y.doubleValue))
        case "task.updated":
            guard let id = d["task_id"] as? String else { return nil }
            self = .task(TaskRecord(id: id, title: d["title"] as? String ?? "", state: d["state"] as? String ?? "active", notes: d["notes"] as? [String] ?? []))
        case "error": self = .trouble(code: d["code"] as? String ?? "", d["message"] as? String ?? "")
        default: return nil
        }
    }
}

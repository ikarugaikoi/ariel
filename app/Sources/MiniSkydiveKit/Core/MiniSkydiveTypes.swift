// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import Foundation

public enum MiniSkydiveConstants {
    /// The brain runs on this Mac, also when the model that thinks for it is elsewhere. Tests have another one: this is the user's.
    public internal(set) static var brain = URL(string: "http://127.0.0.1:8790")!
    /// On every event Ariel makes, so that it is not taken for the user's own hand. `OURS` in actions/mac.py has it too.
    public static let syntheticEventTag: Int64 = 0x05C7_D1FE
    public static let escapeKeyCode: UInt16 = 53
}

public enum ConnectionStatus: String, Equatable, Sendable {
    case offline
    case connecting
    case connected
    case unreachable
}

public struct TaskRecord: Identifiable, Equatable, Sendable {
    public let id: String
    public let title: String
    public var state: String // "active" | "done" | "stopped"
    public let notes: [String]

    public var isActive: Bool { state == "active" }
}

public struct LiveBubble: Equatable, Sendable {
    public let id = UUID()
    public let text: String
    public let isTranscript: Bool
    public let isFinal: Bool
    public let usesScreenCaption: Bool
    public let asksForOK: Bool

    public init(text: String, isTranscript: Bool = false, isFinal: Bool = true, usesScreenCaption: Bool = false, asksForOK: Bool = false) {
        self.text = text
        self.isTranscript = isTranscript
        self.isFinal = isFinal
        self.usesScreenCaption = usesScreenCaption
        self.asksForOK = asksForOK
    }

    /// What is being said right now, still growing.
    public var isDraft: Bool { isTranscript && !isFinal }

    /// How long it stays, in seconds. Every bubble has an end: a draft used to wait for the finished sentence, and
    /// that never came when listening was switched off, stopped or cut off in the middle of it.
    public var life: Double {
        if isDraft { return 6 }  // starts again with each new word
        if isTranscript { return 3 }
        return asksForOK ? 60 : min(20, 3 + Double(text.count) * 0.12)
    }
}

// MARK: - Drawing

public enum InkTool: Sendable { case pen, marker }

/// The colours of the toolbar, in the order they follow each other.
public enum InkColor: UInt32, CaseIterable, Sendable {
    case coral = 0xFF685C, amber = 0xFFD451, sky = 0x45B8FF, mint = 0x43DCA4, violet = 0xAC8BFF, white = 0xFFFFFF, ink = 0x162235

    var color: NSColor { NSColor(hex: rawValue) }
    var next: InkColor {
        let all = Self.allCases
        return all[(all.firstIndex(of: self)! + 1) % all.count]
    }
}

public extension NSColor {
    convenience init(hex: UInt32, alpha: CGFloat = 1.0) {
        let r = CGFloat((hex >> 16) & 0xFF) / 255.0
        let g = CGFloat((hex >> 8) & 0xFF) / 255.0
        let b = CGFloat(hex & 0xFF) / 255.0
        self.init(srgbRed: r, green: g, blue: b, alpha: alpha)
    }
}

// MARK: - Pictures and sound on the wire

public enum MediaPacket {
    public enum Kind: UInt8 { case picture = 1, sound = 2 }

    /// ">BdI" as Python reads it: what it is, when, its number; then the JPEG or the 24 kHz mono PCM16.
    public static func encode(_ kind: Kind, at seconds: Double, number: UInt32, _ payload: Data) -> Data {
        var out = Data(capacity: 13 + payload.count)
        out.append(kind.rawValue)
        withUnsafeBytes(of: seconds.bitPattern.bigEndian) { out.append(contentsOf: $0) }
        withUnsafeBytes(of: number.bigEndian) { out.append(contentsOf: $0) }
        out.append(payload)
        return out
    }
}

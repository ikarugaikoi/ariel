import Carbon.HIToolbox
import CoreGraphics
import Foundation
import Testing
@testable import MiniSkydiveKit

/// The events are looked at and never sent out: nothing here moves the user's mouse.
@Suite("The mouse and the keyboard")
struct HandsTests {
    final class Sent: @unchecked Sendable {
        private let lock = NSLock()
        private var all: [CGEvent] = []
        var after: ((Int) -> Void)?
        func add(_ event: CGEvent) {
            let n = lock.withLock { all.append(event.copy()!); return all.count }
            after?(n)
        }
        var events: [CGEvent] { lock.withLock { all } }
        var kinds: [CGEventType] { events.map(\.type) }
        var words: String {
            events.filter { $0.type == .keyDown }.map { event in
                var n = 0, units = [UniChar](repeating: 0, count: 64)
                event.keyboardGetUnicodeString(maxStringLength: 64, actualStringLength: &n, unicodeString: &units)
                return String(decoding: units.prefix(n), as: UTF16.self)
            }.joined()
        }
    }

    private func perform(_ action: Command.Action, _ sent: Sent, _ hands: QuartzActionExecutor? = nil, obstacle: @escaping (Command) -> String? = { _ in nil }) async -> String? {
        let hands = hands ?? QuartzActionExecutor(post: sent.add, obstacle: obstacle)
        return await withCheckedContinuation { done in DispatchQueue.main.async { hands.perform(Command(action)) { done.resume(returning: $0) } } }
    }

    @Test("Every event carries Ariel's mark and no key the user may be holding")
    func marks() async {
        let sent = Sent()
        #expect(await perform(.click(CGPoint(x: -300, y: 40), times: 2), sent) == nil)
        #expect(sent.kinds == [.mouseMoved, .leftMouseDown, .leftMouseUp, .leftMouseDown, .leftMouseUp])
        #expect(sent.events.map { $0.getIntegerValueField(.mouseEventClickState) }.suffix(2) == [2, 2])
        #expect(await perform(.click(.zero, right: true), sent) == nil)
        #expect(sent.kinds.suffix(2) == [.rightMouseDown, .rightMouseUp])
        #expect(await perform(.scroll(CGPoint(x: 5, y: 5), dx: 80, dy: 400), sent) == nil)
        #expect(await perform(.retype(back: 2, "好"), sent) == nil)
        #expect(sent.events.allSatisfy { $0.getIntegerValueField(.eventSourceUserData) == MiniSkydiveConstants.syntheticEventTag })
        #expect(sent.events.allSatisfy { $0.flags.intersection([.maskCommand, .maskControl, .maskAlternate, .maskShift]).isEmpty })
        #expect(sent.events[0].location == CGPoint(x: -300, y: 40))  // a display to the left of the main one
        let wheel = sent.events.first { $0.type == .scrollWheel }!
        #expect(wheel.getIntegerValueField(.scrollWheelEventPointDeltaAxis1) == -400)  // for macOS up is positive, for the brain down
        #expect(wheel.getIntegerValueField(.scrollWheelEventPointDeltaAxis2) == -80)
        #expect(wheel.flags.isEmpty)  // a key the user holds down is not part of it
        #expect(sent.events.suffix(6).filter { $0.type == .keyDown }.map { $0.getIntegerValueField(.keyboardEventKeycode) } == [51, 51, 38])
    }

    @Test("Typed text comes with no modifier and not with the A key, or fn+A gives the keyboard to the Dock")
    func typedTextIsNoShortcut() throws {
        let words = "暂时不需要，abc 😀"
        for down in [true, false] {
            let ev = try #require(QuartzActionExecutor.textEvent(Array(words.utf16), down: down))
            #expect(ev.flags.intersection([.maskSecondaryFn, .maskCommand, .maskControl, .maskAlternate, .maskShift]).isEmpty)
            #expect(ev.getIntegerValueField(.keyboardEventKeycode) == 38)
            var n = 0, got = [UniChar](repeating: 0, count: 40)
            ev.keyboardGetUnicodeString(maxStringLength: 40, actualStringLength: &n, unicodeString: &got)
            #expect(String(decoding: got.prefix(n), as: UTF16.self) == words)
        }
    }

    @Test("A long text is never cut inside a character", arguments: [
        "今天天气真好我们去公园吧一二三😀四五六", String(repeating: "好", count: 15) + "😀😀", String(repeating: "👨‍👩‍👧‍👦", count: 5), "が" + String(repeating: "か\u{3099}", count: 20),
        "a" + String(repeating: "\u{301}", count: 40), "一\r\n二\n", "",
    ])
    func pieces(text: String) async {
        let pieces = QuartzActionExecutor.pieces(of: text)
        #expect(pieces.flatMap { $0 } == Array(text.utf16))
        for piece in pieces {
            #expect(!piece.isEmpty && piece.count <= 16)
            #expect(!UTF16.isTrailSurrogate(piece.first!) && !UTF16.isLeadSurrogate(piece.last!))
        }
        let sent = Sent()
        #expect(await perform(.type(text), sent) == nil && sent.words == text)
    }

    @Test("Stopped, a long text ends where it is, and a drag lets go of the button")
    func stop() async {
        for (action, at) in [(Command.Action.type(String(repeating: "很长的一段话。", count: 40)), 6), (.retype(back: 300, "x"), 9), (.drag(from: .zero, to: CGPoint(x: 160, y: 0)), 6)] {
            let sent = Sent()
            let hands = QuartzActionExecutor(post: sent.add)
            sent.after = { if $0 == at { hands.stop() } }
            #expect(await perform(action, sent, hands) == "stopped")
            #expect(sent.events.count <= at + 2)
            if case .drag = action {
                #expect(sent.kinds.last == .leftMouseUp && sent.events.last!.location.x < 160)
            }
            sent.after = nil
            #expect(await perform(.press(["enter"]), sent, hands) == nil)  // what is asked for afterwards is done
        }
    }

    @Test("Dictated words stop at once when the user goes to another window")
    func elsewhere() async {
        let sent = Sent()
        #expect(await perform(.type(String(repeating: "一二三四", count: 20)), sent) { _ in sent.events.count >= 4 ? "front_changed" : nil } == "front_changed")
        #expect(sent.words.count == 32)
        #expect(await perform(.type("x"), Sent()) { _ in "password_field" } == "password_field")
    }

    @Test("Keys: ⌘+ too, which used to reach the app as ⌘ alone")
    @MainActor func chords() throws {
        #expect(Chord(["cmd", "shift", "t"]) == Chord(code: 17, flags: [.maskCommand, .maskShift]))
        #expect(Chord(["enter"]) == Chord(code: 36) && Chord(["cmd", "up"]) == Chord(code: 126, flags: .maskCommand) && Chord(["f17"]) == Chord(code: 64))
        #expect(Chord(["cmd"]) == nil && Chord(["cmd", "nonsense"]) == nil && Chord([]) == nil)
        let plus = try #require(Chord(["cmd", "+"]))
        #expect(plus.flags.contains(.maskCommand) && plus.code < 95)
        // On this keyboard the letters and digits are where they always were.
        let before: [(String, CGKeyCode)] = [("a", 0), ("s", 1), ("d", 2), ("c", 8), ("v", 9), ("z", 6), ("w", 13), ("q", 12), ("f", 3), ("n", 45), ("m", 46), ("1", 18), ("5", 23), ("0", 29), (",", 43), (".", 47), ("/", 44)]
        for (name, code) in before { #expect(Chord([name]) == Chord(code: code), "\(name)") }
    }

    @Test("Where a sign is depends on the keyboard")
    @MainActor func layouts() throws {
        let all = TISCreateInputSourceList([kTISPropertyInputSourceID: "com.apple.keylayout.US"] as CFDictionary, true).takeRetainedValue() as! [TISInputSource]
        let us = try #require(all.first)
        let american = try #require(Chord.key(for: "+", on: us, type: 40)), japanese = try #require(Chord.key(for: "+", on: us, type: 42))
        #expect(american == (24, true) && japanese == (41, true))
        #expect(try #require(Chord.key(for: "=", on: us, type: 40)) == (24, false))
        #expect(Chord.key(for: "好", on: us, type: 40) == nil)
    }
}

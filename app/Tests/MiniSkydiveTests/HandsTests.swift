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

    @Test("The veil lies there from before the first key to after the last, also when it was called off in the middle")
    func veiled() async {
        let sent = Sent()
        var log: [String] = [], gone = false
        let hands = QuartzActionExecutor(post: { sent.add($0); if gone, sent.events.count > 20 { log.append("gone") } }, obstacle: { _ in log.last == "gone" ? "front_changed" : nil },
                                         soften: { app, back, text in log.append("\(app) \(back) \(text) \(sent.events.count)"); return { log.append("lifted \(sent.events.count) \($0)") } })
        func write(_ action: Command.Action) async -> String? {
            await withCheckedContinuation { done in DispatchQueue.main.async { hands.perform(Command(action, onlyIn: "codex")) { done.resume(returning: $0) } } }
        }
        #expect(await write(.retype(back: 0, "去")) == nil && log == ["codex 0 去 0", "lifted 2 true"])
        #expect(await write(.retype(back: 2, "去")) == nil && log.suffix(2) == ["codex 2 去 2", "lifted 8 true"])
        gone = true
        #expect(await write(.retype(back: 30, "去")) == "front_changed" && log.last?.hasPrefix("lifted") == true && log.last?.hasSuffix("false") == true)
        gone = false
        let before = log.count
        #expect(await write(.type("去")) == nil && log.count == before)  // not for what Ariel writes herself
    }

    @Test("The new words are found where the picture has changed, and only swept in where nothing was")
    func whereItChanged() {
        let old = [UInt8](repeating: 48, count: 40 * 4 * 20)
        func look(_ new: [UInt8]) -> CGRect? { old.withUnsafeBytes { a in new.withUnsafeBytes { FieldWatch.difference(a.baseAddress!, $0.baseAddress!, row: 160, wide: 30, high: 20) } } }
        var new = old
        #expect(look(new) == nil)
        for (x, y) in [(12, 4), (20, 8)] { new[y * 160 + x * 4 + 1] = 200 }
        new[4 * 160 + 35 * 4 + 1] = 200  // beside the field
        new[6 * 160 + 2 * 4 + 1] = 51    // the same to the eye
        #expect(look(new) == CGRect(x: 12, y: 4, width: 9, height: 5))
        func inked(_ now: [UInt8]) -> Int { now.withUnsafeBytes { FieldWatch.inked($0.baseAddress!, row: 160, wide: 30, high: 20) } }
        #expect(inked(old) == 0 && inked(new) == 2)
        #expect(FieldVeil.plain("去\u{a0}公园 \n\n") == "去 公园 " && FieldVeil.plain("\n") == "")
    }

    @Test("The veil waits for the corrected words, but not when the field was sent in the middle of it", arguments: [
        ("今天去公圆散", true), ("今天去公", true), ("今天去公园", true), ("今天去公园散步", false), ("今天去公园散步吧\u{a0}", false), ("", false), ("今天", false), ("你好", false),
    ])
    func patience(now: String, waits: Bool) { #expect(FieldVeil.stillTyping(now, "今天去公圆散步", 3, "园散步") == waits) }

    @Test("Also at the beginning of a line and when everything is replaced", arguments: [
        ("记：\n今", "记：\n今天", true), ("记：\n", "记：\n今天", true), ("记：", "记：\n今天", true), ("记：\n明天", "记：\n今天", false), ("", "今天", true), ("明", "今天", true), ("明天", "今天", false), ("别的", "今天", false),
    ])
    func patienceAtTheStart(now: String, was: String, waits: Bool) { #expect(FieldVeil.stillTyping(now, was, 2, "明天") == waits) }

    @Test("A word comes up briskly, a long piece is stroked, and in between there is no jump")
    func manner() {
        let (word, piece) = (FieldVeil.manner(letters: 2), FieldVeil.manner(letters: 14))
        #expect(word.cover == 0.45 && word.pace == 700 && piece.cover == 0.65 && piece.pace == 465)
        let covers = (1...16).map { FieldVeil.manner(letters: Double($0)).cover }
        #expect(zip(covers, covers.dropFirst()).allSatisfy { $0 <= $1 && $1 - $0 < 0.05 })
    }

    @Test("Two covers for the same words are one too many; the next word and the line below have their own")
    func oneCover() {
        let piece = CGRect(x: 10, y: 50, width: 170, height: 31)
        #expect(FieldVeil.within(piece, piece) && FieldVeil.within(CGRect(x: 52, y: 51, width: 128, height: 30), piece))
        #expect(!FieldVeil.within(CGRect(x: 182, y: 50, width: 40, height: 31), piece) && !FieldVeil.within(CGRect(x: 10, y: 24, width: 40, height: 31), piece))
        #expect(!FieldVeil.within(CGRect(x: 60, y: 24, width: 40, height: 31), CGRect(x: 10, y: 24, width: 700, height: 57)))  // one that goes over two lines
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

    @Test("An arrow says what a real one says: macOS knows ⌃→ only as ⌃ + fn + →")
    @MainActor func arrows() async {
        let sent = Sent()
        #expect(await perform(.press(["ctrl", "right"]), sent) == nil)
        #expect(sent.events.count == 2 && sent.events.allSatisfy { $0.flags.isSuperset(of: [.maskControl, .maskSecondaryFn, .maskNumericPad]) })
        let letter = Sent()
        #expect(await perform(.press(["cmd", "a"]), letter) == nil)  // fn + A would go to the Dock
        #expect(letter.events.allSatisfy { !$0.flags.contains(.maskSecondaryFn) })
        #expect(Chord.marks(of: 105) == .maskSecondaryFn && Chord.marks(of: 36) == [] && Chord.marks(of: 49) == [])
    }

    @Test("The menu opens under the icon that was clicked, whatever macOS says of its place")
    func menuPlace() {
        let main = (frame: CGRect(x: 0, y: 0, width: 1920, height: 1080), visible: CGRect(x: 0, y: 70, width: 1920, height: 980))
        func at(_ button: CGRect, _ x: CGFloat, _ y: CGFloat, _ screen: (frame: CGRect, visible: CGRect)?) -> CGPoint { MenuPlace.below(button: button, mouse: CGPoint(x: x, y: y), screen: screen, bar: 24) }
        let here = CGRect(x: 1200, y: 1050, width: 30, height: 30), elsewhere = CGRect(x: 2500, y: 1328, width: 30, height: 30)
        #expect(at(here, 1210, 1065, main) == CGPoint(x: 1200, y: 1048))
        #expect(at(elsewhere, 1210, 1065, main) == CGPoint(x: 1200, y: 1048))  // told of the one on the other display
        #expect(at(elsewhere, 1210, 1080, (main.frame, main.frame)) == CGPoint(x: 1200, y: 1054))  // in full screen, at the very edge
        #expect(at(here, 600, 400, main) == CGPoint(x: 1200, y: 1048) && at(here, 600, 400, nil) == CGPoint(x: 1200, y: 1048))  // pressed without the mouse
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

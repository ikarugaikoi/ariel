import AppKit
import Foundation
import SwiftUI
import Testing
@testable import MiniSkydiveApp
@testable import MiniSkydiveKit

/// What the ball, Esc and the menu do with what the brain says. Nothing is put on the screen.
@Suite("The ball", .serialized)
@MainActor struct BallTests {
    init() {
        if ProcessInfo.processInfo.environment["ARIEL_TEST_BRAIN"] == nil { MiniSkydiveConstants.brain = URL(string: "http://127.0.0.1:9")! }  // nobody there
    }

    private func connected() async throws -> (MiniSkydiveViewModel, FakeBrain) {
        let brain = try await FakeBrain(), vm = MiniSkydiveViewModel(session: .harmless(brain.url))
        vm.session.connect(live: true, control: true, includeOwnWindows: false)
        #expect(await brain.hears("session.create") != nil)
        brain.say("session.created")
        #expect(await brain.hears("live.start") != nil)
        return (vm, brain)
    }

    private func soon(_ so: () -> Bool) async -> Bool {
        for _ in 0..<200 {
            if so() { return true }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        return false
    }

    private func task(_ id: String, _ state: String) -> [String: Any] { ["task_id": id, "title": "放首歌", "state": state, "notes": [String]()] }

    @Test("Esc calls a question off although nothing runs any more; without a question it leaves the brain alone")
    func escape() async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        vm.escape(twice: false)
        brain.say("say", ["text": "要付 3000 吗？", "ask": true])
        #expect(await soon { vm.bubble?.asksForOK == true })
        #expect(brain.all("computer.input.nack").isEmpty && !vm.busy)
        vm.escape(twice: false)
        #expect(await brain.hears("computer.input.nack")?["scope"] as? String == "user" && vm.bubble == nil)
        vm.escape(twice: false)
        vm.escape(twice: true)
        #expect(await soon { brain.all("computer.input.nack").count == 2 })
        #expect(brain.all("computer.input.nack").last?["scope"] as? String == "escape" && !vm.liveEnabled)
    }

    @Test("A click on 可以 is an answer in words, and the question is gone")
    func answer() async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        brain.say("say", ["text": "要付 3000 吗？", "ask": true])
        #expect(await soon { vm.bubble?.asksForOK == true })
        vm.answer("可以")
        #expect(await brain.hears("input.text.append")?["text"] as? String == "可以" && vm.bubble == nil)
    }

    @Test("A question is gone wherever the brain forgets it: mute, a lost connection, dictation, another request, control off", arguments: ["mute", "lost", "dictation", "task", "control"])
    func questionForgotten(by what: String) async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        #expect(await soon { vm.connection == .connected })
        brain.say("say", ["text": "要付 3000 吗？", "ask": true])
        #expect(await soon { vm.bubble?.asksForOK == true })
        switch what {
        case "mute": vm.toggleLive()
        case "lost": brain.hangUp()
        case "control":
            vm.driveMode = false
            vm.driveMode = true
            UserDefaults.standard.removeObject(forKey: "ms.driveMode")
        case "task": brain.say("task.updated", task("s1_2", "active"))
        default:
            brain.say("say", ["text": "好，不动。"])  // answered already; what counts is the Esc below
            vm.toggleDictation(id: "com.example.app", name: "Example")
            brain.say("dictation.state", ["on": true, "name": "Example"])
            #expect(await soon { vm.dictatingInto != nil })
            vm.escape(twice: false)  // meant for the program that is dictated into: the dictation goes on
            try await Task.sleep(nanoseconds: 100_000_000)
            #expect(brain.all("computer.input.nack").isEmpty)
        }
        #expect(await soon { vm.bubble?.asksForOK != true })
    }

    @Test("Paused with Esc Esc while nobody is there: the next connection begins muted")
    func pausedAlone() async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        brain.hangUp()
        #expect(await soon { vm.connection == .unreachable })
        vm.escape(twice: true)
        #expect(await brain.hears("session.create", on: 1) != nil)
        brain.say("session.created", on: 1)
        #expect(await brain.hears("live.stop", on: 1) != nil)
        #expect(!brain.types(on: 1).contains("live.start") && !vm.liveEnabled && vm.session.micCapture.isMuted)
    }

    @Test("Dictation ended while the next connection is being made is over, and the key works again")
    func dictationEndedMeanwhile() async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        #expect(await soon { vm.connection == .connected })
        vm.toggleDictation(id: "com.example.app", name: "Example")
        brain.say("dictation.state", ["on": true, "name": "Example"])
        #expect(await soon { vm.dictatingInto == "Example" })
        brain.hangUp()
        #expect(await brain.hears("session.create", on: 1) != nil)
        vm.toggleDictation(id: "com.example.app", name: "Example")  // off: the brain says nothing to it, there was none on this connection
        brain.say("session.created", on: 1)
        #expect(await soon { vm.dictatingInto == nil })
        vm.toggleDictation(id: "com.example.app", name: "Example")
        #expect(await soon { brain.all("dictation.set", on: 1).last?["on"] as? Bool == true })
    }

    @Test("What was going on when the connection was lost is not shown as going on for ever")
    func lost() async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        brain.say("computer.label.updated", ["label": "Working"])
        brain.say("task.updated", task("s1_1", "active"))
        brain.say("live.transcript", ["text": "然后", "final": false])
        #expect(await soon { vm.busy && vm.activeTask != nil && vm.bubble?.isDraft == true })
        brain.hangUp()
        #expect(await soon { vm.connection == .unreachable })
        #expect(!vm.busy && vm.tasks.map(\.state) == ["stopped"] && vm.bubble == nil)
        #expect(await brain.hears("session.create", on: 1) != nil)
        brain.say("session.created", on: 1)
        brain.say("task.updated", task("s2_1", "done"), on: 1)
        #expect(await soon { vm.tasks.map(\.id) == ["s2_1", "s1_1"] })  // the old one is still in the history
        vm.rerun(vm.tasks[1])
        #expect(await brain.hears("input.text.append", on: 1)?["text"] as? String == "放首歌")
    }

    @Test("Listening only for a dictation ends with the key, not a second later when the last words are written")
    func mutedAtOnce() async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        #expect(await soon { vm.connection == .connected })
        vm.toggleLive()
        #expect(await brain.hears("live.stop") != nil)
        vm.toggleDictation(id: "com.example.app", name: "Example")
        brain.say("dictation.state", ["on": true, "name": "Example"])
        #expect(await soon { vm.dictatingInto == "Example" })
        vm.toggleDictation(id: "com.example.app", name: "Example")
        #expect(!vm.liveEnabled && vm.session.micCapture.isMuted && vm.dictatingInto == "Example")  // still being written
        #expect(await soon { brain.all("live.stop").count == 2 && brain.all("dictation.set").last?["on"] as? Bool == false })
        brain.say("dictation.state", ["on": false, "name": "Example"])
        #expect(await soon { vm.dictatingInto == nil } && !vm.liveEnabled)
    }

    @Test("Listening only for a dictation ends with the dictation")
    func onlyForDictation() async throws {
        let (vm, brain) = try await connected()
        defer { vm.session.disconnect() }
        vm.toggleLive()
        #expect(await brain.hears("live.stop") != nil && !vm.liveEnabled)
        #expect(await soon { vm.connection == .connected })
        vm.hotkeys.onDictationNear?("com.example.app")  // the user goes into it: its fields are woken before the key
        #expect(await soon { brain.all("dictation.near").contains { $0["app"] as? String == "com.example.app" } })
        vm.toggleDictation(id: "com.example.app", name: "Example")
        #expect(await brain.hears("dictation.set")?["app"] as? String == "com.example.app" && vm.liveEnabled)
        brain.say("dictation.state", ["on": true, "name": "Example"])
        #expect(await soon { vm.dictatingInto == "Example" })
        brain.hangUp()  // and the user is not in that program
        #expect(await brain.hears("session.create", on: 1) != nil)
        brain.say("session.created", on: 1)
        #expect(await brain.hears("live.stop", on: 1) != nil && !vm.liveEnabled && vm.dictatingInto == nil)
        #expect(!brain.types(on: 1).contains("live.start"))
    }

    @Test("Every state of the ball can be drawn")
    func pictures() throws {
        let given = ProcessInfo.processInfo.environment["ARIEL_PREVIEWS"].map { URL(fileURLWithPath: $0) }
        let folder = given ?? FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { if given == nil { try? FileManager.default.removeItem(at: folder) } }
        BallPreviews.render(to: folder)
        for name in ["cursor", "light", "dark"] {
            let picture = try #require(NSImage(contentsOf: folder.appendingPathComponent(name + ".png")))
            #expect(picture.size.width >= 700, "\(name)")
        }
    }
}

/// A long answer ended in "…", and the wheel did nothing.
@Suite("A long answer", .serialized)
@MainActor struct LongAnswerTests {
    private func shown(_ text: String) -> (host: NSHostingView<BallView>, scroll: NSScrollView?, state: BallState) {
        let vm = MiniSkydiveViewModel(), state = BallState()
        vm.connection = .connected
        (vm.hasScreenPermission, vm.hasAccessibilityPermission, vm.hasMicPermission, vm.liveEnabled) = (true, true, true, true)
        (state.opensLeft, state.opensDown) = (true, true)
        vm.bubble = LiveBubble(text: text)
        let host = NSHostingView(rootView: BallView(vm: vm, state: state, actions: .init()))
        host.sizingOptions = []
        host.frame = NSRect(origin: .zero, size: BallPlacement.canvas)
        let window = NSWindow(contentRect: host.frame, styleMask: .borderless, backing: .buffered, defer: false)  // never on the screen
        window.isReleasedWhenClosed = false
        window.contentView = host
        for _ in 0..<6 { host.layoutSubtreeIfNeeded(); RunLoop.main.run(until: Date().addingTimeInterval(0.03)) }
        func find(_ v: NSView) -> NSScrollView? { v as? NSScrollView ?? v.subviews.lazy.compactMap(find).first }
        return (host, find(host), state)
    }

    @Test("Can be scrolled to its end") func scrolls() throws {
        let text = String(repeating: "The real averages are 494, 487 and 433 ms, about 471 ms overall. ", count: 12)
        let (host, scroll, state) = shown(text)
        let view = try #require(scroll), inside = try #require(view.documentView)
        #expect(inside.frame.height > view.contentSize.height + 50)
        #expect(abs(view.contentSize.height - BallPlacement.mostText) <= 1)
        let area = try #require(state.hotAreas["bubble"])  // here the pointer reaches it
        #expect(CGRect(origin: .zero, size: BallPlacement.canvas).insetBy(dx: -1, dy: -1).contains(area))
        #expect(!area.intersects(state.hotAreas["bar"] ?? .zero))
        if let folder = ProcessInfo.processInfo.environment["PICTURES"], let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) {
            host.cacheDisplay(in: host.bounds, to: rep)
            try rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: folder + "/long.png"))
        }
    }

    @Test("A short one lets clicks through as before") func short() {
        let (_, scroll, state) = shown("好了。")
        #expect(scroll == nil)
        #expect(state.hotAreas["bubble"] == nil)
    }
}

import CoreGraphics
import Foundation
import Network
import Testing
@testable import MiniSkydiveKit

@Suite("What the brain and the app say to each other")
struct WireTests {
    @Test("Steps as api/remote.py sends them")
    func commands() {
        func action(_ item: [String: Any]) -> Command.Action? { Command(item)?.action }
        #expect(action(["do": "click", "x": 735.5, "y": -478]) == .click(CGPoint(x: 735.5, y: -478)))
        #expect(action(["do": "double_click", "x": 1, "y": 2]) == .click(CGPoint(x: 1, y: 2), times: 2))
        #expect(action(["do": "right_click", "x": 1, "y": 2]) == .click(CGPoint(x: 1, y: 2), right: true))
        #expect(action(["do": "drag", "x1": 1, "y1": 2, "x2": 3, "y2": 4]) == .drag(from: CGPoint(x: 1, y: 2), to: CGPoint(x: 3, y: 4)))
        #expect(action(["do": "scroll", "x": 1, "y": 2, "dx": 0, "dy": -20000]) == .scroll(CGPoint(x: 1, y: 2), dx: 0, dy: -20000))
        #expect(action(["do": "type", "text": "说 \"好\""]) == .type("说 \"好\""))
        #expect(action(["do": "press", "keys": ["cmd", "+"]]) == .press(["cmd", "+"]))
        #expect(Command(["do": "retype", "back": 3, "text": "", "only_in": "com.openai.codex"]) == Command(.retype(back: 3, ""), onlyIn: "com.openai.codex"))
        for bad: [String: Any] in [["do": "click", "x": 1], ["do": "press", "keys": [String]()], ["do": "retype", "back": 9999, "text": ""], ["do": "retype", "back": -1, "text": ""], ["do": "fly"], [:]] {
            #expect(Command(bad) == nil, "\(bad)")
        }
    }

    @Test("What the user gets to see")
    func events() {
        #expect(SessionEvent("asr.selected", ["profile": "whisper-small"]) == .speechModel("whisper-small"))
        #expect(SessionEvent("asr.selected", [:]) == nil)
        #expect(SessionEvent("say", ["text": "要付吗？", "ask": true]) == .reply("要付吗？", asksForOK: true))
        #expect(SessionEvent("say", ["text": ""]) == nil)
        #expect(SessionEvent("live.transcript", ["role": "user", "text": "打开", "final": false]) == .transcript("打开", final: false))
        #expect(SessionEvent("dictation.state", ["on": true, "name": "Codex"]) == .dictation("Codex") && SessionEvent("dictation.state", ["on": false, "name": "Codex"]) == .dictation(nil))
        #expect(SessionEvent("computer.label.updated", ["label": "Working", "detail": "Action"]) == .working(true) && SessionEvent("computer.label.updated", ["label": "Listening"]) == .working(false))
        #expect(SessionEvent("cursor.move", ["x": 2000.5, "y": -30, "verb": "click"]) == .pointer(CGPoint(x: 2000.5, y: -30)))
        #expect(SessionEvent("task.updated", ["task_id": "s_1_1", "title": "放歌", "state": "stopped", "notes": ["好"], "outcome": "x"]) == .task(TaskRecord(id: "s_1_1", title: "放歌", state: "stopped", notes: ["好"])))
        #expect(SessionEvent("something.new", [:]) == nil)
    }

    @Test("A packet is what it is, when, and its number, as Python unpacks it")
    func packet() {
        let packet = MediaPacket.encode(.sound, at: 1.5, number: 258, Data([9, 8]))
        #expect(Array(packet) == [2, 0x3F, 0xF8, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 9, 8])
    }
}

/// A brain that only says what the test tells it to.
final class FakeBrain: @unchecked Sendable {
    private let listener: NWListener
    private let lock = NSLock()
    private var lines: [NWConnection] = []
    private var heard: [[(String, [String: Any])]] = []

    init() async throws {
        let options = NWParameters.tcp
        options.defaultProtocolStack.applicationProtocols.insert(NWProtocolWebSocket.Options(), at: 0)
        options.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: .any)
        listener = try NWListener(using: options)
        listener.newConnectionHandler = { [weak self] line in
            guard let self else { return }
            let n = self.lock.withLock { self.lines.append(line); self.heard.append([]); return self.lines.count - 1 }
            line.start(queue: .global())
            self.listen(line, n)
        }
        await withCheckedContinuation { up in
            listener.stateUpdateHandler = { if case .ready = $0 { up.resume() } }
            listener.start(queue: .global())
        }
    }

    deinit { listener.cancel() }

    var url: URL { URL(string: "http://127.0.0.1:\(listener.port!.rawValue)")! }

    private func listen(_ line: NWConnection, _ n: Int) {
        line.receiveMessage { [weak self] data, _, _, error in
            guard let self, error == nil, let data else { return }
            if let message = try? JSONSerialization.jsonObject(with: data) as? [String: Any], let type = message["type"] as? String {
                self.lock.withLock { self.heard[n].append((type, message["data"] as? [String: Any] ?? [:])) }
            }
            self.listen(line, n)
        }
    }

    func say(_ type: String, _ data: [String: Any] = [:], on n: Int = 0) {
        let text = SkydiveSessionClient.message(type, data)!
        let context = NWConnection.ContentContext(identifier: type, metadata: [NWProtocolWebSocket.Metadata(opcode: .text)])
        lock.withLock { lines[n] }.send(content: Data(text.utf8), contentContext: context, completion: .idempotent)
    }

    func hangUp(_ n: Int = 0) { lock.withLock { lines[n] }.cancel() }

    func all(_ type: String, on n: Int = 0) -> [[String: Any]] { lock.withLock { n < heard.count ? heard[n].filter { $0.0 == type }.map(\.1) : [] } }

    func types(on n: Int) -> [String] { lock.withLock { n < heard.count ? heard[n].map(\.0) : [] } }

    /// The first of this kind; nil after three seconds.
    func hears(_ type: String, on n: Int = 0) async -> [String: Any]? {
        for _ in 0..<300 {
            if let first = all(type, on: n).first { return first }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        return nil
    }
}

extension SkydiveSessionClient {
    /// No microphone, no picture of the screen, and events that go nowhere.
    static func harmless(_ brain: URL, _ sent: HandsTests.Sent = .init()) -> SkydiveSessionClient {
        .init(hands: QuartzActionExecutor(post: sent.add), screen: ScreenCaptureEngine(forReal: false), mic: MicCaptureEngine(defaultInputDeviceAvailable: { false }), brain: brain)
    }
}

@Suite("The connection", .serialized)
@MainActor struct ConnectionTests {
    private final class Seen { var events: [SessionEvent] = [] }

    private func connect(control: Bool = true, live: Bool = true) async throws -> (SkydiveSessionClient, FakeBrain, HandsTests.Sent, Seen) {
        let brain = try await FakeBrain(), sent = HandsTests.Sent(), seen = Seen()
        let client = SkydiveSessionClient.harmless(brain.url, sent)
        client.onEvent = { seen.events.append($0) }
        client.connect(live: live, control: control, includeOwnWindows: false)
        #expect(await brain.hears("session.create")?["mode"] as? String == (control ? "drive" : "dry-run"))
        brain.say("session.created", ["session": "s"])
        #expect(await brain.hears(live ? "live.start" : "live.stop") != nil)
        #expect(seen.events.contains(.connection(.connected, nil)))
        return (client, brain, sent, seen)
    }

    private func command(_ id: String, _ step: [String: Any]) -> [String: Any] { ["cmds": [step.merging(["cmd_id": id]) { $1 }]] }

    @Test("A step is done and answered; what the app cannot do is answered as well")
    func steps() async throws {
        let (client, brain, sent, seen) = try await connect()
        defer { client.disconnect() }
        brain.say("computer.commands", command("a", ["do": "click", "x": 10, "y": 20]))
        let done = try #require(await brain.hears("computer.command.results")?["results"] as? [[String: Any]])
        #expect(done[0]["cmd_id"] as? String == "a" && done[0]["ok"] as? Bool == true && sent.kinds == [.mouseMoved, .leftMouseDown, .leftMouseUp])
        #expect(seen.events.contains(.click(CGPoint(x: 10, y: 20))))  // before it: the ball makes way
        brain.say("computer.commands", command("b", ["do": "fly"]))
        brain.say("computer.commands", command("c", ["do": "press", "keys": ["nonsense"]]))
        for _ in 0..<100 where brain.all("computer.command.results").count < 3 { try await Task.sleep(nanoseconds: 10_000_000) }
        let rest = brain.all("computer.command.results").dropFirst().compactMap { ($0["results"] as? [[String: Any]])?.first }
        #expect(rest.map { $0["cmd_id"] as? String } == ["b", "c"] && rest.allSatisfy { $0["ok"] as? Bool == false && !($0["error"] as? String ?? "").isEmpty })
    }

    @Test("Control switched off: nothing is done from that moment, the brain is told, and a new connection knows")
    func controlOff() async throws {
        let (client, brain, sent, _) = try await connect()
        defer { client.disconnect() }
        sent.after = { n in if n == 4 { DispatchQueue.main.async { client.setControl(false) } } }
        brain.say("computer.commands", command("long", ["do": "type", "text": String(repeating: "一二三四", count: 60)]))
        #expect(await brain.hears("control.set")?["on"] as? Bool == false)
        let end = try #require(await brain.hears("computer.command.results")?["results"] as? [[String: Any]])
        #expect(end[0]["ok"] as? Bool == false && sent.words.count < 100)
        let before = sent.events.count
        brain.say("computer.commands", command("late", ["do": "click", "x": 1, "y": 1]))
        for _ in 0..<100 where brain.all("computer.command.results").count < 2 { try await Task.sleep(nanoseconds: 10_000_000) }
        #expect(sent.events.count == before && brain.all("computer.command.results").count == 2)
        brain.hangUp()
        #expect(await brain.hears("session.create", on: 1)?["mode"] as? String == "dry-run")
        brain.say("session.created", on: 1)
        client.setControl(true)
        #expect(await brain.hears("control.set", on: 1)?["on"] as? Bool == true)
    }

    @Test("What was begun for a lost connection ends with it, and is not answered on the next one")
    func oldConnection() async throws {
        let (client, brain, sent, seen) = try await connect()
        defer { client.disconnect() }
        sent.after = { n in
            guard n == 4 else { return }
            brain.hangUp()
            usleep(1_200_000)  // the step hangs until the next connection is there
        }
        brain.say("computer.commands", command("1", ["do": "type", "text": String(repeating: "一二三四", count: 300)]))
        #expect(await brain.hears("session.create", on: 1) != nil)
        brain.say("session.created", on: 1)
        #expect(await brain.hears("live.start", on: 1) != nil)
        try await Task.sleep(nanoseconds: 900_000_000)
        #expect(sent.events.count <= 6)
        #expect(brain.all("computer.command.results", on: 1).isEmpty)
        #expect(seen.events.contains { if case .connection(.unreachable, _) = $0 { true } else { false } })
    }

    @Test("A task that was stopped stops its step too")
    func stoppedTask() async throws {
        let (client, brain, sent, _) = try await connect()
        defer { client.disconnect() }
        sent.after = { n in if n == 4 { brain.say("task.updated", ["task_id": "t", "title": "写", "state": "stopped"]) } }
        brain.say("computer.commands", command("1", ["do": "type", "text": String(repeating: "一二三四", count: 100)]))
        let end = try #require(await brain.hears("computer.command.results")?["results"] as? [[String: Any]])
        #expect(end[0]["ok"] as? Bool == false && sent.words.count < 300)
    }

    @Test("Dictation goes on after a lost connection, before the microphone does: the words must not reach Ariel as a request")
    func dictationGoesOn() async throws {
        let (client, brain, _, _) = try await connect()
        defer { client.disconnect() }
        let here = try #require(KeyboardOwner.current())
        client.setDictation(into: (here, "X"))
        #expect(await brain.hears("dictation.set")?["app"] as? String == here)
        brain.hangUp()
        #expect(await brain.hears("session.create", on: 1) != nil)
        brain.say("session.created", on: 1)
        #expect(await brain.hears("live.start", on: 1) != nil)
        guard KeyboardOwner.current() == here else { return }  // whoever sits at this Mac went to another program meanwhile: then it must not go on
        #expect(brain.types(on: 1).filter { ["dictation.set", "live.start"].contains($0) } == ["dictation.set", "live.start"])
    }

    @Test("It does not go on when the user is somewhere else by now, or when it was over")
    func dictationIsOver() async throws {
        for over in [false, true] {
            let (client, brain, _, seen) = try await connect()
            client.setDictation(into: ("no.such.app", "X"))
            #expect(await brain.hears("dictation.set") != nil)
            if over {
                brain.say("dictation.state", ["on": false, "name": "X"])
                for _ in 0..<100 where !seen.events.contains(.dictation(nil)) { try await Task.sleep(nanoseconds: 10_000_000) }
            }
            brain.hangUp()
            #expect(await brain.hears("session.create", on: 1) != nil)
            brain.say("session.created", on: 1)
            #expect(await brain.hears("live.start", on: 1) != nil)
            #expect(!brain.types(on: 1).contains("dictation.set") && seen.events.contains(.dictation(nil)))
            client.disconnect()
        }
    }

    @Test("Whether Ariel hears herself is said as it is")
    func echo() async throws {
        let (client, brain, _, _) = try await connect()
        defer { client.disconnect() }
        #expect(await brain.hears("session.create")?["capabilities"] as? [String] == ["virtual_cursor"])  // not promised before it is known
        client.micCapture.onHearsItself?(true)
        #expect(await brain.hears("mic.state")?["hears_itself"] as? Bool == true)
    }

    @Test("A picture that cannot be had is said to be missing, not waited for")
    func noPicture() async throws {
        let (client, brain, _, _) = try await connect(live: false)
        defer { client.disconnect() }
        brain.say("media.frame.request", ["request_id": "fr_1"])
        let answer = try #require(await brain.hears("media.frame.result"))
        #expect(answer["request_id"] as? String == "fr_1" && answer["ok"] as? Bool == false)
    }
}

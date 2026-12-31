import CoreGraphics
import Foundation
import Testing
@testable import MiniSkydiveApp
@testable import MiniSkydiveKit

/// Both sides as they are, so that neither is only tested against what the other is thought to say. `with_brain.py` starts the brain
/// (with a made-up model and ear) and checks its half; without it these are skipped.
@Suite("With the real brain", .serialized, .enabled(if: ProcessInfo.processInfo.environment["ARIEL_TEST_BRAIN"] != nil))
@MainActor struct RealBrainTests {
    init() { MiniSkydiveConstants.brain = URL(string: ProcessInfo.processInfo.environment["ARIEL_TEST_BRAIN"]!)! }

    @Test func settings() async throws {
        let before = try #require(await BrainAPI.settings())
        #expect(before.llm.isSame(as: .qwen) && before.virtualCursor && before.capture.maxEdge == 1920 && !before.tts.enabled)
        #expect(try await BrainAPI.change(.init(virtualCursor: false)).virtualCursor == false)
        var tts = before.tts
        (tts.enabled, tts.voice) = (true, "zh-CN")
        let spoken = try await BrainAPI.change(.init(tts: tts, virtualCursor: true))
        #expect(spoken.tts.enabled && spoken.tts.voice == "zh-CN" && spoken.virtualCursor && spoken.llm == before.llm && spoken.asr == before.asr)
        var other = BrainSettings.LLM(dialect: "openai", baseUrl: "https://openrouter.ai/api/v1", model: "x/y")
        other.apiKey = "sk-made-up"
        let away = try await BrainAPI.change(.init(llm: other, tts: before.tts))
        #expect(away.llm.isSame(as: other) && away.llm.hasApiKey == true)
        #expect(try await BrainAPI.change(.init(llm: .haiku)).llm.hasApiKey == false)  // the key went nowhere else
        #expect(try await BrainAPI.change(.init(llm: other)).llm.hasApiKey == true)
        other.apiKey = ""
        #expect(try await BrainAPI.change(.init(llm: other)).llm.hasApiKey == false)
        #expect(try await BrainAPI.change(.init(llm: before.llm)).llm.isSame(as: .qwen))
        #expect(await BrainAPI.speechModels().map(\.id).contains("sensevoice-small"))
        #expect(await BrainAPI.isUp())
    }

    @Test func whatIsBeingTypedStays() async throws {
        let vm = MiniSkydiveViewModel(session: .harmless(MiniSkydiveConstants.brain))
        await vm.sync()
        #expect(vm.applied != nil && vm.draft == vm.applied && vm.models.first?.isSame(as: .qwen) == true && vm.models.count == 2)
        vm.draft.tts.voice = "ja-JP"
        await vm.sync()  // it connects again, or the menu is opened
        #expect(vm.draft.tts.voice == "ja-JP" && vm.applied?.tts.voice == "")
        vm.save()
        for _ in 0..<300 where vm.saved == nil { try await Task.sleep(nanoseconds: 10_000_000) }
        #expect(vm.saved?.ok == true && vm.applied?.tts.voice == "ja-JP" && vm.draft == vm.applied)
        #expect(BrainSettings.environment()["SKYDIVE_TTS_VOICE"] == "ja-JP")
        for key in ["ms.saved.ttsVoice", "ms.ownModel", "ms.otherModel"] { UserDefaults.standard.removeObject(forKey: key) }
        _ = try await BrainAPI.change(.init(llm: .init(dialect: "openai", baseUrl: "https://openrouter.ai/api/v1", model: "x/y"), tts: .init()))
        await vm.sync()
        #expect(vm.models.map { vm.title(of: $0) } == ["本地：千问 4（不联网，不花钱）", "API：Y（联网，按量收费）"])
        vm.rename(vm.models[1], to: "歪")
        #expect(vm.title(of: vm.models[1]) == "API：歪（联网，按量收费）" && vm.name(of: .haiku) == "Haiku 5.5")
        vm.rename(vm.models[1], to: "")
        _ = try await BrainAPI.change(.init(llm: .qwen))
        await vm.sync()
        #expect(vm.models[0].isSame(as: .qwen) && vm.models[1].model == "x/y")  // the last one stays there to be chosen
        for key in ["ms.ownModel", "ms.otherModel", "ms.modelNames"] { UserDefaults.standard.removeObject(forKey: key) }
    }

    @Test func session() async throws {
        let sent = HandsTests.Sent()
        let client = SkydiveSessionClient.harmless(MiniSkydiveConstants.brain, sent)
        var events: [SessionEvent] = [], told: [String] = []
        client.onEvent = { event in
            events.append(event)
            guard case .reply(let text, let ask) = event else { return }
            told.append(text)
            switch text {  // the brain's half of the test asks for these
            case "关掉控制": client.setControl(false)
            case "打开控制": client.setControl(true)
            case "听写": client.setDictation(into: ("com.example.app", "Example"))
            case "听写完了": client.setDictation(into: nil)
            case "打字": client.sendText("放首歌")
            case "闭麦": client.setLive(false)
            case "停": client.stopTask()
            case "可以吗？": #expect(ask)
            default: break
            }
        }
        client.connect(live: true, control: true, includeOwnWindows: false)
        for _ in 0..<1500 where told.last != "完" { try await Task.sleep(nanoseconds: 10_000_000) }
        client.disconnect()
        #expect(told.last == "完")
        #expect(sent.kinds.prefix(3) == [.mouseMoved, .leftMouseDown, .leftMouseUp] && sent.events[0].location == CGPoint(x: 1000, y: -500))
        #expect(events.contains(.click(CGPoint(x: 1000, y: -500))) && events.contains(.pointer(CGPoint(x: 1000, y: -500))))
        #expect(events.contains(.live(true)) && events.contains(.live(false)) && events.contains(.dictation("Example")) && events.contains(.dictation(nil)))
        #expect(events.contains { if case .task(let task) = $0 { task.title == "放首歌" && task.isActive } else { false } })
        #expect(events.contains { if case .task(let task) = $0 { task.title == "放首歌" && !task.isActive } else { false } })
        #expect(events.contains(.working(true)))
    }
}

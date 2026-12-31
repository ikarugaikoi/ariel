import Foundation
import Testing
@testable import MiniSkydiveKit

@Suite("Settings")
struct SettingsTests {
    /// As api/server.py answers.
    private static let answer = """
    {"virtual_cursor": false, "llm": {"dialect": "qwen4", "base_url": "http://127.0.0.1:8000/v1", "model": "Qwen4-35B-A3B-GSQ-RCO-IQ3_S", "has_api_key": true}, \
    "asr": {"mode": "local", "local_profile": "sensevoice-small", "endpoint": "https://api.siliconflow.cn/v1/audio/transcriptions", "model": "FunAudioLLM/SenseVoiceSmall", "has_api_key": false}, \
    "tts": {"enabled": false, "mode": "native", "endpoint": "", "model": "", "voice": "", "rate": 1.0, "has_api_key": false}, \
    "capture": {"max_edge": 1920, "jpeg_quality": 80, "display_target": "auto"}}
    """
    private func settings() throws -> BrainSettings { try BrainSettings.decoder.decode(BrainSettings.self, from: Data(Self.answer.utf8)) }
    private func json(_ change: BrainSettings.Change) throws -> [String: Any] {
        try JSONSerialization.jsonObject(with: BrainSettings.encoder.encode(change)) as! [String: Any]
    }

    @Test("The answer of the brain is read, and only what changes is sent back, under the brain's names")
    func wire() throws {
        let now = try settings()
        #expect(now.llm.isSame(as: .qwen) && now.llm.hasApiKey == true && !now.virtualCursor && now.capture.maxEdge == 1920 && now.tts.rate == 1)
        let one = try json(.init(virtualCursor: true))
        #expect(one.count == 1 && one["virtual_cursor"] as? Bool == true)
        var llm = now.llm
        #expect((try json(.init(llm: llm))["llm"] as? [String: Any])?["api_key"] == nil)  // nothing said about the key: it stays
        llm.apiKey = ""
        let sent = try #require(try json(.init(llm: llm))["llm"] as? [String: Any])
        #expect(sent["base_url"] as? String == "http://127.0.0.1:8000/v1" && sent["api_key"] as? String == "")
    }

    @Test("What is switched off stays off after a restart, and what the user has not touched is left to config.toml")
    func kept() throws {
        let name = "ariel.test.\(UUID().uuidString)", defaults = try #require(UserDefaults(suiteName: name))
        defer { defaults.removePersistentDomain(forName: name) }
        #expect(BrainSettings.environment(from: defaults).isEmpty)
        var before = try settings()
        (before.tts.enabled, before.virtualCursor) = (true, true)
        var now = before
        (now.tts.enabled, now.virtualCursor, now.capture.displayTarget) = (false, false, "id:5")
        now.keep(changedFrom: before, in: defaults)
        #expect(BrainSettings.environment(from: defaults) == ["SKYDIVE_TTS_ENABLED": "0", "SKYDIVE_VIRTUAL_CURSOR": "0", "SKYDIVE_DISPLAY_TARGET": "id:5"])
        before.keep(changedFrom: now, in: defaults)
        #expect(BrainSettings.environment(from: defaults) == ["SKYDIVE_TTS_ENABLED": "1", "SKYDIVE_VIRTUAL_CURSOR": "1", "SKYDIVE_DISPLAY_TARGET": "auto"])
    }

    @Test("The model that thinks is written into config.toml itself, and nothing else in it changes")
    func configFile() throws {
        let file = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("../../../config.toml")
        let text = try String(contentsOf: file, encoding: .utf8)
        #expect(ConfigFile.llm(in: text).isSame(as: .qwen) || ConfigFile.llm(in: text).isClaude)
        let haiku = try #require(ConfigFile.text(text, with: .haiku))
        #expect(ConfigFile.llm(in: haiku).isSame(as: .haiku))
        let changed = zip(text.split(separator: "\n"), haiku.split(separator: "\n")).filter { $0 != $1 }
        #expect(changed.count == 3 && text.split(separator: "\n").count == haiku.split(separator: "\n").count)
        #expect(ConfigFile.text(haiku, with: ConfigFile.llm(in: text)) == text)  // comments and all
        #expect(ConfigFile.text(text, with: .init(dialect: "openai", baseUrl: "http://x/\"\nmodel", model: "m")) == nil)
        #expect(ConfigFile.text("[asr]\nmodel = \"a\"\n", with: .haiku) == nil)
        #expect(ConfigFile.llm(in: "[tts]\nmodel = \"tts-1\"\n[llm]\nmodel = \"m\"\n").model == "m")
    }

    @Test("The menu says what is in use and where it is: the same Qwen at home is not on this Mac")
    func names() {
        for (model, name) in ["Qwen4-35B-A3B-GSQ-RCO-IQ3_S": "千问 4", "claude-haiku-5-5": "Haiku 5.5", "claude-sonnet-4-5-20250929": "Sonnet 4.5", "deepseek-v4-0813": "DeepSeek V4", "DeepSeek-V4-Flash": "DeepSeek V4 Flash",
                              "openai/gpt-4o-mini": "GPT 4o Mini", "gpt-6.1-terra": "GPT 6.1 Terra", "gpt-oss-120b": "GPT OSS", "gemini-4-neon-high": "Gemini 4 Neon High", "Glimmer-1.5-27B-INT4": "Glimmer 1.5",
                              "Qwen3.8-Flash-Next-IQ3_S": "千问 3.8 Flash Next", "/Volumes/x/Mistral-5-Nano-oQ4e": "Mistral 5 Nano", "kimi-k3-0905-preview": "Kimi K3", "35B": "35B", "": "？"] {
            #expect(BrainSettings.LLM(model: model).name == name)
        }
        #expect(BrainSettings.LLM.qwen.isOwn && !BrainSettings.LLM.haiku.isOwn && !BrainSettings.LLM(dialect: "claude", baseUrl: "http://127.0.0.1:1", model: "m").isOwn)
        var home = BrainSettings.LLM.qwen
        home.baseUrl = "http://studio.tail1234.ts.net:8000/v1"
        #expect(!home.isOwn && !home.isSame(as: .qwen))
        home.own = true  // the brain knows that it is the user's
        #expect(home.isOwn && !home.isHere)
    }

    @Test("The user's own commands: what is written by hand is read, and what is written here can be read there")
    func commands() {
        let text = "# 自己写的\n把 Windows 电脑开机 = wakewin -f\n  关机（先问） = ssh pc 'a=1'\n没有命令 =\n没有等号\n"
        var mine = MyCommands(text)
        #expect(mine.rows == [.init(does: "把 Windows 电脑开机", line: "wakewin -f"), .init(does: "关机", line: "ssh pc 'a=1'", asks: true)] && mine.problem == nil)
        #expect(mine.text == "# 自己写的\n把 Windows 电脑开机 = wakewin -f\n关机（先问） = ssh pc 'a=1'\n" && MyCommands(mine.text) == mine)
        let direct = MyCommands("开灯（直接）=a\n关灯 (直接) (先问) = b\n")
        #expect(direct.rows == [.init(does: "开灯", line: "a", direct: true), .init(does: "关灯", line: "b", asks: true)] && MyCommands(direct.text) == MyCommands(MyCommands(direct.text).text))
        var new = MyCommands("")
        new.rows = [.init(does: " a ", line: "b "), .init()]
        let saved = MyCommands(new.text)
        #expect(saved != new && MyCommands(saved.text) == saved)  // what is kept after saving is what the file says
        mine.rows.append(.init())
        #expect(mine.problem == nil && MyCommands(mine.text).rows.count == 2)  // an empty one does no harm
        mine.rows[2].does = "a=b"
        #expect(mine.problem == "“a=b”还没写命令")
        mine.rows[2].line = "x\ny"
        #expect(MyCommands(mine.text).rows.last == .init(does: "a＝b", line: "x y"))
        mine.rows[2].does = "关机"
        #expect(mine.problem == "有两条写的是同一件事" && MyCommands("").text.hasPrefix("# 干什么 = 命令") && MyCommands("").rows.isEmpty)
    }

    @Test("An app starts the brain of the folder it was built from, or none")
    func home() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let record = folder.appendingPathComponent("local-brain.json")
        try Data(#"{"root": "/a/ariel", "python": "/a/python"}"#.utf8).write(to: record)
        let there = ["/a/python", "/a/ariel/config.toml", "/a/ariel/src/skydive_agent/cli.py"]
        #expect(BrainLauncher.Home(record: record, exists: there.contains) == .init(python: "/a/python", root: "/a/ariel"))
        for gone in there { #expect(BrainLauncher.Home(record: record) { $0 != gone && there.contains($0) } == nil) }
        #expect(BrainLauncher.Home(record: folder.appendingPathComponent("none.json")) { _ in true } == nil)
    }

    @Test func presetsAreFoundByNameModelAndAddress() {
        #expect(HTTPVisionPreset.matching("  ").count == HTTPVisionPreset.all.count)
        #expect(HTTPVisionPreset.matching("GOOGLE flash").map(\.id) == ["gemini"])
        #expect(HTTPVisionPreset.matching("openrouter.ai").map(\.id) == ["openrouter"])
        #expect(HTTPVisionPreset.matching("no-matching-provider").isEmpty)
    }
}

import Foundation

/// What the brain answers at /v1/config, and takes there. Only the parts that are given change.
public struct BrainSettings: Decodable, Equatable, Sendable {
    /// `apiKey` is only ever sent: nil leaves the key as it is, "" clears it. What comes back says whether there is one.
    public struct LLM: Codable, Equatable, Sendable {
        public var dialect = "", baseUrl = "", model = ""
        public var hasApiKey: Bool? = false, apiKey: String?, own: Bool?
        public init(dialect: String = "", baseUrl: String = "", model: String = "") {
            (self.dialect, self.baseUrl, self.model) = (dialect, baseUrl, model)
        }

        /// What scripts/switch_brain.sh switches between, too.
        public static let qwen = LLM(dialect: "qwen4", baseUrl: "http://127.0.0.1:8000/v1", model: "Qwen4-35B-A3B-GSQ-RCO-IQ3_S")
        public static let haiku = LLM(dialect: "claude", baseUrl: "https://api.anthropic.com", model: "claude-haiku-5-5")

        public func isSame(as other: LLM) -> Bool { (dialect, baseUrl, model) == (other.dialect, other.baseUrl, other.model) }
        public var isClaude: Bool { dialect == "claude" }
        /// Goes by the address: the same Qwen at home is not on this Mac when this is the laptop.
        public var isHere: Bool { ["127.0.0.1", "localhost", "::1"].contains(URL(string: baseUrl)?.host ?? "") }

        /// On this Mac, or the user's own at home, as the brain says; a model of somebody else's costs money.
        public var isOwn: Bool { own ?? (isHere && !isClaude) }

        /// Read from the front as far as the first word that is a size, a kind of file or a date: "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" is
        /// 千问 4, "deepseek-v4-0813" DeepSeek V4, "claude-haiku-5-5" Haiku 5.5. The user can give it another name in the settings.
        public var name: String {
            let technical = #/(?i)(e?\d+(\.\d+)?[bm]|[ae]\d+(\.\d+)?b|[iuo]?q\d.*|(fp|bf|int|nf|nvfp|uint)\d.*|\d+bits?|gguf|mlx|awq|gptq|gsq|\d{4,})/#
            let file = model.split(separator: "/").last.map(String.init) ?? model
            var words = file.split { "-_ :".contains($0) }.map(String.init)
            if let end = words.firstIndex(where: { $0.wholeMatch(of: technical) != nil }), end > 0 { words.removeSubrange(end...) }
            if words.count > 1, words[0].lowercased() == "claude" { words.removeFirst() }
            var out: [String] = []
            for word in words {
                let number = word.allSatisfy { $0.isNumber || $0 == "." }
                if number, let last = out.last, last.allSatisfy({ $0.isNumber || $0 == "." }) { out[out.count - 1] = "\(last).\(word)"; continue }
                guard let m = word.wholeMatch(of: #/([A-Za-z]+)(\d[\d.]*)?/#) else { out.append(word); continue }
                let known = Self.spelled[m.1.lowercased()]
                let first = known ?? (word == word.lowercased() ? m.1.prefix(1).uppercased() + m.1.dropFirst() : String(m.1))
                out += known != nil && m.2 != nil ? [first, String(m.2!)] : [first + (m.2 ?? "")]
            }
            let short = out.joined(separator: " ")
            return short.isEmpty ? "？" : String(short.prefix(28))
        }
        private static let spelled = ["qwen": "千问", "deepseek": "DeepSeek", "gpt": "GPT", "oss": "OSS", "glm": "GLM", "minimax": "MiniMax", "ista": "ISTA"]
    }
    public struct ASR: Codable, Equatable, Sendable {
        public var mode = "local", localProfile = "sensevoice-small", endpoint = "", model = ""
        public var hasApiKey: Bool? = false, apiKey: String?
    }
    public struct TTS: Codable, Equatable, Sendable {
        public var enabled = false, mode = "native", endpoint = "", model = "", voice = "", rate = 1.0
        public var hasApiKey: Bool? = false, apiKey: String?
    }
    public struct Capture: Codable, Equatable, Sendable {
        public var maxEdge = 1920, jpegQuality = 80, displayTarget = "auto"
    }
    public struct Change: Encodable, Sendable {
        public var llm: LLM?, asr: ASR?, tts: TTS?, capture: Capture?, virtualCursor: Bool?
        public init(llm: LLM? = nil, asr: ASR? = nil, tts: TTS? = nil, capture: Capture? = nil, virtualCursor: Bool? = nil) {
            (self.llm, self.asr, self.tts, self.capture, self.virtualCursor) = (llm, asr, tts, capture, virtualCursor)
        }
    }

    public var llm = LLM(), asr = ASR(), tts = TTS(), capture = Capture(), virtualCursor = true
    public init() {}

    // MARK: Kept for the next start

    /// Under which name a setting is kept in UserDefaults, and under which the brain reads it when it starts (config.py). The model
    /// that thinks is not among them: it stands in config.toml, where scripts/switch_brain.sh changes it too, and in one place only.
    private static let kept: [(key: String, env: String, value: @Sendable (BrainSettings) -> any Equatable & Sendable)] = [
        ("ms.saved.asrMode", "SKYDIVE_ASR_MODE", { $0.asr.mode }), ("ms.saved.asrLocalProfile", "SKYDIVE_ASR_PROFILE", { $0.asr.localProfile }),
        ("ms.saved.asrEndpoint", "SKYDIVE_ASR_URL", { $0.asr.endpoint }), ("ms.saved.asrModel", "SKYDIVE_ASR_MODEL", { $0.asr.model }),
        ("ms.saved.ttsEnabled", "SKYDIVE_TTS_ENABLED", { $0.tts.enabled }), ("ms.saved.ttsMode", "SKYDIVE_TTS_MODE", { $0.tts.mode }),
        ("ms.saved.ttsEndpoint", "SKYDIVE_TTS_URL", { $0.tts.endpoint }), ("ms.saved.ttsModel", "SKYDIVE_TTS_MODEL", { $0.tts.model }),
        ("ms.saved.ttsVoice", "SKYDIVE_TTS_VOICE", { $0.tts.voice }), ("ms.saved.displayTarget", "SKYDIVE_DISPLAY_TARGET", { $0.capture.displayTarget }),
        ("ms.virtualCursor", "SKYDIVE_VIRTUAL_CURSOR", { $0.virtualCursor }),
    ]

    /// Only what the user has changed, so that config.toml goes on counting for the rest.
    public func keep(changedFrom before: BrainSettings, in defaults: UserDefaults = .standard) {
        for one in Self.kept where "\(one.value(self))" != "\(one.value(before))" { defaults.set(one.value(self), forKey: one.key) }
    }

    /// Off is passed on like on: what was switched off came back with the next start when config.toml had it on.
    public static func environment(from defaults: UserDefaults = .standard) -> [String: String] {
        var env: [String: String] = [:]
        for one in kept {
            if one.value(BrainSettings()) is Bool {
                if defaults.object(forKey: one.key) != nil { env[one.env] = defaults.bool(forKey: one.key) ? "1" : "0" }
            } else if let text = defaults.string(forKey: one.key), !text.isEmpty {
                env[one.env] = text
            }
        }
        return env
    }

    // MARK: The wire

    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()
    static let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.keyEncodingStrategy = .convertToSnakeCase
        return e
    }()
}

/// The three lines of config.toml that name the model that thinks.
public enum ConfigFile {
    public static func llm(in text: String) -> BrainSettings.LLM {
        let found = Dictionary(values(in: text).map { ($0.key, String(text[$0.value])) }) { first, _ in first }
        return .init(dialect: found["dialect"] ?? "", baseUrl: found["base_url"] ?? "", model: found["model"] ?? "")
    }

    /// nil: one of them is not there, or cannot be written that way.
    public static func text(_ text: String, with llm: BrainSettings.LLM) -> String? {
        let wanted = ["dialect": llm.dialect, "base_url": llm.baseUrl, "model": llm.model]
        let places = values(in: text).filter { wanted[$0.key] != nil }
        guard Set(places.map(\.key)).count == wanted.count, wanted.values.allSatisfy({ !$0.isEmpty && !$0.contains { "\"\\\n".contains($0) } }) else { return nil }
        var out = text
        for place in places.reversed() { out.replaceSubrange(place.value, with: wanted[place.key]!) }
        return out
    }

    /// `key = "value"` in [llm], and where the value stands.
    private static func values(in text: String) -> [(key: String, value: Range<String.Index>)] {
        var here = false, found: [(String, Range<String.Index>)] = []
        for line in text.split(separator: "\n") {
            if line.hasPrefix("[") { here = line.hasPrefix("[llm]"); continue }
            if here, let m = line.firstMatch(of: #/^(\w+)\s*=\s*"([^"]*)"/#) { found.append((String(m.1), m.2.startIndex..<m.2.endIndex)) }
        }
        return found
    }
}

public struct SpeechModel: Decodable, Identifiable, Equatable, Sendable {
    public let id: String, title: String, approxMb: Int, installed: Bool, downloading: Bool
}

/// The brain's own little API on this Mac (api/server.py).
public enum BrainAPI {
    public static func settings() async -> BrainSettings? { try? await ask("v1/config") }

    public static func change(_ change: BrainSettings.Change) async throws -> BrainSettings {
        try await ask("v1/config", with: BrainSettings.encoder.encode(change))
    }

    public static func speechModels(use id: String? = nil) async -> [SpeechModel] {
        struct Answer: Decodable { let localProfiles: [SpeechModel] }
        let answer: Answer? = if let id { try? await ask("v1/asr/models/select", with: JSONEncoder().encode(["profile": id])) } else { try? await ask("v1/asr/models") }
        return answer?.localProfiles ?? []
    }

    static func isUp() async -> Bool {
        var request = URLRequest(url: MiniSkydiveConstants.brain.appendingPathComponent("health"))
        request.timeoutInterval = 1.5
        return ((try? await URLSession.shared.data(for: request))?.1 as? HTTPURLResponse)?.statusCode == 200
    }

    private static func ask<Answer: Decodable>(_ path: String, with body: Data? = nil) async throws -> Answer {
        var request = URLRequest(url: MiniSkydiveConstants.brain.appendingPathComponent(path))
        request.timeoutInterval = body == nil ? 3 : 6
        if let body {
            request.httpMethod = "POST"
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let (data, response) = try await URLSession.shared.data(for: request)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else {
            throw NSError(domain: "Ariel", code: 1, userInfo: [NSLocalizedDescriptionKey: String(decoding: data.prefix(200), as: UTF8.self)])
        }
        return try BrainSettings.decoder.decode(Answer.self, from: data)
    }
}

// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import Foundation

/// Services that speak as OpenAI does, to fill in their address and a model.
public struct HTTPVisionPreset: Identifiable {
    public let id: String
    public let name: String
    public let baseURL: String
    public let model: String

    public static let all: [Self] = [
        .init(id: "openai", name: "OpenAI", baseURL: "https://api.openai.com/v1", model: "gpt-4o-mini"),
        .init(id: "gemini", name: "Google Gemini", baseURL: "https://generativelanguage.googleapis.com/v1beta/openai", model: "gemini-2.5-flash"),
        .init(id: "openrouter", name: "OpenRouter", baseURL: "https://openrouter.ai/api/v1", model: "openai/gpt-4o-mini"),
    ]

    public static func matching(_ query: String) -> [Self] {
        let words = query.split(whereSeparator: { $0.isWhitespace })
        return all.filter { preset in
            words.allSatisfy { word in
                [preset.id, preset.name, preset.model, preset.baseURL]
                    .contains { $0.localizedCaseInsensitiveContains(String(word)) }
            }
        }
    }
}

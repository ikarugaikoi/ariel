import Foundation

/// The user's own commands, my_commands.txt beside config.toml: "what it does = command", one in a line. The brain reads it again
/// when it changes (actions/commands.py).
public struct MyCommands: Equatable, Sendable {
    public struct Row: Identifiable, Equatable, Sendable {
        public let id = UUID()
        public var does = "", line = "", asks = false, direct = false
        public init(does: String = "", line: String = "", asks: Bool = false, direct: Bool = false) { (self.does, self.line, self.asks, self.direct) = (does, line, asks, direct) }
        public static func == (a: Row, b: Row) -> Bool { (a.does, a.line, a.asks, a.direct) == (b.does, b.line, b.asks, b.direct) }
        var isEmpty: Bool { does.trimmingCharacters(in: .whitespaces).isEmpty && line.trimmingCharacters(in: .whitespaces).isEmpty }
    }
    public var rows: [Row] = []
    private var notes: [String] = []  // lines that begin with #: they stay, at the top

    public init(_ text: String = "") {
        for row in text.split(whereSeparator: \.isNewline).map(String.init) {
            if row.trimmingCharacters(in: .whitespaces).hasPrefix("#") { notes.append(row); continue }
            guard let sign = row.firstIndex(of: "=") else { continue }
            var does = row[..<sign].trimmingCharacters(in: .whitespaces)
            let line = row[row.index(after: sign)...].trimmingCharacters(in: .whitespaces)
            var marks = ""
            while let mark = does.firstMatch(of: #/[（(]\s*(先问我?|直接)\s*[）)]$/#) {
                marks += mark.1
                does = does[..<mark.range.lowerBound].trimmingCharacters(in: .whitespaces)
            }
            if !does.isEmpty, !line.isEmpty { rows.append(Row(does: does, line: line, asks: marks.contains("先问"), direct: marks.contains("直接") && !marks.contains("先问"))) }
        }
    }

    public var text: String {
        let one = { (s: String) in s.split(whereSeparator: \.isNewline).joined(separator: " ").trimmingCharacters(in: .whitespaces) }
        let head = notes.isEmpty ? ["# 干什么 = 命令。一行一条，改完马上生效。写清楚是做什么的就行，不用把各种说法都列出来。", "# 要先问你一声的，在“干什么”后面加上（先问）。说得跟这里一样就不问模型、马上执行的，加上（直接）。"] : notes
        return (head + rows.filter { !$0.isEmpty }.map { "\(one($0.does).replacingOccurrences(of: "=", with: "＝"))\($0.asks ? "（先问）" : $0.direct ? "（直接）" : "") = \(one($0.line))" }).joined(separator: "\n") + "\n"
    }

    /// What is wrong with it, for the user; nil: it can be saved.
    public var problem: String? {
        let full = rows.filter { !$0.isEmpty }, names = full.map { $0.does.trimmingCharacters(in: .whitespaces) }
        if let half = full.first(where: { $0.does.trimmingCharacters(in: .whitespaces).isEmpty || $0.line.trimmingCharacters(in: .whitespaces).isEmpty }) {
            return half.line.trimmingCharacters(in: .whitespaces).isEmpty ? "“\(half.does)”还没写命令" : "有一条还没写是做什么的"
        }
        return Set(names).count == names.count ? nil : "有两条写的是同一件事"
    }

    private static var file: URL? { BrainLauncher.Home.here.map { URL(fileURLWithPath: $0.root).appendingPathComponent("my_commands.txt") } }
    public static func load() -> MyCommands { MyCommands(file.flatMap { try? String(contentsOf: $0, encoding: .utf8) } ?? "") }
    public func save() throws {
        guard let file = Self.file else { throw CocoaError(.fileNoSuchFile) }
        try text.write(to: file, atomically: true, encoding: .utf8)
    }
}

// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import Foundation

/// Starts the brain (`skydive_agent.cli serve`) and ends it with the app.
public final class BrainLauncher: @unchecked Sendable {
    /// Where this app was built from. bundle.sh writes it into the app, so that an app never starts another version that lies around.
    public struct Home: Codable, Equatable, Sendable {
        public let python: String
        public let root: String

        public var config: URL { URL(fileURLWithPath: root).appendingPathComponent("config.toml") }

        init(python: String, root: String) { (self.python, self.root) = (python, root) }

        /// nil: not written down, or something of it is gone.
        init?(record: URL, exists: (String) -> Bool = FileManager.default.fileExists(atPath:)) {
            guard let data = try? Data(contentsOf: record), let home = try? JSONDecoder().decode(Self.self, from: data),
                  exists(home.python), exists(home.config.path), exists(home.root + "/src/skydive_agent/cli.py") else { return nil }
            self = home
        }

        public static let here = Bundle.main.url(forResource: "local-brain", withExtension: "json").flatMap { Home(record: $0) }
    }

    public static let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Skydive-Agent", isDirectory: true)
    private static let log = FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0].appendingPathComponent("Logs/Skydive-Agent/brain.log")

    private let lock = NSLock()
    private var child: Process?

    public init() {}

    /// What went wrong, or nil when it runs.
    public func start(with extra: [String: String]) async -> String? {
        if await BrainAPI.isUp() { return nil }
        guard let home = Home.here else { return "找不到 Ariel 的程序文件夹。它搬走或改名了的话，要重新装一次。" }
        do {
            if lock.withLock({ child?.isRunning != true }) { try run(home, extra) }  // else it is still starting, and a second one would find the port taken
        } catch {
            return "后台程序打不开：\(error.localizedDescription)"
        }
        let end = Date().addingTimeInterval(35)
        while Date() < end {
            if await BrainAPI.isUp() { return nil }
            if lock.withLock({ child?.isRunning != true }) { return "后台程序一启动就停了，原因在 ~/Library/Logs/Skydive-Agent/brain.log" }
            try? await Task.sleep(nanoseconds: 250_000_000)
        }
        return "后台程序 35 秒还没准备好，原因在 ~/Library/Logs/Skydive-Agent/brain.log"
    }

    private func run(_ home: Home, _ extra: [String: String]) throws {
        let files = FileManager.default
        try files.createDirectory(at: Self.log.deletingLastPathComponent(), withIntermediateDirectories: true)
        if !files.fileExists(atPath: Self.log.path) { files.createFile(atPath: Self.log.path, contents: nil) }
        let log = try FileHandle(forWritingTo: Self.log)
        try log.seekToEnd()

        let brain = Process(), port = MiniSkydiveConstants.brain.port!
        brain.executableURL = URL(fileURLWithPath: home.python)
        brain.currentDirectoryURL = URL(fileURLWithPath: home.root)
        brain.arguments = ["-B", "-m", "skydive_agent.cli", "serve", "--config", home.config.path, "--host", MiniSkydiveConstants.brain.host!, "--port", "\(port)"]
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + (env["PATH"] ?? "/usr/bin:/bin")
        env["PYTHONPATH"] = home.root + "/src"
        env["HF_HUB_OFFLINE"] = "1"  // the models are here; nobody is asked for newer ones at every start
        for (key, value) in ["PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"] { env[key] = value }
        if env["LANG"]?.isEmpty ?? true { env["LANG"] = "en_US.UTF-8" }
        brain.environment = env.merging(extra) { $1 }
        (brain.standardOutput, brain.standardError) = (log, log)
        try brain.run()
        lock.withLock { child = brain }
    }

    /// Only the one it started itself.
    public func stop() {
        guard let brain = lock.withLock({ defer { child = nil }; return child }), brain.isRunning else { return }
        brain.terminate()
    }
}

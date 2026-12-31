import Foundation
import MiniSkydiveKit

/// The API keys typed into the settings: a file only the user can read (0600), not the login keychain, which would ask for the
/// password again after every rebuild. A key belongs to one address, so that no other server gets to see it.
enum KeyStore {
    private static let file = BrainLauncher.support.appendingPathComponent("credentials.json")
    private static var all: [String: String] {
        (try? Data(contentsOf: file)).flatMap { try? JSONDecoder().decode([String: String].self, from: $0) } ?? [:]
    }

    static func key(for address: String) -> String? { address.isEmpty ? nil : all[address] }

    /// "" takes it out.
    static func set(_ key: String, for address: String) {
        var keys = all
        keys[address] = key.isEmpty ? nil : key
        guard !address.isEmpty, keys != all else { return }
        do {
            let files = FileManager.default
            try files.createDirectory(at: BrainLauncher.support, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            if !files.fileExists(atPath: file.path) { files.createFile(atPath: file.path, contents: nil, attributes: [.posixPermissions: 0o600]) }
            try JSONEncoder().encode(keys).write(to: file)  // into the file that is there, which keeps its permissions
        } catch {
            msLog("Ariel: the key could not be kept: %@", error.localizedDescription)
        }
    }
}

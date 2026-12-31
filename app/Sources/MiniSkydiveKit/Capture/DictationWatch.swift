import AppKit
import Carbon.HIToolbox
import CoreAudio
import Foundation

/// Tells when another app uses the microphone (a dictation to Claude or Codex, a call, a recording), so that Ariel does
/// not listen to the same words.
///
/// The key that starts a dictation counts at once. From then on only one thing counts: whether an app records, which macOS
/// knows. So pressing once to start and once to stop, holding the key, and clicking a button all work, and a lost key never
/// leaves Ariel deaf. Reads a state only, never sound.
public final class DictationWatch {
    /// The name of the app that uses the microphone ("" when only the key was seen), nil when Ariel may listen again.
    /// Called on a background queue.
    public var onChange: ((String?) -> Void)?

    struct State {
        /// How long a key counts when nothing starts to record.
        static let keyAlone = 1.5
        private(set) var recording: Set<AudioObjectID> = []
        private(set) var ignored: Set<AudioObjectID> = []
        private(set) var keyUntil = 0.0

        /// Recordings the user has not asked to ignore.
        var counting: Set<AudioObjectID> { recording.subtracting(ignored) }

        /// While something records, the key means "stop".
        mutating func key(at now: Double) { if counting.isEmpty { keyUntil = now + Self.keyAlone } }
        mutating func set(_ program: AudioObjectID, records: Bool) {
            if records {
                if recording.insert(program).inserted { keyUntil = 0 }
            } else {
                recording.remove(program)
                ignored.remove(program)
            }
        }
        /// The user wants Ariel to listen although these recordings go on; the next one counts again.
        mutating func listenAnyway() { ignored = recording; keyUntil = 0 }
        func isTaken(at now: Double) -> Bool { !counting.isEmpty || now < keyUntil }
    }

    private let queue = DispatchQueue(label: "io.github.ikarugaikoi.ariel.dictation")
    private var state = State()
    private var known: [AudioObjectID: AudioObjectPropertyListenerBlock] = [:]
    private var names: [AudioObjectID: String] = [:]
    private var listListener: AudioObjectPropertyListenerBlock?
    private var recheck: DispatchSourceTimer?
    private var reported: String?
    private static let system = AudioObjectID(kAudioObjectSystemObject)
    /// macOS sends no notice for "is recording" itself (measured on 27.3), only for these two; either one means: look again.
    private static var notices: [AudioObjectPropertyAddress] {
        [address(kAudioProcessPropertyIsRunning), address(kAudioProcessPropertyDevices, kAudioObjectPropertyScopeInput)]
    }

    public init() {}

    /// Apps the user opened count. Background services do not: one of them (SoundSource's) records all the time. Nor does
    /// System Settings, which only shows the input level, and in which Ariel may be working.
    static func counts(app bundleID: String?, policy: NSApplication.ActivationPolicy?, isAriel: Bool) -> Bool {
        guard let policy, !isAriel else { return false }
        return policy != .prohibited && bundleID != "com.apple.systempreferences"
    }

    /// ⌘D in Claude and ⇧⌘D in Codex; F17, which nothing else uses, anywhere. ⌘D in Codex is Ariel's own dictation.
    static func startsDictation(keyCode: UInt16, modifiers: NSEvent.ModifierFlags, front: () -> String?) -> Bool {
        if Int(keyCode) == kVK_F17 { return true }
        let pressed = modifiers.intersection([.command, .shift, .option, .control])
        guard Int(keyCode) == kVK_ANSI_D, pressed == .command || pressed == [.command, .shift] else { return false }
        switch front() {
        case "com.anthropic.claudefordesktop": return true
        case "com.openai.codex": return pressed == [.command, .shift]
        default: return false
        }
    }

    public func start() {
        queue.async { [self] in
            guard listListener == nil else { return }
            let block: AudioObjectPropertyListenerBlock = { [weak self] _, _ in self?.findPrograms() }
            var list = Self.address(kAudioHardwarePropertyProcessObjectList)
            AudioObjectAddPropertyListenerBlock(Self.system, &list, queue, block)
            listListener = block
            findPrograms()
        }
    }

    public func stop() {
        queue.sync {
            if let block = listListener {
                var list = Self.address(kAudioHardwarePropertyProcessObjectList)
                AudioObjectRemovePropertyListenerBlock(Self.system, &list, queue, block)
            }
            listListener = nil
            for (program, block) in known {
                for var notice in Self.notices { AudioObjectRemovePropertyListenerBlock(program, &notice, queue, block) }
            }
            known.removeAll()
            names.removeAll()
            state = State()
            report()
        }
    }

    public func keyPressed() {
        queue.async { [self] in
            state.key(at: Self.now)
            report()
        }
    }

    public func listenAnyway() {
        queue.async { [self] in
            state.listenAnyway()
            report()
        }
    }

    private static var now: Double { ProcessInfo.processInfo.systemUptime }

    private func findPrograms() {
        guard listListener != nil else { return }
        let running = Self.processes()
        for program in known.keys where !running.contains(program) {
            known[program] = nil
            names[program] = nil
            state.set(program, records: false)
        }
        for program in running where known[program] == nil {
            // Services are remembered too, with nothing to listen for, so that they are not asked about again.
            let block: AudioObjectPropertyListenerBlock = { [weak self] _, _ in self?.look(at: [program]) }
            known[program] = block
            guard let app = Self.app(behind: program), Self.counts(app: app.bundleIdentifier, policy: app.activationPolicy,
                                                                   isAriel: app.processIdentifier == getpid()) else { continue }
            names[program] = app.localizedName ?? app.bundleIdentifier ?? ""
            for var notice in Self.notices { AudioObjectAddPropertyListenerBlock(program, &notice, queue, block) }
            state.set(program, records: Self.records(program))
        }
        report()
    }

    private func look(at programs: Set<AudioObjectID>) {
        for program in programs where names[program] != nil { state.set(program, records: Self.records(program)) }
        report()
    }

    /// While something records, looks again now and then: one lost notice must not leave Ariel deaf.
    private func report() {
        let taken = state.isTaken(at: Self.now)
        if taken, recheck == nil {
            let timer = DispatchSource.makeTimerSource(queue: queue)
            timer.schedule(deadline: .now() + 0.5, repeating: 0.5, leeway: .milliseconds(50))
            timer.setEventHandler { [weak self] in
                guard let self else { return }
                self.look(at: self.state.recording)
            }
            timer.resume()
            recheck = timer
        } else if !taken {
            recheck?.cancel()
            recheck = nil
        }
        let by = taken ? state.counting.compactMap { names[$0] }.min() ?? "" : nil
        guard by != reported else { return }
        reported = by
        onChange?(by)
    }

    // MARK: CoreAudio

    private static func address(_ selector: AudioObjectPropertySelector,
                                _ scope: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal) -> AudioObjectPropertyAddress {
        AudioObjectPropertyAddress(mSelector: selector, mScope: scope, mElement: kAudioObjectPropertyElementMain)
    }

    private static func processes() -> [AudioObjectID] {
        var list = address(kAudioHardwarePropertyProcessObjectList), size: UInt32 = 0
        guard AudioObjectGetPropertyDataSize(system, &list, 0, nil, &size) == noErr, size > 0 else { return [] }
        var found = [AudioObjectID](repeating: 0, count: Int(size) / MemoryLayout<AudioObjectID>.size)
        guard AudioObjectGetPropertyData(system, &list, 0, nil, &size, &found) == noErr else { return [] }
        return Array(found.prefix(Int(size) / MemoryLayout<AudioObjectID>.size))
    }

    /// Helpers record for their app: Claude Helper for Claude, WebKit for Safari. macOS knows whom a process works for, as
    /// in the privacy settings, but has no public call for it; without the call only the process itself is looked at.
    private static let owner: (@convention(c) (pid_t) -> pid_t)? =
        dlsym(UnsafeMutableRawPointer(bitPattern: -2), "responsibility_get_pid_responsible_for_pid")
            .map { unsafeBitCast($0, to: (@convention(c) (pid_t) -> pid_t).self) }

    private static func app(behind program: AudioObjectID) -> NSRunningApplication? {
        var wanted = address(kAudioProcessPropertyPID), size = UInt32(MemoryLayout<pid_t>.size), pid: pid_t = 0
        guard AudioObjectGetPropertyData(program, &wanted, 0, nil, &size, &pid) == noErr, pid > 0 else { return nil }
        let responsible = owner?(pid) ?? pid
        return NSRunningApplication(processIdentifier: responsible > 0 ? responsible : pid)
    }

    private static func records(_ program: AudioObjectID) -> Bool {
        var input = address(kAudioProcessPropertyIsRunningInput), size = UInt32(MemoryLayout<UInt32>.size), value: UInt32 = 0
        return AudioObjectGetPropertyData(program, &input, 0, nil, &size, &value) == noErr && value != 0
    }
}

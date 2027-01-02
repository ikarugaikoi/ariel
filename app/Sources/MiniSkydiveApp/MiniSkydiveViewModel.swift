// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import ApplicationServices
import AVFoundation
import Combine
import CoreGraphics
import MiniSkydiveKit
import SwiftUI

/// The state behind the ball, the menu, the settings and the history, and what their buttons do.
@MainActor
final class MiniSkydiveViewModel: ObservableObject {
    private let defaults = UserDefaults.standard
    let session: SkydiveSessionClient
    let overlay = OverlayController()
    let hotkeys = GlobalHotkeyMonitor()
    private let brain = BrainLauncher()
    private let otherApps = DictationWatch()
    private var cancellables = Set<AnyCancellable>()
    var onToggleBall: (() -> Void)?
    var onReleaseKeyboard: (() -> Void)?

    init(session: SkydiveSessionClient = SkydiveSessionClient()) {
        self.session = session
        session.onEvent = { [weak self] event in MainActor.assumeIsolated { self?.handle(event) } }
        if let data = defaults.data(forKey: Self.shortcutsKey), let saved = try? JSONDecoder().decode([GlobalHotkeyAction: GlobalShortcut].self, from: data) { shortcuts = saved }
        NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)
            .merge(with: NotificationCenter.default.publisher(for: NSWindow.didBecomeKeyNotification))
            .sink { [weak self] _ in Task { @MainActor in self?.checkPermissions() } }
            .store(in: &cancellables)
        wireHotkeys()
        refreshPermissions()
    }

    func startApp() {
        hotkeys.start(shortcuts: shortcuts)
        otherApps.start()
        askForPermissions()
        permissionTimer = Timer.scheduledTimer(withTimeInterval: 2.5, repeats: true) { [weak self] _ in MainActor.assumeIsolated { self?.checkPermissions() } }
        bootAndConnect()
    }

    func shutdown() {
        permissionTimer?.invalidate()
        hotkeys.stop()
        otherApps.stop()
        session.micCapture.stopAndWait(upTo: 6)
        session.disconnect()
        brain.stop()
    }

    func relaunchApp() {
        shutdown()
        let again = Process()
        again.executableURL = URL(fileURLWithPath: "/bin/sh")
        again.arguments = ["-c", "sleep 0.65 && /usr/bin/open -n \"$1\"", "--", Bundle.main.bundleURL.path]
        try? again.run()
        NSApp.terminate(nil)
    }

    // MARK: The connection

    @Published var connection = ConnectionStatus.offline
    @Published var connectionNote: String?

    func bootAndConnect() {
        (connection, connectionNote) = (.connecting, nil)
        Task {
            if let problem = await brain.start(with: BrainSettings.environment()) {
                (connection, connectionNote) = (.unreachable, problem)
                return
            }
            await sync()
            session.connect(live: liveEnabled, control: driveMode, includeOwnWindows: letModelSeeOwnWindow)
        }
    }

    private func handle(_ event: SessionEvent) {
        switch event {
        case .connection(let status, let why):
            (connection, connectionNote) = (status, status == .connected ? nil : why)
            if status == .connected {
                Task {
                    await sync()
                    session.screenCapture.updateDisplayTarget(settings.capture.displayTarget)  // the brain may have been looking elsewhere
                }
            } else {  // nobody will say any more how that went on
                (isSpeaking, working) = (false, false)
                dropQuestion()
                if var task = activeTask {
                    task.state = "stopped"
                    note(task)
                }
                dropDraft()
            }
        case .working(let on): working = on
        case .live(let on):
            liveEnabled = on
            if !on { fallSilent() }
        case .hears(let on): isSpeaking = on
        case .level(let level):
            let shown = isSpeaking ? level : 0  // redraw only for a voice, not for every quiet buffer
            if abs(shown - micLevel) > 0.03 { micLevel = shown }
            if micStarting { micStarting = false }
            if micMissing { micMissing = false }
        case .transcript(let text, let final):
            if text.isEmpty { return dropDraft() }
            guard final || liveEnabled else { return }  // it was on its way when listening was switched off
            let below = routeRepliesToCaptions && text.count <= 140
            if below { overlay.showCaption(text, ttlMs: final ? 4500 : nil, isTranscript: true) }
            present(LiveBubble(text: text, isTranscript: true, isFinal: final, usesScreenCaption: below))
        case .reply(let text, let asksForOK):
            let below = !asksForOK && routeRepliesToCaptions && text.count <= 180
            if below { overlay.showCaption(text, ttlMs: 8000) }
            present(LiveBubble(text: text, usesScreenCaption: below, asksForOK: asksForOK))
            if asksForOK { asked = Date() }
        case .dictation(let name):
            dictatingInto = name
            if name != nil { dropQuestion() }  // Esc is for the program that is dictated into
            if name == nil, muteAfterDictation {
                muteAfterDictation = false
                setLive(false)
            }
        case .releaseKeyboard: onReleaseKeyboard?()
        case .speechModel(let id):
            // The picker can return while the download is still running. Only a model the brain has loaded may come back at login.
            var now = settings
            (now.asr.mode, now.asr.localProfile) = ("local", id)
            now.keep(changedFrom: settings)
            adopt(now)
            Task { speechModels = await BrainAPI.speechModels() }
        case .task(let task):
            if task.isActive { dropQuestion() }
            note(task)
        case .pointer(let place), .click(let place):
            clicksUntil = Date().addingTimeInterval(0.8)
            onAgentPointer?()
            overlay.showPointer(at: place)
            if case .click = event { overlay.showClick(at: place) }
        case .display(let id): overlay.moveToDisplay(id)
        case .trouble(let code, let message):
            refreshPermissions()
            if code == "mic" { (micStarting, micMissing) = (false, true) }
            if code == "mic" || code == "screen" { return }  // the ball says it for as long as it is so
            present(LiveBubble(text: message.isEmpty ? "没做成" : message), for: 9)
        }
    }

    // MARK: Listening

    @Published var liveEnabled = true
    @Published var isSpeaking = false
    @Published var micLevel: Float = 0
    @Published var micStarting = false  // switched on, but no sound has arrived yet
    @Published var micMissing = false   // no microphone, or it would not open: Ariel hears nothing
    @Published var microphoneTakenBy: String?  // another app records, so Ariel does not listen; "" when it has no name yet
    @Published var dictatingInto: String?      // the program that the spoken words are written into
    private var dictationApp: String?          // its bundle id
    private var muteAfterDictation = false     // Ariel was off and only listens for the dictation

    func toggleLive() {
        if liveEnabled && microphoneTakenBy != nil {
            otherApps.listenAnyway()
        } else {
            setLive(!liveEnabled)
        }
    }

    private func setLive(_ on: Bool) {
        liveEnabled = on
        micStarting = on && !session.micCapture.isRunning
        session.setLive(on)
        if !on { fallSilent() }
    }

    private func fallSilent() {
        (isSpeaking, micLevel) = (false, 0)
        dropDraft()
        dropQuestion()
    }

    /// The same key starts and stops.
    func toggleDictation(id: String, name: String) {
        if dictatingInto != nil { return endDictation() }
        if connection != .connected { return present(LiveBubble(text: "还没连上，现在不能听写")) }
        if let other = microphoneTakenBy { return present(LiveBubble(text: "\(other.isEmpty ? "别的软件" : other) 在用麦克风，先停掉那边再听写")) }
        if !liveEnabled {
            muteAfterDictation = true
            setLive(true)
        }
        dictationApp = id
        session.setDictation(into: (id, name))
    }

    /// If Ariel listens only for this, that is over at once, not when the last words are written: what is said meanwhile is for nobody.
    private func endDictation() {
        if muteAfterDictation {
            muteAfterDictation = false
            setLive(false)
        }
        session.setDictation(into: nil)
    }

    private func wireHotkeys() {
        func here(_ work: @escaping @MainActor (MiniSkydiveViewModel) -> Void) -> () -> Void {
            { [weak self] in MainActor.assumeIsolated { if let self { work(self) } } }
        }
        hotkeys.onToggleVoiceMute = here { $0.toggleLive() }
        hotkeys.onToggleFloatingBar = here { $0.onToggleBall?() }
        hotkeys.onToggleDrawMode = here { $0.overlay.toggleDrawing() }
        hotkeys.onDictationKey = here { $0.otherApps.keyPressed() }
        hotkeys.onDictate = { [weak self] id, name in MainActor.assumeIsolated { self?.toggleDictation(id: id, name: name) } }
        hotkeys.onDictationNear = { [weak self] app in MainActor.assumeIsolated { self?.session.expectDictation(in: app) } }
        hotkeys.onKeyboardMoved = here { me in
            guard me.dictatingInto != nil, let app = me.dictationApp, let now = KeyboardOwner.current(), now != app, now != Bundle.main.bundleIdentifier else { return }
            me.endDictation()
        }
        hotkeys.onEscapePressed = { [weak self] twice in MainActor.assumeIsolated { self?.escape(twice: twice) } }
        let mic = session.micCapture
        otherApps.onChange = { [weak self] app in
            mic.isHushed = app != nil
            msLog("Ariel: %@", app.map { "Another app uses the microphone (\($0)), not listening" } ?? "Listening again")
            DispatchQueue.main.async { self?.microphoneTakenBy = app }
        }
    }

    // MARK: Tasks and what is said

    @Published var draftText = ""
    @Published var bubble: LiveBubble?
    @Published var tasks: [TaskRecord] = []
    @Published var working = false
    private var bubbleEnds: DispatchWorkItem?
    private var asked: Date?  // a question of Ariel's waits for a yes, for three minutes (free.py: A_YES_S)

    var activeTask: TaskRecord? { tasks.first { $0.isActive } }
    var busy: Bool { working || activeTask != nil }

    private func note(_ task: TaskRecord) {
        if let n = tasks.firstIndex(where: { $0.id == task.id }) {
            tasks[n] = task
        } else {
            tasks = [task] + tasks.prefix(59)
        }
    }

    func submitDraft() {
        session.sendText(draftText)
        draftText = ""
    }

    /// Also a task of an earlier connection, which the brain knows nothing of any more.
    func rerun(_ task: TaskRecord) { session.sendText(task.title) }
    func clearFinishedTasks() { tasks.removeAll { !$0.isActive } }

    func escape(twice: Bool) {
        if !twice, overlay.hasSomethingToClear { overlay.clear() }
        // Nothing runs while a question waits, but it is there to be called off: a "可以" about something else must not answer it later.
        let waiting = asked.map { Date().timeIntervalSince($0) < 180 } ?? false
        if twice || busy || waiting { stopCurrentTask(pause: twice) }
    }

    /// `pause`: and stops listening.
    func stopCurrentTask(pause: Bool = false) {
        session.stopTask(pause: pause)
        if pause { (liveEnabled, isSpeaking) = (false, false) }
        dropQuestion()
        dropDraft()
    }

    /// Wherever the brain forgets the question too: a click on "可以" would be a new request of its own.
    private func dropQuestion() {
        if bubble?.asksForOK == true { dismissBubble() }
        asked = nil
    }

    /// The user's click on "可以" / "不用" under a question.
    func answer(_ word: String) {
        dismissBubble()
        session.sendText(word)
    }

    private func present(_ new: LiveBubble, for seconds: Double? = nil) {
        bubbleEnds?.cancel()
        bubble = new
        endBubble(new.id, in: seconds ?? new.life)
    }

    /// Not while the pointer is on it: somebody is reading.
    private func endBubble(_ id: UUID, in seconds: Double) {
        let end = DispatchWorkItem { [weak self] in
            guard let self, bubble?.id == id else { return }
            if readingBubble() { endBubble(id, in: 1.5) } else { bubble = nil }
        }
        bubbleEnds = end
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: end)
    }

    var readingBubble: () -> Bool = { false }

    private func dismissBubble() {
        bubbleEnds?.cancel()
        bubble = nil
    }

    /// Nobody listens any more: the half sentence on the screen goes too.
    private func dropDraft() {
        guard bubble?.isDraft == true else { return }
        dismissBubble()
        overlay.dropTranscript()
    }

    // MARK: Ariel's hand and the ball

    private var clicksUntil = Date.distantPast
    /// A click of Ariel's has to reach what lies under the ball.
    var agentClicking: Bool { Date() < clicksUntil }
    var onAgentPointer: (() -> Void)?

    // MARK: Settings of the app itself

    private static let shortcutsKey = "ms.globalShortcuts"
    @Published private(set) var shortcuts: [GlobalHotkeyAction: GlobalShortcut] = [:]

    /// Whether Ariel may click and type.
    @Published var driveMode = UserDefaults.standard.object(forKey: "ms.driveMode") as? Bool ?? true {
        didSet {
            defaults.set(driveMode, forKey: "ms.driveMode")
            session.setControl(driveMode)
            if !driveMode { dropQuestion() }
            refreshPermissions()
        }
    }
    @Published var letModelSeeOwnWindow = UserDefaults.standard.bool(forKey: "ms.seeOwnWindow") {
        didSet {
            defaults.set(letModelSeeOwnWindow, forKey: "ms.seeOwnWindow")
            session.setIncludeOwnWindows(letModelSeeOwnWindow)
        }
    }
    @Published var routeRepliesToCaptions = UserDefaults.standard.bool(forKey: "ms.routeCaptions") {
        didSet { defaults.set(routeRepliesToCaptions, forKey: "ms.routeCaptions") }
    }
    /// How visible the ball is while nothing happens.
    @Published var ballOpacity = max(0.15, UserDefaults.standard.object(forKey: "ms.ballOpacity") as? Double ?? 0.6) {
        didSet { defaults.set(ballOpacity, forKey: "ms.ballOpacity") }
    }

    func shortcut(for action: GlobalHotkeyAction) -> GlobalShortcut { shortcuts[action] ?? action.defaultShortcut }

    func applyShortcuts(_ updated: [GlobalHotkeyAction: GlobalShortcut]) -> Bool {
        guard hotkeys.applyShortcuts(updated) else { return false }
        if shortcuts != updated {
            shortcuts = updated
            defaults.set(try? JSONEncoder().encode(updated), forKey: Self.shortcutsKey)
        }
        return true
    }

    // MARK: Settings of the brain

    /// What is so, as the brain says it.
    @Published private(set) var applied: BrainSettings?
    /// What stands in the settings window, not saved yet.
    @Published var draft = BrainSettings()
    @Published var speechModels: [SpeechModel] = []
    @Published var isSaving = false
    @Published var saved: (text: String, ok: Bool)?

    var settings: BrainSettings { applied ?? BrainSettings() }

    func sync() async {
        guard let now = await BrainAPI.settings() else { return }
        adopt(await withSavedKeys(now))
        speechModels = await BrainAPI.speechModels()
    }

    private func adopt(_ now: BrainSettings) {
        if draft == settings { draft = now }  // what is being typed stays
        applied = now
        overlay.showsPointer = now.virtualCursor
        session.screenCapture.updateCaptureQuality(maxEdge: now.capture.maxEdge, jpegQuality: now.capture.jpegQuality)
        defaults.set(try? JSONEncoder().encode(now.llm), forKey: now.llm.isOwn ? Self.ownKey : Self.otherKey)
    }

    /// The brain forgets keys when it ends. It gets each one again, for the address the key was saved for.
    private func withSavedKeys(_ now: BrainSettings) async -> BrainSettings {
        var change = BrainSettings.Change(), missing = false
        func key(_ has: Bool?, _ address: String) -> String? {
            guard has != true, let key = KeyStore.key(for: address) else { return nil }
            missing = true
            return key
        }
        if let key = key(now.llm.hasApiKey, now.llm.baseUrl) { change.llm = now.llm; change.llm?.apiKey = key }
        if let key = key(now.asr.hasApiKey, now.asr.endpoint) { change.asr = now.asr; change.asr?.apiKey = key }
        if let key = key(now.tts.hasApiKey, now.tts.endpoint) { change.tts = now.tts; change.tts?.apiKey = key }
        return missing ? (try? await BrainAPI.change(change)) ?? now : now
    }

    /// Counts at once, and for the next start too.
    private func change(_ change: BrainSettings.Change) async throws {
        if applied == nil { await sync() }
        let before = settings, now = try await BrainAPI.change(change)
        for (key, address) in [(change.llm?.apiKey, now.llm.baseUrl), (change.asr?.apiKey, now.asr.endpoint), (change.tts?.apiKey, now.tts.endpoint)] {
            if let key { KeyStore.set(key.trimmingCharacters(in: .whitespacesAndNewlines), for: address) }
        }
        now.keep(changedFrom: before)
        adopt(await withSavedKeys(now))
        if !now.llm.isSame(as: before.llm), !Self.write(now.llm) {
            throw NSError(domain: "Ariel", code: 2, userInfo: [NSLocalizedDescriptionKey: "现在用\(name(of: now.llm))，但没能写进 config.toml，下次启动还是原来的"])
        }
    }

    private static func write(_ llm: BrainSettings.LLM) -> Bool {
        guard let file = BrainLauncher.Home.here?.config, let text = try? String(contentsOf: file, encoding: .utf8), let new = ConfigFile.text(text, with: llm) else { return false }
        return new == text || (try? new.write(to: file, atomically: true, encoding: .utf8)) != nil
    }

    /// One switch, changed at once.
    func apply(_ one: BrainSettings.Change) {
        Task { do { try await change(one) } catch { present(LiveBubble(text: "没改成：\(error.localizedDescription)")) } }
    }

    /// Everything in the first page of the settings window.
    func save() {
        guard !isSaving else { return }
        guard !draft.llm.baseUrl.isEmpty, !draft.llm.model.isEmpty else { return saved = ("先填好模型的地址和名字", false) }
        (isSaving, saved) = (true, nil)
        let wanted = draft
        Task {
            do {
                try await change(.init(llm: wanted.llm, asr: wanted.asr, tts: wanted.tts))
                saved = ("已保存并应用", true)
            } catch {
                saved = ("保存失败：\(error.localizedDescription)", false)
            }
            if draft == wanted, applied != nil, saved?.ok == true { draft = settings }
            isSaving = false
        }
    }

    func toggleReadingAloud() {
        var tts = settings.tts
        tts.enabled.toggle()
        apply(.init(tts: tts))
    }

    /// The brain fetches it first if need be, and goes on with the one before until then.
    func selectSpeechModel(_ id: String) {
        draft.asr.localProfile = id
        Task { speechModels = await BrainAPI.speechModels(use: id) }
    }

    // MARK: The model that thinks

    private static let ownKey = "ms.ownModel", otherKey = "ms.otherModel", namesKey = "ms.modelNames"
    /// Two to choose from: the user's own that was in use last, on this Mac or at home, and the last one of a service.
    var models: [BrainSettings.LLM] {
        func last(_ key: String) -> BrainSettings.LLM? { defaults.data(forKey: key).flatMap { try? JSONDecoder().decode(BrainSettings.LLM.self, from: $0) } }
        return [last(Self.ownKey) ?? .qwen, last(Self.otherKey) ?? .haiku]
    }

    /// What the user calls it, if he has said so.
    private var names: [String: String] { defaults.dictionary(forKey: Self.namesKey) as? [String: String] ?? [:] }
    func name(of llm: BrainSettings.LLM) -> String { names[llm.model] ?? llm.name }
    func rename(_ llm: BrainSettings.LLM, to name: String) {
        let name = name.trimmingCharacters(in: .whitespaces)
        var all = names
        all[llm.model] = name.isEmpty || name == llm.name ? nil : name
        defaults.set(all, forKey: Self.namesKey)
        objectWillChange.send()
    }
    func title(of llm: BrainSettings.LLM) -> String {
        "\(!llm.isOwn ? "API" : llm.isHere ? "本地" : "家里")：\(name(of: llm))\(!llm.isOwn ? "（联网，按量收费）" : llm.isHere ? "（不联网，不花钱）" : "（不花钱）")"
    }

    func think(with llm: BrainSettings.LLM) {
        guard !settings.llm.isSame(as: llm) || applied == nil else { return }
        Task {
            do {
                try await change(.init(llm: .init(dialect: llm.dialect, baseUrl: llm.baseUrl, model: llm.model)))
                overlay.showCaption(settings.llm.isSame(as: llm) ? "现在用\(name(of: llm))" : "没换成，还是原来的模型", ttlMs: 500)
            } catch {
                overlay.showCaption(error is URLError ? "没换成，后台程序没连上" : error.localizedDescription, ttlMs: 3500)
            }
        }
    }

    // MARK: Permissions

    @Published var hasScreenPermission = false
    @Published var hasAccessibilityPermission = false
    @Published var hasMicPermission = false
    @Published var micSilentWarning = false
    @Published var permissionNoticeClosed = false
    @Published private var screenDenied = false
    private var permissionTimer: Timer?
    private var screenTriedAt = Date.distantPast

    var screenCaptureBlocked: Bool { !hasScreenPermission || screenDenied }
    var micCaptureBlocked: Bool { liveEnabled && !hasMicPermission }
    var accessibilityBlocked: Bool { driveMode && !hasAccessibilityPermission }

    func refreshPermissions() {
        func set(_ what: ReferenceWritableKeyPath<MiniSkydiveViewModel, Bool>, _ value: Bool) {
            if self[keyPath: what] != value { self[keyPath: what] = value }  // every 2.5 s: do not redraw for nothing
        }
        set(\.hasScreenPermission, CGPreflightScreenCaptureAccess())
        set(\.hasAccessibilityPermission, AXIsProcessTrusted())
        set(\.hasMicPermission, AVCaptureDevice.authorizationStatus(for: .audio) == .authorized)
        set(\.screenDenied, session.screenCapture.permissionDenied)
        set(\.micSilentWarning, liveEnabled && hasMicPermission && session.micCapture.isDeliveringZeroSilence)
        if !screenCaptureBlocked, !micCaptureBlocked, !accessibilityBlocked, !micSilentWarning { set(\.permissionNoticeClosed, false) }
    }

    /// Looks again, and goes on where a permission has come.
    private func checkPermissions() {
        refreshPermissions()
        guard connection == .connected else { return }
        // Not after a refusal: macOS would show its window again and again while the user is looking for the switch.
        if !screenCaptureBlocked, !session.screenCapture.isCapturing, Date().timeIntervalSince(screenTriedAt) >= 4 {
            screenTriedAt = Date()
            Task {
                await session.retryScreenCaptureIfNeeded()
                refreshPermissions()
            }
        }
        startMicIfAllowed()
    }

    private func startMicIfAllowed() {
        let mic = session.micCapture
        if connection == .connected, liveEnabled, hasMicPermission, !mic.isRunning, !mic.isRestarting { mic.start() }
    }

    /// At the first start: an app without a Dock icon has to come forward itself, or macOS's questions stay behind.
    private func askForPermissions() {
        if liveEnabled, AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { self.requestMicPermission() }
        }
        if driveMode, !AXIsProcessTrusted(), !defaults.bool(forKey: "ms.promptedAccessibilityOnce") {
            defaults.set(true, forKey: "ms.promptedAccessibilityOnce")
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.9) { Self.promptForAccessibility() }
        }
    }

    private static func promptForAccessibility() {
        _ = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
    }

    func requestScreenPermission() {
        CGRequestScreenCaptureAccess()
        open("com.apple.preference.security?Privacy_ScreenCapture")
    }

    func requestAccessibilityPermission() {
        Self.promptForAccessibility()
        open("com.apple.preference.security?Privacy_Accessibility")
    }

    func requestMicPermission() {
        guard AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined else {
            refreshPermissions()
            return hasMicPermission ? startMicIfAllowed() : open("com.apple.preference.security?Privacy_Microphone")
        }
        NSApp.activate(ignoringOtherApps: true)  // or System Settings would cover the question
        AVCaptureDevice.requestAccess(for: .audio) { [weak self] granted in
            Task { @MainActor in
                self?.refreshPermissions()
                if granted { self?.startMicIfAllowed() } else { self?.open("com.apple.preference.security?Privacy_Microphone") }
            }
        }
    }

    func openSoundInputSettings() { open("com.apple.Sound-Settings.extension") }

    private func open(_ page: String) {
        URL(string: "x-apple.systempreferences:\(page)").map { _ = NSWorkspace.shared.open($0) }
    }
}

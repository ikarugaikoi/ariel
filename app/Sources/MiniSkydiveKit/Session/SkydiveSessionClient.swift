// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import CoreGraphics
import Foundation
import os

/// The app's side of `/v1/session` (api/session.py has the list of what is said): pictures and sound go out, the brain's steps
/// are done here, and what the user is to see of it comes out as events. Everything but the media runs on the main thread.
public final class SkydiveSessionClient: NSObject, URLSessionWebSocketDelegate {
    public var onEvent: ((SessionEvent) -> Void)?

    public let screenCapture: ScreenCaptureEngine
    public let micCapture: MicCaptureEngine
    public let speechOutput = SpeechOutputEngine()
    private let hands: QuartzActionExecutor
    private var veil: FieldVeil?
    private let address: URL

    /// One WebSocket from its opening to its end. What began while it was open answers through it and never through a later one,
    /// where the same answer would be about something else.
    private final class Line: Sendable {
        let socket: URLSessionWebSocketTask
        let began = CFAbsoluteTimeGetCurrent()

        init(_ socket: URLSessionWebSocketTask) { self.socket = socket }

        func send(_ type: String, _ data: [String: Any] = [:]) {
            guard let text = SkydiveSessionClient.message(type, data) else { return }
            socket.send(.string(text)) { _ in }
        }

        func send(_ kind: MediaPacket.Kind, number: UInt32, _ payload: Data) {
            socket.send(.data(MediaPacket.encode(kind, at: max(0, CFAbsoluteTimeGetCurrent() - began), number: number, payload))) { _ in }
        }

        /// The picture, and then what is known of it: only together are they one for the brain.
        func send(_ picture: Data, _ meta: CapturedFrameMeta, as type: String, _ more: [String: Any]) {
            send(.picture, number: meta.sequence, picture)
            send(type, ["seq": Int(meta.sequence), "display": meta.displayId, "display_bounds": meta.displayBounds].merging(more) { $1 })
        }
    }

    private let current = OSAllocatedUnfairLock<Line?>(initialState: nil)  // the media threads ask for it too
    private var line: Line? { current.withLock { $0 } }

    private var urlSession: URLSession!
    private var stopped = true
    private var attempts = 0
    private var retry: DispatchWorkItem?

    // What the user wants. It holds beyond a lost connection, so every new one is told.
    private var control = true
    private var live = true
    private var dictation: (id: String, name: String)?
    private var includeOwnWindows = false

    init(hands: QuartzActionExecutor, screen: ScreenCaptureEngine, mic: MicCaptureEngine, brain: URL) {
        (self.hands, screenCapture, micCapture) = (hands, screen, mic)
        var url = URLComponents(url: brain.appendingPathComponent("v1/session"), resolvingAgainstBaseURL: false)!
        url.scheme = "ws"
        address = url.url!
        super.init()
        urlSession = URLSession(configuration: .default, delegate: self, delegateQueue: .main)
        wireMedia()
    }

    public override convenience init() {
        let veil = FieldVeil()
        self.init(hands: QuartzActionExecutor(veil: veil), screen: ScreenCaptureEngine(), mic: MicCaptureEngine(), brain: MiniSkydiveConstants.brain)
        self.veil = veil
    }

    // MARK: What the user wants

    public func connect(live: Bool, control: Bool, includeOwnWindows: Bool) {
        (self.live, self.control, self.includeOwnWindows) = (live, control, includeOwnWindows)
        (stopped, attempts) = (false, 0)
        open()
    }

    public func disconnect() {
        stopped = true
        hangUp()
        speechOutput.stop()
        onEvent?(.connection(.offline, nil))
    }

    /// Off: nothing is clicked or typed from this moment on, also what is half done, and the brain is told to stop.
    public func setControl(_ on: Bool) {
        control = on
        if !on { hands.stop() }
        line?.send("control.set", ["on": on])
    }

    public func setIncludeOwnWindows(_ include: Bool) {
        guard includeOwnWindows != include else { return }
        includeOwnWindows = include
        if line != nil { Task { await screenCapture.start(includeOwnWindows: include) } }
    }

    public func setLive(_ on: Bool) {
        live = on
        micCapture.isMuted = !on
        guard let line else { return }
        if on {
            micCapture.start()
        } else {
            speechOutput.stop()
            if dictation == nil { hands.stop() }  // the last words of a dictation are still written
        }
        line.send(on ? "live.start" : "live.stop")
    }

    /// Words go into the text field of `app` as they are spoken, or no longer (nil).
    /// So that its fields can be read when the first word comes: a program that was just opened takes two seconds for it.
    public func expectDictation(in app: String) { line?.send("dictation.near", ["app": app]) }

    public func setDictation(into app: (id: String, name: String)?) {
        speechOutput.stop()
        dictation = app
        if let app {
            veil?.begin(app.id)
            line?.send("dictation.set", ["on": true, "app": app.id, "name": app.name])
        } else if let line {
            line.send("dictation.set", ["on": false])
        } else {
            take(.dictation(nil))  // nobody there who would say so
        }
    }

    public func sendText(_ text: String) {
        let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        speechOutput.stop()
        line?.send("input.text.append", ["text": text])
    }

    /// `pause`: and does not want to be heard for now.
    public func stopTask(pause: Bool = false) {
        speechOutput.stop()
        hands.stop()
        if pause { (live, micCapture.isMuted) = (false, true) }  // also when nobody is there to hear it: the next connection begins muted
        line?.send("computer.input.nack", ["scope": pause ? "escape" : "user"])
    }

    public func retryScreenCaptureIfNeeded() async {
        guard line != nil, !screenCapture.isCapturing else { return }
        await screenCapture.start(includeOwnWindows: includeOwnWindows)
    }

    // MARK: The connection

    private func open() {
        guard !stopped else { return }
        hangUp()
        onEvent?(.connection(.connecting, nil))
        let socket = urlSession.webSocketTask(with: address)
        socket.maximumMessageSize = 32 * 1024 * 1024
        current.withLock { $0 = Line(socket) }
        socket.resume()
    }

    /// Nothing that was still being done for the old connection goes on.
    private func hangUp() {
        retry?.cancel()
        veil?.end()
        guard let old = current.withLock({ line in defer { line = nil }; return line }) else { return }
        old.socket.cancel(with: .goingAway, reason: nil)
        hands.stop()
        micCapture.stop()
        Task { await screenCapture.stop() }
    }

    private func lost(_ socket: URLSessionTask, _ reason: String?) {
        guard !stopped, socket === line?.socket else { return }
        hangUp()
        attempts += 1
        onEvent?(.connection(.unreachable, reason))
        let again = DispatchWorkItem { [weak self] in self?.open() }
        retry = again
        DispatchQueue.main.asyncAfter(deadline: .now() + min(6, pow(1.5, Double(min(attempts, 5))) * 0.5), execute: again)
    }

    public func urlSession(_ session: URLSession, webSocketTask: URLSessionWebSocketTask, didOpenWithProtocol protocol: String?) {
        guard let line, webSocketTask === line.socket else { return }
        attempts = 0
        line.send("session.create", ["mode": control ? "drive" : "dry-run", "capabilities": ["virtual_cursor"]])
        listen(line)
    }

    public func urlSession(_ session: URLSession, webSocketTask: URLSessionWebSocketTask, didCloseWith closeCode: URLSessionWebSocketTask.CloseCode, reason: Data?) {
        lost(webSocketTask, nil)
    }

    public func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        if let error { lost(task, error.localizedDescription) }
    }

    private func listen(_ line: Line) {
        line.socket.receive { [weak self] result in
            DispatchQueue.main.async {
                guard let self, line === self.line else { return }
                switch result {
                case .failure(let error): self.lost(line.socket, error.localizedDescription)
                case .success(let message):
                    if case .string(let text) = message { self.handle(text, from: line) }
                    self.listen(line)
                }
            }
        }
    }

    static func message(_ type: String, _ data: [String: Any]) -> String? {
        (try? JSONSerialization.data(withJSONObject: ["type": type, "data": data])).map { String(decoding: $0, as: UTF8.self) }
    }

    // MARK: Media

    private func wireMedia() {
        screenCapture.onFrame = { [weak self] picture, meta in
            self?.line?.send(picture, meta, as: "media.frame.meta", ["change_ratio": meta.changeRatio])
        }
        screenCapture.onActiveDisplayChanged = { [weak self] id in self?.onEvent?(.display(id)) }
        screenCapture.onError = { [weak self] message in
            msLog("Ariel: screen capture: %@", message)
            DispatchQueue.main.async {
                guard let self, self.screenCapture.permissionDenied else { return }
                self.onEvent?(.trouble(code: "screen", message))
            }
        }

        speechOutput.onSpeakingChanged = { [weak self] speaking in self?.line?.send("tts.state", ["speaking": speaking]) }

        var number: UInt32 = 0, levelAt = 0.0  // of the microphone's thread
        micCapture.onPCMChunk = { [weak self] sound, level in
            let now = CFAbsoluteTimeGetCurrent()
            if now - levelAt >= 0.05 {
                levelAt = now
                DispatchQueue.main.async { self?.onEvent?(.level(level)) }
            }
            guard !sound.isEmpty else { return }
            number &+= 1
            self?.line?.send(.sound, number: number, sound)
        }
        micCapture.onHearsItself = { [weak self] hears in self?.line?.send("mic.state", ["hears_itself": hears]) }
        micCapture.onError = { [weak self] message in
            DispatchQueue.main.async { self?.onEvent?(.trouble(code: "mic", message)) }
        }
    }

    // MARK: What the brain says

    private func handle(_ text: String, from line: Line) {
        guard let message = try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any], let type = message["type"] as? String else { return }
        let d = message["data"] as? [String: Any] ?? [:]
        switch type {
        case "session.created": begin(line)
        case "computer.commands": (d["cmds"] as? [[String: Any]] ?? []).forEach { act($0, for: line) }
        case "media.frame.request":
            Task { [screenCapture] in
                let asked: [String: Any] = ["request_id": d["request_id"] as? String ?? ""]
                if let (picture, meta) = await screenCapture.captureFreshFrame() {
                    line.send(picture, meta, as: "media.frame.result", asked.merging(["ok": true]) { $1 })
                } else {
                    line.send("media.frame.result", asked.merging(["ok": false]) { $1 })
                }
            }
        case "display.target.updated": (d["display_target"] as? String).map(screenCapture.updateDisplayTarget)
        case "tts.speak":
            if d["mode"] as? String == "http", let sound = (d["audio_base64"] as? String).flatMap({ Data(base64Encoded: $0) }), !sound.isEmpty {
                speechOutput.playAudioData(sound)
            } else {
                speechOutput.speakNative(text: d["text"] as? String ?? "", rate: (d["rate"] as? NSNumber)?.doubleValue ?? 1, preferredVoice: d["voice"] as? String ?? "")
            }
        case "tts.stop": speechOutput.stop()
        default: SessionEvent(type, d).map(take)
        }
    }

    private func take(_ event: SessionEvent) {
        switch event {
        case .live(let on):
            live = on
            micCapture.isMuted = !on
            if on { micCapture.start() }
        case .dictation(nil):
            dictation = nil
            veil?.end()
        case .task(let task) where task.state == "stopped": hands.stop()  // what it had still going out is not wanted any more
        default: break
        }
        onEvent?(event)
    }

    /// The brain begins every connection knowing nothing of what the user has chosen.
    private func begin(_ line: Line) {
        onEvent?(.connection(.connected, nil))
        Task { await screenCapture.start(includeOwnWindows: includeOwnWindows) }
        // Before the microphone: what the user goes on dictating must not reach Ariel as a request ("删掉，然后发送").
        if let app = dictation, KeyboardOwner.current() == app.id {
            setDictation(into: app)
        } else {
            take(.dictation(nil))  // also when it was ended while there was no connection: the brain says nothing about one it never knew
        }
        setLive(live)
        for app in GlobalHotkeyMonitor.dictatesInto where !NSRunningApplication.runningApplications(withBundleIdentifier: app).isEmpty { expectDictation(in: app) }
    }

    private func act(_ item: [String: Any], for line: Line) {
        guard let id = item["cmd_id"] as? String else { return }
        func answer(_ error: String?) {
            line.send("computer.command.results", ["results": [["cmd_id": id, "ok": error == nil, "error": error ?? ""] as [String: Any]]])
        }
        guard let command = Command(item) else { return answer("the app does not know this step") }
        guard control else { return answer("control is switched off") }
        if let place = command.place { onEvent?(command.clicks ? .click(place) : .pointer(place)) }
        hands.perform(command, then: answer)
    }
}

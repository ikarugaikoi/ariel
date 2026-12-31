// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AVFoundation
import CoreAudio
import Foundation
import ObjCGuard
import os

/// NSLog text is hidden as <private> in the system log, which made these problems invisible.
public func msLog(_ format: String, _ args: CVarArg...) {
    let line = String(format: format, arguments: args)
    Logger(subsystem: "io.github.ikarugaikoi.ariel", category: "app").notice("\(line, privacy: .public)")
}

/// The microphone as 24 kHz mono PCM16, with macOS taking Ariel's own voice and everything else the loudspeakers play out of it.
/// Where that does not work it goes on without, and it starts anew when the sound devices change.
public final class MicCaptureEngine {
    public var onPCMChunk: ((Data, Float) -> Void)?
    public var onError: ((String) -> Void)?
    /// Whether what Ariel says aloud comes back through the microphone. Told at every start, since it changes with the devices.
    public var onHearsItself: ((Bool) -> Void)?

    public private(set) var isRunning: Bool = false
    public var isMuted: Bool = false
    /// Passes silence instead of the microphone: a sentence that was being said ends here, and nothing after it is heard.
    public var isHushed: Bool = false
    public private(set) var voiceProcessingActive: Bool = false
    public private(set) var isDeliveringZeroSilence: Bool = false

    private var engine = AVAudioEngine()
    private var usedVoiceProcessing = false
    private var retired: [AVAudioEngine] = []
    private let targetFormat: AVAudioFormat
    private var converter: AVAudioConverter?
    private var monoSourceFormat: AVAudioFormat?
    private var activeInputFormat: AVAudioFormat?
    private var isRequestingPermission: Bool = false
    private var consecutiveZeroBuffers: Int = 0
    private var aecFailedWith: String?  // input and output it did not work with; other devices get a new chance
    private var aecDisabledByFallback: Bool {
        get { aecFailedWith != nil && aecFailedWith == Self.currentDevices() }
        set { aecFailedWith = newValue ? Self.currentDevices() : nil }
    }
    private var outputListener: AudioObjectPropertyListenerBlock?
    private var configChangeObserver: NSObjectProtocol?
    private var lastEngineStartAt: TimeInterval = 0
    private var recentRouteChangeTimestamps: [TimeInterval] = []
    private var restartGeneration: UInt64 = 0
    private var isRestartScheduled: Bool = false
    private let defaultInputDeviceAvailable: () -> Bool
    private let lock = NSLock()

    public var isRestarting: Bool {
        // The UI polls this on the main thread; a held lock means the engine is starting right now.
        guard lock.try() else { return true }
        defer { lock.unlock() }
        return isRestartScheduled
    }

    /// Query CoreAudio for a valid system default audio input device with at least one input channel.
    /// Prevents uncatchable ObjC NSExceptions in `AVAudioIONode.setVoiceProcessingEnabled(true)`
    /// (`AUInterfaceBaseV3: _auv3 != nil`) on Macs without a default microphone (e.g. Mac mini, Issue #27).
    public static func systemHasDefaultAudioInputDevice() -> Bool {
        var deviceID = AudioDeviceID(kAudioObjectUnknown)
        var dataSize = UInt32(MemoryLayout<AudioDeviceID>.size)
        var addr = AudioObjectPropertyAddress(
            mSelector: kAudioHardwarePropertyDefaultInputDevice,
            mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain
        )
        let status = AudioObjectGetPropertyData(
            AudioObjectID(kAudioObjectSystemObject),
            &addr,
            0,
            nil,
            &dataSize,
            &deviceID
        )
        guard status == noErr, deviceID != kAudioObjectUnknown else {
            return false
        }

        // Also confirm the default input device exposes at least one input channel.
        var streamAddr = AudioObjectPropertyAddress(
            mSelector: kAudioDevicePropertyStreamConfiguration,
            mScope: kAudioDevicePropertyScopeInput,
            mElement: kAudioObjectPropertyElementMain
        )
        var streamSize: UInt32 = 0
        guard AudioObjectGetPropertyDataSize(deviceID, &streamAddr, 0, nil, &streamSize) == noErr,
              streamSize > 0 else {
            return false
        }
        let rawBuf = UnsafeMutableRawPointer.allocate(
            byteCount: Int(streamSize),
            alignment: MemoryLayout<AudioBufferList>.alignment
        )
        defer { rawBuf.deallocate() }
        guard AudioObjectGetPropertyData(deviceID, &streamAddr, 0, nil, &streamSize, rawBuf) == noErr else {
            return false
        }
        let bufferList = UnsafeMutableAudioBufferListPointer(rawBuf.assumingMemoryBound(to: AudioBufferList.self))
        let totalInputChannels = bufferList.reduce(0) { $0 + Int($1.mNumberChannels) }
        return totalInputChannels > 0
    }

    /// True when the default input and output are the two halves of one Bluetooth headset (e.g. AirPods).
    /// Replies then play into the ears, so there is no speaker echo to cancel, and setting up
    /// VoiceProcessingIO on a Bluetooth headset was measured to block for about 25 s.
    public static func defaultDevicesAreOneBluetoothHeadset() -> Bool {
        func device(_ selector: AudioObjectPropertySelector) -> (uid: String, transport: UInt32)? {
            var id = AudioDeviceID(kAudioObjectUnknown)
            var size = UInt32(MemoryLayout<AudioDeviceID>.size)
            var addr = AudioObjectPropertyAddress(mSelector: selector, mScope: kAudioObjectPropertyScopeGlobal,
                                                  mElement: kAudioObjectPropertyElementMain)
            guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &addr, 0, nil, &size, &id) == noErr,
                  id != kAudioObjectUnknown else { return nil }
            var transport: UInt32 = 0
            size = UInt32(MemoryLayout<UInt32>.size)
            addr.mSelector = kAudioDevicePropertyTransportType
            guard AudioObjectGetPropertyData(id, &addr, 0, nil, &size, &transport) == noErr else { return nil }
            var uid: Unmanaged<CFString>?
            size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
            addr.mSelector = kAudioDevicePropertyDeviceUID
            guard AudioObjectGetPropertyData(id, &addr, 0, nil, &size, &uid) == noErr,
                  let name = uid?.takeRetainedValue() as String? else { return nil }
            return (name, transport)
        }
        guard let input = device(kAudioHardwarePropertyDefaultInputDevice),
              let output = device(kAudioHardwarePropertyDefaultOutputDevice) else { return false }
        return isOneBluetoothHeadset(inputUID: input.uid, inputTransport: input.transport,
                                     outputUID: output.uid, outputTransport: output.transport)
    }

    /// Bluetooth headsets show up as "<address>:input" and "<address>:output".
    static func isOneBluetoothHeadset(inputUID: String, inputTransport: UInt32,
                                      outputUID: String, outputTransport: UInt32) -> Bool {
        let bluetooth = [kAudioDeviceTransportTypeBluetooth, kAudioDeviceTransportTypeBluetoothLE]
        guard bluetooth.contains(inputTransport), bluetooth.contains(outputTransport),
              inputUID.hasSuffix(":input"), outputUID.hasSuffix(":output") else { return false }
        return inputUID.dropLast(":input".count) == outputUID.dropLast(":output".count)
    }

    /// Channel 0 when active, otherwise the loudest. With echo cancellation always channel 0: the others are not cleaned, and
    /// they are the louder ones exactly when a video has just been removed from it.
    static func channel(peaks: [Float], echoCancelled: Bool) -> Int {
        if echoCancelled || (peaks.first ?? 0) > 1e-5 { return 0 }
        return peaks.indices.max { peaks[$0] < peaks[$1] || (peaks[$0] == peaks[$1] && $0 > $1) } ?? 0
    }

    /// True when replies play into headphones, whatever microphone is used. Then there is no echo to cancel.
    /// Setting up VoiceProcessingIO hung macOS's audio service for 15 s until the system restarted it, which
    /// also dropped a Continuity (iPhone) microphone, so it is only used with loudspeakers.
    public static func repliesPlayIntoHeadphones() -> Bool {
        func value<T: BitwiseCopyable>(_ id: AudioObjectID, _ selector: AudioObjectPropertySelector, _ scope: AudioObjectPropertyScope, _ start: T) -> T? {
            var addr = AudioObjectPropertyAddress(mSelector: selector, mScope: scope, mElement: kAudioObjectPropertyElementMain)
            var found = start
            var size = UInt32(MemoryLayout<T>.size)
            return AudioObjectGetPropertyData(id, &addr, 0, nil, &size, &found) == noErr ? found : nil
        }
        let global = kAudioObjectPropertyScopeGlobal
        guard let output = value(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultOutputDevice, global, AudioDeviceID(kAudioObjectUnknown)),
              output != kAudioObjectUnknown else { return false }
        func text(_ id: AudioObjectID, _ selector: AudioObjectPropertySelector) -> String {
            var addr = AudioObjectPropertyAddress(mSelector: selector, mScope: global, mElement: kAudioObjectPropertyElementMain)
            var found: Unmanaged<CFString>?
            var size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
            guard AudioObjectGetPropertyData(id, &addr, 0, nil, &size, &found) == noErr else { return "" }
            return (found?.takeRetainedValue() as String?) ?? ""
        }
        var addr = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDevices, mScope: global, mElement: kAudioObjectPropertyElementMain)
        var size: UInt32 = 0
        AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject), &addr, 0, nil, &size)
        var ids = [AudioDeviceID](repeating: 0, count: Int(size) / MemoryLayout<AudioDeviceID>.size)
        AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &addr, 0, nil, &size, &ids)
        let microphones = ids.filter { id in
            var streams = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyStreams, mScope: kAudioObjectPropertyScopeInput, mElement: kAudioObjectPropertyElementMain)
            var bytes: UInt32 = 0
            return AudioObjectGetPropertyDataSize(id, &streams, 0, nil, &bytes) == noErr && bytes > 0
        }
        return isHeadphones(transport: value(output, kAudioDevicePropertyTransportType, global, UInt32(0)) ?? 0,
                            source: value(output, kAudioDevicePropertyDataSource, kAudioObjectPropertyScopeOutput, UInt32(0)) ?? 0,
                            name: text(output, kAudioObjectPropertyName),
                            microphoneNames: microphones.map { text($0, kAudioObjectPropertyName) })
    }

    /// A Bluetooth / USB device that is also a microphone, i.e. a headset. The headphone jack does not count: macOS calls it
    /// "headphones" whatever is plugged in, and the user's loudspeakers are (every video was heard as speech).
    static func isHeadphones(transport: UInt32, source: UInt32, name: String, microphoneNames: [String]) -> Bool {
        let worn = [kAudioDeviceTransportTypeBluetooth, kAudioDeviceTransportTypeBluetoothLE, kAudioDeviceTransportTypeUSB]
        return worn.contains(transport) && !name.isEmpty && microphoneNames.contains(name)
    }

    public init(defaultInputDeviceAvailable: @escaping () -> Bool = MicCaptureEngine.systemHasDefaultAudioInputDevice) {
        self.defaultInputDeviceAvailable = defaultInputDeviceAvailable
        self.targetFormat = AVAudioFormat(
            commonFormat: .pcmFormatInt16,
            sampleRate: 24_000,
            channels: 1,
            interleaved: true
        )!
    }

    deinit {
        if let block = outputListener {
            var addr = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDefaultOutputDevice, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
            AudioObjectRemovePropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &addr, controlQueue, block)
        }
        if let obs = configChangeObserver {
            NotificationCenter.default.removeObserver(obs)
        }
    }

    /// Opening a Bluetooth mic can block for seconds, so engine start/stop run off the main thread, in order.
    private let controlQueue = DispatchQueue(label: "io.github.ikarugaikoi.ariel.mic-control", qos: .userInitiated)
    private var wantsRunning = false  // touched only on controlQueue

    public func start() {
        guard defaultInputDeviceAvailable() else {
            onError?("No default microphone input device found — voice input disabled (check System Settings → Sound → Input)")
            return
        }
        controlQueue.async { [weak self] in
            self?.wantsRunning = true
            self?.startBlocking()
        }
    }

    /// Every quit of an Ariel that had used echo cancellation was followed by 11-20 s without sound on the whole Mac, until
    /// macOS restarted its audio service (7 of 7); the 8 that had not used it quit cleanly. So it is switched off
    /// on each engine that had it, also the ones set aside, before the app goes.
    private func giveBackVoiceProcessing() {
        lock.lock()
        defer { lock.unlock() }
        let used = retired + (usedVoiceProcessing ? [engine] : [])
        guard !used.isEmpty else { return }
        var off = 0
        for old in used {
            if old.isRunning { old.stop() }
            var failure: String?
            if let raised = MSCatchException({
                do { try old.inputNode.setVoiceProcessingEnabled(false) } catch { failure = error.localizedDescription }
            }) { failure = raised }
            if let failure {
                msLog("Ariel: Voice processing could not be switched off (%@)", failure)
            } else {
                off += 1
            }
        }
        usedVoiceProcessing = false
        msLog("Ariel: Voice processing switched off on %d of %d engine(s) before quitting", off, used.count)
    }

    /// Before quitting: an app that dies with the microphone open left macOS's audio service hung for 15-20 s.
    public func stopAndWait(upTo seconds: Double) {
        let done = DispatchSemaphore(value: 0)
        controlQueue.async { [weak self] in
            self?.wantsRunning = false
            self?.stopBlocking()
            self?.giveBackVoiceProcessing()
            done.signal()
        }
        if done.wait(timeout: .now() + seconds) == .timedOut { msLog("Ariel: Microphone did not stop in time") }
    }

    public func stop() {
        controlQueue.async { [weak self] in
            self?.wantsRunning = false
            self?.stopBlocking()
        }
    }

    private func startBlocking() {
        lock.lock()
        if isRunning {
            lock.unlock()
            return
        }

        guard defaultInputDeviceAvailable() else {
            isRunning = false
            lock.unlock()
            msLog("Ariel: No default audio input device available; skipping microphone capture")
            onError?("No default microphone input device found — voice input disabled (check System Settings → Sound → Input)")
            return
        }

        let status = AVCaptureDevice.authorizationStatus(for: .audio)
        switch status {
        case .denied, .restricted:
            lock.unlock()
            onError?("Microphone permission denied — enable Ariel in System Settings → Privacy & Security → Microphone")
            return
        case .notDetermined:
            if isRequestingPermission {
                lock.unlock()
                return
            }
            isRequestingPermission = true
            lock.unlock()
            AVCaptureDevice.requestAccess(for: .audio) { [weak self] granted in
                guard let self else { return }
                self.lock.lock()
                self.isRequestingPermission = false
                self.lock.unlock()
                if granted {
                    self.controlQueue.async { if self.wantsRunning { self.startBlocking() } }
                } else {
                    self.onError?("Microphone permission denied — enable Ariel in System Settings → Privacy & Security → Microphone")
                }
            }
            return
        case .authorized:
            break
        @unknown default:
            break
        }

        let loudspeakers = Self.repliesPlayThroughLoudspeakers()
        let useAEC = loudspeakers && !aecDisabledByFallback
        watchOutput()
        let began = ProcessInfo.processInfo.systemUptime
        let started = startEngineLocked(useAEC: useAEC)
        msLog("Ariel: Microphone start took %.1fs (echo cancellation %@)",
              ProcessInfo.processInfo.systemUptime - began, useAEC ? "on" : "off")
        if !started && useAEC {
            msLog("Ariel: Retrying microphone capture without VoiceProcessingIO")
            aecDisabledByFallback = true
            _ = startEngineLocked(useAEC: false)
        }
        let ok = isRunning
        let hearsItself = loudspeakers && !voiceProcessingActive
        lock.unlock()
        if ok {
            onHearsItself?(hearsItself)
        } else {
            onError?("Microphone engine failed to start — check System Settings → Sound → Input")
        }
    }

    private func startEngineLocked(useAEC: Bool) -> Bool {
        if let obs = configChangeObserver {
            NotificationCenter.default.removeObserver(obs)
            configChangeObserver = nil
        }
        isRestartScheduled = false
        guard defaultInputDeviceAvailable() else {
            if engine.isRunning {
                engine.stop()
            }
            isRunning = false
            return false
        }

        // Every start gets a new engine. A reused one keeps believing in the format the device had before
        // (AirPods go from 48 to 24 kHz when their microphone opens): installTap raised and killed the app, or the
        // engine failed to start again and again. Engines that used voice processing are kept, stopped, because
        // freeing those can crash (Issue #21); there are only a few in a day.
        if engine.isRunning {
            engine.inputNode.removeTap(onBus: 0)
            engine.stop()
        }
        if usedVoiceProcessing { retired.append(engine) }
        usedVoiceProcessing = false
        engine = AVAudioEngine()
        let inputNode = engine.inputNode

        self.converter = nil
        self.monoSourceFormat = nil
        self.activeInputFormat = nil
        self.voiceProcessingActive = false
        self.consecutiveZeroBuffers = 0
        self.isDeliveringZeroSilence = false

        // Guard against missing/disconnected input device before invoking VoiceProcessingIO or installTap,
        // both of which can raise an uncatchable ObjC NSException when hardware format is 0 Hz / 0 ch (Issue #27).
        let rawInputFmt = inputNode.inputFormat(forBus: 0)
        guard rawInputFmt.sampleRate > 0 && rawInputFmt.channelCount > 0 else {
            msLog("Ariel: Input node has invalid hardware format (%.0f Hz, %d ch); skipping engine start",
                  rawInputFmt.sampleRate, rawInputFmt.channelCount)
            isRunning = false
            return false
        }

        if useAEC {
            do {
                usedVoiceProcessing = true
                var failure: Error?
                if let raised = MSCatchException({ do { try inputNode.setVoiceProcessingEnabled(true) } catch { failure = error } }) {
                    failure = NSError(domain: "io.github.ikarugaikoi.ariel.mic", code: 1, userInfo: [NSLocalizedDescriptionKey: raised])
                }
                if let failure { throw failure }
                inputNode.isVoiceProcessingBypassed = false
                inputNode.isVoiceProcessingAGCEnabled = true
                inputNode.voiceProcessingOtherAudioDuckingConfiguration = AVAudioVoiceProcessingOtherAudioDuckingConfiguration(
                    enableAdvancedDucking: false,
                    duckingLevel: .min
                )
                // Voice processing also expects sound to play. With nothing connected there it failed about 94 times a second
                // and wrote three lines into the system log each time; the mixer hands it silence.
                _ = engine.mainMixerNode
                voiceProcessingActive = true
            } catch {
                voiceProcessingActive = false
                msLog("Ariel: VoiceProcessing AEC unavailable (%@); using raw mic", error.localizedDescription)
            }
        }

        let hwFormat = inputNode.outputFormat(forBus: 0)
        guard hwFormat.sampleRate > 0 && hwFormat.channelCount > 0 else {
            msLog("Ariel: Input node output format invalid after setup (%.0f Hz, %d ch); skipping tap",
                  hwFormat.sampleRate, hwFormat.channelCount)
            isRunning = false
            return false
        }
        configureConverter(for: hwFormat)

        let tapBufferFrames = AVAudioFrameCount(max(512, Int(hwFormat.sampleRate * 0.02)))
        do {
            var failure: Error?
            // `format: nil` follows whatever the device delivers now; processInputBuffer adapts the converter to it.
            let raised = MSCatchException {
                inputNode.removeTap(onBus: 0)
                inputNode.installTap(onBus: 0, bufferSize: tapBufferFrames, format: nil) { [weak self] buffer, _ in
                    self?.processInputBuffer(buffer)
                }
                self.engine.prepare()
                do { try self.engine.start() } catch { failure = error }
            }
            if let raised {
                msLog("Ariel: Microphone not ready (%@); will try again", raised)
                isRunning = false
                return false
            }
            if let failure { throw failure }
            isRunning = true
            lastEngineStartAt = ProcessInfo.processInfo.systemUptime
            configChangeObserver = NotificationCenter.default.addObserver(
                forName: .AVAudioEngineConfigurationChange,
                object: engine,
                queue: nil
            ) { [weak self] _ in
                // Stopping a Bluetooth engine can block too, so this also stays off the main thread.
                self?.controlQueue.async { self?.handleAudioRouteChange() }
            }
            return true
        } catch {
            inputNode.removeTap(onBus: 0)
            engine.stop()
            isRunning = false
            return false
        }
    }

    private func handleAudioRouteChange() {
        lock.lock()
        guard isRunning else {
            lock.unlock()
            return
        }
        let now = ProcessInfo.processInfo.systemUptime
        // Ignore immediate self-triggered configuration-change notifications fired right as the engine starts
        // (but AirPods switching to their microphone also arrives this early, and then the engine has really stopped).
        if (now - lastEngineStartAt) < 0.75, engine.isRunning {
            lock.unlock()
            return
        }
        recentRouteChangeTimestamps = recentRouteChangeTimestamps.filter { (now - $0) <= 8.0 }
        recentRouteChangeTimestamps.append(now)

        if voiceProcessingActive && !aecDisabledByFallback && recentRouteChangeTimestamps.count >= 4 {
            msLog("Ariel: Repeated audio configuration changes with VoiceProcessingIO; falling back to raw microphone")
            aecDisabledByFallback = true
            recentRouteChangeTimestamps.removeAll()
        }

        let delay: TimeInterval = recentRouteChangeTimestamps.count >= 4 ? 2.0 : 0.40
        restartGeneration &+= 1
        let gen = restartGeneration
        isRestartScheduled = true
        if let obs = configChangeObserver {
            NotificationCenter.default.removeObserver(obs)
            configChangeObserver = nil
        }
        engine.inputNode.removeTap(onBus: 0)
        if engine.isRunning {
            engine.stop()
        }
        isRunning = false
        lock.unlock()

        msLog("Ariel: Audio hardware configuration changed; restarting microphone stream in %.2fs", delay)
        controlQueue.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self else { return }
            self.lock.lock()
            let shouldProceed = self.isRestartScheduled && (self.restartGeneration == gen)
            self.isRestartScheduled = false
            self.lock.unlock()
            if shouldProceed && self.wantsRunning {
                self.startBlocking()
            }
        }
    }

    private static func repliesPlayThroughLoudspeakers() -> Bool { !defaultDevicesAreOneBluetoothHeadset() && !repliesPlayIntoHeadphones() }

    static func currentDevices() -> String {
        [kAudioHardwarePropertyDefaultInputDevice, kAudioHardwarePropertyDefaultOutputDevice].map { selector -> String in
            var id = AudioDeviceID(kAudioObjectUnknown)
            var size = UInt32(MemoryLayout<AudioDeviceID>.size)
            var addr = AudioObjectPropertyAddress(mSelector: selector, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
            AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &addr, 0, nil, &size, &id)
            var uid: Unmanaged<CFString>?
            size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
            addr.mSelector = kAudioDevicePropertyDeviceUID
            guard AudioObjectGetPropertyData(id, &addr, 0, nil, &size, &uid) == noErr else { return "-" }
            return (uid?.takeRetainedValue() as String?) ?? "-"
        }.joined(separator: " > ")
    }

    /// From headphones to loudspeakers or back: without voice processing the engine never hears about the output.
    private func watchOutput() {
        guard outputListener == nil else { return }
        let block: AudioObjectPropertyListenerBlock = { [weak self] _, _ in
            self?.controlQueue.asyncAfter(deadline: .now() + 1.5) { [weak self] in
                guard let self, self.wantsRunning else { return }
                self.lock.lock()
                let loudspeakers = Self.repliesPlayThroughLoudspeakers()
                let change = self.isRunning && self.voiceProcessingActive != (loudspeakers && !self.aecDisabledByFallback)
                self.lock.unlock()
                guard change else {
                    self.onHearsItself?(loudspeakers && !self.voiceProcessingActive)
                    return
                }
                msLog("Ariel: Sound output changed; echo cancellation switches over")
                self.stopBlocking()
                self.startBlocking()
            }
        }
        var addr = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDefaultOutputDevice, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
        if AudioObjectAddPropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &addr, controlQueue, block) == noErr { outputListener = block }
    }

    private func fallbackToRawMic() {
        controlQueue.async { [weak self] in
            guard let self else { return }
            self.lock.lock()
            guard self.isRunning, self.voiceProcessingActive, !self.aecDisabledByFallback else {
                self.lock.unlock()
                return
            }
            msLog("Ariel: VoiceProcessingIO delivered silent zeros; switching automatically to raw microphone")
            self.aecDisabledByFallback = true
            self.isRunning = false
            _ = self.startEngineLocked(useAEC: false)
            self.lock.unlock()
            self.onHearsItself?(true)
        }
    }

    private func stopBlocking() {
        lock.lock()
        defer { lock.unlock() }
        restartGeneration &+= 1
        isRestartScheduled = false
        if let obs = configChangeObserver {
            NotificationCenter.default.removeObserver(obs)
            configChangeObserver = nil
        }
        guard isRunning else { return }
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        isRunning = false
    }

    private func configureConverter(for input: AVAudioFormat) {
        // Apple Silicon VoiceProcessingIO and multi-channel audio interfaces expose >1 deinterleaved
        // Float32 channels without a channel layout; extract the active mono channel first.
        if input.channelCount > 1,
           input.commonFormat == .pcmFormatFloat32,
           !input.isInterleaved,
           let mono = AVAudioFormat(standardFormatWithSampleRate: input.sampleRate, channels: 1),
           let conv = AVAudioConverter(from: mono, to: targetFormat) {
            activeInputFormat = input
            monoSourceFormat = mono
            converter = conv
            return
        }
        if let conv = AVAudioConverter(from: input, to: targetFormat) {
            if input.channelCount > 1 {
                conv.channelMap = [0]
            }
            activeInputFormat = input
            monoSourceFormat = nil
            converter = conv
        }
    }

    private func processInputBuffer(_ inputBuffer: AVAudioPCMBuffer) {
        guard !isMuted else {
            onPCMChunk?(Data(), 0)
            return
        }
        if converter == nil || activeInputFormat != inputBuffer.format {
            configureConverter(for: inputBuffer.format)
        }
        guard let converter else { return }

        var source = inputBuffer
        if let monoFmt = monoSourceFormat,
           let src = inputBuffer.floatChannelData,
           inputBuffer.frameLength > 0,
           let monoBuf = AVAudioPCMBuffer(pcmFormat: monoFmt, frameCapacity: inputBuffer.frameLength),
           let dst = monoBuf.floatChannelData {
            monoBuf.frameLength = inputBuffer.frameLength
            let chCount = Int(inputBuffer.format.channelCount)
            let frameLen = Int(inputBuffer.frameLength)
            let probeCount = min(frameLen, 128)
            let bestCh = Self.channel(peaks: (0..<max(1, chCount)).map { c in
                (0..<probeCount).reduce(Float(0)) { max($0, abs(src[c][$1])) }
            }, echoCancelled: voiceProcessingActive)
            memcpy(dst[0], src[bestCh], frameLen * MemoryLayout<Float>.size)
            source = monoBuf
        }

        let ratio = targetFormat.sampleRate / max(1.0, source.format.sampleRate)
        let capacity = AVAudioFrameCount(max(256, Int(ceil(Double(source.frameLength) * ratio)) + 64))
        guard let outBuffer = AVAudioPCMBuffer(pcmFormat: targetFormat, frameCapacity: capacity) else { return }

        var supplied = false
        var convError: NSError?
        let status = converter.convert(to: outBuffer, error: &convError) { _, outStatus in
            if supplied {
                outStatus.pointee = .noDataNow
                return nil
            }
            supplied = true
            outStatus.pointee = .haveData
            return source
        }

        guard status != .error, convError == nil, outBuffer.frameLength > 0,
              let channelPtr = outBuffer.int16ChannelData?[0] else {
            return
        }

        let sampleCount = Int(outBuffer.frameLength)
        let byteCount = sampleCount * MemoryLayout<Int16>.size
        let pcmData = Data(bytes: channelPtr, count: byteCount)

        var sumSq: Double = 0
        for i in 0..<sampleCount {
            let s = Double(channelPtr[i]) / 32768.0
            sumSq += s * s
        }
        // A removed video leaves less than one 16-bit step. Only exact zeros in the original mean that nothing is delivered.
        var dead = sumSq == 0
        if dead, voiceProcessingActive, let f = source.floatChannelData?[0] {
            dead = !(0..<Int(source.frameLength)).contains { f[$0] != 0 }
        }
        if dead {
            consecutiveZeroBuffers += 1
            if voiceProcessingActive && !aecDisabledByFallback && consecutiveZeroBuffers == 35 {
                // Virtual audio drivers (ToDesk/Sunlogin/Tencent Meeting/HDMI) can zero out VoiceProcessingIO;
                // automatically switch to raw mic capture instead of staying silent!
                fallbackToRawMic()
                return
            }
            if consecutiveZeroBuffers == 75 {
                isDeliveringZeroSilence = true
                msLog("Ariel: Microphone input delivered 75 consecutive silent buffers (check System Settings -> Sound -> Input)")
            }
        } else {
            consecutiveZeroBuffers = 0
            if isDeliveringZeroSilence {
                isDeliveringZeroSilence = false
            }
        }
        if isHushed {
            onPCMChunk?(Data(count: byteCount), 0)
            return
        }
        let rms = sqrt(sumSq / Double(max(1, sampleCount)))
        // Boost gently into visual 0...1 range
        let visualLevel = Float(min(1.0, rms * 6.5))

        onPCMChunk?(pcmData, visualLevel)
    }
}

import AVFoundation
import CoreAudio
import CoreGraphics
import Foundation
import ObjCGuard
import Testing
@testable import MiniSkydiveKit

@Suite("Microphone, screen and voice")
struct EngineTests {
    private func pixels(_ width: Int = 320, _ height: Int = 180, _ level: UInt8, mark: CGRect? = nil) -> CVPixelBuffer {
        var made: CVPixelBuffer?
        CVPixelBufferCreate(nil, width, height, kCVPixelFormatType_32BGRA, [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &made)
        let buffer = made!
        CVPixelBufferLockBaseAddress(buffer, [])
        defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
        let base = CVPixelBufferGetBaseAddress(buffer)!, row = CVPixelBufferGetBytesPerRow(buffer)
        memset(base, Int32(level), row * height)
        if let mark {
            for y in Int(mark.minY)..<Int(mark.maxY) { memset(base + y * row + Int(mark.minX) * 4, 255 - Int32(level), Int(mark.width) * 4) }
        }
        return buffer
    }

    @Test("MicCaptureEngine skips cleanly")
    func micCaptureSkipsWithoutDefaultInputDevice() {
        let engine = MicCaptureEngine(defaultInputDeviceAvailable: { false })
        var receivedError: String?
        engine.onError = { msg in
            receivedError = msg
        }

        engine.start()

        #expect(engine.isRunning == false)
        #expect(engine.voiceProcessingActive == false)
        #expect(receivedError?.contains("No default microphone input device") == true)

        // Calling stop() after skipped start must also remain a safe no-op
        engine.stop()
        #expect(engine.isRunning == false)
    }

    @Test("An audio format that no longer matches the device is reported, not a crash")
    func audioExceptionIsCaught() {
        #expect(MSCatchException {} == nil)
        // The same call and the same kind of mismatch that took the app down when AirPods changed their format.
        let engine = AVAudioEngine()
        let player = AVAudioPlayerNode()
        engine.attach(player)
        let bad = AVAudioFormat(standardFormatWithSampleRate: 8_000, channels: 1)!
        let reason = MSCatchException {
            player.installTap(onBus: 0, bufferSize: 512, format: bad) { _, _ in }
            player.installTap(onBus: 0, bufferSize: 512, format: bad) { _, _ in }  // a second tap always raises
        }
        #expect(reason?.isEmpty == false)
    }

    @Test("Echo cancellation is skipped only when one Bluetooth headset is both microphone and speaker")
    func oneBluetoothHeadsetDetection() {
        let bt = kAudioDeviceTransportTypeBluetooth, usb = kAudioDeviceTransportTypeUSB
        func check(_ i: String, _ it: UInt32, _ o: String, _ ot: UInt32) -> Bool {
            MicCaptureEngine.isOneBluetoothHeadset(inputUID: i, inputTransport: it, outputUID: o, outputTransport: ot)
        }
        #expect(check("AA-BB:input", bt, "AA-BB:output", bt))
        #expect(!check("AA-BB:input", bt, "CC-DD:output", bt))
        #expect(!check("AA-BB:input", bt, "BuiltInSpeakerDevice", kAudioDeviceTransportTypeBuiltIn))
        #expect(!check("AA-BB:input", usb, "AA-BB:output", usb))
    }

    @Test("Echo cancellation is for loudspeakers: headphones are told apart from them")
    func headphoneDetection() {
        let bt = kAudioDeviceTransportTypeBluetooth, usb = kAudioDeviceTransportTypeUSB, builtIn = kAudioDeviceTransportTypeBuiltIn
        let mics = ["AirPods Pro", "AKG N9 Hybrid", "iPhone のマイク"]
        func check(_ t: UInt32, _ source: UInt32, _ name: String) -> Bool {
            MicCaptureEngine.isHeadphones(transport: t, source: source, name: name, microphoneNames: mics)
        }
        #expect(check(bt, 0, "AirPods Pro"))
        #expect(check(usb, 0, "AKG N9 Hybrid"))
        #expect(!check(builtIn, 0x6864_706E, "外部ヘッドフォン"))  // loudspeakers can be plugged in there
        #expect(!check(builtIn, 0x6973_706B, "Mac Studioのスピーカー"))
        #expect(!check(kAudioDeviceTransportTypeDisplayPort, 0, "EV2740X"))
        #expect(!check(bt, 0, "Kitchen Speaker"))
        #expect(!check(usb, 0, ""))
    }

    @Test("A cleaned microphone is never swapped for a louder channel that still holds the video")
    func echoCancelledChannel() {
        #expect(MicCaptureEngine.channel(peaks: [0.000_001, 0.2, 0.3], echoCancelled: true) == 0)
        #expect(MicCaptureEngine.channel(peaks: [0, 0.2, 0.3], echoCancelled: true) == 0)
        #expect(MicCaptureEngine.channel(peaks: [0, 0.2, 0.3], echoCancelled: false) == 2)
        #expect(MicCaptureEngine.channel(peaks: [0.1, 0.2, 0.3], echoCancelled: false) == 0)
        #expect(MicCaptureEngine.channel(peaks: [0, 0], echoCancelled: false) == 0)
        #expect(!MicCaptureEngine.currentDevices().isEmpty)
    }

    @Test("A single change is looked at at once; a video settles at about five pictures a second")
    func framePacing() {
        var pacer = FramePacer()
        #expect(pacer.wait(now: 100) == 0)
        pacer.looked(now: 100); pacer.sent(now: 100)
        #expect(abs(pacer.wait(now: 100.01) - 0.03) < 1e-6)
        #expect(pacer.wait(now: 100.5) == 0)
        var video = FramePacer(), sent = 0
        for tick in 0..<600 {
            let now = 200 + Double(tick) / 60
            if video.wait(now: now) == 0 { video.looked(now: now); video.sent(now: now); sent += 1 }
        }
        #expect(sent >= 45 && sent <= 80)
        #expect(video.wait(now: 212.5) == 0)
    }

    @Test("A picture kept back on one display never goes out as the picture of the next one")
    func heldPictureStaysWithItsDisplay() async throws {
        final class Box: @unchecked Sendable { var sent: [Int] = [] }
        let engine = ScreenCaptureEngine(forReal: false), got = Box()
        engine.onFrame = { _, meta in got.sent.append(meta.displayId) }
        let first = CaptureRun(of: NSObject(), display: 11), second = CaptureRun(of: NSObject(), display: 22)
        engine.sampleQueue.sync {
            engine.run = first
            let now = CFAbsoluteTimeGetCurrent()
            engine.take(pixels(320, 180, 10), for: first, now: now)
            engine.take(pixels(320, 180, 200), for: first, now: now)  // too soon: kept back
            engine.run = second
            engine.take(pixels(320, 180, 90), for: second, now: CFAbsoluteTimeGetCurrent())
        }
        try await Task.sleep(nanoseconds: 300_000_000)
        engine.sampleQueue.sync { #expect(got.sent == [11, 22]) }
        // without a switch the kept picture does go out
        engine.sampleQueue.sync {
            let now = CFAbsoluteTimeGetCurrent()
            engine.take(pixels(320, 180, 10), for: second, now: now)
            engine.take(pixels(320, 180, 250), for: second, now: now)
        }
        try await Task.sleep(nanoseconds: 300_000_000)
        engine.sampleQueue.sync { #expect(got.sent == [11, 22, 22, 22]) }
    }

    @Test("Starting and stopping the capture take turns, in the order they were asked for")
    func captureTurns() async {
        final class Log: @unchecked Sendable { let lock = NSLock(); var steps: [String] = []; func add(_ s: String) { lock.lock(); steps.append(s); lock.unlock() } }
        let engine = ScreenCaptureEngine(forReal: false), log = Log()
        async let slow: Void = engine.inTurn { log.add("start"); try? await Task.sleep(nanoseconds: 80_000_000); log.add("started") }
        try? await Task.sleep(nanoseconds: 20_000_000)
        async let stop: Void = engine.inTurn { log.add("stop") }
        _ = await (slow, stop)
        #expect(log.steps == ["start", "started", "stop"])
    }

    @Test("Every bubble has an end, also a sentence that is never finished")
    func bubblesEnd() {
        let draft = LiveBubble(text: "啊，等一下，我想一个问题", isTranscript: true, isFinal: false)
        #expect(draft.isDraft && draft.life == 6)
        #expect(!LiveBubble(text: "好", isTranscript: true).isDraft && LiveBubble(text: "好", isTranscript: true).life == 3)
        #expect(LiveBubble(text: "要我按吗？", asksForOK: true).life == 60)
        #expect(LiveBubble(text: String(repeating: "字", count: 900)).life == 20)
    }

    @Test("SpeechOutputEngine detects Chinese vs English language tags and supports safe silent stop")
    func speechOutputLanguageDetectionAndStop() {
        #expect(SpeechOutputEngine.detectBCP47Language(for: "你好，副屏现在显示的是终端窗口") == "zh-CN")
        #expect(SpeechOutputEngine.detectBCP47Language(for: "Opened the terminal window on your secondary monitor.") == "en-US")

        let tts = SpeechOutputEngine()
        #expect(tts.isSpeaking == false)
        // Whitespace-only input must never trigger audio output
        tts.speakNative(text: "   \n  ")
        #expect(tts.isSpeaking == false)
        tts.stop()
        #expect(tts.isSpeaking == false)
    }

    @Test("A changed part is found, an unchanged picture is not, and a slow fade is noticed in the end")
    func changes() {
        let eye = FrameDiffEstimator()
        #expect(eye.changed(pixels(1280, 720, 40)) == 1)  // the first
        eye.markSent()
        #expect(eye.changed(pixels(1280, 720, 40)) == 0)
        let found = eye.changed(pixels(1280, 720, 40, mark: CGRect(x: 100, y: 160, width: 300, height: 200)))!
        #expect(found > 0.03 && found < 0.12)
        #expect(eye.changed(pixels(1280, 720, 40, mark: CGRect(x: 900, y: 0, width: 200, height: 18))) == 0)  // the clock in the menu bar
        var noticed = 0
        for level in stride(from: 42, through: 120, by: 2) where eye.changed(pixels(1280, 720, UInt8(level)))! >= 0.004 {
            eye.markSent()
            noticed += 1
        }
        #expect(noticed >= 3)
    }

    @Test("Two far corners are two tiles, not the whole screen")
    func corners() {
        let before = [UInt8](repeating: 40, count: 160)
        var now = before
        (now[16], now[159]) = (220, 220)
        #expect(FrameDiffEstimator.share(of: now, unlike: before, across: 16, down: 10) == 2.0 / 144)
        (now[16], now[159], now[14], now[152]) = (40, 40, 250, 250)  // the menu bar, and where captions are
        #expect(FrameDiffEstimator.share(of: now, unlike: before, across: 16, down: 10) == 0)
    }

    @Test("Which display is meant: macOS's own numbers are not the third, second and first")
    func displays() {
        let ids: [CGDirectDisplayID] = [5, 3, 2]
        #expect(ScreenCaptureEngine.display(for: "auto", among: ids) == nil)
        #expect(ScreenCaptureEngine.display(for: "id:3", among: ids) == 3 && ScreenCaptureEngine.display(for: "3", among: ids) == 2)
        #expect(ScreenCaptureEngine.display(for: "id:7", among: ids) == nil && ScreenCaptureEngine.display(for: "4", among: ids) == nil)
    }

    @Test("A portrait display keeps its shape")
    func sizes() {
        #expect(ScreenCaptureEngine.scaledDimensions(width: 1080, height: 1920, maxEdge: 1280) == (720, 1280))
        #expect(ScreenCaptureEngine.scaledDimensions(width: 1921, height: 1081, maxEdge: 1921) == (1920, 1080))
    }
}

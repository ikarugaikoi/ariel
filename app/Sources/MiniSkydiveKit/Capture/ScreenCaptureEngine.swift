// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import CoreGraphics
import CoreImage
import CoreMedia
import CoreVideo
import Foundation
import ImageIO
import ScreenCaptureKit
import UniformTypeIdentifiers

public struct CapturedFrameMeta: Equatable, Sendable {
    public let sequence: UInt32
    public let displayId: Int
    public let displayBounds: [Int] // [originX, originY, widthPt, heightPt] in global Quartz logical points
    public let changeRatio: Double // share of the screen that has changed, 0...1
}

/// How much of the screen has changed, by the brightness of 64 x 36 tiles.
final class FrameDiffEstimator {
    static let across = 64, down = 36
    private var sent: [UInt8]?
    private var latest: [UInt8]?

    /// Compares with the last picture that was sent, not the last one seen. At 60 looks a second a slow fade changes too little
    /// from one look to the next and would never be reported.
    func markSent() { sent = latest }

    /// Straight from the captured pixels. Most looks find no change, and turning each one into an image first took a quarter of a
    /// processor core at 60 looks a second.
    func changed(_ buffer: CVPixelBuffer) -> Double? {
        guard CVPixelBufferGetPixelFormatType(buffer) == kCVPixelFormatType_32BGRA,
              CVPixelBufferLockBaseAddress(buffer, .readOnly) == kCVReturnSuccess else { return nil }
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        let across = Self.across, down = Self.down, points = 6  // points per tile and direction
        let w = CVPixelBufferGetWidth(buffer), h = CVPixelBufferGetHeight(buffer), row = CVPixelBufferGetBytesPerRow(buffer)
        guard w >= across, h >= down, let base = CVPixelBufferGetBaseAddress(buffer)?.assumingMemoryBound(to: UInt8.self) else { return nil }
        var tiles = [UInt8](repeating: 0, count: across * down)
        for gy in 0..<down {
            for gx in 0..<across {
                var sum = 0
                for py in 0..<points {
                    let line = base + ((gy * points + py) * 2 + 1) * h / (2 * down * points) * row
                    for px in 0..<points {
                        let p = line + ((gx * points + px) * 2 + 1) * w / (2 * across * points) * 4
                        sum += (Int(p[0]) * 29 + Int(p[1]) * 150 + Int(p[2]) * 77) >> 8
                    }
                }
                tiles[gy * across + gx] = UInt8(min(255, sum / (points * points)))
            }
        }
        latest = tiles
        return sent.map { Self.share(of: tiles, unlike: $0) } ?? 1
    }

    /// The top row does not count, where the clock and the meters of the menu bar are, nor does the middle of the bottom, the place
    /// of Ariel's captions.
    static func share(of now: [UInt8], unlike before: [UInt8], across: Int = across, down: Int = down) -> Double {
        let captions = Int(Double(down) * 0.76)..., middle = Int(Double(across) * 0.22)..<Int(Double(across) * 0.78)
        var changed = 0
        for y in 1..<down {
            for x in 0..<across where !(captions.contains(y) && middle.contains(x)) && abs(Int(now[y * across + x]) - Int(before[y * across + x])) >= 15 { changed += 1 }
        }
        return Double(changed) / Double((down - 1) * across)
    }
}

/// Watches one display: a JPEG whenever something on it has changed, and one on demand.
public final class ScreenCaptureEngine: NSObject, SCStreamOutput, SCStreamDelegate {
    public var onFrame: ((Data, CapturedFrameMeta) -> Void)?
    public var onError: ((String) -> Void)?
    public var onActiveDisplayChanged: ((CGDirectDisplayID) -> Void)?

    private var activeDisplayId: CGDirectDisplayID = CGMainDisplayID()
    private var displayTarget = "auto"  // see display(for:among:)
    public private(set) var isCapturing: Bool = false
    public private(set) var permissionDenied: Bool = false

    let sampleQueue = DispatchQueue(label: "io.github.ikarugaikoi.ariel.capture", qos: .userInitiated)
    private let ciContext = CIContext(options: [.useSoftwareRenderer: false])

    var run: CaptureRun?  // only touched on sampleQueue
    private var current: CaptureRun? { sampleQueue.sync { run } }
    private var lastTurn: Task<Void, Never>?
    private var sequenceLock = NSLock()
    private var sequence: UInt32 = 0
    private var includeOwnWindows: Bool = false
    private var maxEdge: Int = 1280
    private var jpegQuality: CGFloat = 0.58
    private var lastDisplayCheckTime: CFAbsoluteTime = 0
    private var isSwitchingDisplay: Bool = false
    private let forReal: Bool

    /// `forReal`: not in a test, where macOS would ask whoever sits there for the permission.
    init(forReal: Bool = true) { self.forReal = forReal }

    public func updateCaptureQuality(maxEdge: Int, jpegQuality: Int) {
        let clampedEdge = max(640, min(3840, maxEdge))
        let clampedQ = CGFloat(max(30, min(95, jpegQuality))) / 100.0
        sequenceLock.lock()
        self.maxEdge = clampedEdge
        self.jpegQuality = clampedQ
        sequenceLock.unlock()
    }

    /// How often a second the screen may be looked at, chosen in the menu bar. Fewer looks save power on a laptop.
    public static let lookChoices = [60, 30, 15, 8]
    private var looksPerSecond = 60

    public func updateLooksPerSecond(_ wanted: Int) {
        looksPerSecond = Self.lookChoices.contains(wanted) ? wanted : 60
        guard let run = current, let stream = run.stream, let cfg = run.configuration else { return }  // not capturing yet: used at the next start
        cfg.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(looksPerSecond))
        Task { [weak self] in
            do { try await stream.updateConfiguration(cfg) } catch { self?.onError?("Screen capture rate not changed: \(error.localizedDescription)") }
        }
    }

    public func updateDisplayTarget(_ target: String) {
        guard target != displayTarget else { return }
        displayTarget = target
        if isCapturing { Task { await start(includeOwnWindows: includeOwnWindows) } }
    }

    /// "auto" = the one with the pointer; "2" = the second, as in config.toml; "id:5" = the one macOS calls 5. The two are written
    /// differently because macOS counts from 1 as well: "3" was taken for the third display when display 3 was meant.
    static func display(for target: String, among ids: [CGDirectDisplayID]) -> CGDirectDisplayID? {
        if target.hasPrefix("id:") { return CGDirectDisplayID(target.dropFirst(3)).flatMap { ids.contains($0) ? $0 : nil } }
        return Int(target).flatMap { ids.indices.contains($0 - 1) ? ids[$0 - 1] : nil }
    }

    private func resolveDesiredDisplayID() -> CGDirectDisplayID {
        Self.display(for: displayTarget, among: NSScreen.screens.compactMap(\.displayID)) ?? Self.preferredActiveDisplayID()
    }

    private static func logicalBoundsArray(for displayId: CGDirectDisplayID) -> [Int] {
        let b = CGDisplayBounds(displayId)
        return [
            Int( b.origin.x.rounded() ),
            Int( b.origin.y.rounded() ),
            max(1, Int( b.size.width.rounded() )),
            max(1, Int( b.size.height.rounded() )),
        ]
    }

    private static func preferredActiveDisplayID() -> CGDirectDisplayID {
        let mouse = NSEvent.mouseLocation
        return (NSScreen.screens.first { NSMouseInRect(mouse, $0.frame, false) } ?? NSScreen.main)?.displayID ?? CGMainDisplayID()
    }

    /// Starting and stopping take turns. Both wait for macOS in the middle, and a stop that came during a
    /// start found nothing to stop yet and left a stream running that nobody listened to.
    func inTurn(_ work: @escaping () async -> Void) async {
        let turn = sequenceLock.withLock {
            let before = lastTurn
            let turn = Task { await before?.value; await work() }
            lastTurn = turn
            return turn
        }
        await turn.value
    }

    public func start(includeOwnWindows: Bool = false) async {
        await inTurn { await self.begin(includeOwnWindows: includeOwnWindows) }
    }

    public func stop() async {
        await inTurn { await self.end() }
    }

    private func begin(includeOwnWindows: Bool) async {
        self.includeOwnWindows = includeOwnWindows
        await end()
        guard forReal else { return }

        let preferredId = await MainActor.run { self.resolveDesiredDisplayID() }
        do {
            let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
            let mainId = CGMainDisplayID()
            guard let display = content.displays.first(where: { $0.displayID == preferredId })
                ?? content.displays.first(where: { $0.displayID == mainId })
                ?? content.displays.first else {
                isCapturing = false
                onError?("No active display available for capture")
                return
            }
            let prevId = activeDisplayId
            activeDisplayId = display.displayID
            if display.displayID != prevId {
                let newId = display.displayID
                let callback = self.onActiveDisplayChanged
                DispatchQueue.main.async {
                    callback?(newId)
                }
            }

            let myPid = ProcessInfo.processInfo.processIdentifier
            let excludedApps: [SCRunningApplication] = includeOwnWindows
                ? []
                : content.applications.filter { $0.processID == myPid }

            let filter = SCContentFilter(display: display, excludingApplications: excludedApps, exceptingWindows: [])
            let cfg = SCStreamConfiguration()

            let (outW, outH) = Self.scaledDimensions(
                width: display.width,
                height: display.height,
                maxEdge: maxEdge
            )
            cfg.width = outW
            cfg.height = outH
            cfg.pixelFormat = kCVPixelFormatType_32BGRA
            cfg.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(looksPerSecond))  // macOS only delivers when something changed
            cfg.queueDepth = 5
            cfg.showsCursor = true

            let scStream = SCStream(filter: filter, configuration: cfg, delegate: self)
            let fresh = CaptureRun(of: scStream, display: display.displayID, filter: filter, configuration: cfg)
            sampleQueue.sync { run = fresh }
            try scStream.addStreamOutput(self, type: .screen, sampleHandlerQueue: sampleQueue)
            try await scStream.startCapture()
            self.isCapturing = current === fresh  // it may have stopped again already
            self.permissionDenied = false
        } catch {
            self.isCapturing = false
            sampleQueue.sync { run = nil }
            let nsErr = error as NSError
            if nsErr.code == -3801 || !CGPreflightScreenCaptureAccess() {
                self.permissionDenied = true
            }
            onError?("Screen capture start failed: \(error.localizedDescription)")
        }
    }

    private func end() async {
        isCapturing = false
        let old: CaptureRun? = sampleQueue.sync { defer { run = nil }; return run }
        try? await old?.stream?.stopCapture()
    }

    private func nextSequence() -> UInt32 {
        sequenceLock.lock()
        defer { sequenceLock.unlock() }
        sequence &+= 1
        return sequence
    }

    /// Capture a single up-to-date screenshot on demand.
    ///
    /// The streaming path is throttled and change-gated (and may not emit at all while a frozen frame is
    /// static), which can leave post-action verification with a stale pre-action frame. This pull path
    /// always captures the current display so the runtime can confirm an action's real visual result.
    public func captureFreshFrame() async -> (Data, CapturedFrameMeta)? {
        let preferredId = await MainActor.run { self.resolveDesiredDisplayID() }
        if !isCapturing || preferredId != activeDisplayId {
            await start(includeOwnWindows: includeOwnWindows)
        }
        // This display from here to the end, also when another one is switched to meanwhile.
        guard let run = current, let filter = run.filter, let cfg = run.configuration else { return nil }
        let image: CGImage
        do {
            image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: cfg)
        } catch {
            onError?("On-demand screen capture failed: \(error.localizedDescription)")
            return nil
        }
        guard image.width > 0, image.height > 0, let jpegData = Self.encodeJPEG(image, quality: jpegQuality) else { return nil }
        // Another display may be watched by now: then this is no longer "the screen".
        let number: UInt32? = sampleQueue.sync { self.run === run ? nextSequence() : nil }
        return number.map { (jpegData, CapturedFrameMeta(sequence: $0, displayId: Int(run.display), displayBounds: Self.logicalBoundsArray(for: run.display), changeRatio: 0)) }
    }

    static func scaledDimensions(width: Int, height: Int, maxEdge: Int) -> (Int, Int) {
        guard width > 0, height > 0 else { return (1280, 800) }
        let longest = max(width, height)
        if longest <= maxEdge {
            return (width & ~1, height & ~1)
        }
        let ratio = Double(maxEdge) / Double(longest)
        let w = max(2, Int(round(Double(width) * ratio)) & ~1)
        let h = max(2, Int(round(Double(height) * ratio)) & ~1)
        return (w, h)
    }

    public func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, sampleBuffer.isValid else { return }
        if let attachments = CMSampleBufferGetSampleAttachmentsArray(sampleBuffer, createIfNecessary: false) as? [[SCStreamFrameInfo: Any]],
           let statusRaw = attachments.first?[.status] as? Int,
           let status = SCFrameStatus(rawValue: statusRaw),
           status != .complete {
            return
        }
        let now = CFAbsoluteTimeGetCurrent()
        if displayTarget == "auto",
           !isSwitchingDisplay,
           (now - lastDisplayCheckTime) >= 1.2 {
            lastDisplayCheckTime = now
            DispatchQueue.main.async { [weak self] in
                guard let self, self.isCapturing, !self.isSwitchingDisplay, self.displayTarget == "auto" else { return }
                let desired = self.resolveDesiredDisplayID()
                if desired != self.activeDisplayId {
                    self.isSwitchingDisplay = true
                    Task { [weak self] in
                        guard let self else { return }
                        await self.start(includeOwnWindows: self.includeOwnWindows)
                        self.isSwitchingDisplay = false
                    }
                }
            }
        }
        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer), let run, run.source === stream else { return }
        take(pixelBuffer, for: run, now: now)
    }

    func take(_ pixelBuffer: CVPixelBuffer, for run: CaptureRun, now: CFAbsoluteTime) {
        let wait = run.pacer.wait(now: now)
        if wait > 0 {
            // Never drop the newest picture: if nothing moves after it, nobody would send it again.
            let scheduled = run.held != nil
            run.held = pixelBuffer
            if !scheduled {
                sampleQueue.asyncAfter(deadline: .now() + wait) { [weak self] in
                    guard let self, self.run === run, let latest = run.held else { return }  // of a display no longer watched
                    run.held = nil
                    self.look(at: latest, for: run)
                }
            }
            return
        }
        run.held = nil
        look(at: pixelBuffer, for: run)
    }

    /// Send this picture if it differs from the last one sent.
    private func look(at pixelBuffer: CVPixelBuffer, for run: CaptureRun) {
        let now = CFAbsoluteTimeGetCurrent()
        run.pacer.looked(now: now)
        guard let ratio = run.differences.changed(pixelBuffer) else { return }

        // The first picture always; after it when something has really changed (0.4% of the tiles), or after two seconds.
        let hasChange = ratio >= 0.004
        if let last = run.lastSent, !hasChange, now - last < 2.0 {
            return
        }

        let ciImage = CIImage(cvPixelBuffer: pixelBuffer)
        guard ciImage.extent.width > 0, ciImage.extent.height > 0,
              let cgImage = ciContext.createCGImage(ciImage, from: ciImage.extent),
              let jpegData = Self.encodeJPEG(cgImage, quality: jpegQuality) else { return }
        run.lastSent = now
        run.pacer.sent(now: now)
        run.differences.markSent()
        onFrame?(jpegData, CapturedFrameMeta(sequence: nextSequence(), displayId: Int(run.display), displayBounds: Self.logicalBoundsArray(for: run.display), changeRatio: hasChange ? ratio : 0))
    }

    public func stream(_ stream: SCStream, didStopWithError error: Error) {
        sampleQueue.async { [weak self] in
            guard let self, self.run?.source === stream else { return }
            self.run = nil
            self.isCapturing = false  // the next request for a picture starts it again
        }
        onError?("Screen capture stopped: \(error.localizedDescription)")
    }

    private static func encodeJPEG(_ image: CGImage, quality: CGFloat) -> Data? {
        let data = NSMutableData()
        guard let dest = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil) else {
            return nil
        }
        let opts = [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary
        CGImageDestinationAddImage(dest, image, opts)
        guard CGImageDestinationFinalize(dest) else { return nil }
        return data as Data
    }
}

/// Everything that belongs to watching one display once. Switching displays or starting again makes a new one,
/// so a picture kept back on one display can never go out as the picture of another.
final class CaptureRun {
    let source: AnyObject
    let display: CGDirectDisplayID
    let filter: SCContentFilter?
    let configuration: SCStreamConfiguration?
    var stream: SCStream? { source as? SCStream }
    let differences = FrameDiffEstimator()
    var pacer = FramePacer()
    var held: CVPixelBuffer?  // changed too soon after the last look, looked at as soon as its turn comes
    var lastSent: CFAbsoluteTime?

    init(of source: AnyObject, display: CGDirectDisplayID, filter: SCContentFilter? = nil, configuration: SCStreamConfiguration? = nil) {
        self.source = source
        self.display = display
        self.filter = filter
        self.configuration = configuration
    }
}

/// A single change goes out at once; while everything keeps moving (a video) about five pictures a second are enough.
struct FramePacer {
    private var lastLook: CFAbsoluteTime = 0
    private var sentTimes: [CFAbsoluteTime] = []

    /// Seconds until the next look is due; 0 = now.
    mutating func wait(now: CFAbsoluteTime) -> Double {
        sentTimes.removeAll { now - $0 > 2.0 }
        let interval = sentTimes.count >= 10 ? 0.2 : 0.04
        return max(0, interval - (now - lastLook))
    }

    mutating func looked(now: CFAbsoluteTime) { lastLook = now }
    mutating func sent(now: CFAbsoluteTime) { sentTimes.append(now) }
}

extension NSScreen {
    public var displayID: CGDirectDisplayID? { (deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value }
}

import AppKit
import ApplicationServices
import ScreenCaptureKit
import VideoToolbox

/// Dictated words come up softly: the field as it was lies over itself as a picture while they are typed underneath. Then they are
/// there faintly, with the caret behind them, and grow strong from left to right, as if a hand passed over them. What was misheard is replaced behind the same picture, but that goes
/// at once: old and new letters half seen through each other, a few points apart, look like trembling. It is only for the eye:
/// whenever there is no picture at hand the words change as they did before.
public final class FieldVeil: @unchecked Sendable {
    /// How much of the ground lies over new words at first, and how many points a second the hand goes, for letters of 21 points.
    /// A word or two come up briskly, a long piece is stroked. Out of nothing, the caret would stand in an empty place before they come.
    static func manner(letters: Double) -> (cover: Float, pace: Double) {
        let long = min(1, max(0, (letters - 4) / 6))
        return (Float(0.45 + 0.2 * long), 700 - 235 * long)
    }

    /// At the right end of what has changed stands the caret. It is never covered: always there, always behind the last word.
    private static let caret = 2.0

    private let field: (String) -> CGRect?
    private let words: (String) -> String?
    private let lock = NSLock()
    private var watch: FieldWatch?
    private var round = 0           // goes up with each beginning and end: what was still being prepared is not wanted any more
    private var preparing = false
    private var turn = 0            // goes up with each change of the field
    private var cover: CoverPanel?  // on the main thread, like the pictures on it
    private var pictures: [CALayer] = []

    public convenience init() { self.init(field: Self.field(of:), words: Self.words(in:)) }
    init(field: @escaping (String) -> CGRect?, words: @escaping (String) -> String?) { (self.field, self.words) = (field, words) }

    /// From the beginning of a dictation the field is watched, so that nobody has to wait for a picture when its words change.
    public func begin(_ app: String) {
        let mine = lock.withLock { () -> Int in
            (round, preparing) = (round + 1, false)
            return round
        }
        DispatchQueue.global(qos: .userInitiated).async {
            guard let rect = self.field(app) else { return msLog("Ariel: macOS does not say where the field of %@ is, words come up without the veil", app) }
            self.watch(rect, in: mine)
        }
    }

    /// The last words may still be on their way, and have come up by then.
    public func end() {
        let mine = lock.withLock { () -> Int in
            (round, preparing) = (round + 1, false)
            return round
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
            let old = self.lock.withLock { () -> FieldWatch? in
                guard self.round == mine else { return nil }  // the next one has begun
                defer { (self.watch, self.round) = (nil, mine + 1) }
                self.cover?.orderOut(nil)
                return self.watch
            }
            old?.stop()
        }
    }

    /// `mine`: the round in which it was asked for. Where the field is may be said so late that the dictation is over.
    private func watch(_ rect: CGRect, in mine: Int) {
        guard lock.withLock({ () -> Bool in
            defer { preparing = preparing || round == mine }
            return round == mine && !preparing
        }) else { return }
        Task {
            await MainActor.run { _ = panel(on: rect) }  // what has no window yet cannot be left out of the picture
            let new = await FieldWatch(around: rect)
            msLog("Ariel: the field is %@watched", new == nil ? "not " : "")
            let old = lock.withLock { () -> FieldWatch? in
                guard round == mine else { return new }
                preparing = false
                guard let new else { return nil }
                defer { watch = new }
                return watch
            }
            old?.stop()
        }
    }

    /// Lays the picture over the field of `app` and gives back what takes it away again. Not on the main thread.
    /// So many characters are about to be taken back and `text` typed. What it gives back wants to know whether they were.
    func lay(over app: String, back: Int, text: String) -> ((Bool) -> Void)? {
        let (eye, now) = lock.withLock { (watch, round) }
        guard !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion, let rect = field(app)?.integral else { return nil }
        guard let eye, let before = eye.now, let image = eye.picture(of: rect, in: before) else {  // it has moved or grown out of what is watched
            watch(rect, in: now)
            return nil
        }
        let mine = lock.withLock { () -> Int in turn += 1; return turn }
        let adding = back == 0, was = adding ? nil : words(app).map(Self.plain)
        let layer = CALayer()
        let there = CGRect(x: rect.minX - eye.desk.minX, y: eye.desk.maxY - rect.maxY, width: rect.width, height: rect.height)
        guard DispatchQueue.main.sync(execute: { show(image, on: eye.display, at: there, in: layer) }) else { return nil }
        usleep(17_000)  // one frame, or the words would change before it lies there
        return { done in
            guard done else { return DispatchQueue.main.async { self.take(away: layer, nil, nil) } }
            let changed = CACurrentMediaTime()
            DispatchQueue.global(qos: .userInteractive).async {
                // An editor in a web page is still busy with the keys when the last one has been sent, and its picture may stand still
                // for a moment in between: taken away too early, one sees the caret run back through the text and forth again.
                if let was {
                    let latest = changed + (was.count > back ? 1.5 : 0.6)  // empty may also mean that it was sent
                    var answered = changed
                    while CACurrentMediaTime() < latest, self.lock.withLock({ self.turn }) == mine {
                        if let now = self.words(app) {
                            guard Self.stillTyping(now, was, back, text) else { break }
                            answered = CACurrentMediaTime()
                        } else if CACurrentMediaTime() > answered + 0.2 {  // no field any more: it was sent, and has gone
                            return DispatchQueue.main.async { self.take(away: layer, nil, nil) }
                        }
                        usleep(20_000)
                    }
                }
                let part = eye.changed(since: changed, from: before, in: rect, rest: adding ? 0.03 : was == nil ? 0.15 : 0.05)
                let ground = adding ? part.flatMap { eye.ground($0, of: rect, in: before) } : nil
                msLog("Ariel: veil %@ %d ms%@", adding ? "add" : "replace", Int((CACurrentMediaTime() - changed) * 1000), part == nil ? ", nothing seen" : ground == nil ? "" : ", swept")
                DispatchQueue.main.async { self.take(away: layer, part, ground) }
            }
        }
    }

    /// On the display with the middle of `rect`.
    private func panel(on rect: CGRect) -> CoverPanel? {
        var id: CGDirectDisplayID = 0, count: UInt32 = 0
        guard CGGetDisplaysWithPoint(CGPoint(x: rect.midX, y: rect.midY), 1, &id, &count) == .success, count > 0,
              let screen = NSScreen.screens.first(where: { $0.displayID == id }) else { return nil }
        let panel = cover ?? CoverPanel(screen.frame)
        cover = panel
        if panel.frame != screen.frame { panel.setFrame(screen.frame, display: true) }
        if !panel.isVisible { panel.orderFrontRegardless() }
        return panel
    }

    private func show(_ image: CGImage, on id: CGDirectDisplayID, at place: CGRect, in layer: CALayer) -> Bool {
        guard let panel = panel(on: CGDisplayBounds(id)) else { return false }
        pictures.append(layer)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        (layer.contents, layer.frame) = (image, place)
        panel.contentView?.layer?.insertSublayer(layer, at: 0)  // under those that are still going: each word comes up in its own time
        CATransaction.commit()
        CATransaction.flush()
        return true
    }

    /// As a hand goes over it, from left to right: in `part`, where the new words are and nothing was before, in points from the top
    /// left of the picture; the field is of the colour `ground` there. Without one at once, and with it those before it: they show
    /// letters that stand elsewhere now.
    private func take(away layer: CALayer, _ part: CGRect?, _ ground: CGColor?) {
        guard let place = pictures.firstIndex(where: { $0 === layer }) else { return }
        guard let part, let ground else {
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            pictures[...place].forEach { $0.removeFromSuperlayer() }
            CATransaction.commit()
            pictures.removeSubrange(...place)
            return
        }
        // The edge that passes is wide, or it would be a line that runs; points, points a second, for letters of 21 points.
        let size = min(1.2, max(0.5, part.height / 25)), wide = max(1, part.width - Self.caret)
        let (cover, pace) = Self.manner(letters: wide / (21 * size)), soft = 145 * size
        let lies = CGRect(x: layer.frame.minX + part.minX, y: layer.frame.maxY - part.maxY, width: wide, height: part.height)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        defer { CATransaction.commit() }
        // Words typed in quick succession may be seen as one piece by both: one cover is enough for them.
        let passing = pictures.filter { $0.contents == nil }
        if passing.contains(where: { Self.within(lies, $0.frame) }) { return gone(layer) }
        passing.filter { Self.within($0.frame, lies) }.forEach(gone)
        (layer.contents, layer.backgroundColor) = (nil, ground)  // the picture would show the caret where it was
        layer.opacity = cover
        layer.frame = lies
        let mask = CAGradientLayer(), steps = (0...8).map { Double($0) / 8 }, edge = soft / wide
        mask.frame = layer.bounds
        (mask.startPoint, mask.endPoint) = (CGPoint(x: 0, y: 0.5), CGPoint(x: 1, y: 0.5))
        mask.colors = steps.map { CGColor(gray: 0, alpha: $0 * $0 * (3 - 2 * $0)) }
        mask.locations = steps.map { NSNumber(value: 1 + $0 * edge) }
        layer.mask = mask
        CATransaction.setCompletionBlock { self.gone(layer) }
        let hand = CABasicAnimation(keyPath: "locations")
        hand.fromValue = steps.map { NSNumber(value: ($0 - 1) * edge) }
        hand.toValue = mask.locations
        hand.duration = (wide + soft) / (pace * size)
        mask.add(hand, forKey: "pass")
    }

    /// Over the same line or lines, and not reaching out to the left or the right.
    static func within(_ a: CGRect, _ b: CGRect) -> Bool {
        abs(a.minY - b.minY) < 5 && abs(a.maxY - b.maxY) < 5 && a.minX >= b.minX - 1 && a.maxX <= b.maxX + 1
    }

    private func gone(_ layer: CALayer) {
        layer.removeFromSuperlayer()
        pictures.removeAll { $0 === layer }
    }

    // MARK: Where the field is

    /// The text field of this program that has the keyboard, in points from the top left of the desk.
    static func field(of app: String) -> CGRect? {
        guard let focus = focus(in: app), let at: AXValue = value(focus, kAXPositionAttribute), let size: AXValue = value(focus, kAXSizeAttribute) else { return nil }
        var rect = CGRect.zero
        return AXValueGetValue(at, .cgPoint, &rect.origin) && AXValueGetValue(size, .cgSize, &rect.size) ? rect : nil
    }

    /// What stands in it before the caret.
    static func words(in app: String) -> String? {
        guard let focus = focus(in: app), let all: String = value(focus, kAXValueAttribute), let marked: AXValue = value(focus, kAXSelectedTextRangeAttribute) else { return nil }
        var range = CFRange()
        guard AXValueGetValue(marked, .cfRange, &range), range.location >= 0, range.location <= all.utf16.count else { return nil }
        return String(decoding: all.utf16.prefix(range.location), as: UTF16.self)
    }

    /// Editors write a blank at the end as another character, and a line end that nobody typed.
    static func plain(_ text: String) -> String {
        String(text.replacingOccurrences(of: "\u{a0}", with: " ").reversed().drop { $0 == "\n" }.reversed())
    }

    /// So many characters of what `was` there are being taken back, or `text` is being typed in their place. Anything else: it is
    /// done, the field has been sent, or it is the user's own now.
    static func stillTyping(_ now: String, _ was: String, _ back: Int, _ text: String) -> Bool {
        let now = plain(now), kept = String(was.dropLast(back)), goal = plain(kept + text)
        return now.count >= plain(kept).count && !now.hasPrefix(goal) && (was.hasPrefix(now) || goal.hasPrefix(now))
    }

    private static func focus(in app: String) -> AXUIElement? {
        for one in NSRunningApplication.runningApplications(withBundleIdentifier: app) {
            let program = AXUIElementCreateApplication(one.processIdentifier)
            AXUIElementSetMessagingTimeout(program, 0.05)
            guard let focus: AXUIElement = value(program, kAXFocusedUIElementAttribute) else { continue }
            AXUIElementSetMessagingTimeout(focus, 0.05)
            if let role: String = value(focus, kAXRoleAttribute), [kAXTextAreaRole, kAXTextFieldRole, kAXComboBoxRole].contains(role) { return focus }
        }
        return nil
    }

    private static func value<T>(_ element: AXUIElement, _ name: String) -> T? {
        var out: CFTypeRef?
        return AXUIElementCopyAttributeValue(element, name as CFString, &out) == .success ? out as? T : nil
    }
}

/// Sees a field and a little around it, without anything of Ariel's own, and has the newest picture at hand.
final class FieldWatch: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    static let margin = 3.0  // points above and below what has changed
    let display: CGDirectDisplayID, desk: CGRect
    private let region: CGRect, scale: CGFloat
    private var stream: SCStream?
    private let news = NSCondition()
    private var newest: CMSampleBuffer?  // the whole of it: macOS draws the next picture into one that nobody holds

    init?(around rect: CGRect) async {
        var id: CGDirectDisplayID = 0, count: UInt32 = 0
        guard CGPreflightScreenCaptureAccess(), CGGetDisplaysWithPoint(CGPoint(x: rect.midX, y: rect.midY), 1, &id, &count) == .success, count > 0,
              let all = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false),
              let screen = all.displays.first(where: { $0.displayID == id }) else { return nil }
        (display, desk) = (id, CGDisplayBounds(id))
        region = rect.insetBy(dx: -8, dy: -160).intersection(desk).integral  // it grows with the text
        let filter = SCContentFilter(display: screen, excludingApplications: all.applications.filter { $0.processID == getpid() }, exceptingWindows: [])
        scale = CGFloat(filter.pointPixelScale)
        super.init()
        let how = SCStreamConfiguration()
        how.sourceRect = region.offsetBy(dx: -desk.minX, dy: -desk.minY)
        (how.width, how.height) = (Int(region.width * scale), Int(region.height * scale))
        how.pixelFormat = kCVPixelFormatType_32BGRA
        how.minimumFrameInterval = CMTime(value: 1, timescale: 60)
        how.showsCursor = false
        how.queueDepth = 6  // one that is held is not there for the next picture
        let stream = SCStream(filter: filter, configuration: how, delegate: self)
        self.stream = stream
        do {
            try stream.addStreamOutput(self, type: .screen, sampleHandlerQueue: DispatchQueue(label: "io.github.ikarugaikoi.ariel.field", qos: .userInteractive))
            try await stream.startCapture()
        } catch { return nil }
    }

    func stop() {
        stream?.stopCapture { _ in }
        stream = nil
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard CMSampleBufferGetImageBuffer(buffer) != nil else { return }  // without: nothing has changed
        news.withLock {
            newest = buffer
            news.broadcast()
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) { news.withLock { newest = nil } }

    var now: CMSampleBuffer? { news.withLock { newest } }

    func picture(of rect: CGRect, in buffer: CMSampleBuffer) -> CGImage? {
        guard region.contains(rect), let pixels = CMSampleBufferGetImageBuffer(buffer) else { return nil }
        var image: CGImage?
        VTCreateCGImageFromCVPixelBuffer(pixels, options: nil, imageOut: &image)
        return image?.cropping(to: CGRect(x: (rect.minX - region.minX) * scale, y: (rect.minY - region.minY) * scale, width: rect.width * scale, height: rect.height * scale))
    }

    /// The part of `rect` that looks different, in points from its top left; nil when nothing does.
    func change(from before: CMSampleBuffer, to after: CMSampleBuffer, in rect: CGRect) -> CGRect? {
        guard let old = CMSampleBufferGetImageBuffer(before), let new = CMSampleBufferGetImageBuffer(after) else { return nil }
        CVPixelBufferLockBaseAddress(old, .readOnly)
        CVPixelBufferLockBaseAddress(new, .readOnly)
        defer {
            CVPixelBufferUnlockBaseAddress(old, .readOnly)
            CVPixelBufferUnlockBaseAddress(new, .readOnly)
        }
        guard let a = CVPixelBufferGetBaseAddress(old), let b = CVPixelBufferGetBaseAddress(new) else { return nil }
        let row = CVPixelBufferGetBytesPerRow(old), left = Int((rect.minX - region.minX) * scale), top = Int((rect.minY - region.minY) * scale)
        let wide = Int(rect.width * scale), high = Int(rect.height * scale)
        guard row == CVPixelBufferGetBytesPerRow(new), (left + wide) * 4 <= row, top + high <= CVPixelBufferGetHeight(old) else { return nil }
        let start = top * row + left * 4
        guard let part = Self.difference(a + start, b + start, row: row, wide: wide, high: high) else { return nil }
        // Nothing more on the left: there stands the last letter; nor on the right, where the caret is.
        let more = Self.margin
        return CGRect(x: part.minX / scale, y: part.minY / scale - more, width: part.width / scale, height: part.height / scale + 2 * more + 1)
            .intersection(CGRect(origin: .zero, size: rect.size))
    }

    /// The colour of this part of `rect` when there was nothing in it but the caret. Else lines have moved, a grey hint stood there,
    /// or it goes over two lines.
    func ground(_ part: CGRect, of rect: CGRect, in buffer: CMSampleBuffer) -> CGColor? {
        guard let pixels = CMSampleBufferGetImageBuffer(buffer) else { return nil }
        CVPixelBufferLockBaseAddress(pixels, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(pixels, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(pixels) else { return nil }
        let row = CVPixelBufferGetBytesPerRow(pixels), from = Int((rect.minY - region.minY + part.minY) * scale) * row + Int((rect.minX - region.minX + part.minX) * scale) * 4
        let wide = Int(min(part.width + Self.margin, rect.width - part.minX) * scale)  // a little beyond the caret, for the colour
        guard Self.inked(base + from, row: row, wide: wide, high: Int(part.height * scale)) <= Int(5 * scale) else { return nil }
        let at = (base + from + max(0, wide - 1) * 4).assumingMemoryBound(to: UInt8.self), space = CVImageBufferGetColorSpace(pixels)?.takeUnretainedValue()
        return CGColor(colorSpace: space ?? CGColorSpaceCreateDeviceRGB(), components: [CGFloat(at[2]) / 255, CGFloat(at[1]) / 255, CGFloat(at[0]) / 255, 1])
    }

    /// How many columns have something else in them than the right end of their first line.
    static func inked(_ pixels: UnsafeRawPointer, row: Int, wide: Int, high: Int) -> Int {
        let at = pixels.assumingMemoryBound(to: UInt8.self), ground = Int(at[max(0, wide - 1) * 4 + 1])
        return (0..<wide).filter { x in stride(from: 0, to: high, by: 2).contains { abs(Int(at[$0 * row + x * 4 + 1]) - ground) > 24 } }.count
    }

    /// From the first pixel (four bytes) that differs to the last, every other line looked at; nil when they are the same to the eye.
    static func difference(_ old: UnsafeRawPointer, _ new: UnsafeRawPointer, row: Int, wide: Int, high: Int) -> CGRect? {
        var (x0, x1, y0, y1) = (wide, -1, high, -1)
        for y in stride(from: 0, to: high, by: 2) where memcmp(old + y * row, new + y * row, wide * 4) != 0 {
            let a = (old + y * row).assumingMemoryBound(to: UInt8.self), b = (new + y * row).assumingMemoryBound(to: UInt8.self)
            for x in 0..<wide where abs(Int(a[x * 4 + 1]) - Int(b[x * 4 + 1])) > 6 {
                (x0, x1, y0, y1) = (min(x0, x), max(x1, x), min(y0, y), max(y1, y))
            }
        }
        return x1 < x0 ? nil : CGRect(x: x0, y: y0, width: x1 - x0 + 1, height: y1 - y0 + 1)
    }

    /// Comes back when the field has been drawn with what was changed at `then` and rests again: the part that looks different from
    /// `before`. What else goes on around it does not count, an answer that is just coming in for one.
    func changed(since then: Double, from before: CMSampleBuffer, in rect: CGRect, rest: Double) -> CGRect? {
        var seen = before, moved: Double?
        while true {
            if let now, now !== seen {
                if change(from: seen, to: now, in: rect) != nil { moved = CACurrentMediaTime() }
                seen = now
            }
            let until = moved.map { min($0 + rest, then + 1.5) } ?? then + 0.25, left = until - CACurrentMediaTime()
            if left <= 0 { return change(from: before, to: seen, in: rect) }
            news.withLock { if newest === seen { _ = news.wait(until: Date(timeIntervalSinceNow: left)) } }
        }
    }
}

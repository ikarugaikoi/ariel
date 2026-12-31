// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import CoreText
import NaturalLanguage
import QuartzCore

private func glassBackdrop(frame: NSRect, radius: CGFloat) -> NSView {
    if #available(macOS 26.0, *) {
        let glass = NSGlassEffectView(frame: frame)
        glass.style = .regular
        glass.cornerRadius = radius
        glass.tintColor = NSColor(srgbRed: 0.10, green: 0.14, blue: 0.21, alpha: 0.30)
        return glass
    }
    let blur = NSVisualEffectView(frame: frame)
    blur.material = .hudWindow
    blur.blendingMode = .behindWindow
    blur.state = .active
    return blur
}

/// Both platters use the system backdrop. Put controls above it in the host view.
func makeGlass(frame: NSRect, radius: CGFloat) -> NSView {
    let surface = glassBackdrop(frame: frame, radius: radius)
    surface.appearance = NSAppearance(named: .darkAqua)
    surface.wantsLayer = true
    surface.layer?.cornerRadius = radius
    surface.layer?.masksToBounds = true
    surface.layer?.borderWidth = 1
    surface.layer?.borderColor = NSColor.white.withAlphaComponent(0.26).cgColor
    return surface
}

private func fade(_ layer: CALayer, from: Float, to: Float, duration: Double) {
    let animation = CABasicAnimation(keyPath: "opacity")
    animation.fromValue = from
    animation.toValue = to
    animation.duration = duration
    animation.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
    layer.opacity = to
    layer.add(animation, forKey: "fade")
}

/// Layout in points and draw into unflipped, device-scale bitmaps. Retain entire
/// CTLines so that fallback fonts, grapheme clusters and bidi shaping survive.
private struct InkText {
    let lines: [CTLine]
    let size: CGSize
    let lineHeight: CGFloat
    let baseline: CGFloat

    init(_ text: String, font: NSFont, color: NSColor, maxWidth: CGFloat,
         maxLines: Int, keepLatest: Bool = false) {
        let rich = NSAttributedString(string: text, attributes: [.font: font, .foregroundColor: color])
        let setter = CTFramesetterCreateWithAttributedString(rich)
        let range = CFRange(location: 0, length: 0)
        let measured = CTFramesetterSuggestFrameSizeWithConstraints(
            setter, range, nil, CGSize(width: maxWidth, height: .greatestFiniteMagnitude), nil
        )
        let width = min(maxWidth, ceil(measured.width) + 2)
        lineHeight = ceil(font.pointSize * 1.36)
        baseline = round((lineHeight + font.ascender + font.descender) / 2)
        let box = CGRect(x: 0, y: 0, width: width, height: ceil(measured.height) + lineHeight)
        let frame = CTFramesetterCreateFrame(setter, range, CGPath(rect: box, transform: nil), nil)
        let all = CTFrameGetLines(frame) as! [CTLine]
        lines = Array(keepLatest ? all.suffix(maxLines) : all.prefix(maxLines))
        size = CGSize(width: width, height: CGFloat(max(1, lines.count)) * lineHeight)
    }

    func draw(in context: CGContext, origin: CGPoint) {
        context.textMatrix = .identity
        for (index, line) in lines.enumerated() {
            let y = origin.y + size.height - baseline - CGFloat(index) * lineHeight
            context.textPosition = CGPoint(x: origin.x, y: y)
            CTLineDraw(line, context)
        }
    }
}

private func bitmap(_ size: CGSize, scale: CGFloat, draw: (CGContext) -> Void) -> CGImage? {
    guard let context = CGContext(data: nil, width: Int(ceil(size.width * scale)),
                                  height: Int(ceil(size.height * scale)), bitsPerComponent: 8,
                                  bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
    context.scaleBy(x: scale, y: scale)
    draw(context)
    return context.makeImage()
}

private final class StatusOrb: CALayer {
    private let sphere = CAGradientLayer()
    private let check = CAShapeLayer()
    private var completed: Bool?

    init(diameter: CGFloat) {
        super.init()
        bounds = CGRect(x: 0, y: 0, width: diameter, height: diameter)
        sphere.frame = bounds
        sphere.cornerRadius = diameter / 2
        sphere.masksToBounds = true
        sphere.type = .radial
        sphere.startPoint = CGPoint(x: 0.34, y: 0.24)
        sphere.endPoint = CGPoint(x: 1.10, y: 1.01)
        sphere.locations = [0, 0.39, 0.74, 1]
        sphere.borderColor = NSColor.white.withAlphaComponent(0.24).cgColor
        sphere.borderWidth = 1
        addSublayer(sphere)
        let path = CGMutablePath()
        path.move(to: CGPoint(x: diameter * 0.28, y: diameter * 0.5))
        path.addLine(to: CGPoint(x: diameter * 0.43, y: diameter * 0.34))
        path.addLine(to: CGPoint(x: diameter * 0.73, y: diameter * 0.66))
        check.path = path
        check.frame = bounds
        check.lineWidth = diameter * 0.09
        check.lineCap = .round
        check.lineJoin = .round
        check.fillColor = nil
        check.strokeColor = NSColor.white.cgColor
        addSublayer(check)
        shadowOffset = .zero
        shadowRadius = diameter * 0.35
        shadowOpacity = 0.64
        update(done: false)
    }

    override init(layer: Any) { super.init(layer: layer) }
    required init?(coder: NSCoder) { nil }

    func update(done: Bool) {
        guard completed != done else { return }
        completed = done
        check.isHidden = !done
        if done {
            removeAnimation(forKey: "breathing")
            sphere.colors = [0x78EDD0, 0x38CFA1, 0x1EBA8C, 0x139770].map(rgb)
            shadowColor = rgb(0x38CFA1)
            let trace = CABasicAnimation(keyPath: "strokeEnd")
            trace.fromValue = 0
            trace.toValue = 1
            trace.duration = 0.28
            check.add(trace, forKey: "trace")
        } else {
            sphere.colors = [0xEAFFFF, 0x70D9FF, 0x888AFF, 0xFF9989].map(rgb)
            shadowColor = rgb(0x74BDFF)
            let pulse = CABasicAnimation(keyPath: "transform.scale")
            pulse.fromValue = 0.88
            pulse.toValue = 1.07
            pulse.duration = 0.95
            pulse.autoreverses = true
            pulse.repeatCount = .infinity
            pulse.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            add(pulse, forKey: "breathing")
        }
    }

    private func rgb(_ value: Int) -> CGColor {
        CGColor(red: CGFloat(value >> 16) / 255, green: CGFloat(value >> 8 & 255) / 255,
                blue: CGFloat(value & 255) / 255, alpha: 1)
    }
}

/// The panel stays still. Only its glass surface moves, so live text never
/// resizes the window server's backing store or competes for keyboard focus.
final class SkydiveSubtitlePlatter: NSPanel {
    override var canBecomeMain: Bool { false }
    override var canBecomeKey: Bool { false }
    var hasCaption: Bool { !displayed.isEmpty }

    private let host: NSView
    private let surface: NSView
    private let shadow = CALayer()
    private let clip = CALayer()
    private let orb: StatusOrb
    private let font: NSFont
    private let unit: CGFloat
    private var currentText: CALayer?
    private var stream: Timer?
    private var spring: Timer?
    private var expiry: Timer?
    private var dismissal: Timer?
    private var targetSize = CGSize.zero
    private var surfaceSize = CGSize.zero
    private var velocity = CGVector.zero
    private var previousTick: CFTimeInterval = 0
    private var displayed = ""
    private var pending = [String]()
    private var next = 0

    init(screen: NSScreen) {
        let area = screen.frame
        let scale = max(0.68, min(1.3, min(area.width / 1920, area.height / 1080)))
        unit = scale
        font = .systemFont(ofSize: round(28 * scale), weight: .medium)
        orb = StatusOrb(diameter: round(31 * scale))
        let panelFrame = NSRect(x: area.minX, y: screen.visibleFrame.minY + 104 - round(49 * scale), width: area.width,
                                height: ceil(300 * scale))
        host = NSView(frame: NSRect(origin: .zero, size: panelFrame.size))
        surface = makeGlass(frame: .zero, radius: round(40 * scale))
        super.init(contentRect: panelFrame, styleMask: [.borderless, .nonactivatingPanel],
                   backing: .buffered, defer: false)
        level = .screenSaver
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        sharingType = .readOnly
        hidesOnDeactivate = false
        ignoresMouseEvents = true
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        isReleasedWhenClosed = false
        animationBehavior = .none
        host.wantsLayer = true
        contentView = host
        shadow.shadowColor = NSColor.black.cgColor
        shadow.shadowOffset = CGSize(width: 0, height: -7 * unit)
        shadow.shadowRadius = 16 * unit
        shadow.shadowOpacity = 0.35
        host.layer?.addSublayer(shadow)
        host.addSubview(surface)
        clip.zPosition = 1
        orb.zPosition = 1
        clip.masksToBounds = true
        host.layer?.addSublayer(clip)
        host.layer?.addSublayer(orb)
    }

    deinit {
        stream?.invalidate()
        spring?.invalidate()
        expiry?.invalidate()
        dismissal?.invalidate()
    }

    // Reserve 104 pt above the Dock for the 52 pt bar, its padding and shadow.
    // Keep the platter above an expanded drawer while leaving dragged bars alone.
    func position(in visible: CGRect, avoiding bar: CGRect?) {
        let inset = round(49 * unit)
        var bottom = visible.minY + 104
        if let bar, bar.intersects(visible), bar.minY < bottom + targetSize.height {
            bottom = max(bottom, min(bar.maxY + 8, visible.maxY - frame.height + inset))
        }
        if frame.minY != bottom - inset {
            setFrameOrigin(CGPoint(x: frame.minX, y: bottom - inset))
        }
    }

    private func words(_ text: String) -> [String] {
        let tokenizer = NLTokenizer(unit: .word)
        tokenizer.string = text
        let starts = tokenizer.tokens(for: text.startIndex..<text.endIndex).dropFirst().map(\.lowerBound)
        // Keep original spacing and punctuation even across chunk boundaries.
        return zip([text.startIndex] + starts, starts + [text.endIndex]).map { String(text[$0..<$1]) }
    }

    /// Live sends cumulative snapshots. Append a suffix without restarting
    /// the word reveal, and replace only on corrections or a rolling window.
    func transcript(_ text: String) {
        let incremental = !displayed.isEmpty && next == pending.count && text.hasPrefix(displayed)
        let delta = incremental ? String(text.dropFirst(displayed.count)) : text
        show(text: delta, interval: 0, done: false, append: incremental, ttlMs: 2500)
        isTranscript = true
    }

    /// The user's own words are shown, not an answer.
    private(set) var isTranscript = false

    func show(text: String, interval: Double, done: Bool, append: Bool, ttlMs: Int? = nil) {
        isTranscript = false
        let entering = !isVisible || dismissal != nil
        expiry?.invalidate()
        stream?.invalidate()
        dismissal?.invalidate()
        dismissal = nil
        if append {
            pending.removeFirst(next)
        } else {
            pending.removeAll(keepingCapacity: true)
            displayed = ""
        }
        next = 0
        if !text.isEmpty { pending += interval > 0 ? words(text) : [text] }
        guard !pending.isEmpty || !displayed.isEmpty else { dismiss(); return }
        // A fast live producer can outpace the reader. Catch up in one
        // frame instead of letting stale subtitles accumulate indefinitely.
        if interval <= 0 || pending.count > 4096 {
            displayed += pending.joined()
            pending.removeAll()
        }
        reveal(done: done, entering: entering, replacing: !append)
        if next < pending.count {
            let timer = Timer(timeInterval: max(0.016, interval), repeats: true) { [weak self] timer in
                guard let self else { timer.invalidate(); return }
                self.reveal(done: done, entering: false)
                if self.next == self.pending.count { timer.invalidate() }
            }
            stream = timer
            RunLoop.main.add(timer, forMode: .common)
        }
        let hold = min(14, max(3.5, 0.065 * Double(text.count)))
        let duration = ttlMs.map { Double($0) / 1000 } ?? (Double(pending.count) * interval + hold)
        if duration > 0 {
            let timer = Timer(timeInterval: duration, repeats: false) { [weak self] _ in self?.dismiss() }
            expiry = timer
            RunLoop.main.add(timer, forMode: .common)
        }
    }

    private func reveal(done: Bool, entering: Bool, replacing: Bool = false) {
        if next < pending.count {
            displayed += pending[next]
            next += 1
        }
        if displayed.utf8.count > 8192 { displayed = String(displayed.suffix(1024)) }
        let layout = InkText(displayed, font: font, color: .white,
                             maxWidth: max(100, floor(min(host.bounds.width * 0.76, 1250 * unit))),
                             maxLines: 4, keepLatest: true)
        let scale = backingScaleFactor
        let line = CALayer()
        line.contentsScale = scale
        line.contents = bitmap(layout.size, scale: scale) { layout.draw(in: $0, origin: .zero) }
        line.frame = CGRect(origin: .zero, size: layout.size)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let changedLine = currentText?.bounds.height != layout.size.height
        let crossFade = replacing || changedLine || layout.lines.count > 1
        if let old = currentText, !entering, crossFade {
            CATransaction.begin()
            CATransaction.setCompletionBlock { old.removeFromSuperlayer() }
            fade(old, from: old.presentation()?.opacity ?? 1, to: 0, duration: 0.12)
            CATransaction.commit()
        } else {
            currentText?.removeFromSuperlayer()
        }
        clip.addSublayer(line)
        if crossFade { fade(line, from: 0, to: 1, duration: 0.14) }
        currentText = line
        orb.update(done: done && next == pending.count)
        CATransaction.commit()
        targetSize = CGSize(width: layout.size.width + round(104 * unit),
                            height: layout.size.height + round(42 * unit))
        if entering {
            surfaceSize = CGSize(width: targetSize.width * 0.84, height: targetSize.height * 0.8)
            velocity = .zero
            alphaValue = 1
            updateSurface()
            orderFrontRegardless()
            if let layer = host.layer { fade(layer, from: 0, to: 1, duration: 0.23) }
        }
        if spring == nil {
            previousTick = CACurrentMediaTime()
            let timer = Timer(timeInterval: 1.0 / 60, repeats: true) { [weak self] timer in
                guard let self else { timer.invalidate(); return }
                self.tick()
            }
            spring = timer
            RunLoop.main.add(timer, forMode: .common)
        }
    }

    // Integrate a damped spring in bounded steps, independent of token cadence.
    private func tick() {
        let now = CACurrentMediaTime()
        var remaining = min(0.08, now - previousTick)
        previousTick = now
        while remaining > 0 {
            let dt = min(remaining, 1.0 / 240)
            velocity.dx += ((targetSize.width - surfaceSize.width) * 980 - velocity.dx * 46) * dt
            velocity.dy += ((targetSize.height - surfaceSize.height) * 980 - velocity.dy * 46) * dt
            surfaceSize.width += velocity.dx * dt
            surfaceSize.height += velocity.dy * dt
            remaining -= dt
        }
        if abs(targetSize.width - surfaceSize.width) + abs(targetSize.height - surfaceSize.height) < 0.25,
           abs(velocity.dx) + abs(velocity.dy) < 3 {
            surfaceSize = targetSize
            velocity = .zero
            spring?.invalidate()
            spring = nil
        }
        updateSurface()
    }

    private func updateSurface() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let rect = CGRect(x: round(host.bounds.midX - surfaceSize.width / 2), y: round(49 * unit),
                          width: round(surfaceSize.width), height: round(surfaceSize.height))
        let radius = min(round(41 * unit), rect.height / 2)
        surface.frame = rect
        surface.layer?.cornerRadius = radius
        if #available(macOS 26.0, *) { (surface as? NSGlassEffectView)?.cornerRadius = radius }
        shadow.frame = rect
        shadow.shadowPath = CGPath(roundedRect: shadow.bounds, cornerWidth: radius,
                                   cornerHeight: radius, transform: nil)
        orb.position = CGPoint(x: rect.minX + round(42 * unit), y: round(rect.midY))
        let textHeight = currentText?.bounds.height ?? 0
        clip.frame = CGRect(x: rect.minX + round(75 * unit), y: round(rect.midY - textHeight / 2),
                            width: max(0, rect.width - round(90 * unit)), height: textHeight)
        CATransaction.commit()
    }

    func dismiss(animated: Bool = true) {
        expiry?.invalidate()
        expiry = nil
        stream?.invalidate()
        stream = nil
        spring?.invalidate()
        spring = nil
        displayed = ""
        pending.removeAll()
        next = 0
        if !animated {
            dismissal?.invalidate()
            dismissal = nil
            orderOut(nil)
            return
        }
        guard isVisible, dismissal == nil else { return }
        if let layer = host.layer { fade(layer, from: 1, to: 0, duration: 0.24) }
        let timer = Timer(timeInterval: 0.25, repeats: false) { [weak self] _ in
            self?.orderOut(nil)
            self?.dismissal = nil
        }
        dismissal = timer
        RunLoop.main.add(timer, forMode: .common)
    }
}

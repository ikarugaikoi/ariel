// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import QuartzCore

/// Covers a display to its very edges and never takes the keyboard.
private final class CoverPanel: NSPanel {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }  // also over the menu bar
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }

    init(_ frame: NSRect) {
        super.init(contentRect: frame, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .screenSaver
        sharingType = .readOnly
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        ignoresMouseEvents = true
        isReleasedWhenClosed = false
        hidesOnDeactivate = false
        animationBehavior = .none
        collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenAuxiliary, .ignoresCycle]
        let root = NSView(frame: NSRect(origin: .zero, size: frame.size))
        root.wantsLayer = true
        contentView = root
    }
}

/// What Ariel shows over everything else: her own pointer, captions, and what the user draws for her.
public final class OverlayController {
    public weak var ball: NSWindow?  // captions keep clear of it
    public var onDrawing: ((Bool) -> Void)?
    public var showsPointer = true { didSet { if !showsPointer { hidePointer() } } }

    /// The display Ariel looks at.
    private var display = CGMainDisplayID()
    private var screen: NSScreen? { Self.screen(display) ?? NSScreen.main ?? NSScreen.screens.first }

    public init() {}

    private static func screen(_ id: CGDirectDisplayID) -> NSScreen? { NSScreen.screens.first { $0.displayID == id } }

    public func moveToDisplay(_ id: CGDirectDisplayID) { display = id }

    // MARK: The pointer

    private var cover: CoverPanel?
    private var pointer: CALayer?
    private var pointerRests: DispatchWorkItem?

    /// `place` counts from the top left of the desk, as macOS does for the mouse; the layer it is drawn in, and where there.
    private func locate(_ place: CGPoint) -> (CALayer, CGPoint)? {
        var id: CGDirectDisplayID = 0, count: UInt32 = 0
        guard CGGetDisplaysWithPoint(place, 1, &id, &count) == .success, count > 0, let screen = Self.screen(id) else { return nil }
        let panel = cover ?? CoverPanel(screen.frame)
        cover = panel
        if panel.frame != screen.frame { panel.setFrame(screen.frame, display: true) }
        if !panel.isVisible { panel.orderFrontRegardless() }
        let bounds = CGDisplayBounds(id)
        return panel.contentView?.layer.map { ($0, CGPoint(x: place.x - bounds.minX, y: bounds.height - (place.y - bounds.minY))) }
    }

    /// A ring that opens where Ariel clicks.
    public func showClick(at place: CGPoint) {
        guard let (layer, at) = locate(place) else { return }
        let ring = CAShapeLayer()
        ring.bounds = CGRect(x: 0, y: 0, width: 32, height: 32)
        ring.position = at
        ring.path = CGPath(ellipseIn: ring.bounds, transform: nil)
        ring.fillColor = nil
        ring.strokeColor = NSColor(hex: 0xD97757).cgColor
        ring.lineWidth = 2.2
        ring.opacity = 0
        layer.addSublayer(ring)

        let scale = CABasicAnimation(keyPath: "transform.scale")
        (scale.fromValue, scale.toValue) = (0.35, 1.65)
        let fade = CABasicAnimation(keyPath: "opacity")
        (fade.fromValue, fade.toValue) = (0.9, 0)
        let both = CAAnimationGroup()
        both.animations = [scale, fade]
        both.duration = 0.48
        both.timingFunction = CAMediaTimingFunction(name: .easeOut)
        CATransaction.begin()
        CATransaction.setCompletionBlock { ring.removeFromSuperlayer() }
        ring.add(both, forKey: "ripple")
        CATransaction.commit()
    }

    /// Ariel's own pointer: warm orange, no label (the user knows whose it is).
    public static func makeCursor() -> CALayer {
        let container = CALayer()
        container.bounds = CGRect(x: 0, y: 0, width: 16, height: 36)
        container.anchorPoint = CGPoint(x: 0, y: 1) // the arrow's tip, in AppKit bottom-left coordinates

        let arrow = CAShapeLayer()
        let p = CGMutablePath()
        for (i, pt) in [(0, 36), (0, 17), (5, 22), (10, 14), (13, 16), (8, 24), (14, 24)].enumerated() {
            let c = CGPoint(x: pt.0, y: pt.1)
            if i == 0 { p.move(to: c) } else { p.addLine(to: c) }
        }
        p.closeSubpath()
        arrow.path = p
        arrow.fillColor = NSColor(hex: 0xD97757).cgColor
        arrow.strokeColor = NSColor.white.cgColor
        arrow.lineWidth = 1.4
        arrow.lineJoin = .round
        arrow.shadowColor = NSColor(hex: 0xE8916F).cgColor
        arrow.shadowOpacity = 0.6
        arrow.shadowRadius = 4
        arrow.shadowOffset = .zero
        container.addSublayer(arrow)
        return container
    }

    /// Glides to where Ariel does something, and goes away again after a moment.
    public func showPointer(at place: CGPoint) {
        guard showsPointer, let (layer, at) = locate(place) else { return }
        if let pointer {
            let glide = CABasicAnimation(keyPath: "position")
            glide.fromValue = pointer.presentation()?.position ?? pointer.position
            glide.toValue = at
            glide.duration = 0.14
            glide.timingFunction = CAMediaTimingFunction(name: .easeOut)
            pointer.position = at
            pointer.add(glide, forKey: "glide")
        } else {
            let new = Self.makeCursor()
            new.position = at
            layer.addSublayer(new)
            pointer = new
        }
        pointerRests?.cancel()
        let rest = DispatchWorkItem { [weak self] in self?.hidePointer() }
        pointerRests = rest
        DispatchQueue.main.asyncAfter(deadline: .now() + 3.4, execute: rest)
    }

    private func hidePointer() {
        pointerRests?.cancel()
        guard let old = pointer else { return }
        pointer = nil
        CATransaction.begin()
        CATransaction.setAnimationDuration(0.22)
        CATransaction.setCompletionBlock { old.removeFromSuperlayer() }
        old.opacity = 0
        CATransaction.commit()
    }

    // MARK: Captions

    private var captions: (place: NSRect, platter: SkydiveSubtitlePlatter)?

    public func showCaption(_ text: String, ttlMs: Int? = nil, isTranscript: Bool = false) {
        guard let screen else { return }
        if captions?.place != screen.frame {  // it is measured for one display, where that stands now
            captions?.platter.dismiss(animated: false)
            captions = (screen.frame, SkydiveSubtitlePlatter(screen: screen))
        }
        guard let platter = captions?.platter else { return }
        platter.position(in: screen.visibleFrame, avoiding: ball?.isVisible == true ? ball?.frame : nil)
        if isTranscript {
            platter.transcript(text)
        } else {
            platter.show(text: text, interval: 0.025, done: true, append: false, ttlMs: ttlMs)
        }
    }

    /// Takes away the half sentence nobody will finish; an answer stays.
    public func dropTranscript() {
        if let platter = captions?.platter, platter.isTranscript { platter.dismiss() }
    }

    // MARK: Drawing

    private var ink: (panel: CoverPanel, canvas: MetalInkCanvas, input: DoodleInput, toolbar: SkydiveInkToolbar)?
    private(set) var drawing = false
    var tool = InkTool.pen { didSet { showToolbar() } }
    var color = InkColor.coral { didSet { showToolbar() } }

    /// Esc clears it.
    public var hasSomethingToClear: Bool { drawing || ink?.canvas.hasInk == true || captions?.platter.hasCaption == true }

    public func toggleDrawing() { setDrawing(!drawing) }

    /// On the display with the mouse. What has been drawn stays when drawing ends, until it is cleared.
    public func setDrawing(_ on: Bool) {
        let mouse = NSEvent.mouseLocation
        if on, let screen = NSScreen.screens.first(where: { NSMouseInRect(mouse, $0.frame, false) }) ?? screen, ink?.panel.frame != screen.frame {
            closeInk()
            ink = makeInk(on: screen)
        }
        drawing = on && ink != nil
        onDrawing?(drawing)
        ink?.panel.ignoresMouseEvents = !drawing
        ink?.input.isHidden = !drawing
        if drawing { ink?.panel.orderFrontRegardless() }
        if !drawing, ink?.canvas.isEmpty == true { closeInk() }
        showToolbar()
    }

    public func clear() {
        captions?.platter.dismiss()
        ink?.canvas.clear()  // dissolves, and the panel goes with the last of it
        setDrawing(false)
    }

    private func showToolbar() {
        guard let ink else { return }
        if drawing || ink.canvas.hasInk {
            ink.toolbar.update(drawing: drawing, marker: tool == .marker, color: color)
        } else {
            ink.toolbar.orderOut(nil)
        }
    }

    private func closeInk() {
        ink?.toolbar.orderOut(nil)
        ink?.panel.orderOut(nil)
        ink = nil
    }

    private func makeInk(on screen: NSScreen) -> (CoverPanel, MetalInkCanvas, DoodleInput, SkydiveInkToolbar)? {
        let panel = CoverPanel(screen.frame)
        guard let root = panel.contentView else { return nil }
        do {
            let canvas = try MetalInkCanvas(size: screen.frame.size, scale: screen.backingScaleFactor)
            canvas.onGone = { [weak self] in if self?.drawing == false { self?.closeInk() } }
            let input = DoodleInput(frame: root.bounds)
            (input.canvas, input.controller) = (canvas, self)
            root.addSubview(canvas)
            root.addSubview(input)
            return (panel, canvas, input, SkydiveInkToolbar(screen: screen, controller: self))
        } catch {
            msLog("Ariel: no canvas to draw on: %@", error.localizedDescription)
            return nil
        }
    }
}

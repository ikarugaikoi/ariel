// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit

private final class InkButton: NSButton {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

/// A separate hit region, even when the canvas is entirely click-through.
final class SkydiveInkToolbar: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
    private let draw = InkButton()
    private let brush = InkButton()
    private let swatch = InkButton()
    weak var controller: OverlayController?
    private let display: NSScreen

    init(screen: NSScreen, controller: OverlayController) {
        display = screen
        self.controller = controller
        let area = screen.visibleFrame
        let frame = CGRect(x: area.maxX - 354, y: area.maxY - 60, width: 330, height: 40)
        super.init(contentRect: frame, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .screenSaver
        sharingType = .readOnly
        isOpaque = false
        backgroundColor = .clear
        hasShadow = true
        isReleasedWhenClosed = false
        hidesOnDeactivate = false
        ignoresMouseEvents = false
        animationBehavior = .none
        collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenAuxiliary, .ignoresCycle]
        appearance = NSAppearance(named: .darkAqua)
        let root = NSView(frame: NSRect(origin: .zero, size: frame.size))
        contentView = root
        root.addSubview(makeGlass(frame: root.bounds, radius: 20))
        for x in [104, 190, 284] {
            let divider = NSView(frame: NSRect(x: x, y: 11, width: 1, height: 18))
            divider.wantsLayer = true
            divider.layer?.backgroundColor = NSColor.white.withAlphaComponent(0.24).cgColor
            root.addSubview(divider)
        }
        let clear = InkButton()
        for b in [clear, draw, brush, swatch] {
            b.isBordered = false
            b.focusRingType = .none
            b.target = self
            b.font = .systemFont(ofSize: 14, weight: .medium)
            b.contentTintColor = .white
            b.imagePosition = .imageLeft
            b.imageHugsTitle = true
            root.addSubview(b)
        }
        clear.frame = NSRect(x: 3, y: 1, width: 101, height: 38)
        clear.title = "Clear · Esc"
        clear.toolTip = "Clear drawings and captions (Esc)"
        clear.action = #selector(clearPressed)
        draw.frame = NSRect(x: 105, y: 1, width: 85, height: 38)
        draw.action = #selector(drawPressed)
        brush.frame = NSRect(x: 191, y: 1, width: 94, height: 38)
        brush.action = #selector(brushPressed)
        brush.toolTip = "Switch between pen and marker"
        swatch.frame = NSRect(x: 285, y: 1, width: 40, height: 38)
        swatch.imagePosition = .imageOnly
        swatch.action = #selector(colorPressed)
        swatch.image = NSImage(systemSymbolName: "circle.fill", accessibilityDescription: "Ink color")?
            .withSymbolConfiguration(.init(pointSize: 21, weight: .medium))
    }

    func update(drawing: Bool, marker: Bool, color: InkColor) {
        draw.title = drawing ? " Done" : " Draw"
        draw.image = NSImage(systemSymbolName: drawing ? "checkmark" : "pencil", accessibilityDescription: nil)
        draw.contentTintColor = drawing ? .systemMint : .white
        draw.toolTip = drawing ? "Resume click-through (⌥D)" : "Draw on screen (⌥D)"
        brush.title = marker ? " Marker" : " Pen"
        brush.image = NSImage(systemSymbolName: marker ? "highlighter" : "pencil.tip", accessibilityDescription: nil)
        brush.contentTintColor = marker ? .systemYellow : .white
        swatch.contentTintColor = color.color
        swatch.toolTip = "\(color) · Next color"
        swatch.setAccessibilityLabel("Ink color: \(color). Select next color")
        // Beside the settings, when they are open in that corner.
        let area = display.visibleFrame
        var rect = NSRect(x: area.maxX - frame.width - 24, y: area.maxY - frame.height - 20, width: frame.width, height: frame.height)
        if let window = NSApp.windows.first(where: { $0 !== self && $0.isVisible && $0.styleMask.contains(.titled) && $0.frame.intersects(rect) }) {
            rect.origin.x = max(area.minX + 8, window.frame.minX - rect.width - 12)
        }
        if rect != frame { setFrame(rect, display: true) }
        orderFrontRegardless()  // above the canvas, which has just come to the front
    }

    @objc private func clearPressed() { controller?.clear() }
    @objc private func drawPressed() { controller?.toggleDrawing() }
    @objc private func brushPressed() { controller.map { $0.tool = $0.tool == .marker ? .pen : .marker } }
    @objc private func colorPressed() { controller.map { $0.color = $0.color.next } }
}

/// Takes the mouse while the user draws; nothing of it reaches the desktop.
final class DoodleInput: NSView {
    weak var canvas: MetalInkCanvas?
    weak var controller: OverlayController?
    override var isFlipped: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func resetCursorRects() { addCursorRect(bounds, cursor: .crosshair) }

    override func mouseDown(with event: NSEvent) {
        guard let canvas, let controller, controller.drawing else { return }
        let marker = controller.tool == .marker || event.modifierFlags.contains(.shift)
        canvas.beginDoodle(at: convert(event.locationInWindow, from: nil), color: controller.color.color, width: marker ? 38 : 6, marker: marker)
    }
    override func mouseDragged(with event: NSEvent) {
        canvas?.continueDoodle(at: convert(event.locationInWindow, from: nil))
    }
    override func mouseUp(with event: NSEvent) {
        canvas?.continueDoodle(at: convert(event.locationInWindow, from: nil))
        canvas?.endDoodle()
    }
}

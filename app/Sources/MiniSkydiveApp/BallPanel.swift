import AppKit
import Combine
import MiniSkydiveKit
import SwiftUI

/// Borderless, non-activating panel: clicking it never takes the foreground from the user's app.
final class BallPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
    var onLostKeyboard: (() -> Void)?
    override func resignKey() {
        super.resignKey()
        onLostKeyboard?()
    }
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }  // any display, any edge

    init(frame: NSRect) {
        super.init(contentRect: frame, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .floating
        sharingType = .readOnly
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        hidesOnDeactivate = false
        isReleasedWhenClosed = false
        becomesKeyOnlyIfNeeded = true  // only the input box takes the keyboard
        ignoresMouseEvents = true      // switched on only while the pointer is over a visible part
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
    }
}

/// Places the ball, lets clicks through everywhere else, and opens the input box on hover.
@MainActor
final class BallPanelController {
    private static let centerKey = "ms.ballCenter"

    let panel: BallPanel
    let state = BallState()
    private let vm: MiniSkydiveViewModel
    private var placement: BallPlacement
    private var grab = CGPoint.zero  // where on the small window the pointer holds it
    private var lateTicks = 0
    private var timer: Timer?
    private var hoverSince: Date?
    private var awaySince: Date?
    private var observers: [NSObjectProtocol] = []

    init(vm: MiniSkydiveViewModel, openSettings: @escaping () -> Void, openHistory: @escaping () -> Void) {
        self.vm = vm
        let saved = UserDefaults.standard.string(forKey: Self.centerKey).map(NSPointFromString)
        placement = Self.place(saved)
        panel = BallPanel(frame: placement.windowFrame)
        var actions = BallView.Actions(openSettings: openSettings, openHistory: openHistory)
        actions.hide = { [weak self] in self?.hide() }
        actions.dragged = { [weak self] event in self?.startDrag(event) }
        actions.releaseKeyboard = { [weak self] in self?.releaseKeyboard() }
        let host = NSHostingView(rootView: BallView(vm: vm, state: state, actions: actions))
        host.sizingOptions = []
        host.frame = NSRect(origin: .zero, size: BallPlacement.canvas)
        panel.contentView = host
        panel.onLostKeyboard = { [weak self] in
            self?.state.fieldFocused = false
            self?.state.keyboardLost += 1
        }
        apply()
        vm.onAgentPointer = { [weak self] in self?.panel.ignoresMouseEvents = true }  // the timer below would be too late for this click
        vm.readingBubble = { [weak self] in
            guard let self, panel.isVisible, let area = state.hotAreas["bubble"] else { return false }
            return area.contains(CGPoint(x: NSEvent.mouseLocation.x - panel.frame.minX, y: panel.frame.maxY - NSEvent.mouseLocation.y))
        }
        for (name, open) in [(NSMenu.didBeginTrackingNotification, true), (NSMenu.didEndTrackingNotification, false)] {
            observers.append(NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                MainActor.assumeIsolated { self?.state.menuOpen = open }
            })
        }
    }

    // MARK: Place

    private static func place(_ wanted: CGPoint?) -> BallPlacement {
        let main = (NSScreen.screens.first ?? NSScreen.main)?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        return BallPlacement(wanted: wanted, displays: NSScreen.screens.map(\.visibleFrame), main: main)
    }

    private func apply() {
        state.opensLeft = placement.opensLeft
        state.opensDown = placement.opensDown
        panel.setFrame(placement.windowFrame, display: true)
    }

    /// Hand the ball to the window server, which moves it together with the pointer. Moving it ourselves after each
    /// mouse event was always a frame or two late.
    private func startDrag(_ event: NSEvent) {
        guard !state.dragging else { return }
        let mouse = NSEvent.mouseLocation
        // Grabbed on the wide bar: bring the ball under the pointer instead of dragging an empty window.
        let reach = BallPlacement.ball / 2 - 4
        let c = placement.center
        let center = CGPoint(x: min(max(c.x, mouse.x - reach), mouse.x + reach), y: min(max(c.y, mouse.y - reach), mouse.y + reach))
        var frame = placement.smallFrame
        frame.origin.x += center.x - c.x
        frame.origin.y += center.y - c.y
        withTransaction(Transaction(animation: nil)) {
            state.dragging = true
            state.expanded = false
        }
        panel.contentView?.layoutSubtreeIfNeeded()
        panel.setFrame(frame, display: true)
        grab = CGPoint(x: mouse.x - frame.minX, y: mouse.y - frame.minY)
        lateTicks = 0
        if let press = NSEvent.mouseEvent(
            with: .leftMouseDown, location: grab, modifierFlags: [], timestamp: event.timestamp, windowNumber: panel.windowNumber,
            context: nil, eventNumber: event.eventNumber, clickCount: 1, pressure: 1
        ) { panel.performDrag(with: press) }
    }

    /// Runs from the pointer timer while the ball is held.
    private func followDrag() {
        let mouse = NSEvent.mouseLocation
        if NSEvent.pressedMouseButtons & 1 == 0 {
            placement = Self.place(CGPoint(x: panel.frame.midX, y: panel.frame.midY))
            UserDefaults.standard.set(NSStringFromPoint(placement.center), forKey: Self.centerKey)
            withTransaction(Transaction(animation: nil)) { state.dragging = false }
            apply()
            return
        }
        // Safety net: if the system did not take the drag, or stopped at an edge, catch up ourselves.
        let wanted = CGPoint(x: mouse.x - grab.x, y: mouse.y - grab.y)
        let behind = hypot(wanted.x - panel.frame.minX, wanted.y - panel.frame.minY)
        lateTicks = behind > 60 ? lateTicks + 1 : 0
        if lateTicks >= 3 { panel.setFrameOrigin(wanted) }
    }

    /// Displays were added, removed or rearranged. The saved spot stays saved for when its display comes back.
    func displaysChanged() {
        placement = Self.place(UserDefaults.standard.string(forKey: Self.centerKey).map(NSPointFromString))
        apply()
    }

    // MARK: Show, hide, keyboard

    func show(focus: Bool = false) {
        panel.orderFrontRegardless()
        msLog("Ball shown at %@, visible %d", NSStringFromPoint(placement.center), panel.isVisible ? 1 : 0)
        startTracking()
        if focus { focusInput() }
    }

    func hide() {
        msLog("Ball hidden")
        timer?.invalidate()
        timer = nil
        state.expanded = false
        panel.orderOut(nil)
    }

    func toggle() {
        if panel.isVisible { hide() } else { show(focus: true) }
    }

    private func focusInput() {
        state.expanded = true
        panel.makeKey()
        state.focusWanted = true
    }

    /// Give the keyboard back to the app the user (or the agent) is working in.
    func releaseKeyboard() {
        guard panel.isKeyWindow else { return }
        panel.makeFirstResponder(nil)
        guard panel.isVisible else { return }
        panel.orderOut(nil)  // a non-activating panel only lets go of the keyboard when it leaves the screen
        panel.orderFrontRegardless()
    }

    // MARK: Pointer

    private func startTracking() {
        guard timer == nil else { return }
        let t = Timer(timeInterval: 0.05, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.track() }
        }
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    private func track() {
        if state.dragging { return followDrag() }
        let mouse = NSEvent.mouseLocation, frame = panel.frame
        let point = CGPoint(x: mouse.x - frame.minX, y: frame.maxY - mouse.y)
        let onPart = state.hotAreas.values.contains { $0.insetBy(dx: -3, dy: -3).contains(point) }
        // While the agent clicks, its click must reach the app underneath.
        let through = !onPart || vm.agentClicking
        if panel.ignoresMouseEvents != through { panel.ignoresMouseEvents = through }

        let onBar = (state.hotAreas["bar"]?.insetBy(dx: -8, dy: -8).contains(point) ?? false) && !vm.agentClicking
        if state.hovering != onBar { state.hovering = onBar }
        let now = Date()
        if onBar {
            awaySince = nil
            if hoverSince == nil { hoverSince = now }
            if !state.expanded, now.timeIntervalSince(hoverSince ?? now) > 0.25, NSEvent.pressedMouseButtons == 0 { state.expanded = true }
        } else {
            hoverSince = nil
            guard state.expanded, !state.fieldFocused, !state.menuOpen, vm.draftText.isEmpty else { awaySince = nil; return }
            if awaySince == nil { awaySince = now }
            if now.timeIntervalSince(awaySince ?? now) > 0.6 { state.expanded = false }
        }
    }
}

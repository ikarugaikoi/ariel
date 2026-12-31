import AppKit
import MiniSkydiveKit
import SwiftUI

/// What the panel controller and the ball tell each other.
@MainActor
final class BallState: ObservableObject {
    @Published var opensLeft = true
    @Published var opensDown = false
    @Published var expanded = false
    @Published var hovering = false
    @Published var dragging = false        // only the ball is shown while it moves
    @Published var focusWanted = false     // put the cursor into the input box, once
    @Published var keyboardLost = 0        // the user went back to another app
    var menuOpen = false
    var fieldFocused = false
    /// Parts that react to the mouse, in canvas coordinates (y down). Everything else lets clicks through.
    var hotAreas: [String: CGRect] = [:]
}

/// The whole floating UI: a small ball; input box and menu on hover; short bubbles beside it.
struct BallView: View {
    @ObservedObject var vm: MiniSkydiveViewModel
    @ObservedObject var state: BallState
    var actions: Actions
    var flat = false  // plain colours for rendered previews, where system glass cannot be drawn

    struct Actions {
        var openSettings: () -> Void = {}
        var openHistory: () -> Void = {}
        var hide: () -> Void = {}
        var dragged: (NSEvent) -> Void = { _ in }
        var releaseKeyboard: () -> Void = {}
    }

    @FocusState private var typing: Bool

    var body: some View {
        VStack(alignment: state.opensLeft ? .trailing : .leading, spacing: 8) {
            if state.dragging {
                bar
            } else {
                if !state.opensDown { Spacer(minLength: 0); bubble }
                bar
                if state.opensDown { bubble; Spacer(minLength: 0) }
            }
        }
        .padding(BallPlacement.margin)
        .frame(width: state.dragging ? BallPlacement.small.width : BallPlacement.canvas.width,
               height: state.dragging ? BallPlacement.small.height : BallPlacement.canvas.height,
               alignment: state.opensLeft ? .trailing : .leading)
        .coordinateSpace(name: "canvas")
        .onPreferenceChange(HotAreaKey.self) { state.hotAreas = $0 }
        .animation(.easeOut(duration: 0.16), value: state.expanded)
        .animation(.easeOut(duration: 0.16), value: vm.bubble?.id)
        .animation(.easeOut(duration: 0.16), value: status.word)
    }

    // MARK: Status

    enum Mark { case wave, micOff, alert }

    private var status: (word: String, color: Color, mark: Mark, busy: Bool) {
        switch vm.connection {
        case .offline, .connecting: return ("连接中", .orange, .alert, false)
        case .unreachable: return ("没连上", .red, .alert, false)
        case .connected: break
        }
        if vm.screenCaptureBlocked || vm.accessibilityBlocked || vm.micCaptureBlocked { return ("缺权限", .red, .alert, false) }
        if vm.liveEnabled && vm.micMissing { return ("没有麦克风", .orange, .alert, false) }
        let listens = vm.liveEnabled && vm.microphoneTakenBy == nil
        let mark: Mark = listens ? .wave : .micOff
        if vm.dictatingInto != nil, listens { return ("听写中", .pink, mark, false) }
        if vm.isSpeaking { return ("在听", .blue, mark, false) }
        if vm.busy { return ("操作中", .indigo, mark, true) }
        if vm.liveEnabled && vm.micStarting { return ("开麦中", .orange, mark, false) }
        return ("", listens ? .green : .secondary, mark, false)
    }

    private var resting: Bool { !state.hovering && !state.expanded && status.word.isEmpty && vm.bubble == nil }

    // MARK: Bar

    private var bar: some View {
        let s = status
        let open = !state.dragging && (state.expanded || !s.word.isEmpty)
        return HStack(spacing: 6) {
            if state.opensLeft {
                if open { extras(s) }
                ball(s)
            } else {
                ball(s)
                if open { extras(s) }
            }
        }
        .frame(height: BallPlacement.ball)
        .background { if !flat { DragArea(onDrag: actions.dragged) } }
        .modifier(Glass(shape: Capsule(), flat: flat))
        .opacity(resting ? vm.ballOpacity : 1)
        .hotArea("bar")
        .contextMenu { menuItems }
    }

    private func ball(_ s: (word: String, color: Color, mark: Mark, busy: Bool)) -> some View {
        ZStack {
            Circle()
                .strokeBorder(s.color.opacity(vm.liveEnabled || s.mark == .alert ? 0.75 : 0.25), lineWidth: 1.5)
                .padding(3)
            switch s.mark {
            case .wave: Wave(level: vm.isSpeaking ? Double(vm.micLevel) : 0, color: s.color)
            case .micOff: Image(systemName: "mic.slash.fill").font(.system(size: 13, weight: .medium)).foregroundStyle(.secondary)
            case .alert: Image(systemName: "exclamationmark").font(.system(size: 15, weight: .bold)).foregroundStyle(s.color)
            }
        }
        .frame(width: BallPlacement.ball, height: BallPlacement.ball)
        .contentShape(Circle())
        .overlay {
            if !flat {
                DragArea(onDrag: actions.dragged, onClick: vm.toggleLive,
                         tip: !vm.liveEnabled ? "点一下开麦，按住可以拖走"
                             : vm.microphoneTakenBy.map { "\($0.isEmpty ? "别的软件" : $0) 在用麦克风，Ariel 先不听，用完自动恢复。点一下让她现在就听" }
                                 ?? "Ariel 在听。点一下关麦，按住可以拖走")
            }
        }
        .accessibilityElement()
        .accessibilityLabel(vm.liveEnabled && vm.microphoneTakenBy == nil ? "关麦" : "开麦")
        .accessibilityAddTraits(.isButton)
        .accessibilityAction { vm.toggleLive() }
    }

    @ViewBuilder
    private func extras(_ s: (word: String, color: Color, mark: Mark, busy: Bool)) -> some View {
        let label = Text(s.word).font(.system(size: 12, weight: .medium)).foregroundStyle(s.color).lineLimit(1).fixedSize()
        let stop = Button { vm.stopCurrentTask() } label: {
            Image(systemName: "stop.fill").font(.system(size: 10)).foregroundStyle(.white)
                .frame(width: 24, height: 24).background(Circle().fill(.red))
        }
        .buttonStyle(.plain).help("停下（Esc）")
        let side: Edge.Set = state.opensLeft ? .leading : .trailing

        if state.expanded {
            HStack(spacing: 8) {
                if state.opensLeft { menu }
                if s.busy { stop } else if !s.word.isEmpty { label }
                input
                if !state.opensLeft { menu }
            }
            .padding(side, 8)
        } else {
            HStack(spacing: 8) {
                label
                if s.busy { stop }
            }
            .padding(side, s.busy ? 8 : 14)
        }
    }

    @ViewBuilder private var input: some View {
        if flat {
            Text(vm.draftText.isEmpty ? "打字也行" : vm.draftText).font(.system(size: 13)).foregroundStyle(.secondary)
                .frame(width: 190, alignment: .leading)
        } else {
            TextField("打字也行", text: $vm.draftText)
                .textFieldStyle(.plain)
                .font(.system(size: 13))
                .focused($typing)
                .onSubmit {
                    vm.submitDraft()
                    actions.releaseKeyboard()
                }
                .onExitCommand { actions.releaseKeyboard() }
                .onChange(of: typing) { state.fieldFocused = typing }
                .onChange(of: state.focusWanted) { takeFocusIfWanted() }
                .onChange(of: state.keyboardLost) { typing = false }
                .onAppear { takeFocusIfWanted() }
                .onDisappear { state.fieldFocused = false }
                .frame(width: 190)
        }
    }

    private func takeFocusIfWanted() {
        guard state.focusWanted else { return }
        state.focusWanted = false
        typing = true
    }

    // MARK: Menu

    private var menu: some View {
        Group {
            if flat {
                Image(systemName: "ellipsis")
            } else {
                Menu { menuItems } label: { Image(systemName: "ellipsis") }
                    .menuStyle(.borderlessButton)
                    .menuIndicator(.hidden)
            }
        }
        .font(.system(size: 13, weight: .semibold))
        .foregroundStyle(.secondary)
        .frame(width: 24, height: 24)
        .help("更多")
    }

    @ViewBuilder private var menuItems: some View {
        Button("画给它看（\(vm.shortcut(for: .toggleDraw).displayName)）") { vm.overlay.setDrawing(true) }
        Button("擦掉画的") { vm.overlay.clear() }
        Toggle("把回复念出来", isOn: Binding(get: { vm.settings.tts.enabled }, set: { _ in vm.toggleReadingAloud() }))
        Divider()
        Picker("不用时的透明度", selection: $vm.ballOpacity) {
            ForEach([0.25, 0.4, 0.6, 0.8, 1.0], id: \.self) { v in
                Text(v == 1 ? "不透明" : "\(Int(v * 100))%").tag(v)
            }
        }
        Button("最近做过的…") { actions.openHistory() }
        Button("设置…") { actions.openSettings() }
        Divider()
        Button("先藏起来（\(vm.shortcut(for: .toggleBar).displayName) 叫回来）") { actions.hide() }
        Button("退出 Ariel") { NSApp.terminate(nil) }
    }

    // MARK: Bubble

    @ViewBuilder private var bubble: some View {
        if let notice {
            card(for: notice.text, atLeast: 210) {
                Text(notice.text).font(.system(size: 12.5)).fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 8) {
                    Spacer(minLength: 0)
                    if notice.canClose { smallButton("先不管") { vm.permissionNoticeClosed = true } }
                    smallButton(notice.button, strong: true, action: notice.action)
                }
            }
            .hotArea("bubble")
        } else if let b = vm.bubble, !b.usesScreenCaption {
            if b.asksForOK {
                card(for: b.text, atLeast: 150) {
                    Text(b.text).font(.system(size: 13, weight: .medium)).fixedSize(horizontal: false, vertical: true)
                    HStack(spacing: 8) {
                        Spacer(minLength: 0)
                        smallButton("不用") { vm.answer("不用") }
                        smallButton("可以", strong: true) { vm.answer("可以") }
                    }
                }
                .hotArea("bubble")
            } else {
                let words = Text(b.text).font(.system(size: 13)).foregroundStyle(b.isTranscript ? .secondary : .primary).fixedSize(horizontal: false, vertical: true)
                if BallPlacement.textHeight(b.text) > BallPlacement.mostText {
                    // More than there is room for: the wheel turns it. What is still being said stays in sight at its end.
                    card(for: b.text) {
                        ScrollView(.vertical) { words.frame(maxWidth: .infinity, alignment: .leading) }
                            .defaultScrollAnchor(b.isTranscript ? .bottom : .top)
                            .frame(height: BallPlacement.mostText)
                    }
                    .hotArea("bubble")
                } else {
                    card(for: b.text) { words }.allowsHitTesting(false)
                }
            }
        }
    }

    /// As wide as its text needs, up to a readable line length.
    private func card<C: View>(for text: String, atLeast: CGFloat = 0, @ViewBuilder _ content: () -> C) -> some View {
        let line = (text as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: 13, weight: .medium)]).width
        return VStack(alignment: .leading, spacing: 8, content: content)
            .frame(width: min(BallPlacement.textWidth, max(atLeast, ceil(line) + 2)), alignment: .leading)
            .padding(.horizontal, 13)
            .padding(.vertical, 10)
            .fixedSize(horizontal: false, vertical: true)
            .modifier(Glass(shape: RoundedRectangle(cornerRadius: 15, style: .continuous), flat: flat))
            .transition(.opacity)
    }

    private func smallButton(_ title: String, strong: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title).font(.system(size: 12, weight: .semibold))
                .foregroundStyle(strong ? Color.white : .primary)
                .padding(.horizontal, 12).frame(height: 25)
                .background(Capsule().fill(strong ? Color.accentColor : Color.primary.opacity(0.1)))
        }
        .buttonStyle(.plain)
    }

    private var notice: (text: String, button: String, canClose: Bool, action: () -> Void)? {
        if vm.connection == .unreachable {
            return (vm.connectionNote ?? "后台程序没连上。", "再连一次", false, { vm.bootAndConnect() })
        }
        guard vm.connection == .connected, !vm.permissionNoticeClosed else { return nil }
        if vm.screenCaptureBlocked { return ("还看不到屏幕，要在系统设置里允许“录屏”，然后重开。", "去允许", true, { vm.requestScreenPermission() }) }
        if vm.accessibilityBlocked { return ("还不能替你点东西，要在系统设置里允许“辅助功能”。", "去允许", true, { vm.requestAccessibilityPermission() }) }
        if vm.micCaptureBlocked { return ("还不能用麦克风。", "去允许", true, { vm.requestMicPermission() }) }
        if vm.micSilentWarning { return ("麦克风开着，但没有声音。看看输入音量，或换一个麦克风。", "打开声音设置", true, { vm.openSoundInputSettings() }) }
        return nil
    }
}

// MARK: - Pieces

/// System glass where it exists (macOS 26 and later), blurred material before that.
private struct Glass<S: InsettableShape>: ViewModifier {
    let shape: S
    let flat: Bool

    func body(content: Content) -> some View {
        if flat {
            content.background(shape.fill(Color(nsColor: .windowBackgroundColor).opacity(0.86)))
                .overlay(shape.strokeBorder(Color.primary.opacity(0.14), lineWidth: 0.8))
        } else if #available(macOS 26.0, *) {
            content.glassEffect(.regular, in: shape)
        } else {
            content.background(shape.fill(.regularMaterial).shadow(color: .black.opacity(0.18), radius: 6, y: 2))
                .overlay(shape.strokeBorder(Color.primary.opacity(0.12), lineWidth: 0.8))
        }
    }
}

/// Four bars that follow the voice and stand still in silence.
private struct Wave: View {
    let level: Double
    let color: Color

    var body: some View {
        HStack(spacing: 2.5) {
            ForEach(Array([0.55, 1.0, 0.8, 0.45].enumerated()), id: \.offset) { _, weight in
                Capsule().fill(color).frame(width: 2.6, height: 5 + min(1, level * 1.6) * 13 * weight)
            }
        }
        .animation(.easeOut(duration: 0.1), value: level)
    }
}

private struct HotAreaKey: PreferenceKey {
    static let defaultValue: [String: CGRect] = [:]
    static func reduce(value: inout [String: CGRect], nextValue: () -> [String: CGRect]) {
        value.merge(nextValue()) { $1 }
    }
}

private extension View {
    func hotArea(_ name: String) -> some View {
        background(GeometryReader { geo in
            Color.clear.preference(key: HotAreaKey.self, value: [name: geo.frame(in: .named("canvas"))])
        })
    }
}

/// Press and move to drag the ball; press and let go is a click.
struct DragArea: NSViewRepresentable {
    var onDrag: (NSEvent) -> Void
    var onClick: (() -> Void)?
    var tip: String?

    func makeNSView(context: Context) -> Pad { Pad() }

    func updateNSView(_ view: Pad, context: Context) {
        view.onDrag = onDrag
        view.onClick = onClick
        view.toolTip = tip
    }

    final class Pad: NSView {
        var onDrag: ((NSEvent) -> Void)?
        var onClick: (() -> Void)?
        private var start: CGPoint?

        override var mouseDownCanMoveWindow: Bool { false }
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
        override func mouseDown(with event: NSEvent) { start = NSEvent.mouseLocation }

        override func mouseDragged(with event: NSEvent) {
            let now = NSEvent.mouseLocation
            guard let from = start, hypot(now.x - from.x, now.y - from.y) >= 3 else { return }
            start = nil  // the system moves the window from here on; the panel controller notices the release
            onDrag?(event)
        }

        override func mouseUp(with event: NSEvent) {
            if start != nil { onClick?() }
            start = nil
        }
    }
}

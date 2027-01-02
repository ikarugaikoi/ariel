// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import Combine
import MiniSkydiveKit
import ServiceManagement
import SwiftUI

@MainActor
final class MiniSkydiveAppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private let vm = MiniSkydiveViewModel()
    private var statusItem: NSStatusItem?
    private let statusMenu = NSMenu()
    private var ball: BallPanelController?
    private var settingsWindow: NSWindow?
    private var historyWindow: NSWindow?
    private var commandsWindow: NSWindow?
    private var editKeyMonitor: Any?
    private var cancellables = Set<AnyCancellable>()

    private var terminationSignal: DispatchSourceSignal?

    func applicationDidFinishLaunching(_ notification: Notification) {
        // `kill` and logout tools should end like a normal quit: microphone closed first.
        signal(SIGTERM, SIG_IGN)
        let term = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        term.setEventHandler { NSApp.terminate(nil) }
        term.resume()
        terminationSignal = term
        NSApp.setActivationPolicy(.accessory)
        setupMainMenu()
        installEditShortcutMonitor()
        setupMenuBar()
        setupBall()

        vm.overlay.ball = ball?.panel
        vm.onToggleBall = { [weak self] in self?.ball?.toggle() }
        // The ball stays within reach above the canvas while the user draws.
        vm.overlay.onDrawing = { [weak self] drawing in
            self?.ball?.panel.level = drawing ? NSWindow.Level(rawValue: NSWindow.Level.screenSaver.rawValue + 1) : .floating
        }

        vm.$working
            .receive(on: DispatchQueue.main)
            .sink { [weak self] working in self?.statusItem?.button?.setAccessibilityLabel(working ? "Ariel，操作中" : "Ariel") }
            .store(in: &cancellables)

        NotificationCenter.default.publisher(for: NSApplication.didChangeScreenParametersNotification)
            .receive(on: DispatchQueue.main)
            .sink { [weak self] _ in
                self?.ball?.displaysChanged()
                self?.vm.objectWillChange.send()  // the settings list the displays
            }
            .store(in: &cancellables)

        vm.startApp()
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        ball?.show(focus: true)
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    func applicationWillTerminate(_ notification: Notification) {
        if let monitor = editKeyMonitor {
            NSEvent.removeMonitor(monitor)
            editKeyMonitor = nil
        }
        vm.shutdown()
    }

    /// Standard application & Edit menu so Cmd+C / Cmd+V / Cmd+X / Cmd+A / Cmd+Z work in all windows.
    private func setupMainMenu() {
        let mainMenu = NSMenu()

        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "设置…", action: #selector(menuOpenSettings), keyEquivalent: ",")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "退出 Ariel", action: #selector(menuQuit), keyEquivalent: "q")
        appMenuItem.submenu = appMenu

        let editMenuItem = NSMenuItem()
        mainMenu.addItem(editMenuItem)
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = NSMenuItem(title: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        editMenu.addItem(redo)
        editMenu.addItem(.separator())
        editMenu.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "复制", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu

        NSApp.mainMenu = mainMenu
    }

    /// Route Cmd+V/C/X/A/Z/Q/, directly inside `.nonactivatingPanel`
    /// (where `NSApp.isActive` is false and menu-bar key equivalents would otherwise be ignored).
    private func installEditShortcutMonitor() {
        editKeyMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            let flags = event.modifierFlags.intersection(.deviceIndependentFlagsMask)
            guard flags.contains(.command), !flags.contains(.control), !flags.contains(.option) else {
                return event
            }
            guard let key = event.charactersIgnoringModifiers?.lowercased() else {
                return event
            }
            if flags == [.command, .shift], key == "z" {
                if NSApp.sendAction(Selector(("redo:")), to: nil, from: nil) { return nil }
                return event
            }
            guard flags == [.command] else { return event }
            if key == "q" {
                NSApp.terminate(nil)
                return nil
            }
            if key == "," {
                self?.openSettingsWindow()
                return nil
            }
            let action: Selector?
            switch key {
            case "v": action = #selector(NSText.paste(_:))
            case "c": action = #selector(NSText.copy(_:))
            case "x": action = #selector(NSText.cut(_:))
            case "a": action = #selector(NSText.selectAll(_:))
            case "z": action = Selector(("undo:"))
            default: action = nil
            }
            if let action, NSApp.sendAction(action, to: nil, from: nil) {
                return nil
            }
            return event
        }
    }

    private func setupMenuBar() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        let icon = Bundle.main.url(forResource: "BrandMark", withExtension: "png").flatMap(NSImage.init(contentsOf:))
        icon?.size = NSSize(width: 18, height: 18)
        item.button?.image = icon ?? NSImage(systemSymbolName: "waveform.circle.fill", accessibilityDescription: "Ariel")
        item.button?.setAccessibilityLabel("Ariel")

        let menu = statusMenu
        menu.delegate = self
        @discardableResult func add(_ title: String, _ action: Selector?, key: String = "", tag: Int = 0, to menu: NSMenu = menu) -> NSMenuItem {
            let new = NSMenuItem(title: title, action: action, keyEquivalent: key)
            (new.target, new.tag) = (self, tag)
            menu.addItem(new)
            return new
        }
        add("", #selector(menuToggleBar))  // these three are named when the menu opens, with their shortcuts
        add("", #selector(menuToggleLive))
        add("", #selector(menuToggleDraw))
        add("每秒看屏幕", nil).submenu = looksMenu
        for n in ScreenCaptureEngine.lookChoices { add("\(n) 次\([60: "（反应最快）", 8: "（最省电）"][n] ?? "")", #selector(menuSetLooks), tag: n, to: looksMenu) }
        showLooks()
        menu.addItem(.separator())
        add("设置与 API…", #selector(menuOpenSettings), key: ",")
        for n in 0..<2 { add("", #selector(menuSetModel), tag: n).indentationLevel = 1 }  // and these too: the user's own model, and the one of a service
        add("我的命令…", #selector(menuOpenCommands))
        add("开机自动启动", #selector(menuToggleLogin))
        add("任务历史…", #selector(menuOpenHistory))
        menu.addItem(.separator())
        add("退出 Ariel", #selector(menuQuit), key: "q")
        // Not item.menu: with several displays macOS 27 sometimes opens it at the far end of the menu bar.
        item.button?.target = self
        item.button?.action = #selector(statusClicked)
        item.button?.sendAction(on: [.leftMouseDown, .rightMouseDown])
        statusItem = item
    }

    @objc private func statusClicked(_ button: NSStatusBarButton) {
        let byKey = NSApp.currentEvent?.type == .keyDown  // then the pointer says nothing
        let mouse = byKey ? .zero : NSEvent.mouseLocation, screen = NSScreen.screens.first { NSMouseInRect(mouse, $0.frame, false) }
        let place = button.window.map { $0.convertToScreen(button.convert(button.bounds, to: nil)) } ?? .zero
        let at = MenuPlace.below(button: place, mouse: mouse, screen: byKey ? nil : screen.map { ($0.frame, $0.visibleFrame) }, bar: NSStatusBar.system.thickness)
        button.highlight(true)
        statusMenu.popUp(positioning: nil, at: at, in: nil)
        button.highlight(false)
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.items.first { $0.action == #selector(menuToggleLogin) }?.state = LoginItem.isOn ? .on : .off
        for (selector, title, action) in [(#selector(menuToggleBar), "显示／隐藏悬浮条", GlobalHotkeyAction.toggleBar), (#selector(menuToggleLive), "开启／暂停实时语音", .toggleVoice),
                                          (#selector(menuToggleDraw), "屏幕标注", .toggleDraw)] {
            menu.items.first { $0.action == selector }?.title = "\(title) (\(vm.shortcut(for: action).displayName))"
        }
        showModel(in: menu)
        Task {
            await vm.sync()  // scripts/switch_brain.sh may have changed it meanwhile
            showModel(in: menu)
        }
    }

    /// The one in use is the one the brain says it uses, not what stands in a file.
    private func showModel(in menu: NSMenu) {
        let models = vm.models
        for choice in menu.items where choice.action == #selector(menuSetModel) {
            choice.title = vm.title(of: models[choice.tag])
            choice.state = vm.applied?.llm.isSame(as: models[choice.tag]) == true ? .on : .off
        }
    }

    private func setupBall() {
        let ball = BallPanelController(
            vm: vm,
            openSettings: { [weak self] in self?.openSettingsWindow() },
            openHistory: { [weak self] in self?.openHistoryWindow() }
        )
        self.ball = ball
        vm.onReleaseKeyboard = { [weak ball] in ball?.releaseKeyboard() }
        ball.show()
    }

    func openSettingsWindow() {
        settingsWindow = settingsWindow ?? window("Ariel 设置", 680, 500, .miniaturizable, SettingsWindowView(vm: vm))
        settingsWindow.map(bringForward)
    }

    func openCommandsWindow() {
        commandsWindow = commandsWindow ?? window("Ariel · 我的命令", 680, 380, .resizable, CommandsWindowView())
        commandsWindow.map(bringForward)
    }

    func openHistoryWindow() {
        historyWindow = historyWindow ?? window("Ariel 任务历史", 540, 480, .resizable, HistoryWindowView(vm: vm))
        historyWindow.map(bringForward)
    }

    private func window(_ title: String, _ width: CGFloat, _ height: CGFloat, _ style: NSWindow.StyleMask, _ content: some View) -> NSWindow {
        let new = NSWindow(contentRect: NSRect(x: 0, y: 0, width: width, height: height), styleMask: [.titled, .closable, style], backing: .buffered, defer: false)
        new.title = title
        new.isReleasedWhenClosed = false
        new.center()
        new.contentView = NSHostingView(rootView: content)
        return new
    }

    private func bringForward(_ window: NSWindow) {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// How often the screen is looked at; remembered for the next start.
    private let looksMenu = NSMenu()
    private static let looksKey = "ms.looksPerSecond"

    private func showLooks() {
        let saved = UserDefaults.standard.integer(forKey: Self.looksKey)
        let now = ScreenCaptureEngine.lookChoices.contains(saved) ? saved : 60
        for choice in looksMenu.items { choice.state = choice.tag == now ? .on : .off }
        vm.session.screenCapture.updateLooksPerSecond(now)
    }

    @objc private func menuSetLooks(_ sender: NSMenuItem) {
        UserDefaults.standard.set(sender.tag, forKey: Self.looksKey)
        showLooks()
    }

    /// One click changes the model that thinks for Ariel, at once and for the next start.
    @objc private func menuSetModel(_ sender: NSMenuItem) {
        if vm.models.indices.contains(sender.tag) { vm.think(with: vm.models[sender.tag]) }
    }

    @objc private func menuToggleLogin() {
        if let problem = LoginItem.set(!LoginItem.isOn) { vm.overlay.showCaption(problem, ttlMs: 3500) }
    }

    @objc private func menuToggleBar() { ball?.toggle() }
    @objc private func menuToggleLive() { vm.toggleLive() }
    @objc private func menuToggleDraw() { vm.overlay.toggleDrawing() }
    @objc private func menuOpenSettings() { openSettingsWindow() }
    @objc private func menuOpenCommands() { openCommandsWindow() }
    @objc private func menuOpenHistory() { openHistoryWindow() }
    @objc private func menuQuit() { NSApp.terminate(nil) }
}

/// Ariel opens when the user logs in. macOS keeps the list (System Settings > General > Login Items), so nothing is
/// saved here and a change made there shows here too.
@MainActor
enum LoginItem {
    static var isOn: Bool { SMAppService.mainApp.status == .enabled }

    /// What to tell the user if it did not work.
    static func set(_ on: Bool) -> String? {
        var reason = ""
        do {
            if on { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
        } catch { reason = error.localizedDescription }
        if on, SMAppService.mainApp.status == .requiresApproval {
            SMAppService.openSystemSettingsLoginItems()
            return "请在刚打开的列表里允许 Ariel"
        }
        return isOn == on ? nil : "没改成。\(reason)"
    }
}

@main
struct MiniSkydiveEntrypoint {
    @MainActor static func main() {
#if DEBUG
        if CommandLine.arguments.count == 3, CommandLine.arguments[1] == "--render-previews" {
            return BallPreviews.render(to: URL(fileURLWithPath: CommandLine.arguments[2]))
        }
#endif
        let app = NSApplication.shared
        let delegate = MiniSkydiveAppDelegate()
        app.delegate = delegate
        app.run()
    }
}

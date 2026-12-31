// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import MiniSkydiveKit
import SwiftUI

struct SettingsWindowView: View {
    @ObservedObject var vm: MiniSkydiveViewModel

    enum SectionTab: String, CaseIterable, Identifiable {
        case api = "接口与模型"
        case general = "通用"
        case permissions = "权限"
        case shortcuts = "快捷键"

        var id: String { rawValue }
        var icon: (String, Color) {
            switch self {
            case .api: return ("key.horizontal.fill", MSDesign.sky)
            case .general: return ("gearshape.fill", .gray)
            case .permissions: return ("lock.fill", MSDesign.emerald)
            case .shortcuts: return ("command", .gray)
            }
        }
    }

    @State private var selectedTab: SectionTab? = .api
    @State private var opensAtLogin = LoginItem.isOn
    @State private var loginProblem: String?
    @State private var recordingShortcut: GlobalHotkeyAction?
    @State private var shortcutMonitor: Any?
    @State private var shortcutError: String?
    @State private var showingPresets = false
    @State private var presetQuery = ""

    var body: some View {
        NavigationSplitView {
            List(SectionTab.allCases, selection: $selectedTab) { tab in
                Label {
                    Text(tab.rawValue).font(.system(size: 13))
                } icon: {
                    Image(systemName: tab.icon.0)
                        .font(.system(size: 10, weight: .semibold))
                        .foregroundStyle(.white)
                        .frame(width: 20, height: 20)
                        .background(RoundedRectangle(cornerRadius: 5).fill(tab.icon.1.opacity(0.85)))
                }
                .tag(tab)
            }
            .navigationSplitViewColumnWidth(170)
            .safeAreaInset(edge: .bottom) {
                VStack(spacing: 0) {
                    Divider()
                    Button(role: .destructive) {
                        NSApp.terminate(nil)
                    } label: {
                        Label("退出 Ariel", systemImage: "power")
                            .font(.system(size: 12.5, weight: .medium))
                            .foregroundStyle(MSDesign.rose)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(.horizontal, 14)
                            .padding(.vertical, 10)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }
        } detail: {
            Group {
                switch selectedTab ?? .api {
                case .api: apiTab
                case .general: generalTab
                case .permissions: permissionsTab
                case .shortcuts: shortcutsTab
                }
            }
            .formStyle(.grouped)
            .toggleStyle(IndigoSwitchStyle())
        }
        .tint(MSDesign.indigo)
        .frame(width: 680, height: 500)
        .onAppear {
            vm.refreshPermissions()
            Task { await vm.sync() }
        }
        // The window is kept when it is closed, and the menu bar and System Settings change this too.
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.didBecomeKeyNotification)) { _ in
            opensAtLogin = LoginItem.isOn
        }
    }

    private var apiTab: some View {
        Form {
            Section("用来想的模型") {
                Picker("协议", selection: dialect) {
                    Text("千问").tag("qwen4")
                    Text("Claude").tag("claude")
                    Text("OpenAI 格式").tag("openai")
                }
                .pickerStyle(.segmented)
                if dialect.wrappedValue == "openai" {
                    Button("浏览服务商预设…") {
                        presetQuery = ""
                        showingPresets = true
                    }
                    .popover(isPresented: $showingPresets) { providerPresets }
                }
                address("API 基础地址", $vm.draft.llm.baseUrl)
                address("视觉模型", $vm.draft.llm.model)
                TextField("菜单里叫它", text: Binding(get: { vm.name(of: vm.draft.llm) == vm.draft.llm.name ? "" : vm.name(of: vm.draft.llm) }, set: { vm.rename(vm.draft.llm, to: $0) }), prompt: Text(vm.draft.llm.name))
                if dialect.wrappedValue == "claude" {
                    Text("Claude 用的是钥匙串里叫 ariel-anthropic 的密钥，或环境变量 ANTHROPIC_API_KEY，这里不用填。").font(.caption).foregroundStyle(.secondary)
                } else {
                    key($vm.draft.llm.apiKey, saved: vm.settings.llm.hasApiKey, "API 密钥（sk-…）")
                }
            }

            Section("语音识别") {
                Picker("引擎", selection: $vm.draft.asr.mode) {
                    Text("本地离线识别").tag("local")
                    Text("自定义／自建接口").tag("http")
                }
                .pickerStyle(.segmented)

                if vm.draft.asr.mode == "local" {
                    Picker("本地识别模型", selection: Binding(get: { vm.draft.asr.localProfile }, set: { vm.selectSpeechModel($0) })) {
                        if vm.speechModels.isEmpty { Text(vm.draft.asr.localProfile).tag(vm.draft.asr.localProfile) }
                        ForEach(vm.speechModels) { model in
                            Text(model.title + (model.installed ? " ✓" : model.downloading ? "（正在下载…）" : "（约 \(model.approxMb) MB）")).tag(model.id)
                        }
                    }
                    Text("都在这台 Mac 上跑。没下载过的，选中以后会下载一次，之后不用联网。")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                } else {
                    address("语音识别接口地址", $vm.draft.asr.endpoint, "https://api.example.com/v1/audio/transcriptions")
                    address("语音识别模型", $vm.draft.asr.model)
                    key($vm.draft.asr.apiKey, saved: vm.settings.asr.hasApiKey)
                }
            }

            Section("语音输出（TTS · 说话自动打断）") {
                Toggle("朗读助手回复", isOn: $vm.draft.tts.enabled)
                if vm.draft.tts.enabled {
                    Picker("语音合成引擎", selection: $vm.draft.tts.mode) {
                        Text("系统原生语音（0 MB）").tag("native")
                        Text("自定义 TTS 接口（/v1/audio/speech）").tag("http")
                    }
                    .pickerStyle(.segmented)
                    if vm.draft.tts.mode == "http" {
                        address("TTS 接口地址", $vm.draft.tts.endpoint, "https://api.example.com/v1/audio/speech")
                        HStack {
                            address("TTS 模型", $vm.draft.tts.model, "tts-1")
                            address("音色 ID", $vm.draft.tts.voice, "alloy")
                        }
                        key($vm.draft.tts.apiKey, saved: vm.settings.tts.hasApiKey)
                    }
                }
            }

            Section {
                HStack {
                    if let saved = vm.saved { Text(saved.text).foregroundStyle(saved.ok ? .green : .red) }
                    Spacer()
                    Button(vm.isSaving ? "正在应用…" : "保存并应用") { vm.save() }
                        .buttonStyle(.borderedProminent)
                        .disabled(vm.isSaving)
                }
            }
        }
    }

    /// Whatever is neither Qwen nor Claude is spoken to as OpenAI is.
    private var dialect: Binding<String> {
        Binding(get: { ["qwen4", "claude"].contains(vm.draft.llm.dialect) ? vm.draft.llm.dialect : "openai" }, set: { new in
            guard new != self.dialect.wrappedValue else { return }
            vm.draft.llm = vm.models.first { $0.dialect == new } ?? (new == "claude" ? .haiku : new == "qwen4" ? .qwen : .init(dialect: new))  // the address of the other one is no use here
        })
    }

    private func address(_ title: String, _ text: Binding<String>, _ example: String = "") -> some View {
        TextField(title, text: text, prompt: Text(example)).font(.system(.body, design: .monospaced))
    }

    /// Empty: the saved one stays.
    private func key(_ key: Binding<String?>, saved: Bool?, _ title: String = "API 密钥（可选）") -> some View {
        HStack {
            SecureField(saved == true ? "已保存（输入新密钥可替换）" : title, text: Binding(get: { key.wrappedValue ?? "" }, set: { key.wrappedValue = $0.isEmpty ? nil : $0 }))
                .font(.system(.body, design: .monospaced))
            if saved == true {
                Button("清除") {
                    key.wrappedValue = ""
                    vm.save()
                }
            }
        }
    }

    private var providerPresets: some View {
        let presets = HTTPVisionPreset.matching(presetQuery)
        return VStack(alignment: .leading, spacing: 10) {
            TextField("搜索服务商或模型", text: $presetQuery)
            if presets.isEmpty {
                Text("未找到匹配预设，你可以直接填写自定义接口地址。")
                    .foregroundStyle(.secondary)
            }
            ForEach(presets) { preset in
                Button {
                    vm.draft.llm = .init(dialect: "openai", baseUrl: preset.baseURL, model: preset.model)
                    showingPresets = false
                } label: {
                    VStack(alignment: .leading) {
                        Text(preset.name).font(.headline)
                        Text(preset.model).font(.caption).foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            Text("预设仅自动填入地址与模型名，保存前可自由修改。")
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding()
        .frame(width: 315)
    }

    private var generalTab: some View {
        Form {
            Section("后端连接") {
                HStack {
                    Text("状态：\(status)").foregroundStyle(.secondary)
                    Spacer()
                    Button("重新连接") { vm.bootAndConnect() }
                }
                Picker("目标显示器", selection: Binding(get: { vm.settings.capture.displayTarget }, set: { target in
                    var capture = vm.settings.capture
                    capture.displayTarget = target
                    vm.apply(.init(capture: capture))
                })) {
                    ForEach(displays, id: \.target) { Text($0.name).tag($0.target) }
                }
            }

            Section("行为") {
                Toggle("开机自动启动", isOn: Binding(get: { opensAtLogin }, set: {
                    loginProblem = LoginItem.set($0)
                    opensAtLogin = LoginItem.isOn
                }))
                if let loginProblem { Text(loginProblem).font(.caption).foregroundStyle(.secondary) }
                Toggle("允许控制桌面（操作模式）", isOn: $vm.driveMode)
                Toggle("显示 AI 虚拟光标", isOn: Binding(get: { vm.settings.virtualCursor }, set: { vm.apply(.init(virtualCursor: $0)) }))
                Slider(value: $vm.ballOpacity, in: 0.15...1) { Text("小球不用时的透明度") }
                Toggle("在屏幕底部显示简短回复与转写字幕", isOn: $vm.routeRepliesToCaptions)
                Toggle("允许模型看到 Ariel 自身窗口", isOn: $vm.letModelSeeOwnWindow)
            }
        }
    }

    private var status: String {
        switch vm.connection {
        case .offline: "离线"
        case .connecting: "连接中"
        case .connected: "已连接"
        case .unreachable: "无法连接"
        }
    }

    private var displays: [(target: String, name: String)] {
        let all = NSScreen.screens.map { (target: "id:\($0.displayID ?? 0)", name: "\($0.localizedName) · \(Int($0.frame.width))×\(Int($0.frame.height))") }
        let now = vm.settings.capture.displayTarget
        return [("auto", "自动（跟着鼠标）")] + all + (now == "auto" || all.contains { $0.target == now } ? [] : [(now, Int(now) == nil ? "另一块，现在没接着" : "第 \(now) 块")])
    }

    private var permissionsTab: some View {
        Form {
            Section("macOS 隐私与安全性") {
                permissionRow(
                    title: "屏幕录制",
                    detail: "实时识别和主动观察屏幕所需。",
                    granted: vm.hasScreenPermission,
                    action: { vm.requestScreenPermission() }
                )
                permissionRow(
                    title: "辅助功能",
                    detail: "在 macOS 中点击、输入、滚动和执行快捷键所需。",
                    granted: vm.hasAccessibilityPermission,
                    action: { vm.requestAccessibilityPermission() }
                )
                permissionRow(
                    title: "麦克风",
                    detail: "持续实时语音输入所需。",
                    granted: vm.hasMicPermission,
                    action: { vm.requestMicPermission() }
                )
            }

            Section {
                HStack(spacing: 12) {
                    Button("刷新状态") {
                        vm.refreshPermissions()
                    }
                    Button("重新启动应用") {
                        vm.relaunchApp()
                    }
                }
                Text("提示：更新后若系统设置显示权限已开启，但应用未识别，请选中 Ariel，点击「−」移除，再点击「+」重新添加。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private func permissionRow(title: String, detail: String, granted: Bool, action: @escaping () -> Void) -> some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.headline)
                Text(detail).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            if granted {
                Label("已授权", systemImage: "checkmark.circle.fill")
                    .foregroundStyle(.green)
            } else {
                Button("授权…", action: action)
                    .buttonStyle(.borderedProminent)
            }
        }
    }

    private var shortcutsTab: some View {
        Form {
            Section("全局快捷键") {
                editableShortcut(.toggleVoice, "闭麦，或者重新开始听")
                editableShortcut(.toggleBar, "显示或隐藏悬浮条")
                editableShortcut(.toggleDraw, "开启或关闭屏幕标注模式")
                if let shortcutError {
                    Text(shortcutError).font(.callout).foregroundStyle(.red)
                }
                Button("恢复默认快捷键") {
                    shortcutError = vm.applyShortcuts([:]) ? nil : "默认快捷键已被其他操作占用。"
                }
                .disabled(recordingShortcut != nil || vm.shortcuts.isEmpty)
            }
            Section("紧急停止控制") {
                shortcutRow("Esc", "清除屏幕标注或停止当前任务")
                shortcutRow("Esc × 2", "停下一切并闭麦")
            }
        }
        .onDisappear { finishRecording() }
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.didResignKeyNotification)) { _ in
            finishRecording()
        }
    }

    private func editableShortcut(_ action: GlobalHotkeyAction, _ title: String) -> some View {
        LabeledContent(title) {
            Button(recordingShortcut == action ? "请按下快捷键…" : vm.shortcut(for: action).displayName) {
                if recordingShortcut == action {
                    finishRecording()
                } else {
                    startRecording(action)
                }
            }
            .accessibilityLabel("\(title): \(recordingShortcut == action ? "请按下快捷键…" : vm.shortcut(for: action).displayName)")
            .help("请按下包含 Control、Option 或 Command 的组合键，按 Esc 取消录制。")
        }
    }

    private func startRecording(_ action: GlobalHotkeyAction) {
        finishRecording()
        vm.hotkeys.beginRecording()
        recordingShortcut = action
        shortcutError = nil
        shortcutMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            if event.keyCode == MiniSkydiveConstants.escapeKeyCode {
                finishRecording()
            } else if let shortcut = GlobalShortcut(event: event) {
                finishRecording(shortcut)
            } else if !event.isARepeat {
                shortcutError = "请同时按下修饰键（Control、Option 或 Command）与普通按键。"
            }
            return nil
        }
        if shortcutMonitor == nil { finishRecording() }
    }

    private func finishRecording(_ shortcut: GlobalShortcut? = nil) {
        guard let action = recordingShortcut else { return }
        if let shortcutMonitor { NSEvent.removeMonitor(shortcutMonitor) }
        shortcutMonitor = nil
        recordingShortcut = nil
        shortcutError = nil

        var updated = vm.shortcuts
        if let shortcut {
            if GlobalHotkeyAction.allCases.contains(where: { $0 != action && vm.shortcut(for: $0).matches(shortcut) }) {
                shortcutError = "该快捷键已分配给另一个 Ariel 操作。"
            } else {
                updated[action] = action.defaultShortcut.matches(shortcut) ? nil : shortcut
            }
        }
        if !vm.applyShortcuts(updated) { shortcutError = "这个快捷键用不了，可能已经被别的软件占了。" }
    }

    private func shortcutRow(_ keys: String, _ desc: String) -> some View {
        HStack {
            Text(keys)
                .font(.system(.body, design: .monospaced).weight(.semibold))
                .frame(width: 90, alignment: .leading)
            Text(desc)
                .foregroundStyle(.secondary)
        }
    }
}

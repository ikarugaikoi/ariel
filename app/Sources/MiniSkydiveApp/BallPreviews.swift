#if DEBUG
import AppKit
import MiniSkydiveKit
import SwiftUI

/// Draws every state of the ball into one picture, without opening a window: `MiniSkydiveApp --render-previews <folder>`.
@MainActor
enum BallPreviews {
    static func render(to folder: URL) {
        let k: CGFloat = 5
        if let ctx = CGContext(data: nil, width: 760, height: 240, bitsPerComponent: 8, bytesPerRow: 0,
                               space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) {
            for (i, bg) in [NSColor.white, NSColor(white: 0.13, alpha: 1)].enumerated() {
                ctx.setFillColor(bg.cgColor)
                ctx.fill(CGRect(x: i * 380, y: 0, width: 380, height: 240))
                ctx.saveGState()
                ctx.translateBy(x: CGFloat(i * 380) + 30, y: 30)
                ctx.scaleBy(x: k, y: k)
                OverlayController.makeCursor().render(in: ctx)
                ctx.restoreGState()
            }
            if let image = ctx.makeImage() {
                try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?
                    .write(to: folder.appendingPathComponent("cursor.png"))
            }
        }
        let cases: [(String, Bool, Bool, (MiniSkydiveViewModel, BallState) -> Void)] = [
            ("关麦", true, false, { vm, _ in vm.liveEnabled = false }),
            ("在等你说话", true, false, { _, _ in }),
            ("你在跟 Claude 说", true, false, { vm, _ in vm.microphoneTakenBy = "Claude" }),
            ("在听", true, false, { vm, _ in vm.isSpeaking = true; vm.micLevel = 0.5; vm.bubble = LiveBubble(text: "在搜索框里输入，卡芙卡", isTranscript: true, isFinal: false) }),
            ("听写中", true, false, { vm, _ in vm.dictatingInto = "Codex"; vm.bubble = LiveBubble(text: "先看一下日志，再决定要不要改", isTranscript: true, isFinal: false) }),
            ("操作中", true, false, { vm, _ in vm.working = true }),
            ("问你", true, false, { vm, _ in vm.bubble = LiveBubble(text: "要我按「发送按钮」吗？", asksForOK: true) }),
            ("鼠标移上去", true, false, { _, s in s.expanded = true }),
            ("放在左上角", false, true, { vm, _ in vm.bubble = LiveBubble(text: "付款类的按钮我不碰：「立即购买」。这一步你来吧。") }),
            ("没戴耳机", true, false, { vm, _ in vm.micMissing = true }),
            ("缺权限", true, false, { vm, _ in vm.hasScreenPermission = false }),
        ]
        for dark in [false, true] {
            let tiles = cases.map { title, left, down, setup -> (String, BallView) in
                let vm = MiniSkydiveViewModel(), state = BallState()
                vm.connection = .connected
                (vm.hasScreenPermission, vm.hasAccessibilityPermission, vm.hasMicPermission) = (true, true, true)
                vm.liveEnabled = true
                vm.ballOpacity = 0.6
                state.opensLeft = left
                state.opensDown = down
                setup(vm, state)
                return (title, BallView(vm: vm, state: state, actions: .init(), flat: true))
            }
            let sheet = LazyVGrid(columns: Array(repeating: GridItem(.fixed(380)), count: 4), spacing: 10) {
                ForEach(Array(tiles.enumerated()), id: \.offset) { _, tile in
                    VStack(spacing: 2) {
                        Text(tile.0).font(.system(size: 13, weight: .bold))
                        tile.1.background(LinearGradient(colors: dark ? [.black, .gray] : [.white, .cyan.opacity(0.35)], startPoint: .top, endPoint: .bottom))
                            .border(.gray.opacity(0.4))
                    }
                }
            }
            .padding(10)
            .frame(width: 1580)
            .background(dark ? Color(white: 0.15) : .white)
            .environment(\.colorScheme, dark ? .dark : .light)
            let renderer = ImageRenderer(content: sheet)
            renderer.scale = 1
            guard let image = renderer.cgImage else { continue }
            let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])
            try? png?.write(to: folder.appendingPathComponent(dark ? "dark.png" : "light.png"))
        }
        let mine = MyCommands("把 Windows 电脑开机（直接） = wakewin -f\n把 Windows 电脑关机（先问） = ssh windows shutdown /s /t 0\n看硬盘还剩多少 = df -h /\n")
        for (name, size, view) in [("commands", NSSize(width: 680, height: 380), AnyView(CommandsWindowView(mine))), ("settings", NSSize(width: 680, height: 500), AnyView(SettingsWindowView(vm: MiniSkydiveViewModel())))] {
            let hosting = NSHostingView(rootView: view.background(.background))
            let window = NSWindow(contentRect: NSRect(origin: .zero, size: size), styleMask: [.titled], backing: .buffered, defer: false)
            window.contentView = hosting
            hosting.layoutSubtreeIfNeeded()
            RunLoop.main.run(until: Date().addingTimeInterval(0.3))
            guard let picture = hosting.bitmapImageRepForCachingDisplay(in: hosting.bounds) else { continue }
            hosting.cacheDisplay(in: hosting.bounds, to: picture)
            try? picture.representation(using: .png, properties: [:])?.write(to: folder.appendingPathComponent("\(name).png"))
        }
    }
}
#endif

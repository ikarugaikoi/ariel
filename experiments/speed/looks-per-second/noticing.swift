import AppKit
import MiniSkydiveKit
import ImageIO
setvbuf(stdout, nil, _IOLBF, 0)
let app = NSApplication.shared; app.setActivationPolicy(.accessory)
let main = NSScreen.screens[0], H = main.frame.height
let box = NSRect(x: 40, y: H - 640, width: 380, height: 240)
let win = NSWindow(contentRect: box, styleMask: .borderless, backing: .buffered, defer: false)
win.level = .floating; win.isOpaque = true; win.ignoresMouseEvents = true; win.backgroundColor = .red; win.orderFrontRegardless()
let engine = ScreenCaptureEngine(); let lock = NSLock()
var flippedAt = 0.0, green = false, waiting = false, delays: [Double] = [], frames = 0
engine.updateCaptureQuality(maxEdge: 1920, jpegQuality: 80); engine.updateDisplayTarget("1")
engine.onError = { print("error", $0) }
engine.onFrame = { data, meta in
    let t = CACurrentMediaTime(); lock.lock(); frames += 1; let w = waiting, g = green, f = flippedAt; lock.unlock()
    guard w, let src = CGImageSourceCreateWithData(data as CFData, nil), let im = CGImageSourceCreateImageAtIndex(src, 0, nil) else { return }
    let k = Double(im.width) / Double(main.frame.width), c = CGContext(data: nil, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let px = im.cropping(to: CGRect(x: 230 * k, y: 520 * k, width: 2, height: 2))!; c.draw(px, in: CGRect(x: 0, y: 0, width: 1, height: 1))
    let p = c.data!.assumingMemoryBound(to: UInt8.self); if (p[1] > p[0]) == g { lock.lock(); if waiting { delays.append((t - f) * 1000); waiting = false }; lock.unlock() }
}
Task { @MainActor in
    await engine.start(includeOwnWindows: true); try? await Task.sleep(nanoseconds: 1_200_000_000); var missed = 0
    for _ in 0..<25 {
        lock.lock(); green.toggle(); flippedAt = CACurrentMediaTime(); waiting = true; lock.unlock()
        win.backgroundColor = green ? .green : .red; win.display(); CATransaction.flush()
        try? await Task.sleep(nanoseconds: UInt64.random(in: 600_000_000...1_000_000_000))
        lock.lock(); if waiting { missed += 1; waiting = false }; lock.unlock()
    }
    let s = delays.sorted(); if s.isEmpty { print("nothing seen", missed) } else { print(String(format: "seen %d of 25, median %.0f ms, fastest %.0f, slowest %.0f, not seen within 0.6-1 s: %d, pictures sent %d", s.count, s[s.count/2], s[0], s.last!, missed, frames)) }
    exit(0)
}
app.run()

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
    func flip(_ to: Bool) { win.backgroundColor = to ? .green : .red; win.display(); CATransaction.flush() }
    for _ in 0..<12 {   // two changes 80 ms apart, then rest: is the second one noticed?
        lock.lock(); let end = green; lock.unlock(); flip(!end); try? await Task.sleep(nanoseconds: 80_000_000)
        lock.lock(); green = end; flippedAt = CACurrentMediaTime(); waiting = true; lock.unlock(); flip(end)
        try? await Task.sleep(nanoseconds: 1_000_000_000); lock.lock(); if waiting { missed += 1; waiting = false }; green.toggle(); let g = green; lock.unlock(); flip(g); try? await Task.sleep(nanoseconds: 300_000_000)
    }
    let s = delays.sorted(); print("second change: seen \(s.count) of 12, median \(s.isEmpty ? 0 : Int(s[s.count/2])) ms, slowest \(Int(s.last ?? 0)), missed for a whole second \(missed)")
    func cpu() -> Double { var u = rusage(); getrusage(RUSAGE_SELF, &u); return Double(u.ru_utime.tv_sec + u.ru_stime.tv_sec) + Double(u.ru_utime.tv_usec + u.ru_stime.tv_usec) / 1e6 }
    lock.lock(); let f0 = frames; lock.unlock(); let c0 = cpu(), t0 = CACurrentMediaTime()
    try? await Task.sleep(nanoseconds: 4_000_000_000); let c1 = cpu(), t1 = CACurrentMediaTime(); lock.lock(); let f1 = frames; lock.unlock()
    print(String(format: "nothing done by the test: %.0f%% of one core, %.1f pictures a second", 100*(c1-c0)/(t1-t0), Double(f1-f0)/(t1-t0)))
    for n in 0..<300 { win.backgroundColor = NSColor(hue: CGFloat(n % 30) / 30, saturation: 1, brightness: 1, alpha: 1); win.display(); CATransaction.flush(); try? await Task.sleep(nanoseconds: 16_000_000) }
    let c2 = cpu(), t2 = CACurrentMediaTime(); lock.lock(); let f2 = frames; lock.unlock()
    print(String(format: "always moving: %.0f%% of one core, %.1f pictures a second", 100*(c2-c1)/(t2-t1), Double(f2-f1)/(t2-t1)))
    exit(0)
}
app.run()

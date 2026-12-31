import AppKit
import MetalKit
import Testing
@testable import MiniSkydiveKit

/// Drawn into a picture, never onto the screen.
@Suite("Drawing by hand")
@MainActor struct InkTests {
    /// How much of the canvas has paint on it, 0...1, and at which height its middle is.
    private func paint(on canvas: MetalInkCanvas, at now: Double = CACurrentMediaTime()) throws -> (amount: Double, middle: Double) {
        let device = try #require(canvas.device), queue = try #require(device.makeCommandQueue()), cmd = try #require(queue.makeCommandBuffer())
        let w = Int(canvas.drawableSize.width), h = Int(canvas.drawableSize.height)
        let form = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: w, height: h, mipmapped: false)
        (form.usage, form.storageMode) = (.renderTarget, .shared)
        let picture = try #require(device.makeTexture(descriptor: form)), pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = picture
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 0)
        pass.colorAttachments[0].storeAction = .store
        _ = canvas.render(into: pass, cmd, at: now)
        cmd.commit()
        cmd.waitUntilCompleted()
        var bytes = [UInt8](repeating: 0, count: w * h * 4)
        picture.getBytes(&bytes, bytesPerRow: w * 4, from: MTLRegionMake2D(0, 0, w, h), mipmapLevel: 0)
        var sum = 0.0, rows = 0.0
        for i in 0..<(w * h) {
            sum += Double(bytes[i * 4 + 3])
            rows += Double(bytes[i * 4 + 3]) * Double(i / w)
        }
        return (sum / 255 / Double(w * h), sum > 0 ? rows / sum / Double(h) : 0)
    }

    @Test("A stroke stands where it was drawn, stays, and dissolves when it is cleared", .enabled(if: MTLCreateSystemDefaultDevice() != nil))
    func stroke() async throws {
        let canvas = try MetalInkCanvas(size: CGSize(width: 300, height: 200), scale: 1)
        #expect(canvas.isEmpty)
        #expect(try paint(on: canvas).amount == 0)
        canvas.beginDoodle(at: CGPoint(x: 20, y: 40), color: InkColor.coral.color, width: 38, marker: true)
        for x in stride(from: 30, through: 280, by: 10) { canvas.continueDoodle(at: CGPoint(x: x, y: 40)) }
        #expect(canvas.hasInk)
        let half = try paint(on: canvas)
        canvas.endDoodle()
        let later = CACurrentMediaTime() + 5  // the light under the pointer is out by then
        let whole = try paint(on: canvas, at: later)
        #expect(half.amount > 0.03 && whole.amount > 0.05 && abs(whole.middle - 0.2) < 0.03)  // from the top, as the mouse counts
        #expect(abs(try paint(on: canvas, at: later + 60).amount - whole.amount) < 0.01)
        var gone = false
        canvas.onGone = { gone = true }
        canvas.clear()
        #expect(!canvas.hasInk && !canvas.isEmpty)
        #expect(try paint(on: canvas).amount > 0.02)
        #expect(try paint(on: canvas, at: CACurrentMediaTime() + 1).amount == 0)
        try await Task.sleep(nanoseconds: 50_000_000)
        #expect(canvas.isEmpty && gone)
    }

    @Test func coloursFollowEachOther() {
        var color = InkColor.coral, seen: Set<UInt32> = []
        for _ in InkColor.allCases { seen.insert(color.rawValue); color = color.next }
        #expect(color == .coral && seen.count == InkColor.allCases.count)
    }
}

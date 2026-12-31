// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import MetalKit
import simd

private typealias XY = SIMD2<Float>
private typealias Vec4 = SIMD4<Float>

private extension CGPoint {
    var xy: XY { XY(Float(x), Float(y)) }
}

private struct Brush {
    let rgba: Vec4
    let diameter: Float
    let marker: Bool
    init(_ color: NSColor, _ width: CGFloat, _ marker: Bool) {
        let c = color.usingColorSpace(.sRGB) ?? .white
        let alpha = Float(c.alphaComponent)
        rgba = Vec4(Float(c.redComponent), Float(c.greenComponent), Float(c.blueComponent),
                    marker && alpha == 1 ? 0.46 : alpha)
        diameter = Float(max(0.5, min(width, 512)))
        self.marker = marker
    }

    func radius(speed: Float, distance: Float) -> Float {
        let undulation = sin(0.052 * distance) + 0.5 * sin(0.121 * distance)
        if marker { return diameter * (0.5 + 0.007 * undulation) }
        let taper = distance / max(2, diameter * 2)
        let pressure = 1.10 - 0.26 * speed / (speed + 900)
        let eased = pow(max(0, min(taper, 1)), 0.74)
        return max(0.17, diameter * 0.5 * eased * pressure * (1 + 0.022 * undulation))
    }
}

/// One analytic, variable-radius brush stamp. The GPU unions these capsules
/// before compositing paint, so slow movement cannot over-saturate a wash.
private struct Dab {
    let a: Vec4
    let b: Vec4

    init(_ from: XY, _ to: XY, _ r0: Float, _ r1: Float) {
        a = Vec4(from.x, from.y, r0, 0)
        b = Vec4(to.x, to.y, r1, 0)
    }
}

private enum Spline {
    // Centripetal Catmull-Rom in Hermite form. Nonuniform knots avoid the
    // loops a uniform spline can produce around tightly spaced control points.
    static func span(_ a: XY, _ b: XY, _ c: XY, _ d: XY, diameter: Float, emit: (XY) -> Void) {
        let ab = sqrt(max(0.0001, simd_distance(a, b)))
        let bc = sqrt(max(0.0001, simd_distance(b, c)))
        let cd = sqrt(max(0.0001, simd_distance(c, d)))
        let cb = c - b
        let baOverAb = (b - a) / ab
        let caOverAbBc = (c - a) / (ab + bc)
        let dcOverCd = (d - c) / cd
        let dbOverBcCd = (d - b) / (bc + cd)
        let m = bc * (baOverAb - caOverAbBc) + cb
        let n = bc * (dcOverCd - dbOverBcCd) + cb
        // A broad wash tolerates longer chords. Limit overdraw for wide
        // brushes, while keeping several samples even on tight bends.
        let step = min(36, max(3, diameter * 0.105))
        let count = Int(min(1024, max(3, ceil(bc * bc / step))))
        for i in 1...count {
            let t = Float(i) / Float(count)
            let u = 1 - t
            let chord = b + (c - b) * (t * t * (3 - 2 * t))
            emit(chord + (m * u - n * t) * (t * u))
        }
    }
}

/// Keep one point of lookahead for a continuous tangent under the pointer.
private final class Freehand {
    let brush: Brush
    var points: [XY]
    var length: Float = 0
    var radius: Float
    var speed: Float = 0
    var lastTime: Double

    init(_ point: XY, brush: Brush, now: Double) {
        self.brush = brush
        points = [point]
        radius = brush.radius(speed: 0, distance: 0)
        lastTime = now
    }

    func add(_ point: XY?, now: Double) -> [Dab] {
        if let point, let last = points.last {
            let ds = simd_distance(last, point)
            guard ds > 0.2 else { return [] }
            speed = 0.65 * speed + 0.35 * ds / Float(max(0.002, now - lastTime))
            lastTime = now
            points.append(point)
            if points.count < 3 { return [] }
        }
        if points.count == 1 {
            let r = brush.diameter * 0.5
            return [Dab(points[0], points[0], r, r)]
        }
        let i = points.count - (point == nil ? 2 : 3)
        let b = points[i], c = points[i + 1]
        let a = i > 0 ? points[i - 1] : 2 * b - c
        let d = point ?? (2 * c - b)
        var last = b
        var dabs: [Dab] = []
        Spline.span(a, b, c, d, diameter: brush.diameter) { p in
            length += simd_distance(last, p)
            var r = brush.radius(speed: speed, distance: length)
            if point == nil && !brush.marker {
                r *= min(1, simd_distance(c, p) / max(1, min(brush.diameter * 2, simd_distance(b, c))))
            }
            dabs.append(Dab(last, p, radius, r))
            radius = r
            last = p
        }
        if points.count == 4 { points.removeFirst() }
        return dabs
    }
}

private struct InkCursor {
    private var trail: [(point: XY, time: Double)] = []

    mutating func move(to point: XY, at time: Double) {
        if let last = trail.last, last.time == time {
            trail.removeLast()
        }
        trail.append((point, time))
        if trail.count > 9 { trail.removeFirst() }
    }

    func uniforms(at now: Double) -> [Vec4] {
        var values = [Vec4](repeating: .zero, count: 9)
        for (i, sample) in trail.reversed().enumerated() {
            let age = Float(now - sample.time)
            let opacity = i == 0 ? (0.58 - age) / 0.36 : (0.145 - age) / 0.145
            values[i] = Vec4(sample.point.x, sample.point.y, min(1, max(0, opacity)), 0)
        }
        return values
    }
}

private let inkMSL = """
#include <metal_stdlib>
using namespace metal;
struct Dab { float4 a, b; };
struct Stamp {
    float4 position [[position]];
    float4 a [[flat]];
    float4 b [[flat]];
};
vertex Stamp stampVertex(uint v [[vertex_id]], uint i [[instance_id]],
                         const device Dab *dabs [[buffer(0)]],
                         constant float4 &screen [[buffer(1)]]) {
    const Dab dab = dabs[i];
    float padding = max(dab.a.z, dab.b.z) * 1.27 + 2;
    float2 corner = float2(v & 1, v >> 1);
    float2 p = mix(min(dab.a.xy, dab.b.xy) - padding,
                   max(dab.a.xy, dab.b.xy) + padding, corner);
    float2 clip = p / screen.xy * float2(2, -2) + float2(-1, 1);
    return {float4(clip, 0, 1), dab.a, dab.b};
}
float grain(float2 p) {
    float3 q = fract(p.xyx * float3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
fragment half stampFragment(Stamp in [[stage_in]], constant float4 &screen [[buffer(1)]]) {
    float2 p = in.position.xy / screen.z;
    float2 v = in.b.xy - in.a.xy, q = p - in.a.xy;
    if (screen.w > 0) {
        // A slightly raked, elliptical chisel in screen space.
        v = float2(v.x + v.y * 0.14, v.y * 1.28);
        q = float2(q.x + q.y * 0.14, q.y * 1.28);
    }
    float t = saturate(dot(q, v) / max(0.00001, dot(v, v)));
    float radius = mix(in.a.z, in.b.z, t);
    float distance = length(q - t * v);
    float paper = grain(floor(p * 1.4)) - 0.5;
    float aa = 0.57 / screen.z;
    if (screen.w > 0) {
        float pooled = sin(p.x * 0.097 + p.y * 0.043) * sin(p.y * 0.16);
        distance += (paper * 0.34 + pooled * 0.60) * min(1.0, radius * 0.1);
        float feather = aa + radius * 0.11;
        float wash = 1.0 - smoothstep(radius - feather, radius + feather, distance);
        float edge = smoothstep(0.62 * radius, radius, distance);
        return half(saturate(wash * (0.88 + 0.095 * edge + 0.042 * paper + 0.033 * pooled)));
    }
    distance += paper * 0.095;
    float core = 1.0 - smoothstep(radius - aa, radius + aa, distance);
    float bleed = 1.0 - smoothstep(radius - aa, radius * 1.21 + aa, distance);
    return half(mix(core, bleed, 0.16));
}
vertex float4 screenVertex(uint v [[vertex_id]]) {
    return float4(v == 1 ? 3.0 : -1.0, v == 2 ? 3.0 : -1.0, 0, 1);
}
half4 paint(half mask, half4 color) {
    half a = mask * color.a;
    return half4(color.rgb * a, a);
}
fragment half4 dryInk(float4 position [[position]], texture2d<half> mask [[texture(0)]],
                      constant float4 &color [[buffer(0)]]) {
    return paint(mask.read(uint2(position.xy)).r, half4(color));
}
half4 over(half4 top, half4 bottom) {
    return fma(bottom, 1.h - top.a, top);
}
half4 composite(float2 point, texture2d<half> pen, texture2d<half> marker,
                texture2d<half> wet, constant float4 *u) {
    constexpr sampler tap(coord::pixel, filter::linear, address::clamp_to_zero);
    half4 ink = pen.sample(tap, point);
    half4 wash = marker.sample(tap, point);
    if (u[1].w > 0) {
        half4 live = paint(wet.sample(tap, point).r, half4(u[2]));
        if (u[1].z > 0) wash = over(live, wash);
        else ink = over(live, ink);
    }
    return over(ink, wash);
}

fragment half4 submittedInk(float4 position [[position]],
                            texture2d<half> pen [[texture(0)]],
                            texture2d<half> marker [[texture(1)]],
                            texture2d<half> wet [[texture(2)]],
                            constant float4 *u [[buffer(0)]]) {
    float scale = u[0].z, time = u[0].w;
    float2 p = position.xy / scale;
    half4 ink = composite(position.xy, pen, marker, wet, u);
    // Gaussian footprint with bilinear taps. Keep the central sample sharp.
    constexpr float2 axis[4] = {float2(1,0), float2(0,1), float2(-1,0), float2(0,-1)};
    half4 halo = ink * 0.16h;
    for (int i = 0; i < 4; ++i) {
        float2 a = axis[i], b = axis[(i + 1) % 4];
        halo += 0.145h * composite(position.xy + 1.8 * a * scale, pen, marker, wet, u);
        halo += 0.065h * composite(position.xy + 2.65 * (a + b) * scale, pen, marker, wet, u);
    }
    float2 relative = (p - u[12].xy) / max(u[12].zw, float2(1));
    float x = dot(relative, float2(0.79, 0.21));
    float wave = sin(time * 2.8 - 10.0 * x);
    float shine = 0.019 * (wave + 1);
    float fade = 1;
    if (u[1].x > 0) {
        float radial = length(relative - 0.5);
        float edge = 0.82 * x + 0.18 * radial + 0.04 * wave + 0.075 * grain(floor(p * 0.5));
        float separation = edge - fma(1.63, u[1].x, -0.35);
        fade = smoothstep(-0.26, 0.26, separation);
        shine += 0.34 * exp(-separation * separation * 28.0);
    }
    half3 tint = half3(1.0h, 0.94h, 0.81h) + half3(-0.16h, 0.0h, 0.16h) * half(wave);
    ink.rgb = mix(ink.rgb, min(tint, half3(1)) * ink.a, half(shine));
    // A faint opposite-luminance rim keeps pale ink legible over white
    // windows and dark ink over black without sampling the desktop.
    half luma = dot(halo.rgb, half3(0.21h, 0.72h, 0.07h)) / max(halo.a, 0.002h);
    half3 rimColor = mix(half3(1), half3(0.07h, 0.10h, 0.16h), smoothstep(0.37h, 0.88h, luma));
    half4 rim = paint(saturate(halo.a - ink.a) * 0.58h, half4(rimColor, 1.h));
    halo.rgb = mix(halo.rgb, half3(halo.a), 0.46h);
    half4 bloom = halo * half(0.27 + 0.65 * shine);
    half4 result = over(ink, over(bloom, rim)) * half(fade);

    if (u[3].z > 0) {
        float trail = 0;
        for (int i = 4; i < 12 && u[i].z > 0; ++i) {
            float2 v = u[i-1].xy - u[i].xy;
            float2 q = p - u[i].xy;
            float t = saturate(dot(q, v) / max(0.01, dot(v, v)));
            float2 d = q - v * t;
            trail = max(trail, u[i].z * exp(-dot(d, d) / 14.0));
        }
        float r = length(p - u[3].xy);
        float ring = 1.0 - smoothstep(0.72, 1.62, abs(r - 8.1));
        float dotAlpha = 1.0 - smoothstep(2.55, 3.5, r);
        float glow = 0.50 * exp(-r * r / 143.0);
        half4 light = paint(half(max(0.53 * trail, glow)), half4(0.42h,0.87h,1.h,1.h));
        half4 shadow = paint(half(0.30 * (1 - smoothstep(9.0, 11.0, r))), half4(0.03h,0.11h,0.18h,1.h));
        half4 nib = paint(half(ring + dotAlpha), half4(1.h,1.h,1.h,1.h));
        result = over(over(nib, over(light, shadow)) * half(u[3].z), result);
    }
    return result;
}
"""

private enum CanvasError: LocalizedError {
    case missing(String)
    var errorDescription: String? {
        switch self {
        case .missing(let part): return "Metal ink could not initialize \(part)"
        }
    }
}

/// GPU-only paint store. A single 8-bit wet coverage plane is shared by
/// successive strokes. A completed wash always dries below the pen plane.
private final class RasterInkSurface {
    let queue: MTLCommandQueue
    let scale: CGFloat
    let screen: CGRect
    let pen, marker, wet: MTLTexture
    let stamp, dry, submit: MTLRenderPipelineState
    private var brush: Brush?
    private var wetBounds: CGRect = .null
    private var inkBounds: CGRect = .null
    var needsReset = true

    init(device: MTLDevice, size: CGSize, scale: CGFloat) throws {
        guard let queue = device.makeCommandQueue() else { throw CanvasError.missing("a command queue") }
        self.queue = queue
        self.scale = scale
        screen = CGRect(origin: .zero, size: size)
        func makeTexture(_ format: MTLPixelFormat, _ label: String) throws -> MTLTexture {
            let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format,
               width: Int((size.width * scale).rounded()), height: Int((size.height * scale).rounded()),
               mipmapped: false)
            desc.usage = [.renderTarget, .shaderRead]
            desc.storageMode = .private
            guard let tex = device.makeTexture(descriptor: desc) else { throw CanvasError.missing(label) }
            tex.label = label
            return tex
        }
        pen = try makeTexture(.bgra8Unorm, "RasterInkPen")
        marker = try makeTexture(.bgra8Unorm, "RasterInkMarker")
        wet = try makeTexture(.r8Unorm, "Wet coverage")

        let lib = try device.makeLibrary(source: inkMSL, options: nil)
        func pipeline(_ vertex: String, _ fragment: String, _ format: MTLPixelFormat,
                      _ blend: MTLBlendOperation? = nil) throws -> MTLRenderPipelineState {
            let desc = MTLRenderPipelineDescriptor()
            desc.label = fragment
            desc.vertexFunction = lib.makeFunction(name: vertex)
            desc.fragmentFunction = lib.makeFunction(name: fragment)
            let color = desc.colorAttachments[0]!
            color.pixelFormat = format
            if let blend {
                color.isBlendingEnabled = true
                color.rgbBlendOperation = blend
                color.alphaBlendOperation = blend
                color.sourceRGBBlendFactor = .one
                color.sourceAlphaBlendFactor = .one
                color.destinationRGBBlendFactor = blend == .max ? .one : .oneMinusSourceAlpha
                color.destinationAlphaBlendFactor = color.destinationRGBBlendFactor
            }
            return try device.makeRenderPipelineState(descriptor: desc)
        }
        stamp = try pipeline("stampVertex", "stampFragment", .r8Unorm, .max)
        dry = try pipeline("screenVertex", "dryInk", .bgra8Unorm, .add)
        submit = try pipeline("screenVertex", "submittedInk", .bgra8Unorm)
    }

    private func target(_ tex: MTLTexture, clear: Bool) -> MTLRenderPassDescriptor {
        let pass = MTLRenderPassDescriptor()
        let attachment = pass.colorAttachments[0]!
        attachment.texture = tex
        attachment.loadAction = clear ? .clear : .load
        attachment.storeAction = .store
        attachment.clearColor = MTLClearColorMake(0, 0, 0, 0)
        return pass
    }

    func resetIfNeeded(_ cmd: MTLCommandBuffer) {
        guard needsReset else { return }
        for tex in [pen, marker, wet] {
            cmd.makeRenderCommandEncoder(descriptor: target(tex, clear: true))?.endEncoding()
        }
        brush = nil
        wetBounds = .null
        inkBounds = .null
        needsReset = false
    }

    private func scissor(_ rect: CGRect) -> MTLScissorRect? {
        guard !rect.isEmpty else { return nil }
        let pixels = rect.applying(CGAffineTransform(scaleX: scale, y: scale)).integral
            .intersection(CGRect(x: 0, y: 0, width: pen.width, height: pen.height))
        guard !pixels.isEmpty else { return nil }
        return MTLScissorRect(x: Int(pixels.minX), y: Int(pixels.minY),
                              width: Int(pixels.width), height: Int(pixels.height))
    }

    func deposit(_ dabs: [Dab], with paint: Brush, in cmd: MTLCommandBuffer) {
        guard let first = dabs.first else { return }
        var low = first.a.xy, high = low
        for dab in dabs {
            low = simd_min(low, dab.b.xy)
            high = simd_max(high, dab.b.xy)
        }
        let inset = -CGFloat(paint.diameter) * 0.67 - 2
        let area = CGRect(x: CGFloat(low.x), y: CGFloat(low.y),
                          width: CGFloat(high.x - low.x), height: CGFloat(high.y - low.y))
            .insetBy(dx: inset, dy: inset).intersection(screen)
        guard !area.isEmpty,
              let encoder = cmd.makeRenderCommandEncoder(descriptor: target(wet, clear: brush == nil))
        else { return }
        brush = paint
        wetBounds = wetBounds.union(area)
        inkBounds = inkBounds.union(area)
        encoder.setRenderPipelineState(stamp)
        var config = Vec4(Float(screen.width), Float(screen.height), Float(scale), paint.marker ? 1 : 0)
        encoder.setVertexBytes(&config, length: MemoryLayout<Vec4>.stride, index: 1)
        encoder.setFragmentBytes(&config, length: MemoryLayout<Vec4>.stride, index: 1)
        dabs.withUnsafeBytes { bytes in
            guard let base = bytes.baseAddress else { return }
            if bytes.count <= 4096 {
                encoder.setVertexBytes(base, length: bytes.count, index: 0)
            } else if let buffer = queue.device.makeBuffer(bytes: base, length: bytes.count, options: .storageModeShared) {
                encoder.setVertexBuffer(buffer, offset: 0, index: 0)
            } else {
                return
            }
            guard let region = scissor(area) else { return }
            encoder.setScissorRect(region)
            encoder.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: dabs.count)
        }
        encoder.endEncoding()
    }

    func finish(_ cmd: MTLCommandBuffer) {
        guard let brush else { return }
        let dest = brush.marker ? marker : pen
        guard let region = scissor(wetBounds),
              let encoder = cmd.makeRenderCommandEncoder(descriptor: target(dest, clear: false))
        else { return }
        var color = brush.rgba
        encoder.setRenderPipelineState(dry)
        encoder.setScissorRect(region)
        encoder.setFragmentTexture(wet, index: 0)
        encoder.setFragmentBytes(&color, length: MemoryLayout<Vec4>.stride, index: 0)
        encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        encoder.endEncoding()
        self.brush = nil
        wetBounds = .null
    }

    func render(_ cmd: MTLCommandBuffer, pass: MTLRenderPassDescriptor,
                time: Float, fade: Float, cursor: [Vec4]) {
        guard let encoder = cmd.makeRenderCommandEncoder(descriptor: pass) else { return }
        defer { encoder.endEncoding() }
        var bounds = inkBounds.insetBy(dx: -7, dy: -7)
        for tip in cursor where tip.z > 0 {
            let rect = CGRect(x: CGFloat(tip.x) - 34, y: CGFloat(tip.y) - 34, width: 68, height: 68)
            bounds = bounds.union(rect)
        }
        guard let region = scissor(bounds) else { return }
        let span = inkBounds.isNull ? screen : inkBounds
        var uniforms = [
            Vec4(Float(screen.width), Float(screen.height), Float(scale), time),
            Vec4(fade, 0, brush?.marker == true ? 1 : 0, brush == nil ? 0 : 1),
            brush?.rgba ?? .zero
        ]
        uniforms += cursor
        uniforms.append(Vec4(Float(span.minX), Float(span.minY), Float(span.width), Float(span.height)))
        encoder.setRenderPipelineState(submit)
        encoder.setScissorRect(region)
        encoder.setFragmentTexture(pen, index: 0)
        encoder.setFragmentTexture(marker, index: 1)
        encoder.setFragmentTexture(wet, index: 2)
        uniforms.withUnsafeBytes { bytes in
            encoder.setFragmentBytes(bytes.baseAddress!, length: bytes.count, index: 0)
        }
        encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
    }
}

private extension SIMD4 where Scalar == Float {
    var xy: XY { XY(x, y) }
}

/// What the user draws by hand. It stays until it is cleared, and then dissolves.
final class MetalInkCanvas: MTKView {
    private static let dissolveSeconds = 0.65

    private let surface: RasterInkSurface
    private let epoch = CACurrentMediaTime()
    private var cursor = InkCursor()
    private var dissolveEnd: Double?
    private var hand: Freehand?
    private var strokes: [(brush: Brush, dabs: [Dab], finished: Bool)] = []  // mouse events queue geometry only; the GPU works in draw()
    private(set) var hasInk = false
    var isEmpty: Bool { !hasInk && dissolveEnd == nil }
    /// The last of it has dissolved.
    var onGone: (() -> Void)?
    override var isOpaque: Bool { false }

    init(size: CGSize, scale: CGFloat) throws {
        guard let gpu = MTLCreateSystemDefaultDevice() else { throw CanvasError.missing("a Metal device") }
        surface = try RasterInkSurface(device: gpu, size: size, scale: scale)
        super.init(frame: CGRect(origin: .zero, size: size), device: gpu)
        isPaused = true
        wantsLayer = true
        layer?.isOpaque = false
        layer?.backgroundColor = NSColor.clear.cgColor
        colorPixelFormat = .bgra8Unorm
        colorspace = CGColorSpace(name: CGColorSpace.sRGB)
        autoResizeDrawable = false
        drawableSize = CGSize(width: surface.pen.width, height: surface.pen.height)
        clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0)
        framebufferOnly = false
        enableSetNeedsDisplay = false
        preferredFramesPerSecond = 60
    }

    @available(*, unavailable)
    required init(coder: NSCoder) { fatalError("Use init(size:scale:)") }

    func clear() {
        guard hasInk else { return }
        hasInk = false
        hand = nil
        strokes.removeAll()
        cursor = InkCursor()
        // What stands there is frozen, also a stroke that is not finished; new ink waits until it is gone.
        if dissolveEnd == nil { dissolveEnd = CACurrentMediaTime() + Self.dissolveSeconds }
        isPaused = false
    }

    func beginDoodle(at point: CGPoint, color: NSColor, width: CGFloat, marker: Bool) {
        endDoodle()
        let now = CACurrentMediaTime()
        hand = Freehand(point.xy, brush: Brush(color, width, marker), now: now)
        hasInk = true
        cursor = InkCursor()
        cursor.move(to: point.xy, at: now)
        isPaused = false
    }

    func continueDoodle(at point: CGPoint) {
        guard let hand else { return }
        let now = CACurrentMediaTime()
        let dabs = hand.add(point.xy, now: now)
        if !dabs.isEmpty { strokes.append((hand.brush, dabs, false)) }
        cursor.move(to: point.xy, at: now)
        isPaused = false
    }

    func endDoodle() {
        guard let hand else { return }
        strokes.append((hand.brush, hand.add(nil, now: CACurrentMediaTime()), true))
        self.hand = nil
        isPaused = false
    }

    /// Puts what has been drawn since the last time onto the surface.
    private func paint(in cmd: MTLCommandBuffer, at now: Double) {
        if let end = dissolveEnd, now >= end {
            dissolveEnd = nil
            surface.needsReset = true
            if !hasInk { DispatchQueue.main.async { [weak self] in self?.onGone?() } }
        }
        surface.resetIfNeeded(cmd)
        guard dissolveEnd == nil else { return }
        for stroke in strokes {
            surface.deposit(stroke.dabs, with: stroke.brush, in: cmd)
            if stroke.finished { surface.finish(cmd) }
        }
        strokes.removeAll(keepingCapacity: true)
    }

    func render(into pass: MTLRenderPassDescriptor, _ cmd: MTLCommandBuffer, at now: Double) -> Bool {
        paint(in: cmd, at: now)
        let trail = cursor.uniforms(at: now)
        surface.render(cmd, pass: pass, time: Float(now - epoch), fade: dissolveEnd.map { 1 - Float(($0 - now) / Self.dissolveSeconds) } ?? 0, cursor: trail)
        return dissolveEnd != nil || trail[0].z > 0  // it goes on moving
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let pass = currentRenderPassDescriptor, let drawable = currentDrawable, let cmd = surface.queue.makeCommandBuffer() else { return }
        let moves = render(into: pass, cmd, at: CACurrentMediaTime())
        cmd.present(drawable)
        cmd.commit()
        if !moves { isPaused = true }
    }
}

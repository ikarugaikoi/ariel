import AppKit

/// Where the floating ball sits and which way its text opens. All values are AppKit screen points (y goes up).
///
/// The window is a fixed transparent canvas; the ball is pinned to one of its corners, so showing a bubble or the
/// input box never moves the ball.
public struct BallPlacement: Equatable, Sendable {
    public static let ball: CGFloat = 40
    public static let margin: CGFloat = 14  // room for the shadow
    public static let canvas = CGSize(width: 372, height: 300)
    public static let textWidth: CGFloat = 274
    /// So high may the text over the ball become before it has to be scrolled; the rest of the canvas is the ball and the edges.
    public static let mostText: CGFloat = 184  // eleven lines and a half: the cut one shows that there is more

    /// How high an answer is as it stands in the bubble.
    public static func textHeight(_ text: String) -> CGFloat {
        ceil((text as NSString).boundingRect(with: CGSize(width: textWidth, height: .greatestFiniteMagnitude), options: [.usesLineFragmentOrigin, .usesFontLeading],
                                             attributes: [.font: NSFont.systemFont(ofSize: 13)]).height)
    }

    /// The window while it is dragged: the ball and its shadow, nothing else to redraw.
    public static let small = CGSize(width: ball + margin * 2, height: ball + margin * 2)

    public let center: CGPoint
    public let opensLeft: Bool
    public let opensDown: Bool

    /// Keep the wanted spot if it is on any display (they may be arranged in any way); otherwise use the main display's corner.
    public init(wanted: CGPoint?, displays: [CGRect], main: CGRect) {
        let half = Self.ball / 2 + 4
        let near = wanted.flatMap { p in
            displays.filter { $0.insetBy(dx: -Self.ball, dy: -Self.ball).contains(p) }
                .min { Self.distance(p, $0) < Self.distance(p, $1) }.map { (p, $0) }
        }
        let (point, screen) = near ?? (CGPoint(x: main.maxX - 48, y: main.minY + 64), main)
        center = CGPoint(
            x: min(max(point.x, screen.minX + half), screen.maxX - half),
            y: min(max(point.y, screen.minY + half), screen.maxY - half)
        )
        opensLeft = center.x > screen.midX
        opensDown = center.y > screen.midY
    }

    public var ballOffset: CGPoint {
        let inset = Self.margin + Self.ball / 2
        return CGPoint(
            x: opensLeft ? Self.canvas.width - inset : inset,
            y: opensDown ? Self.canvas.height - inset : inset
        )
    }

    public var windowFrame: CGRect {
        CGRect(origin: CGPoint(x: center.x - ballOffset.x, y: center.y - ballOffset.y), size: Self.canvas)
    }

    public var smallFrame: CGRect {
        CGRect(origin: CGPoint(x: center.x - Self.small.width / 2, y: center.y - Self.small.height / 2), size: Self.small)
    }

    private static func distance(_ p: CGPoint, _ r: CGRect) -> CGFloat {
        let dx = max(r.minX - p.x, 0, p.x - r.maxX), dy = max(r.minY - p.y, 0, p.y - r.maxY)
        return dx * dx + dy * dy
    }
}

import CoreGraphics

/// Where the menu of the icon in the menu bar opens (its upper left corner; y counts upwards).
public enum MenuPlace {
    /// Every display shows the icon, and macOS does not always say where the one is that was clicked. Then the pointer says it,
    /// unless it is not up in the menu bar at all: the icon can also be pressed without the mouse.
    public static func below(button: CGRect, mouse: CGPoint, screen: (frame: CGRect, visible: CGRect)?, bar: CGFloat) -> CGPoint {
        let bottom = screen.map { min($0.visible.maxY, $0.frame.maxY - bar) } ?? .infinity  // in full screen nothing is kept free for the bar
        guard mouse.y >= bottom, !button.insetBy(dx: -4, dy: -4).contains(mouse) else { return CGPoint(x: button.minX, y: button.minY - 2) }
        return CGPoint(x: mouse.x - 10, y: bottom - 2)
    }
}

// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import AppKit
import Carbon.HIToolbox
import Foundation
import Testing
@testable import MiniSkydiveKit

@Suite("macOS floating bar controls")
struct FloatingBarControlsTests {
    // A main display with a portrait one to its right and another below it, as on the user's desk.
    private static let desk = [
        CGRect(x: 0, y: 0, width: 1920, height: 1080), CGRect(x: 1920, y: -562, width: 1080, height: 1920), CGRect(x: 565, y: -720, width: 960, height: 720),
    ]

    @Test func ballStaysWhereItWasDroppedOnEveryDisplay() {
        for spot in [CGPoint(x: 300, y: 500), CGPoint(x: 2500, y: -300), CGPoint(x: 2100, y: 1300), CGPoint(x: 1000, y: -400)] {
            let place = BallPlacement(wanted: spot, displays: Self.desk, main: Self.desk[0])
            #expect(place.center == spot)
            #expect(CGPoint(x: place.smallFrame.midX, y: place.smallFrame.midY) == spot && place.windowFrame.contains(place.smallFrame))
        }
    }

    @Test func ballIsPulledBackFromEdgesAndMissingDisplays() {
        let half = BallPlacement.ball / 2 + 4
        let edge = BallPlacement(wanted: CGPoint(x: -10, y: 1075), displays: Self.desk, main: Self.desk[0])
        #expect(edge.center == CGPoint(x: half, y: 1080 - half))
        let gone = BallPlacement(wanted: CGPoint(x: 2500, y: -300), displays: [Self.desk[0]], main: Self.desk[0])
        #expect(gone.center == CGPoint(x: 1920 - 48, y: 64))
        #expect(BallPlacement(wanted: nil, displays: Self.desk, main: Self.desk[0]).center == gone.center)
    }

    @Test func textOpensTowardsTheMiddleOfItsDisplay() {
        for screen in Self.desk {
            for (fx, fy) in [(0.03, 0.03), (0.97, 0.03), (0.03, 0.97), (0.97, 0.97)] {
                let spot = CGPoint(x: screen.minX + screen.width * fx, y: screen.minY + screen.height * fy)
                let place = BallPlacement(wanted: spot, displays: Self.desk, main: Self.desk[0])
                #expect(place.opensLeft == (fx > 0.5) && place.opensDown == (fy > 0.5))
                // all of the canvas except the shadow margin stays on the ball's own display
                #expect(screen.insetBy(dx: -BallPlacement.margin, dy: -BallPlacement.margin).contains(place.windowFrame))
            }
        }
    }

    @Test func recordAndPersistModifiedShortcut() throws {
        let event = try #require(keyEvent(kVK_ANSI_K, [.control, .option], "k"))
        let shortcut = try #require(GlobalShortcut(event: event))
        #expect(shortcut.displayName == "⌃⌥K")
        let encoded = try JSONEncoder().encode([GlobalHotkeyAction.toggleVoice: shortcut])
        let restored = try JSONDecoder().decode([GlobalHotkeyAction: GlobalShortcut].self, from: encoded)
        #expect(restored[.toggleVoice] == shortcut)
        #expect(!shortcut.matches(GlobalHotkeyAction.toggleVoice.defaultShortcut))
    }

    @Test func rejectTypingKeysAndReserveEscape() throws {
        let bare = try #require(keyEvent(kVK_ANSI_K, [], "k"))
        let escape = try #require(keyEvent(kVK_Escape, [.control], "\u{1B}"))
        #expect(GlobalShortcut(event: bare) == nil)
        #expect(GlobalShortcut(event: escape) == nil)
    }

    private func keyEvent(_ keyCode: Int, _ flags: NSEvent.ModifierFlags, _ characters: String) -> NSEvent? {
        NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: flags, timestamp: 0, windowNumber: 0,
                         context: nil, characters: characters, charactersIgnoringModifiers: characters,
                         isARepeat: false, keyCode: UInt16(keyCode))
    }
}

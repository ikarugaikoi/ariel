import AppKit
import Carbon.HIToolbox
import Testing
@testable import MiniSkydiveKit

@Suite("Not listening while another app uses the microphone")
struct DictationWatchTests {
    @Test("Once to start, once to stop: quiet from the first press until the recording ends, however long it is")
    func pressTwice() {
        var s = DictationWatch.State()
        #expect(!s.isTaken(at: 10))
        s.key(at: 10)
        #expect(s.isTaken(at: 10))
        s.set(7, records: true)
        #expect(s.isTaken(at: 130))
        s.key(at: 130)  // the second press stops the recording and must not start a new quiet time
        s.set(7, records: false)
        #expect(!s.isTaken(at: 130.01))
    }

    @Test("A key after which nothing records counts only for a moment")
    func keyAlone() {
        var s = DictationWatch.State()
        s.key(at: 10)
        #expect(s.isTaken(at: 11))
        #expect(!s.isTaken(at: 12))
    }

    @Test("A click on the button, without any key, and two apps at once")
    func noKey() {
        var s = DictationWatch.State()
        s.set(7, records: true)
        s.set(8, records: true)
        s.set(7, records: false)
        #expect(s.isTaken(at: 0))
        s.set(8, records: false)
        #expect(!s.isTaken(at: 0))
    }

    @Test("Listening anyway holds for the recordings that go on, not for the next one")
    func listenAnyway() {
        var s = DictationWatch.State()
        s.set(7, records: true)  // a long call
        s.listenAnyway()
        #expect(!s.isTaken(at: 5))
        s.set(7, records: true)  // looked at again
        #expect(!s.isTaken(at: 6))
        s.key(at: 7)
        #expect(s.isTaken(at: 7))
        s.set(8, records: true)  // a dictation during the call
        #expect(s.isTaken(at: 60))
        s.set(8, records: false)
        #expect(!s.isTaken(at: 61))
        s.set(7, records: false)
        s.set(7, records: true)  // the next call
        #expect(s.isTaken(at: 90))
    }

    @Test("The key counts only in Claude and Codex; F17 anywhere")
    func keys() {
        func starts(_ key: Int, _ m: NSEvent.ModifierFlags, _ app: String?) -> Bool {
            DictationWatch.startsDictation(keyCode: UInt16(key), modifiers: m, front: { app })
        }
        #expect(starts(kVK_ANSI_D, [.command], "com.anthropic.claudefordesktop"))
        #expect(starts(kVK_ANSI_D, [.command, .shift], "com.openai.codex"))
        #expect(starts(kVK_ANSI_D, [.command, .shift, .capsLock], "com.openai.codex"))
        #expect(!starts(kVK_ANSI_D, [.command], "com.apple.finder"))
        #expect(!starts(kVK_ANSI_D, [], "com.anthropic.claudefordesktop"))
        #expect(!starts(kVK_ANSI_D, [.command, .option], "com.anthropic.claudefordesktop"))
        #expect(!starts(kVK_ANSI_D, [.command], nil))
        #expect(starts(kVK_F17, [.function], "com.apple.finder"))
    }

    @Test("Apps count, with or without a Dock icon; background services, Ariel and System Settings do not")
    func whatCounts() {
        #expect(DictationWatch.counts(app: "us.zoom.xos", policy: .regular, isAriel: false))
        #expect(DictationWatch.counts(app: "a.menu.bar.dictation", policy: .accessory, isAriel: false))
        #expect(!DictationWatch.counts(app: nil, policy: nil, isAriel: false))
        #expect(!DictationWatch.counts(app: "a.service", policy: .prohibited, isAriel: false))
        #expect(!DictationWatch.counts(app: "io.github.ikarugaikoi.ariel", policy: .regular, isAriel: true))
        #expect(!DictationWatch.counts(app: "com.apple.systempreferences", policy: .regular, isAriel: false))
    }

    @Test func commandDInCodexIsArielsOwnDictation() {
        let d = UInt16(kVK_ANSI_D)
        #expect(!DictationWatch.startsDictation(keyCode: d, modifiers: .command, front: { "com.openai.codex" }))
        #expect(DictationWatch.startsDictation(keyCode: d, modifiers: [.command, .shift], front: { "com.openai.codex" }))
        #expect(DictationWatch.startsDictation(keyCode: d, modifiers: .command, front: { "com.anthropic.claudefordesktop" }))
        #expect(!DictationWatch.startsDictation(keyCode: d, modifiers: .command, front: { "com.apple.finder" }))
    }

    @Test func theKeyIsTakenOnlyWhereItIsMeant() {
        for app in ["com.anthropic.claudefordesktop", "com.apple.finder", "com.apple.Safari", "com.microsoft.VSCode"] {
            #expect(!GlobalHotkeyMonitor.dictatesInto.contains(app))
        }
        #expect(GlobalHotkeyMonitor.dictatesInto.contains("com.openai.codex"))
    }

    @Test func dictatedWordsNeverGoIntoAnotherProgram() {
        let words = Command(.type("x"), onlyIn: "com.openai.codex")
        #expect(QuartzActionExecutor.obstacle(for: words, owner: "jp.naver.line.mac", secret: false) == "front_changed")
        #expect(QuartzActionExecutor.obstacle(for: words, owner: "com.openai.codex", secret: true) == "password_field")
        #expect(QuartzActionExecutor.obstacle(for: words, owner: "com.openai.codex", secret: false) == nil)
    }

    @Test("What the brain has checked in one program is not typed into Companion's panel over it")
    func checkedElsewhere() throws {
        let enter = try #require(Command(["do": "press", "keys": ["enter"], "app": "com.apple.Notes"]))
        #expect(QuartzActionExecutor.obstacle(for: enter, owner: KeyboardOwner.companion, secret: false)?.contains("Companion") == true)
        #expect(QuartzActionExecutor.obstacle(for: enter, owner: "com.apple.Notes", secret: false) == nil)
        #expect(QuartzActionExecutor.obstacle(for: enter, owner: "com.apple.Spotlight", secret: false) == nil)  // only she says it for certain
        #expect(QuartzActionExecutor.obstacle(for: Command(.press(["enter"]), lookedAt: KeyboardOwner.companion), owner: KeyboardOwner.companion, secret: false) == nil)
    }

    @Test func companionHasTheKeyboardOverAnotherProgram() {
        #expect(KeyboardOwner.owner(front: "com.openai.codex", companionHasIt: true) == "io.github.ikarugaikoi.companion")
        #expect(KeyboardOwner.owner(front: "com.openai.codex", companionHasIt: false) == "com.openai.codex")
        // ⌘D in her reply box over Claude is not Claude's dictation: Ariel goes on listening
        #expect(!DictationWatch.startsDictation(keyCode: 2, modifiers: .command) { KeyboardOwner.owner(front: "com.anthropic.claudefordesktop", companionHasIt: true) })
    }

    @Test("Companion has the keyboard only as long as the one that said so runs")
    func companionGone() {
        KeyboardOwner.companionSays(true, by: "no.such.app")  // she crashed right after
        #expect(KeyboardOwner.current() == NSWorkspace.shared.frontmostApplication?.bundleIdentifier)
        KeyboardOwner.companionSays(false)
    }
}

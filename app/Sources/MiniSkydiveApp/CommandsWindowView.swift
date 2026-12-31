import MiniSkydiveKit
import SwiftUI

/// "我的命令": what the user can have Ariel run on this Mac.
struct CommandsWindowView: View {
    @State var commands: MyCommands
    @State private var kept: MyCommands
    @State private var said: (text: String, ok: Bool)?

    init(_ commands: MyCommands = .load()) { (_commands, _kept) = (State(initialValue: commands), State(initialValue: commands)) }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("左边写这条是做什么的，照平常的话写就行，不用把各种说法都列出来，Ariel 会按意思对上。右边写要执行的命令。勾了“直接”的，说得跟左边一样就马上执行，不问模型，更快。")
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 8) {
                Text("做什么").frame(width: 210, alignment: .leading)
                Text("命令").frame(maxWidth: .infinity, alignment: .leading)
                Text("先问我").frame(width: 50)
                Text("直接").frame(width: 50)
                Spacer().frame(width: 22)
            }
            .font(.caption.weight(.semibold)).foregroundStyle(.secondary)
            ScrollView {
                VStack(spacing: 8) {
                    ForEach($commands.rows) { $row in
                        HStack(spacing: 8) {
                            TextField("把 Windows 电脑开机", text: $row.does).frame(width: 210)
                            TextField("wakewin -f", text: $row.line).font(.system(.body, design: .monospaced))
                            Toggle("先问我", isOn: Binding(get: { row.asks }, set: { (row.asks, row.direct) = ($0, $0 ? false : row.direct) })).labelsHidden().toggleStyle(.checkbox).frame(width: 50).help("每次都先问你一声，你答应了才执行")
                            Toggle("直接", isOn: $row.direct).labelsHidden().toggleStyle(.checkbox).frame(width: 50).disabled(row.asks)
                                .help("你说得跟左边写的一样，就不问模型，马上执行。说法不同的，照样按意思对")
                            Button { commands.rows.removeAll { $0.id == row.id } } label: { Image(systemName: "minus.circle").foregroundStyle(MSDesign.rose) }
                                .buttonStyle(.plain).frame(width: 22).help("删掉这一条").accessibilityLabel("删掉“\(row.does)”")
                        }
                    }
                }
                .textFieldStyle(.roundedBorder)
            }
            HStack {
                Button { commands.rows.append(.init()) } label: { Label("加一条", systemImage: "plus") }
                Spacer()
                if let problem = commands.problem { Text(problem).foregroundStyle(.secondary) } else if let said { Text(said.text).foregroundStyle(said.ok ? .green : .red) }
                Button("保存") { save() }
                    .buttonStyle(.borderedProminent).tint(MSDesign.indigo).keyboardShortcut("s")
                    .disabled(commands == kept || commands.problem != nil)
            }
        }
        .padding(18)
        .frame(minWidth: 620, minHeight: 320)
        .onChange(of: commands) { if commands != kept { said = nil } }
        // The window is kept when it is closed, and the file may have been changed by hand meanwhile.
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.didBecomeKeyNotification)) { _ in
            let now = MyCommands.load()
            if commands == kept, now != kept { (commands, kept, said) = (now, now, nil) }
        }
    }

    private func save() {
        let there = MyCommands.load()
        guard there == kept else { return (kept, said) = (there, ("这个表刚在别处改过。再按一次保存，就换成这里的", false)) }
        do {
            try commands.save()
            commands = MyCommands(commands.text)  // as it stands in the file now
            (kept, said) = (commands, ("已保存，马上生效", true))
        } catch {
            said = ("没存上：\(error.localizedDescription)", false)
        }
    }
}

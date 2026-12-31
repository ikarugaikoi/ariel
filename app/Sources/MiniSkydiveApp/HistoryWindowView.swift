// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import MiniSkydiveKit
import SwiftUI

struct HistoryWindowView: View {
    @ObservedObject var vm: MiniSkydiveViewModel

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("做过的事（\(vm.tasks.count)）")
                    .font(.system(size: 13, weight: .semibold))
                Spacer()
                if vm.tasks.contains(where: { !$0.isActive }) {
                    Button("清掉做完的") {
                        vm.clearFinishedTasks()
                    }
                    .buttonStyle(MSSecondaryButtonStyle())
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)

            Divider()

            if vm.tasks.isEmpty {
                ContentUnavailableView("还没有做过什么", systemImage: "clock.arrow.circlepath", description: Text("说一句话，或在小球的输入框里打字，做过的事会列在这里。"))
            } else {
                List(vm.tasks) { task in
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(spacing: 8) {
                            Text(task.title)
                                .font(.system(size: 13.5, weight: .semibold))
                                .lineLimit(2)
                            Spacer()
                            if task.isActive {
                                Button("停止") { vm.stopCurrentTask() }
                                    .buttonStyle(.borderless)
                                    .foregroundStyle(MSDesign.rose)
                                    .font(.caption.weight(.semibold))
                            } else {
                                Button("重新运行") { vm.rerun(task) }
                                    .buttonStyle(.borderless)
                                    .foregroundStyle(MSDesign.indigo)
                                    .font(.caption.weight(.semibold))
                            }
                            let (word, color) = badge(task.state)
                            Text(word)
                                .font(.system(size: 10, weight: .bold))
                                .padding(.horizontal, 8)
                                .padding(.vertical, 2)
                                .background(Capsule().fill(color.opacity(0.16)))
                                .foregroundStyle(color)
                        }

                        if !task.notes.isEmpty {
                            VStack(alignment: .leading, spacing: 3) {
                                ForEach(Array(task.notes.enumerated()), id: \.offset) { _, note in
                                    Text("• \(note)")
                                        .font(.system(size: 12))
                                        .foregroundStyle(.secondary)
                                        .textSelection(.enabled)
                                }
                            }
                        }
                    }
                    .padding(.vertical, 4)
                }
            }
        }
        .frame(minWidth: 500, minHeight: 420)
    }

    private func badge(_ state: String) -> (String, Color) {
        switch state {
        case "active": ("进行中", MSDesign.sky)
        case "done": ("做完了", MSDesign.emerald)
        default: ("停下了", MSDesign.amber)
        }
    }
}

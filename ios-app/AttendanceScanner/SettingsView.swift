//
//  SettingsView.swift
//  AttendanceScanner
//
//  Staff-only configuration, opened via the gear icon + PIN on the kiosk.
//  Nothing here contains Veracross credentials — only the middleware URL
//  and this device's key.
//

import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var vm: CheckInViewModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("Attendance Server") {
                    TextField("Server URL (https://attendance.myschool.org)", text: $vm.serverURL)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Device Key", text: $vm.deviceKey)
                }

                Section("This Kiosk") {
                    TextField("Device name (e.g. Front Entrance iPad)", text: $vm.deviceName)
                    Toggle("Auto-switch Arrival → Departure", isOn: $vm.autoModeSwitch)
                    if vm.autoModeSwitch {
                        Stepper(value: $vm.modeSwitchMinutes, in: 0...(24 * 60 - 15), step: 15) {
                            Text("Switch to Departure at \(timeLabel(vm.modeSwitchMinutes))")
                        }
                    }
                }

                Section("Security") {
                    SecureField("Staff PIN for this screen", text: $vm.adminPIN)
                        .keyboardType(.numberPad)
                    Text("Tip: run the app in iPadOS Guided Access so students can't leave the kiosk screen. See the setup guide.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                Section("Lost / Damaged Badge") {
                    NavigationLink {
                        ManualEntryView().environmentObject(vm)
                    } label: {
                        Label("Manual check-in / out", systemImage: "keyboard")
                    }
                }

                Section("Status") {
                    LabeledContent("Pending offline scans", value: "\(vm.pendingCount)")
                }
            }
            .navigationTitle("Scanner Settings")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }

    private func timeLabel(_ minutes: Int) -> String {
        let comps = DateComponents(hour: minutes / 60, minute: minutes % 60)
        let date = Calendar.current.date(from: comps) ?? Date()
        return date.formatted(date: .omitted, time: .shortened)
    }
}

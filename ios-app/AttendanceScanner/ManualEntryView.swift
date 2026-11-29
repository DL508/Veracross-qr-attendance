//
//  ManualEntryView.swift
//  AttendanceScanner
//
//  Staff-only (PIN-gated) fallback for a lost or damaged badge: type the
//  student's ID and check them in or out. This calls the dedicated
//  /api/manual-scan endpoint, so it works WITHOUT enabling unsigned QR codes
//  on the kiosk — badge security stays intact. Every manual entry is tagged
//  with the staff name in the server's audit log.
//

import SwiftUI

struct ManualEntryView: View {
    @EnvironmentObject var vm: CheckInViewModel
    @Environment(\.dismiss) private var dismiss

    @State private var studentID = ""
    @State private var staffName = ""
    @State private var direction: Direction = .arrival
    @State private var working = false
    @State private var result: String?
    @State private var isError = false

    var body: some View {
        NavigationStack {
            Form {
                Section("Student") {
                    TextField("Student ID (person ID)", text: $studentID)
                        .keyboardType(.numberPad)
                    Picker("Direction", selection: $direction) {
                        ForEach(Direction.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.segmented)
                }
                Section("Staff") {
                    TextField("Your name (for the record)", text: $staffName)
                        .textInputAutocapitalization(.words)
                }
                Section {
                    Button(action: submit) {
                        HStack {
                            if working { ProgressView().padding(.trailing, 6) }
                            Text(working ? "Submitting…" : "Record \(direction.label)")
                                .fontWeight(.semibold)
                        }
                    }
                    .disabled(working || studentID.isEmpty || staffName.isEmpty)
                }
                if let result {
                    Section {
                        Label(result, systemImage: isError ? "xmark.octagon.fill" : "checkmark.circle.fill")
                            .foregroundStyle(isError ? .red : .green)
                    }
                }
                Section {
                    Text("Use this only when a badge is lost or damaged. Prefer scanning whenever possible.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Manual Entry")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }

    private func submit() {
        working = true
        result = nil
        let client = APIClient(baseURL: vm.serverURL, deviceKey: vm.deviceKey)
        Task {
            do {
                let resp = try await client.manualScan(
                    personID: studentID.trimmingCharacters(in: .whitespaces),
                    direction: direction,
                    staff: staffName,
                    deviceName: vm.deviceName)
                isError = !(resp.ok)
                let name = resp.studentName ?? "Student \(studentID)"
                result = "\(name) — \(resp.status ?? direction.verb)"
                if resp.ok { studentID = "" }
            } catch {
                isError = true
                result = error.localizedDescription
            }
            working = false
        }
    }
}

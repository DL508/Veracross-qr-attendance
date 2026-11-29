//
//  ContentView.swift
//  AttendanceScanner
//
//  Full-screen kiosk layout: live camera preview with a scan frame, a large
//  Arrival/Departure mode indicator, a clock, and a big color-coded feedback
//  banner after each scan.
//

import SwiftUI

struct ContentView: View {
    @EnvironmentObject var vm: CheckInViewModel
    @State private var now = Date()
    @State private var pinPrompt = false
    @State private var pinEntry = ""

    private let clock = Timer.publish(every: 1, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            ScannerView { vm.handleScan($0) }
                .ignoresSafeArea()

            // Dim overlay + scan frame
            scanFrame

            VStack {
                header
                Spacer()
                feedbackBanner
                    .padding(.bottom, 30)
                footer
            }
            .padding(24)
        }
        .sheet(isPresented: $vm.showSettings) {
            SettingsView().environmentObject(vm)
        }
        .alert("Staff PIN", isPresented: $pinPrompt) {
            SecureField("PIN", text: $pinEntry)
                .keyboardType(.numberPad)
            Button("Open Settings") {
                if pinEntry == vm.adminPIN { vm.showSettings = true }
                pinEntry = ""
            }
            Button("Cancel", role: .cancel) { pinEntry = "" }
        } message: {
            Text("Enter the staff PIN to change scanner settings.")
        }
        .onReceive(clock) { date in
            now = date
            vm.applyAutoMode()
        }
    }

    // MARK: - Pieces

    private var header: some View {
        HStack(alignment: .top) {
            VStack(alignment: .leading, spacing: 4) {
                Text(vm.deviceName)
                    .font(.title3.weight(.semibold))
                Text(now.formatted(date: .complete, time: .omitted))
                    .font(.subheadline)
                    .opacity(0.85)
            }
            Spacer()
            Text(now.formatted(date: .omitted, time: .standard))
                .font(.system(size: 44, weight: .bold, design: .rounded))
                .monospacedDigit()
        }
        .foregroundStyle(.white)
        .shadow(radius: 3)
    }

    private var scanFrame: some View {
        VStack(spacing: 16) {
            modePicker
            RoundedRectangle(cornerRadius: 28)
                .strokeBorder(.white.opacity(0.9), lineWidth: 5)
                .frame(width: 320, height: 320)
                .background(
                    RoundedRectangle(cornerRadius: 28).fill(.white.opacity(0.05))
                )
            Text("Hold your badge inside the frame")
                .font(.title2.weight(.medium))
                .foregroundStyle(.white)
                .shadow(radius: 3)
        }
    }

    private var modePicker: some View {
        HStack(spacing: 0) {
            ForEach(Direction.allCases) { mode in
                Button {
                    vm.autoModeSwitch = false      // manual override sticks
                    vm.direction = mode
                } label: {
                    Text(mode == .arrival ? "☀️ Arrival" : "🏠 Departure")
                        .font(.title2.weight(.bold))
                        .padding(.vertical, 14)
                        .padding(.horizontal, 34)
                        .background(vm.direction == mode
                                    ? (mode == .arrival ? Color.green : Color.orange)
                                    : Color.black.opacity(0.35))
                        .foregroundStyle(.white)
                }
            }
        }
        .clipShape(Capsule())
        .overlay(Capsule().strokeBorder(.white.opacity(0.6), lineWidth: 2))
    }

    @ViewBuilder
    private var feedbackBanner: some View {
        switch vm.feedback {
        case .idle:
            EmptyView()

        case .success(let name, let status, let direction):
            banner(color: direction == .arrival ? .green : .orange,
                   icon: "checkmark.circle.fill",
                   title: direction == .arrival ? "Welcome, \(name)!" : "Goodbye, \(name)!",
                   subtitle: "\(status) • \(now.formatted(date: .omitted, time: .shortened))")

        case .duplicate(let name):
            banner(color: .blue,
                   icon: "info.circle.fill",
                   title: "\(name), you're already recorded",
                   subtitle: "No changes made")

        case .queued:
            banner(color: .teal,
                   icon: "tray.and.arrow.down.fill",
                   title: "Scan saved",
                   subtitle: "Will sync when the connection returns")

        case .failure(let message):
            banner(color: .red,
                   icon: "xmark.octagon.fill",
                   title: "Scan not accepted",
                   subtitle: message)
        }
    }

    private func banner(color: Color, icon: String, title: String, subtitle: String) -> some View {
        HStack(spacing: 18) {
            Image(systemName: icon)
                .font(.system(size: 52))
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.system(size: 34, weight: .bold, design: .rounded))
                Text(subtitle).font(.title3)
            }
        }
        .foregroundStyle(.white)
        .padding(.vertical, 24)
        .padding(.horizontal, 36)
        .background(color.gradient, in: RoundedRectangle(cornerRadius: 24))
        .shadow(radius: 8)
        .transition(.move(edge: .bottom).combined(with: .opacity))
    }

    private var footer: some View {
        HStack {
            // Small rolling log so a supervising staff member can glance at activity.
            VStack(alignment: .leading, spacing: 2) {
                ForEach(vm.recentScans, id: \.self) { line in
                    Text(line).font(.caption).foregroundStyle(.white.opacity(0.8))
                }
            }
            Spacer()
            if vm.pendingCount > 0 {
                Label("\(vm.pendingCount) pending sync", systemImage: "wifi.exclamationmark")
                    .font(.callout.weight(.semibold))
                    .padding(8)
                    .background(.yellow.opacity(0.9), in: Capsule())
            }
            Button { pinPrompt = true } label: {
                Image(systemName: "gearshape.fill")
                    .font(.title2)
                    .foregroundStyle(.white.opacity(0.7))
                    .padding(10)
            }
        }
    }
}

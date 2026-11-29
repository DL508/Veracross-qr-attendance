//
//  CheckInViewModel.swift
//  AttendanceScanner
//

import SwiftUI
import AudioToolbox

@MainActor
final class CheckInViewModel: ObservableObject {

    // MARK: - Configuration (persisted; edited in SettingsView)

    @AppStorage("serverURL")   var serverURL: String = ""
    @AppStorage("deviceKey")   var deviceKey: String = ""
    @AppStorage("deviceName")  var deviceName: String = "Front Entrance iPad"
    @AppStorage("adminPIN")    var adminPIN: String = "0000"
    @AppStorage("autoModeSwitch") var autoModeSwitch: Bool = true
    /// Local time (minutes after midnight) at which the kiosk automatically
    /// flips from Arrival to Departure mode. Default 12:00 noon.
    @AppStorage("modeSwitchMinutes") var modeSwitchMinutes: Int = 12 * 60

    // MARK: - Live state

    @Published var direction: Direction = .arrival
    @Published var feedback: FeedbackState = .idle
    @Published var pendingCount: Int = 0
    @Published var showSettings: Bool = false
    @Published var recentScans: [String] = []   // short on-screen log for staff

    private let queue = OfflineQueue()
    private var lastPayload: String?
    private var lastPayloadTime: Date = .distantPast
    private var resetTask: Task<Void, Never>?
    private var retryTask: Task<Void, Never>?

    private var client: APIClient {
        APIClient(baseURL: serverURL, deviceKey: deviceKey)
    }

    init() {
        applyAutoMode()
        startRetryLoop()
        Task { pendingCount = await queue.count }
    }

    // MARK: - Scan handling

    /// Entry point called by ScannerView for every recognized QR frame.
    func handleScan(_ payload: String) {
        // The camera reports the same code many times per second while it is
        // in view; also stop a student double-scanning within a few seconds.
        let now = Date()
        if payload == lastPayload && now.timeIntervalSince(lastPayloadTime) < 4 { return }
        lastPayload = payload
        lastPayloadTime = now

        // Ignore obviously foreign QR codes (Wi-Fi setup codes, URLs, etc.).
        guard payload.hasPrefix("VX1.") || payload.allSatisfy(\.isNumber) else {
            show(.failure(message: "Not a student badge — please use your school QR code."))
            playSound(success: false)
            return
        }

        let event = ScanEvent(payload: payload,
                              direction: direction,
                              scannedAt: now,
                              deviceName: deviceName)
        Task { await submit(event) }
    }

    private func submit(_ event: ScanEvent) async {
        do {
            let response = try await client.submit(event)
            if response.ok {
                let name = response.studentName ?? "Student"
                if response.alreadyRecorded == true {
                    show(.duplicate(name: name))
                } else if response.deferred == true {
                    // Stored safely on the server; Veracross was briefly
                    // unreachable and will be reconciled automatically.
                    show(.queued)
                } else {
                    show(.success(name: name,
                                  status: response.status ?? event.direction.verb,
                                  direction: event.direction))
                }
                playSound(success: true)
                log("\(name) — \(response.status ?? event.direction.verb)")
            } else {
                show(.failure(message: response.message ?? "Scan rejected."))
                playSound(success: false)
            }
        } catch let error as APIError where error.isRetryable {
            // Network problem: keep the scan, sync later. Attendance still counts.
            await queue.enqueue(event)
            pendingCount = await queue.count
            show(.queued)
            playSound(success: true)
            log("Saved offline (\(pendingCount) pending)")
        } catch {
            show(.failure(message: error.localizedDescription))
            playSound(success: false)
        }
    }

    // MARK: - Offline retry loop

    private func startRetryLoop() {
        retryTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(20))
                await self?.drainQueue()
            }
        }
    }

    private func drainQueue() async {
        guard await queue.count > 0, await client.ping() else {
            pendingCount = await queue.count
            return
        }
        while let event = await queue.peek() {
            do {
                _ = try await client.submit(event)
                await queue.removeFirst()
            } catch let error as APIError where error.isRetryable {
                break   // still offline; try again on the next tick
            } catch {
                // Permanently rejected (e.g. revoked badge) — drop it so the
                // queue doesn't jam, but keep a note in the on-screen log.
                await queue.removeFirst()
                log("Dropped queued scan: \(error.localizedDescription)")
            }
        }
        pendingCount = await queue.count
    }

    // MARK: - UI helpers

    private func show(_ state: FeedbackState) {
        withAnimation(.spring(duration: 0.3)) { feedback = state }
        resetTask?.cancel()
        resetTask = Task {
            try? await Task.sleep(for: .seconds(3))
            guard !Task.isCancelled else { return }
            withAnimation { self.feedback = .idle }
        }
    }

    private func log(_ line: String) {
        let stamp = Date().formatted(date: .omitted, time: .shortened)
        recentScans.insert("\(stamp)  \(line)", at: 0)
        if recentScans.count > 6 { recentScans.removeLast() }
    }

    private func playSound(success: Bool) {
        // 1057 = short positive "tink", 1073 = error tone. iPads generally have
        // no Taptic Engine, so audio + the full-screen color flash carry the feedback.
        AudioServicesPlaySystemSound(success ? 1057 : 1073)
    }

    func applyAutoMode() {
        guard autoModeSwitch else { return }
        let comps = Calendar.current.dateComponents([.hour, .minute], from: Date())
        let minutes = (comps.hour ?? 0) * 60 + (comps.minute ?? 0)
        direction = minutes < modeSwitchMinutes ? .arrival : .departure
    }
}

# AttendanceScanner (iPad app)

SwiftUI kiosk app. Full build/deploy instructions are in
`../docs/SETUP_GUIDE.md` §6 — in short: create a new SwiftUI iOS App project
named `AttendanceScanner` in Xcode 15+, drop in the nine Swift files from
`AttendanceScanner/`, add the `NSCameraUsageDescription` Info key, set the
deployment target to iPadOS 16, and run on device.

Files:
- `AttendanceScannerApp.swift` — entry point, keeps screen awake
- `ContentView.swift` — kiosk UI (clock, mode toggle, feedback banner, log)
- `ScannerView.swift` — AVFoundation QR capture (front camera preferred)
- `CheckInViewModel.swift` — scan debounce, submit, offline retry loop
- `APIClient.swift` — talks to the middleware (never to Veracross directly)
- `OfflineQueue.swift` — persists unsent scans across launches
- `SettingsView.swift` — PIN-protected configuration
- `ManualEntryView.swift` — PIN-gated lost/damaged-badge manual check-in
- `Models.swift` — shared types

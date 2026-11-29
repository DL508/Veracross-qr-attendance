//
//  AttendanceScannerApp.swift
//  AttendanceScanner
//
//  Kiosk-style QR attendance scanner for iPad.
//  Students scan their QR badge on arrival/departure; the app forwards the
//  scan to the school's attendance middleware, which updates Veracross SIS
//  in real time via the Veracross Data API v3.
//

import SwiftUI

@main
struct AttendanceScannerApp: App {
    @StateObject private var viewModel = CheckInViewModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(viewModel)
                .statusBarHidden(true)
                .persistentSystemOverlays(.hidden)   // hide home indicator in kiosk mode
                .onAppear {
                    // Keep the iPad awake while the kiosk app is running.
                    UIApplication.shared.isIdleTimerDisabled = true
                }
        }
    }
}

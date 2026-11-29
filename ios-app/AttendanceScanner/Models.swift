//
//  Models.swift
//  AttendanceScanner
//

import Foundation

/// Whether the student is arriving at or leaving school.
enum Direction: String, Codable, CaseIterable, Identifiable {
    case arrival
    case departure

    var id: String { rawValue }

    var label: String {
        switch self {
        case .arrival:   return "Arrival"
        case .departure: return "Departure"
        }
    }

    var verb: String {
        switch self {
        case .arrival:   return "Checked In"
        case .departure: return "Checked Out"
        }
    }
}

/// A single scan event captured at the kiosk. This is exactly what gets
/// POSTed to the middleware (and queued locally if the network is down).
struct ScanEvent: Codable, Identifiable, Equatable {
    var id: UUID = UUID()
    let payload: String          // raw QR contents, e.g. "VX1.12345.20260901.a1b2c3..."
    let direction: Direction
    let scannedAt: Date          // device time when the code was read
    let deviceName: String       // e.g. "Front Entrance iPad"

    enum CodingKeys: String, CodingKey {
        case id
        case payload
        case direction
        case scannedAt = "scanned_at"
        case deviceName = "device_name"
    }
}

/// Response returned by the middleware after it records the scan in Veracross.
struct ScanResponse: Codable {
    let ok: Bool
    let studentName: String?     // "Alex Johnson"
    let status: String?          // "Present", "Late", "Departed", "Re-entry", ...
    let message: String?         // human-readable detail or error text
    let alreadyRecorded: Bool?   // true if this was a duplicate scan today
    let deferred: Bool?          // true if stored server-side but not yet in Veracross

    enum CodingKeys: String, CodingKey {
        case ok
        case studentName = "student_name"
        case status
        case message
        case alreadyRecorded = "already_recorded"
        case deferred
    }
}

/// What the big feedback banner on screen is currently showing.
enum FeedbackState: Equatable {
    case idle
    case success(name: String, status: String, direction: Direction)
    case duplicate(name: String)
    case queued                  // stored offline, will sync later
    case failure(message: String)
}

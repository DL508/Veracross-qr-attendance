//
//  OfflineQueue.swift
//  AttendanceScanner
//
//  If the school Wi-Fi drops, scans are persisted to disk here and replayed
//  in order once the middleware is reachable again. The middleware treats
//  each event's original `scanned_at` timestamp as the attendance time, so
//  late syncing never distorts arrival times.
//

import Foundation

actor OfflineQueue {
    private var events: [ScanEvent] = []
    private let fileURL: URL

    init() {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        fileURL = dir.appendingPathComponent("pending_scans.json")
        if let data = try? Data(contentsOf: fileURL),
           let stored = try? decoder.decode([ScanEvent].self, from: data) {
            events = stored
        }
    }

    private let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return d
    }()

    private let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.dateEncodingStrategy = .iso8601
        return e
    }()

    var count: Int { events.count }

    func enqueue(_ event: ScanEvent) {
        events.append(event)
        persist()
    }

    func peek() -> ScanEvent? { events.first }

    func removeFirst() {
        guard !events.isEmpty else { return }
        events.removeFirst()
        persist()
    }

    private func persist() {
        guard let data = try? encoder.encode(events) else { return }
        try? data.write(to: fileURL, options: .atomic)
    }
}

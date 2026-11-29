//
//  APIClient.swift
//  AttendanceScanner
//
//  Talks to the school-hosted attendance middleware — NOT directly to
//  Veracross. Veracross explicitly requires that OAuth client secrets and
//  access tokens never be embedded in mobile apps, so all Veracross API
//  calls happen server-side. The iPad authenticates to the middleware with
//  a per-device API key sent in the X-Device-Key header.
//

import Foundation

enum APIError: LocalizedError {
    case notConfigured
    case badURL
    case transport(Error)          // network unreachable, timeout, etc. → queue offline
    case unauthorized              // bad device key → do NOT queue, surface to admin
    case rejected(String)          // middleware rejected the scan (bad QR, unknown student)
    case badResponse

    var errorDescription: String? {
        switch self {
        case .notConfigured: return "Scanner not configured. Open Settings (gear icon)."
        case .badURL:        return "Server URL is invalid. Check Settings."
        case .transport:     return "No connection — scan saved and will sync."
        case .unauthorized:  return "Device key rejected by server. Check Settings."
        case .rejected(let m): return m
        case .badResponse:   return "Unexpected server response."
        }
    }

    /// Only transport-level failures should be retried from the offline queue.
    var isRetryable: Bool {
        if case .transport = self { return true }
        return false
    }
}

struct APIClient {
    let baseURL: String       // e.g. "https://attendance.myschool.org"
    let deviceKey: String

    private var session: URLSession {
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 10
        config.waitsForConnectivity = false
        return URLSession(configuration: config)
    }

    /// POST a scan event to the middleware and decode the result.
    func submit(_ event: ScanEvent) async throws -> ScanResponse {
        guard !baseURL.isEmpty, !deviceKey.isEmpty else { throw APIError.notConfigured }
        guard let url = URL(string: baseURL.trimmingCharacters(in: .whitespaces))?
            .appendingPathComponent("api/scan") else { throw APIError.badURL }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(deviceKey, forHTTPHeaderField: "X-Device-Key")

        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        request.httpBody = try encoder.encode(event)

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw APIError.transport(error)
        }

        guard let http = response as? HTTPURLResponse else { throw APIError.badResponse }

        switch http.statusCode {
        case 200, 201:
            guard let decoded = try? JSONDecoder().decode(ScanResponse.self, from: data) else {
                throw APIError.badResponse
            }
            return decoded
        case 401, 403:
            throw APIError.unauthorized
        case 400, 404, 422:
            let decoded = try? JSONDecoder().decode(ScanResponse.self, from: data)
            throw APIError.rejected(decoded?.message ?? "Scan was rejected by the server.")
        default:
            throw APIError.badResponse
        }
    }

    /// Lost/damaged-badge fallback: check a student in/out by typed ID. Hits a
    /// dedicated server endpoint so this does NOT require enabling unsigned QR
    /// codes globally. Gated behind the staff PIN in the UI.
    func manualScan(personID: String, direction: Direction, staff: String,
                    deviceName: String) async throws -> ScanResponse {
        guard !baseURL.isEmpty, !deviceKey.isEmpty else { throw APIError.notConfigured }
        guard let url = URL(string: baseURL.trimmingCharacters(in: .whitespaces))?
            .appendingPathComponent("api/manual-scan") else { throw APIError.badURL }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(deviceKey, forHTTPHeaderField: "X-Device-Key")

        let body: [String: String] = [
            "person_id": personID,
            "direction": direction.rawValue,
            "scanned_at": ISO8601DateFormatter().string(from: Date()),
            "device_name": deviceName,
            "staff": staff,
        ]
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response): (Data, URLResponse)
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw APIError.transport(error)
        }
        guard let http = response as? HTTPURLResponse else { throw APIError.badResponse }
        switch http.statusCode {
        case 200, 201:
            guard let decoded = try? JSONDecoder().decode(ScanResponse.self, from: data) else {
                throw APIError.badResponse
            }
            return decoded
        case 401, 403: throw APIError.unauthorized
        case 400, 404, 422:
            let decoded = try? JSONDecoder().decode(ScanResponse.self, from: data)
            throw APIError.rejected(decoded?.message ?? "Manual entry was rejected.")
        default: throw APIError.badResponse
        }
    }

    /// Lightweight connectivity check used by the offline queue before retrying.
    func ping() async -> Bool {
        guard let url = URL(string: baseURL)?.appendingPathComponent("api/health") else { return false }
        var request = URLRequest(url: url)
        request.timeoutInterval = 5
        guard let (_, response) = try? await session.data(for: request),
              let http = response as? HTTPURLResponse else { return false }
        return http.statusCode == 200
    }
}

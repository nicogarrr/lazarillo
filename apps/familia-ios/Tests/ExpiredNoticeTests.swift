import Foundation
import XCTest
@testable import LazarilloOSFamilia

final class ExpiredNoticeTests: XCTestCase {
    private let row: [String: Any] = [
        "id": "call_1", "elder_id": "carmen", "kind": "call", "sender": "Pilar",
        "known": true, "call_count": 2, "phone": "600000000", "body": "Privado",
        "happened_at": "2026-12-08T12:00:00.123456+00:00", "expired_at": "2026-12-10T12:00:00+00:00",
        "seen_at": "2026-12-09T12:00:00+00:00"
    ]

    func testKnownSeenCall() throws {
        let notice = try XCTUnwrap(ExpiredNotice(row: row))
        XCTAssertTrue(notice.seen)
        XCTAssertEqual(notice.title, "2 llamadas perdidas de Pilar")
        XCTAssertEqual(notice.elderId, "carmen")
        XCTAssertTrue(notice.isRecent(at: notice.expiredAt.addingTimeInterval(7 * 86400)))
        XCTAssertFalse(notice.isRecent(at: notice.expiredAt.addingTimeInterval(7 * 86400 + 1)))
    }

    func testUnknownDoesNotExposeSuppliedSender() throws {
        var unknown = row
        unknown["known"] = false
        unknown["seen_at"] = NSNull()
        let notice = try XCTUnwrap(ExpiredNotice(row: unknown))
        XCTAssertEqual(notice.title, "2 llamadas perdidas de número desconocido")
        XCTAssertFalse(notice.seen)
    }
}

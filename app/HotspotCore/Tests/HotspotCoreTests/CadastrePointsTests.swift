import XCTest
@testable import HotspotCore

final class CadastrePointsTests: XCTestCase {
    /// Small ZIP made with Python: five SOBR rows (codes 3, 4, 6, empty, state 1) plus one far away.
    static let zipBase64 = "UEsDBBQAAAAIAPq5hV2dnzkq2AAAANQBAAAFAAAAMS52ZmtVz01ugzAQBeB9pd7BqyzRePxXNCvASEWhdhQgatn4/rfIBFMrXvFm0Kfxu/RL7O80eREU0LJ2j+S7VQSka7du+5iukX9ZGqZljmm//ewimHNaZxH0mfvoNxEk0nabw5iO5TEvcbt3PkzDmP54AU21+j1XfGX47vMx/Py4+ONVkoAcOkBNyhCPygCAJKcRv2QjSYLGFtoGHKmisFaYFR6qhQaykoaTLkjVSGWkMpIFWU62IF0jnZHOCAtynIoxXOPNmGzMfycsneRbJVsfshlZRq9vPnQmRk9QSwECFAMUAAAACAD6uYVdnZ85KtgAAADUAQAABQAAAAAAAAAAAAAAgAEAAAAAMS52ZmtQSwUGAAAAAAEAAQAzAAAA+wAAAAAA"
    let here = GeoPoint(latitude: 50.08903742726531, longitude: 14.428374041010214)

    func testKrovakMatchesPROJHelmertPipeline() throws {
        let cases: [(Double, Double, Double, Double)] = [
            (1042909.07, 742281.1, 14.428374041010214, 50.08903742726531),
            (1100000, 600000, 16.492051649973934, 49.736407096226465),
            (1200000, 800000, 13.943086511864164, 48.617962033919866)
        ]
        for (x, y, lon, lat) in cases {
            let point = try XCTUnwrap(Sjtsk.geographic(southing: x, westing: y))
            XCTAssertEqual(point.longitude, lon, accuracy: 2e-7)
            XCTAssertEqual(point.latitude, lat, accuracy: 2e-7)
        }
        XCTAssertNil(Sjtsk.geographic(southing: 0, westing: 0))
        let back = try XCTUnwrap(Sjtsk.southingWesting(of: here))
        XCTAssertEqual(back.southing, 1042909.07, accuracy: 0.05)
        XCTAssertEqual(back.westing, 742281.1, accuracy: 0.05)
    }

    func testSigmaByQualityCodeIncludesTransformation() {
        let sigmas = [3, 4, 5].map { (hypot(CadastreRegistry.sigmaByQuality[$0]!, 1.0) * 1000).rounded() / 1000 }
        XCTAssertEqual(CadastreRegistry.sigmaByQuality, [3: 0.14, 4: 0.26, 5: 0.50])
        var scanner = CadastreRegistry.VFKScanner(center: here, radius: 100)
        let vfk = """
        &BSOBR;ID N30;STAV_DAT N2;KATUZE_KOD N6;CISLO_ZPMZ N5;CISLO_TL N4;CISLO_BODU N12;UPLNE_CISLO N12;SOURADNICE_Y N10.2;SOURADNICE_X N10.2;KODCHB_KOD N2
        &DSOBR;1;0;727024;35;;1;350001;742281.1;1042909.07;3
        &DSOBR;2;0;727024;35;;2;350002;742290.0;1042915.0;4
        &DSOBR;3;0;727024;;;7;350003;742285.0;1042912.0;5

        """
        scanner.feed(Data(vfk.utf8)); scanner.finish()
        XCTAssertEqual(scanner.found.map(\.sigma), sigmas)
        XCTAssertEqual(scanner.found.map(\.id), ["KN-727024-35-1", "KN-727024-35-2", "KN-727024-7"])
        XCTAssertTrue(scanner.found.allSatisfy { $0.source == .cuzkCadastre })
    }

    func testParsingKeepsOnlyGoodCurrentNearbyRows() throws {
        var scanner = CadastreRegistry.VFKScanner(center: here, radius: 50)
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("cadastre-\(UUID().uuidString).zip")
        try XCTUnwrap(Data(base64Encoded: Self.zipBase64)).write(to: file)
        defer { try? FileManager.default.removeItem(at: file) }
        try CadastreRegistry.inflateFirstMember(of: file) { scanner.feed($0) }
        scanner.finish()
        XCTAssertTrue(scanner.sawSOBRTable)
        // Row 1 (code 3) and 2 (code 4) are kept; code 6, empty code, old state 1 and the far row are rejected.
        XCTAssertEqual(scanner.found.map(\.id), ["KN-727024-35-1", "KN-727024-35-2"])
        let first = try XCTUnwrap(scanner.found.first)
        XCTAssertEqual(first.title, "Katastr – roh budovy / lomový bod (kód kvality 3)")
        XCTAssertTrue(first.note.contains("pata zdi"))
        XCTAssertEqual(first.sigma, 1.01, accuracy: 0.001)
        XCTAssertEqual(first.position.latitude, here.latitude, accuracy: 2e-7)
        XCTAssertEqual(scanner.qualityCounts["6"], 1)
        XCTAssertEqual(scanner.qualityCounts["empty"], 1)
    }

    func testBadQualityAndMalformedRowsAreRejected() {
        var scanner = CadastreRegistry.VFKScanner(center: here, radius: 100)
        scanner.feed(Data("""
        &BSOBR;ID N30;STAV_DAT N2;KATUZE_KOD N6;CISLO_ZPMZ N5;CISLO_BODU N12;SOURADNICE_Y N10.2;SOURADNICE_X N10.2;KODCHB_KOD N2
        &DSOBR;1;0;727024;1;1;742281.1;1042909.07;6
        &DSOBR;2;0;727024;1;2;742281.1;1042909.07;
        &DSOBR;3;0;727024;1;3;abc;1042909.07;3
        &DSOBR;4;0;727024;1;;742281.1;1042909.07;3
        """.utf8))
        scanner.finish()
        XCTAssertTrue(scanner.found.isEmpty)
    }

    func testAreaResponseAndURLs() throws {
        XCTAssertEqual(try CadastreRegistry.parseAreaCodes(Data(#"{"features":[{"attributes":{"kod":727181}},{"attributes":{"kod":5}}]}"#.utf8)), [727181])
        XCTAssertThrowsError(try CadastreRegistry.parseAreaCodes(Data(#"{"error":{"code":400}}"#.utf8)))
        XCTAssertThrowsError(try CadastreRegistry.parseAreaCodes(Data("<html>".utf8)))
        let urls = CadastreRegistry.vfkURLs(area: 727181, today: Date(timeIntervalSince1970: 1_798_000_000), count: 3)
        XCTAssertEqual(urls.count, 3)
        XCTAssertTrue(urls[0].absoluteString.hasSuffix("/727181.zip"))
        XCTAssertTrue(urls[0].absoluteString.contains("/stavy/2026"))
        XCTAssertThrowsError(try {
            let bad = FileManager.default.temporaryDirectory.appendingPathComponent("bad-\(UUID().uuidString).zip")
            try Data("not a zip file at all, definitely not".utf8).write(to: bad)
            defer { try? FileManager.default.removeItem(at: bad) }
            try CadastreRegistry.inflateFirstMember(of: bad) { _ in }
        }())
    }
}

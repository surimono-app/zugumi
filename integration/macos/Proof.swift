import AppKit
import CryptoKit
import Foundation
import PDFKit
import SurimonoCore
import WebKit

private struct ProofFailure: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

private func sha256(_ data: Data) -> String {
    SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

private func json(_ value: Any, to url: URL) throws {
    let data = try JSONSerialization.data(withJSONObject: value, options: [.prettyPrinted, .sortedKeys])
    try data.write(to: url, options: .atomic)
}

private let pageHTML = """
<!doctype html><html lang="ja"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:">
<style>*{box-sizing:border-box} html,body,.mermaid-block{margin:0;padding:0}
.mermaid-block > svg{display:block;margin:0 auto} html{background:white;color:black}</style>
</head><body><div class="mermaid-block"><pre class="mermaid-source"></pre></div></body></html>
"""

@MainActor
private final class LoadDelegate: NSObject, WKNavigationDelegate {
    var pending: CheckedContinuation<Void, Error>?

    func load(_ webView: WKWebView) async throws {
        try await withCheckedThrowingContinuation { continuation in
            pending = continuation
            webView.loadHTMLString(pageHTML, baseURL: nil)
        }
    }

    private func finish(_ error: Error?) {
        let continuation = pending
        pending = nil
        if let error { continuation?.resume(throwing: error) }
        else { continuation?.resume() }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        finish(nil)
    }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        finish(error)
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        finish(error)
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        finish(ProofFailure("WKWebViewの描画プロセスが終了しました。"))
    }
}

@MainActor
private final class PrintDelegate: NSObject {
    var pending: CheckedContinuation<Void, Error>?

    @objc func didPrint(_ operation: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) {
        let continuation = pending
        pending = nil
        if success { continuation?.resume() }
        else { continuation?.resume(throwing: ProofFailure("印刷ジョブをPDFとして保存できませんでした。")) }
    }

    func save(_ operation: NSPrintOperation, in window: NSWindow) async throws {
        try await withCheckedThrowingContinuation { continuation in
            pending = continuation
            operation.runModal(for: window, delegate: self,
                                didRun: #selector(didPrint(_:success:contextInfo:)), contextInfo: nil)
        }
    }
}

private struct Paper {
    let name: String
    let size: CGSize
    let margin: CGFloat = 15 * 72 / 25.4
    var columnWidth: CGFloat { size.width - 2 * margin }
    var columnHeight: CGFloat { size.height - 2 * margin }

    init(_ name: String, widthMM: CGFloat, heightMM: CGFloat) {
        self.name = name
        self.size = CGSize(width: widthMM * 72 / 25.4, height: heightMM * 72 / 25.4)
    }
}

@MainActor
private final class NativeProof {
    let output: URL
    let manifest: [String: String]
    let resources: [String: Data]
    let world = WKContentWorld.world(name: "surimono")
    let family: String

    init(root: URL, output: URL, manifestURL: URL) throws {
        self.output = output
        let manifest = try JSONDecoder().decode([String: String].self, from: Data(contentsOf: manifestURL))
        self.manifest = manifest
        var verified: [String: Data] = [:]
        for (path, expected) in manifest {
            let bytes = try Data(contentsOf: root.appendingPathComponent(path))
            guard sha256(bytes) == expected else { throw ProofFailure("入力のSHA-256が違います。\(path)") }
            verified[path] = bytes
        }
        self.resources = verified
        let names = ["HiraginoSans-W3", "NotoSansCJKjp-Regular", "NotoSansJP-Regular", "YuGothic-Medium"]
        guard let font = names.compactMap({ NSFont(name: $0, size: 12)?.familyName }).first else {
            throw ProofFailure("利用できる和文書体がありません。ヒラギノ角ゴシックまたはNoto Sans JPを確認してください。")
        }
        self.family = font
    }

    func text(_ path: String) throws -> String {
        guard let bytes = resources[path], let text = String(data: bytes, encoding: .utf8) else {
            throw ProofFailure("検証対象のUTF-8ファイルを読めません。\(path)")
        }
        return text
    }

    enum Scenario: String {
        case manuscript = "fixtures/field-notes.mmd"
        case sankey = "fixtures/unsupported/sankey.mmd"
        case rejected = "fixtures/unsupported/multi-target-style.mmd"
    }

    func runCase(_ paper: Paper, percent: Int, scenario: Scenario) async throws -> [String: Any] {
        let start = ProcessInfo.processInfo.systemUptime
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.defaultWebpagePreferences.allowsContentJavaScript = false
        config.preferences.shouldPrintBackgrounds = true
        let scripts = ["comparison/vendor/mermaid-12.2.0.min.js", "dist/zugumi.js",
                       "dist/surimono-bridge.js", "integration/macos/proof.js"]
        for path in scripts {
            let script = WKUserScript(source: try text(path), injectionTime: .atDocumentEnd, forMainFrameOnly: true,
                                      in: world)
            config.userContentController.addUserScript(script)
        }
        let frame = CGRect(x: 0, y: 0, width: paper.columnWidth, height: paper.size.height)
        let web = WKWebView(frame: frame, configuration: config)
        let window = NSWindow(contentRect: frame, styleMask: [.borderless], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.contentView = web
        let loader = LoadDelegate()
        web.navigationDelegate = loader
        defer { web.stopLoading(); window.close() }
        try await loader.load(web)
        let ready = ProcessInfo.processInfo.systemUptime

        let source = try text(scenario.rawValue)
        let scale = Double(percent) / 100
        let input: [String: Any] = ["source": source, "scenario": scenario == .sankey ? "sankey" : "flowchart", "widthPx": paper.columnWidth * 1.25,
                                    "heightPx": paper.columnHeight * 1.25, "scale": scale, "font": family]
        let call = "return JSON.stringify(await globalThis.runZugumiMacProof(input));"
        let answer = try await web.callAsyncJavaScript(call, arguments: ["input": input], in: nil, contentWorld: world)
        guard let string = answer as? String,
              var row = try JSONSerialization.jsonObject(with: Data(string.utf8)) as? [String: Any]
        else { throw ProofFailure("JavaScriptから校正結果を取得できませんでした。") }
        if scenario != .manuscript {
            guard let returned = row.removeValue(forKey: "source") as? String, returned == source else {
                throw ProofFailure("検査対象の原文を照合できません。")
            }
            row["sourceSHA256"] = sha256(Data(returned.utf8))
        }
        if scenario == .rejected {
            guard row["ok"] as? Bool == false else { throw ProofFailure("拒否対象の原稿にSVGが生成されました。") }
            return row
        }
        guard row["ok"] as? Bool == true else { throw ProofFailure("校正を通過しませんでした。\(row)") }
        if scenario == .sankey {
            for variant in ["whole", "paper"] {
                guard let drawing = row.removeValue(forKey: variant) as? String else {
                    throw ProofFailure("サンキー図を保存できません。")
                }
                let data = Data(drawing.utf8)
                try data.write(to: output.appendingPathComponent("sankey-" + variant + ".svg"), options: .atomic)
                row[variant + "SHA256"] = sha256(data)
            }
            return row
        }
        let id = "\(paper.name.lowercased())-\(percent)"
        guard let svg = row.removeValue(forKey: "svg") as? String,
              let returned = row.removeValue(forKey: "source") as? String, returned == source
        else { throw ProofFailure("元の原文または元SVGを保存できません。\(id)") }
        let hidden = try await web.evaluateJavaScript("typeof globalThis.Zugumi === 'undefined' && typeof globalThis.runZugumiMacProof === 'undefined'")
        guard hidden as? Bool == true else { throw ProofFailure("ページのJavaScriptから検証ワールドが見えます。") }

        let rendered = ProcessInfo.processInfo.systemUptime
        // Save the SVG returned by the upstream PDF figure index below. The
        // canonical copy here is used to confirm the resulting viewBox.
        guard !svg.isEmpty else { throw ProofFailure("元のSVGが空です。") }
        let pdfURL = output.appendingPathComponent(id + ".pdf")
        try await printPage(web, window: window, paper: paper, destination: pdfURL)
        let printed = ProcessInfo.processInfo.systemUptime
        let pdf = try Data(contentsOf: pdfURL)
        guard let doc = PDFDocument(data: pdf), doc.pageCount == 1, let page = doc.page(at: 0),
              let ref = page.pageRef, let text = page.string else {
            throw ProofFailure("\(id) のPDFに、抽出できる日本語を含む1ページが必要です。")
        }
        let box = page.bounds(for: .mediaBox)
        let glyphs = try inspectTextPositions(page, paper: paper)
        let preview = try rasterPreview(page, height: 1200)
        try preview.write(to: output.appendingPathComponent(id + ".png"), options: .atomic)
        let metrics = ZugumiMeasurePDFPage(ref)
        let cleanAnchors = page.annotations.compactMap { $0.url ?? ($0.action as? PDFActionURL)?.url }
        guard !cleanAnchors.contains(where: { $0.scheme == "surimono-diagram" }) else {
            throw ProofFailure("仕上がりPDFに図の位置検出用リンクが残りました。")
        }
        let inspected = ProcessInfo.processInfo.systemUptime
        let indexed = try await indexOriginal(web, window: window, paper: paper, id: id)
        let labelOffsets = try comparePDFPositions(document: doc, page: page, diagram: indexed.diagram, probes: row["anchors"])
        let svgData = Data(indexed.diagram.svg.utf8)
        try svgData.write(to: output.appendingPathComponent(id + ".svg"), options: .atomic)
        let size = indexed.diagram.pointSize
        let rect = indexed.diagram.rect
        row["hostIndex"] = [
            "pdfSHA256": indexed.hash, "number": indexed.diagram.number, "pageIndex": indexed.diagram.pageIndex,
            "pointSize": [size.width, size.height], "rectPt": [rect.minX, rect.minY, rect.width, rect.height],
            "centerHit": true, "outsideMiss": true, "cleanFinalPdf": true, "labelOffsetsPt": labelOffsets,
        ] as [String: Any]
        let exported = ProcessInfo.processInfo.systemUptime
        row["timingsMs"] = ["load": (ready - start) * 1000, "render": (rendered - ready) * 1000,
                            "savePdf": (printed - rendered) * 1000, "inspectAndRasterize": (inspected - printed) * 1000,
                            "exportIndex": (exported - inspected) * 1000]
        row.merge(["id": id, "paper": paper.name, "scale": scale, "jsPageIsolated": true,
                   "nativePageCount": doc.pageCount, "pageSizePt": [box.width, box.height], "extractedText": text,
                   "sourceSHA256": sha256(Data(returned.utf8)), "svgSHA256": sha256(svgData), "pdfSHA256": sha256(pdf),
                   "pngSHA256": sha256(preview), "glyphsMeasured": glyphs.total,
                   "glyphsOutsidePaper": glyphs.outsidePaper, "glyphsOutsideMargins": glyphs.outsideMargins,
                   "minimumTextPt": metrics.minimumTextPt, "minimumStrokePt": metrics.minimumStrokePt,
                   "shownTextOperations": Int(metrics.shownTextOperations), "paintedStrokes": Int(metrics.paintedStrokes),
                   "unmeasuredOperations": Int(metrics.unmeasuredOperations)]) { _, measured in measured }
        return row
    }

    // The host prints a second disposable pass with links that identify each
    // figure. The production PDF above remains free of those annotations.
    func indexOriginal(_ web: WKWebView, window: NSWindow, paper: Paper, id: String) async throws
        -> (diagram: RenderedDiagram, hash: String) {
        let token = UUID().uuidString
        let body = DiagramGeometry.anchors(printWidth: paper.columnWidth * 1.25, token: token)
        let value = try await web.callAsyncJavaScript(body, arguments: [:], in: nil, contentWorld: world)
        guard let string = value as? String else { throw ProofFailure("図の回収結果を読めません。") }
        let sources = try JSONDecoder().decode([DiagramGeometry.Source].self, from: Data(string.utf8))
        guard sources.count == 1 else { throw ProofFailure("図の回収数が1件ではありません。") }
        let folder = output.appendingPathComponent("index", isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let url = folder.appendingPathComponent(id + ".pdf")
        try await printPage(web, window: window, paper: paper, destination: url)
        let bytes = try Data(contentsOf: url)
        guard let document = PDFDocument(data: bytes) else { throw ProofFailure("図索引用PDFを開けません。") }
        let pass = DiagramGeometry.Pass(document: document, sources: sources, token: token)
        let items = try pass.diagrams(transform: nil)
        guard items.count == 1, let d = items.first, d.number == 1, d.pageIndex == 0,
              d.pointSize.width > 0, d.pointSize.height > 0, d.svg == sources[0].svg else {
            throw ProofFailure("索引用PDFのリンクから完全な原図を1件回収できません。")
        }
        let center = CGPoint(x: d.rect.midX, y: d.rect.midY)
        let outside = CGPoint(x: d.rect.minX - 5, y: d.rect.minY - 5)
        guard RenderedDiagram.hitTest(center, pageIndex: 0, in: items) == d,
              RenderedDiagram.hitTest(outside, pageIndex: 0, in: items) == nil else {
            throw ProofFailure("実PDFの図の位置と原図を対応づけられません。")
        }
        return (d, sha256(bytes))
    }

    // Compare the index rectangle against actual printed labels in the clean
    // PDF. Testing only the rectangle's self-reported center would accept an
    // index that had moved sideways without changing size.
    func comparePDFPositions(document: PDFDocument, page: PDFPage, diagram: RenderedDiagram, probes: Any?) throws
        -> [[String: Any]] {
        guard let items = probes as? [[String: Any]], items.count == 4 else {
            throw ProofFailure("原図の位置照合用ラベルが揃っていません。")
        }
        var offsets: [[String: Any]] = []
        for probe in items {
            guard let label = probe["label"] as? String, let x = probe["x"] as? Double,
                  let y = probe["y"] as? Double, (0...1).contains(x), (0...1).contains(y) else {
                throw ProofFailure("原図のラベルの位置が不明です。")
            }
            let selections = document.findString(label, withOptions: [])
            guard selections.count == 1, let selection = selections.first else {
                throw ProofFailure("仕上がりPDFの「\(label)」の位置を一意に取得できません。")
            }
            let box = selection.bounds(for: page)
            let center = CGPoint(x: box.midX, y: box.midY)
            guard !box.isNull, !box.isEmpty, RenderedDiagram.hitTest(center, pageIndex: 0, in: [diagram]) == diagram else {
                throw ProofFailure("紙面上の「\(label)」が図の領域に入りません。")
            }
            offsets.append(["label": label,
                            "dx": box.midX - (diagram.rect.minX + x * diagram.rect.width),
                            "dy": box.midY - (diagram.rect.maxY - y * diagram.rect.height)])
        }
        return offsets
    }

    // PDFKit can still extract text beyond a crop. Test the actual character
    // locations against the final paper and the intended body, after reopening.
    func inspectTextPositions(_ page: PDFPage, paper: Paper) throws -> (total: Int, outsidePaper: Int, outsideMargins: Int) {
        guard let text = page.string else { throw ProofFailure("日本語テキストを取得できません。") }
        let media = page.bounds(for: .cropBox)
        // Up to 0.75 pt only for rectangle coordinates and print-grid rounding.
        // The actual type and stroke minimums use no tolerance.
        let paperBounds = media.insetBy(dx: -0.75, dy: -0.75)
        let bodyBounds = media.insetBy(dx: paper.margin - 0.75, dy: paper.margin - 0.75)
        var total = 0, outsidePaper = 0, outsideMargins = 0
        // PDFKit's selectable ranges count UTF-16, including synthetic line
        // breaks, while characterBounds counts drawn glyphs. Use selection
        // ranges for both the text and its position.
        var offset = 0
        for character in text {
            let token = String(character)
            let length = token.utf16.count
            let range = NSRange(location: offset, length: length)
            offset += length
            if character.isWhitespace { continue }
            guard let selection = page.selection(for: range),
                  selection.string?.filter({ !$0.isWhitespace }) == token else {
                throw ProofFailure("抽出した「\(token)」と選択範囲を対応付けられません。")
            }
            let rect = selection.bounds(for: page)
            guard rect.width > 0, rect.height > 0, !rect.isNull, !rect.isInfinite else {
                throw ProofFailure("PDFの日本語に可視の文字枠がありません。")
            }
            total += 1
            if !paperBounds.contains(rect) { outsidePaper += 1 }
            if !bodyBounds.contains(rect) { outsideMargins += 1 }
        }
        return (total, outsidePaper, outsideMargins)
    }

    func rasterPreview(_ page: PDFPage, height: CGFloat) throws -> Data {
        let media = page.bounds(for: .cropBox)
        let size = CGSize(width: ceil(height * media.width / media.height), height: height)
        let image = page.thumbnail(of: size, for: .cropBox)
        guard let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff),
              let png = bitmap.representation(using: .png, properties: [:])
        else { throw ProofFailure("仕上がりPDFの確認用PNGを保存できません。") }
        return png
    }

    func printPage(_ web: WKWebView, window: NSWindow, paper: Paper, destination: URL) async throws {
        let raw = destination.deletingPathExtension().appendingPathExtension("uncut.pdf")
        let allowance: CGFloat = 2
        let info = NSPrintInfo()
        info.paperSize = CGSize(width: paper.size.width, height: paper.size.height + allowance)
        info.topMargin = paper.margin
        info.bottomMargin = paper.margin + allowance
        info.leftMargin = paper.margin
        // The upstream host quantizes its print column to whole points.
        let wholeColumn = floor(paper.columnWidth - 0.005) + 0.01
        info.rightMargin = paper.size.width - paper.margin - wholeColumn
        info.horizontalPagination = .fit
        info.verticalPagination = .automatic
        info.isHorizontallyCentered = false
        info.isVerticallyCentered = false
        info.jobDisposition = .save
        info.dictionary()[NSPrintInfo.AttributeKey.jobSavingURL] = raw
        let op = web.printOperation(with: info)
        op.showsPrintPanel = false
        op.showsProgressPanel = false
        op.canSpawnSeparateThread = true
        op.view?.frame = web.bounds
        let completion = PrintDelegate()
        try await completion.save(op, in: window)
        // Preserve the upper edge when taking the host's spare two points off.
        guard let doc = PDFDocument(url: raw), doc.pageCount == 1, let page = doc.page(at: 0) else {
            throw ProofFailure("元の印刷PDFのページ数が1ではありません。\(raw.lastPathComponent)")
        }
        let media = page.bounds(for: .mediaBox)
        guard abs(media.width - paper.size.width) <= 0.75,
              abs(media.height - (paper.size.height + allowance)) <= 0.75
        else { throw ProofFailure("元の印刷用紙が指定寸法と異なります。\(media)") }
        let box = CGRect(x: media.minX, y: media.maxY - paper.size.height, width: media.width, height: paper.size.height)
        page.setBounds(box, for: .mediaBox)
        page.setBounds(box, for: .cropBox)
        guard doc.write(to: destination) else { throw ProofFailure("仕上がりPDFを保存できません。") }
        try FileManager.default.removeItem(at: raw)
    }

    func run() async throws {
        let a4 = Paper("A4", widthMM: 210, heightMM: 297)
        let a5 = Paper("A5", widthMM: 148, heightMM: 210)
        var rows: [[String: Any]] = []
        for paper in [a4, a5] {
            for percent in [100, 80] {
                print("WKWebView印刷 \(paper.name) \(percent)%")
                do {
                    rows.append(try await runCase(paper, percent: percent, scenario: .manuscript))
                } catch {
                    let id = "\(paper.name.lowercased())-\(percent)"
                    rows.append(["id": id, "paper": paper.name, "scale": Double(percent)/100,
                                 "ok": false, "failure": error.localizedDescription])
                    FileHandle.standardError.write(Data(("\(id)　\(error.localizedDescription)\n").utf8))
                }
            }
        }
        let sankey: [String: Any]
        do { sankey = try await runCase(a5, percent: 100, scenario: .sankey) }
        catch { sankey = ["failure": error.localizedDescription] }
        let rejection: [String: Any]
        do { rejection = try await runCase(a5, percent: 100, scenario: .rejected) }
        catch { rejection = ["failure": error.localizedDescription] }
        let framework = Bundle(for: WKWebView.self)
        let webkit = (framework.object(forInfoDictionaryKey: "CFBundleVersion") as? String) ?? ""
        try json(["schema": 2, "platform": "macOS", "route": "WKWebView.printOperation",
                  "systemVersion": ProcessInfo.processInfo.operatingSystemVersionString, "webKitVersion": webkit,
                  "inputSHA256": manifest, "cases": rows, "sankey": sankey, "rejection": rejection],
                 to: output.appendingPathComponent("native.json"))
    }
}

@MainActor
private final class ApplicationDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        Task { @MainActor in
            do {
                let args = CommandLine.arguments
                guard args.count == 4 else { throw ProofFailure("プロジェクト、出力先、入力マニフェストを指定してください。") }
                let proof = try NativeProof(root: URL(fileURLWithPath: args[1]), output: URL(fileURLWithPath: args[2]),
                                            manifestURL: URL(fileURLWithPath: args[3]))
                try await proof.run()
                exit(EXIT_SUCCESS)
            } catch {
                FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
                exit(EXIT_FAILURE)
            }
        }
    }
}

@main
private enum Main {
    @MainActor static func main() {
        if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--measure" {
            do {
                guard let document = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[2])) else {
                    throw ProofFailure("PDF測定器の校正用原稿を開けません。")
                }
                var pages: [[String: Any]] = []
                for number in 0..<document.pageCount {
                    guard let ref = document.page(at: number)?.pageRef else {
                        throw ProofFailure("校正用PDFのページを読めません。")
                    }
                    let m = ZugumiMeasurePDFPage(ref)
                    pages.append(["minimumTextPt": m.minimumTextPt, "minimumStrokePt": m.minimumStrokePt,
                                  "shownTextOperations": Int(m.shownTextOperations),
                                  "paintedStrokes": Int(m.paintedStrokes), "unmeasuredOperations": Int(m.unmeasuredOperations)])
                }
                FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: pages))
                return
            } catch {
                FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
                exit(EXIT_FAILURE)
            }
        }
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let delegate = ApplicationDelegate()
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}

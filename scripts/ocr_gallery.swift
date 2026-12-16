import Foundation
import Vision
import AppKit

let root = CommandLine.arguments.dropFirst().first ?? "."
let fm = FileManager.default
var paths: [String] = []
if let enumerator = fm.enumerator(atPath: root) {
    for case let name as String in enumerator {
        let lower = name.lowercased()
        if lower.hasSuffix(".jpg") || lower.hasSuffix(".jpeg") || lower.hasSuffix(".png") {
            paths.append((root as NSString).appendingPathComponent(name))
        }
    }
}
paths.sort()
for path in paths {
    let url = URL(fileURLWithPath: path)
    guard let img = NSImage(contentsOf: url),
          let tiff = img.tiffRepresentation,
          let rep = NSBitmapImageRep(data: tiff),
          let cg = rep.cgImage else {
        continue
    }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .fast
    req.recognitionLanguages = ["ko-KR", "en-US"]
    req.usesLanguageCorrection = false
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    try? handler.perform([req])
    let text = (req.results ?? [])
        .compactMap { $0.topCandidates(1).first?.string }
        .joined(separator: " ")
        .replacingOccurrences(of: "\n", with: " ")
    if text.count < 6 { continue }
    print(path + "\t" + text)
    fflush(stdout)
}

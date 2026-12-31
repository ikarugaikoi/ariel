// macOS Vision, accurate OCR with spelling and language correction disabled.
// Input is an explicit list of picture paths. Output is one JSON record per path.
import Foundation
import ImageIO
import Vision

@main struct ScreenRead {
    static func main() async throws {
        var request = RecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.automaticallyDetectsLanguage = true
        let spans = ProcessInfo.processInfo.environment["OCR_SPANS"] == "1"
        for file in CommandLine.arguments.dropFirst() {
            let started = Date()
            let url = URL(fileURLWithPath:file)
            guard let source = CGImageSourceCreateWithURL(url as CFURL,nil),
                  let image = CGImageSourceCreateImageAtIndex(source,0,nil) else {
                throw CocoaError(.fileReadCorruptFile)
            }
            func box(_ a: NormalizedPoint, _ b: NormalizedPoint) -> [Double] {
                let w=Double(image.width), h=Double(image.height)
                return [(a.x*w).rounded(), ((1-a.y)*h).rounded(), (b.x*w).rounded(), ((1-b.y)*h).rounded()]
            }
            let observations = try await request.perform(on:url)
            var lines = [[Any]]()
            for obs in observations {
                guard let top = obs.topCandidates(1).first else { continue }
                let s = top.string
                var chars = [Any]()
                if spans {
                    for i in s.indices {
                        if let b = top.boundingBox(for:i..<s.index(after:i)) {
                            chars.append(box(b.topLeft,b.bottomRight))
                        } else {
                            chars.append(NSNull())
                        }
                    }
                }
                lines.append([s, box(obs.topLeft,obs.bottomRight), top.confidence, chars])
            }
            let rec: [String:Any] = [
                "image":url.lastPathComponent, "w":image.width, "h":image.height, "lines":lines,
                "elapsed":Date().timeIntervalSince(started)
            ]
            let data = try JSONSerialization.data(withJSONObject:rec)
            FileHandle.standardOutput.write(data)
            FileHandle.standardOutput.write(Data("\n".utf8))
        }
    }
}

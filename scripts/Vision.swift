// Read one metadata-free PNG from the parent process. Never write the image to disk.
import Foundation
import Vision

let input = FileHandle.standardInput.readDataToEndOfFile()
guard input.starts(with: [137, 80, 78, 71, 13, 10, 26, 10]) else { exit(1) }

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
// Detect script per region so English labels and Chinese error messages can coexist.
if #available(macOS 13, *) {
    request.recognitionLanguages = ["en-US", "zh-Hans"]
    request.automaticallyDetectsLanguage = true
} else {
    request.recognitionLanguages = ["zh-Hans", "en-US"]
}
// Spelling correction can turn model identifiers and units into dictionary words.
request.usesLanguageCorrection = false

do {
    try VNImageRequestHandler(data: input, options: [:]).perform([request])
    for line in request.results ?? [] {
        if let candidate = line.topCandidates(1).first {
            print(candidate.string)
        }
    }
} catch {
    // Do not log potentially sensitive input or system error details.
    exit(2)
}

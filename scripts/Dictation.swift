// On-device only. No microphone access, asset installation or audio files.
import Foundation
import AVFAudio
import Speech

guard #available(macOS 26.0, *), SpeechTranscriber.isAvailable else { exit(2) }
let installed = await SpeechTranscriber.installedLocales
let locales = ["en-US": "en_US", "zh-CN": "zh_CN"]
let choices = locales.compactMapValues { code in
    installed.first { $0.identifier == code || ($0.identifier == "zh_Hans_CN" && code == "zh_CN") }
}
guard CommandLine.arguments.count == 2 else { exit(1) }
let language = CommandLine.arguments[1]
if language == "--languages" {
    print(choices.keys.sorted().joined(separator: " "))
    exit(0)
}
guard let locale = choices[language] else { exit(2) }
let data = FileHandle.standardInput.readDataToEndOfFile()
guard (32_000...960_000).contains(data.count), data.count % 2 == 0,
      let format = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000,
                                 channels: 1, interleaved: false) else { exit(1) }
let transcriber = SpeechTranscriber(locale: locale, preset: .transcription)
let analyzer = SpeechAnalyzer(modules: [transcriber])
let input = AsyncStream<AnalyzerInput> { continuation in
    for start in stride(from: 0, to: data.count, by: 8000) {
        let end = min(start + 8000, data.count)
        let count = AVAudioFrameCount((end - start) / 2)
        guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: count),
              let samples = buffer.int16ChannelData?[0] else { exit(2) }
        buffer.frameLength = count
        data.copyBytes(to: UnsafeMutableBufferPointer(start: samples, count: Int(count)),
                           from: start..<end)
        continuation.yield(AnalyzerInput(buffer: buffer))
    }
    continuation.finish()
}
do {
    let result = Task {
        var text = ""
        for try await segment in transcriber.results {
            text += String(segment.text.characters)
        }
        return text
    }
    let end = try await analyzer.analyzeSequence(input)
    guard let end else { exit(3) }
    try await analyzer.finalizeAndFinish(through: end)
    print(try await result.value)
} catch {
    exit(2)
}

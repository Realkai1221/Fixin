import Foundation
import FoundationModels

@main
struct FixinModel {
    static func fail(_ message: String, code: Int32) -> Never {
        FileHandle.standardError.write(Data((message + "\n").utf8))
        exit(code)
    }

    static func main() async {
        guard #available(macOS 26.0, *) else {
            fail("Requires macOS 26 or later", code: 2)
        }
        let model = SystemLanguageModel.default
        if case .unavailable(let reason) = model.availability {
            fail("On-device model unavailable: \(reason)", code: 2)
        }
        if CommandLine.arguments.dropFirst().first == "--check" {
            print("available")
            return
        }
        let data = FileHandle.standardInput.readDataToEndOfFile()
        guard let prompt = String(data: data, encoding: .utf8),
              !prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            fail("Expected a UTF-8 prompt on stdin", code: 1)
        }
        do {
            let session = LanguageModelSession(model: model)
            let options = GenerationOptions(sampling: .greedy, maximumResponseTokens: 700)
            let response = try await session.respond(to: prompt, options: options)
            print(response.content)
        } catch {
            fail("On-device generation failed: \(error.localizedDescription)", code: 3)
        }
    }
}

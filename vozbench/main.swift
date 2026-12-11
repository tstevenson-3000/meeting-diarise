import Foundation
import Voz

// usage: vozbench OUTDIR REPS audio... -- name=vocabfile|none ...
let a = Array(CommandLine.arguments.dropFirst())
guard a.count >= 4, let sep = a.firstIndex(of: "--"), let reps = Int(a[1]) else {
    print("usage: vozbench OUTDIR REPS audio... -- name=vocabfile|none ..."); exit(2)
}
let outDir = URL(fileURLWithPath: a[0])
let audios = Array(a[2..<sep]), configs = Array(a[(sep+1)...])
func log(_ s: String) { FileHandle.standardError.write(Data((s + "\n").utf8)) }

var t = Date()
log("[load] downloading (first run) and loading Voz")
let voz = try await Voz()
log(String(format: "[load] ready in %.1fs", Date().timeIntervalSince(t)))
_ = try await voz.transcribe(URL(fileURLWithPath: audios[0]))
log("[warm-up] done")

var rows: [[String: Any]] = []
let total = audios.count * configs.count * reps
var n = 0
for audio in audios {
    for cfg in configs {
        let p = cfg.split(separator: "=", maxSplits: 1).map(String.init)
        let vocab: [String] = p[1] == "none" ? [] : try String(contentsOfFile: p[1], encoding: .utf8)
            .split(whereSeparator: \.isNewline).map(String.init)
        let stem = URL(fileURLWithPath: audio).deletingPathExtension().lastPathComponent
        for r in 1...reps {
            n += 1
            t = Date()
            let res = try await voz.transcribe(URL(fileURLWithPath: audio), vocabulary: vocab)
            let wall = Date().timeIntervalSince(t)
            log(String(format: "[%d/%d] %@ %@ rep %d: %.2fs (%.0fx)", n, total, stem, p[0], r, wall, res.duration / wall))
            rows.append(["file": stem, "config": p[0], "rep": r, "wall_s": wall, "audio_s": res.duration, "terms": vocab.count])
            if r == 1 {
                try res.text.write(to: outDir.appendingPathComponent("voz_\(stem)_\(p[0]).txt"), atomically: true, encoding: .utf8)
                let w = res.words.map { ["w": $0.text, "s": $0.start, "e": $0.end] as [String: Any] }
                try JSONSerialization.data(withJSONObject: w).write(to: outDir.appendingPathComponent("voz_\(stem)_\(p[0]).words.json"))
            }
        }
    }
}
try JSONSerialization.data(withJSONObject: rows, options: .prettyPrinted).write(to: outDir.appendingPathComponent("voz_timing.json"))

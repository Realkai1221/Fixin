"""Optional acoustic smoke test. macOS 26, installed US English model, Samantha and Node.
Synthesizes the project's English fixtures, never opens a microphone or sends audio.
"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

from sample_voice import CLEAN, CHALLENGE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fixin.dictation import _run


def main():
    if "en-US" not in _run("--languages").split():
        raise SystemExit("Install a local US English SpeechTranscriber model on macOS 26 first.")
    rows = []
    with TemporaryDirectory(prefix="fixin-speech-") as folder:
        for n, (_, expected, _, prompt) in enumerate(CLEAN + CHALLENGE):
            path = Path(folder) / f"{n}.wav"
            subprocess.run(["/usr/bin/say", "-v", "Samantha", "-o", path, "--file-format=WAVE",
                            "--data-format=LEI16@16000", prompt], check=True, timeout=30)
            with wave.open(str(path)) as audio:
                assert (audio.getframerate(), audio.getsampwidth(), audio.getnchannels()) == (16000, 2, 1)
                data = audio.readframes(audio.getnframes())
            path.unlink()
            assert 32000 <= len(data) <= 960000
            rows.append({"id": n + 1, "text": _run("en-US", data), "expected": expected})
    # Count complete matches of every signed number, prefix and unit following normalization.
    subprocess.run(["node", "--input-type=module", "-e", r"""
import {normalizeSpeech} from './static/voice-measurements.js'
import {readFileSync} from 'node:fs'
const rows=JSON.parse(readFileSync(0, 'utf8')), misses=[]
for (const {id,text,expected} of rows) {
  const actual=normalizeSpeech(text).match(/(?<![.\d])[-+]?\d+(?:\.\d+)? [µmknMG]?(?:Hz|[AV](?:rms|pp)?|Ω|s)(?:\/div)?(?![A-Za-z0-9/])/gu)||[]
  if (JSON.stringify(actual)!==JSON.stringify(expected)) misses.push({id,expected,actual})
}
console.log(JSON.stringify({test:'Synthetic English audio, normalized quantities', total:rows.length,
  transcribed:rows.filter(r=>r.text).length, exact:rows.length-misses.length, misses},null,2))
"""], cwd=ROOT, input=json.dumps(rows).encode(), check=True)


if __name__ == "__main__":
    main()

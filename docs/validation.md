# Fixin · Validation

## Version 0.4.5

The same 50 diagnosis scenarios now pass with the model disabled. All 33 returned
citations match the original catalog entries. We used the previous missed case to
improve recognition of a tenfold voltage discrepancy when a 10X probe is explicitly
present. This is a development regression result and cannot estimate real-world
accuracy. See the [website checks](phase45-checks.md) for review and sharing tests.

## Version 0.4.0

The main risk in these checks was losing a value, sign or unit before diagnosis. **Review every confirmed reading against its original source.** In particular, getting a transcript does not establish that the measurements survived transcription.

### Development results

| Check | Matched | What was compared |
| --- | ---: | --- |
| Apple Vision, clean screens | 188/188 readings · 80/80 screens | All expected numeric fields and units |
| Apple Vision, tilted and blurred screens | 44/46 readings · 18/20 screens | Two frequency units read as `kHZ` instead of `kHz` |
| Tables and logs | 50/50 files | 40 series and 10 logs across five file types |
| Simulated transcript review | 50/50 prompts | Ordered quantities from 25 Chinese and 25 English texts |
| Synthesized English audio | 15/25 prompts | All 25 yielded text. Ten lost or changed at least one expected quantity or yielded an extra one |
| Retrieval and routing, model off | 49/50 scenarios | 24/25 primary guides, 5/5 comparisons, 5/5 follow-ups, 5/5 unsupported cases and 10/10 hazard referrals |

These fixtures were visible during development. The transcript score rose from 47/50 and the primary-guide score from 23/25 after fixes on the same sets. These are regression checks. They cannot establish field accuracy, safe operation or successful repair. The [sample notes](samples.md) describe independent checks on public measurements and screenshots, including a missed minus sign.

- **Screens.** Generated English labels share one layout family. All 100 instrument classes and model codes matched. A complete screen requires the expected parameter set, class and model without extras. The scorer ignores manufacturer, spacing and equivalent representations of minus, micro, probe multiplier and ohm. SI prefix case matters.
- **Files.** The parser chooses its own axes. The check covers count, extrema, mean and sample standard deviation. It checks the FFT peak on 12 series, absence of a spectrum on 28, and slope, intercept and mean deviation on eight calibration files. Numeric tolerance is relative `5e-8` or absolute `1e-10` for displayed results. Logs are scored on code sets and flagged line counts.
- **Speech.** The text check uses simulated recognition events. The audio check uses macOS Samantha and the installed English SpeechTranscriber model. Both compare complete ordered quantities after unit normalization. Neither used a microphone. Chinese audio, lab noise and varied speakers remain untested.
- **Diagnosis.** The questions use prewritten summaries. A correct guide or comparison must cite the expected primary record and preserve its answer. One probe attenuation scenario went to review. All 33 returned source entries matched catalog records, counting repeats. The check covers attribution only. The underlying research needs separate validation. Hazard cases require a stop message and referral without suggestions, procedures or citations.

## Repeat locally

From the repository root, with the Python 3.14 environment and development dependencies installed, run the following commands. The release checks used macOS 26.6 and Node 24.

```sh
SAMPLES="$(mktemp -d)"
.venv/bin/python scripts/samples.py --out "$SAMPLES"
.venv/bin/python scripts/validate_series.py "$SAMPLES"
.venv/bin/python scripts/validate_diagnosis.py
node scripts/validate_voice.mjs "$SAMPLES"
.venv/bin/python -m pytest -q tests/test_validation*.py
```

The following optional checks need local platform support. OCR reports its engine, and exits with status 2 if none is available. The audio check requires macOS 26, a compatible Swift toolchain, Samantha, the installed US English speech model and Node. Results may vary by system.

```sh
.venv/bin/python scripts/validate_ocr.py "$SAMPLES"
.venv/bin/python scripts/validate_dictation.py
```

For a field evaluation, reserve unseen instruments and operators, label signs, units, settings and outcomes independently, and keep ambiguous referrals separate from wrong advice. Recheck outcomes with a lab reviewer before considering the workflows validated.

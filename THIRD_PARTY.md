# Third-party software and models

Vexo is MIT licensed ([LICENSE](LICENSE)). It uses the software and models below. **Nothing here is bundled in the Vexo package: models are
downloaded on first use, to your machine, from their own sources.**

| Component | What it does in Vexo | License | How this was checked |
|---|---|---|---|
| [WeSpeaker](https://github.com/wenet-e2e/wespeaker) `voxceleb_resnet34_LM` speaker model, as converted by [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | the voice check (is it you?) | **CC BY 4.0**, because it was trained on VoxCeleb. WeSpeaker's docs say its VoxCeleb models follow the VoxCeleb data license | read in WeSpeaker's `docs/pretrained.md`, 2026-12-18 |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Python package) | runs the speaker model | Apache-2.0 | package metadata |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and [CTranslate2](https://github.com/OpenNMT/CTranslate2) | speech to text, on your machine | MIT | package metadata |
| Whisper `small.en` / `base.en` weights ([OpenAI Whisper](https://github.com/openai/whisper), converted by Systran) | the speech model | MIT (the Whisper repository is MIT; OpenAI's README says the weights are MIT too) | repository license read from GitHub, 2026-12-18; the README statement about the weights was not re-read |
| [Silero VAD](https://github.com/snakers4/silero-vad) (shipped inside faster-whisper) | detects when you are speaking | MIT | repository license read from GitHub, 2026-12-18 |
| [onnxruntime](https://github.com/microsoft/onnxruntime), [NumPy](https://numpy.org), [mcp](https://github.com/modelcontextprotocol/python-sdk) | runtime and tool protocol | MIT / BSD / MIT | package metadata |

The AI you choose (Claude, Gemini, OpenAI, a local model ...) has its own terms. Vexo does not bundle or resell any of them. Vexo is not made by or
connected to Anthropic, OpenAI, Google or GitHub.

If a license above is wrong or has changed, please open an issue.

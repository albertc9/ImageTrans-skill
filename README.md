# ImageTrans Skill

A Codex skill for translating Chinese text in graphics into readable English PNGs. Codex handles translation and visual review; the locally installed ImageTrans application handles OCR, text removal, typesetting, and rendering.

## Requirements

- macOS
- [ImageTrans](https://www.basiccat.org/imagetrans/) installed locally
- Codex with skill support

## Installation

Ask Codex:

> Install the skill from https://github.com/albertc9/ImageTrans-skill/tree/main/imagetrans-translation

Start a new Codex task after installation so the skill is discovered.

## Usage

Attach an image or provide an image-directory path, then ask Codex to translate the Chinese graphic into English. Finished PNGs are written to `~/Downloads/` with collision-safe names.

The workflow uses ImageTrans for OCR and rendering, while Codex supplies the translation. ImageTrans machine-translation backends are not used.

## Validation

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

## License

[MIT](LICENSE)

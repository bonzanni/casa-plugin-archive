<!-- Source: github.com/bonzanni/casa-plugin-google-drive @ 466aecb (server/) -->
# Vendored modules

These files are verbatim copies. Never edit them here; update them by copying
the new upstream version and recording its commit and sha256 below.

| File | Upstream path | Commit | sha256 |
|---|---|---|---|
| `casa_handoff.py` | `casa-plugin-google-drive/server/casa_handoff.py` | `466aecb` (last changed in `39d9044`) | `2e33208dc382b37f71982d5e856cad89927be2529f327c7956df6ba8dd75c519` |

# Vendored dependencies

`server/vendor/` holds `mcp==2.3.0`, `PyMuPDF==1.28.2` and `PyYAML==6.0.5`
with their dependencies (cp311 / abi3, manylinux x86_64 wheels that run on a
manylinux_2_28 host), installed by `scripts/vendor.sh` from
`requirements.txt`. Only those three are pinned; the rest resolve from them,
and the resolved set imports as is (no extra pins, no local patches):

annotated-types 0.8.0, anyio 4.16.0, attrs 26.1.0, cffi 2.1.1, click 8.5.1,
cryptography 51.0.1, h11 0.16.0, httpcore2 2.18.1, httpx2 2.18.1, idna 3.22,
jsonschema 4.26.0, jsonschema-specifications 2025.9.1, mcp-types 2.3.0,
opentelemetry-api 1.46.1, pycparser 3.12, pydantic 2.14.4, pydantic-core
2.50.5, pyjwt 2.15.1, python-multipart 0.0.34, referencing 0.37.0, rpds-py
2026.9.1, sse-starlette 4.0.1, starlette 1.10.0, truststore 0.10.5,
typing-extensions 4.16.0, typing-inspection 0.4.5, uvicorn 0.57.0.

`vendor.sh` also passes the `manylinux_2_17` / `manylinux2014` platform tags:
pip does not count older manylinux wheels as compatible with an explicit
`--platform`, and `rpds-py` ships only `manylinux_2_17` wheels.

Two things `vendor.sh` removes from what pip installs:

- `vendor/bin/`: console scripts, unused, whose shebangs name the build machine.
- `vendor/pymupdf-1.28.2.dist-info/README.md`: PyMuPDF's project page, which is
  HTML inside Markdown. Casa scans every `*.md` in a plugin's tree before it
  installs the plugin as a specialist's dependency, and refuses the plugin when
  one holds an HTML tag or template syntax. Nothing reads the file, and
  PyMuPDF's licence text is `COPYING` in the same folder, which stays. The
  folder's `RECORD` still lists the README. No other `*.md` under `vendor/`
  trips the scan (five licence files, checked by `tests/test_markers.py`).

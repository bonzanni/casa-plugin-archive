#!/usr/bin/env bash
# Rebuild server/vendor from server/requirements.txt: CPython 3.11,
# manylinux_2_28 x86_64 wheels only. Run from anywhere inside the repository.
# pip does not count older manylinux tags as compatible with an explicit
# --platform, so the older tags a manylinux_2_28 host also runs are listed too
# (rpds-py, a jsonschema dependency of mcp, ships only manylinux_2_17 wheels).
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
cd "$root"
rm -rf server/vendor
mkdir server/vendor
python3.11 -m pip install --target server/vendor \
  --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 \
  --platform manylinux2014_x86_64 --python-version 3.11 --only-binary=:all: \
  -r server/requirements.txt
# Console scripts are not used, and their shebangs name this machine's python.
rm -rf server/vendor/bin
# PyMuPDF's README is HTML inside Markdown. Casa refuses to install a plugin as
# a specialist's dependency when any *.md in its tree holds an HTML tag
# (tests/test_markers.py). The licence text is COPYING, which stays.
rm -f server/vendor/pymupdf-*.dist-info/README.md

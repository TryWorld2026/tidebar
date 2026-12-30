#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tidebar contributors
"""Pack Smooth's 16 language tables into embedded Blood data and res/lang/.

Default source: `<repo>/res/lang/*.txt` (self-contained, no checkout-specific path
needed). Passing `--lang-dir DIR` refreshes `res/lang/` from Smooth's
`crates/core/src/lang/*.txt` first, then packs from `res/lang/`.
Upstream origin: Smooth crates/core/src/lang/*.txt and crates/core/build.rs
(commit 1f8b2cc07c88b0a524974bae6487ce537c1d9786, https://github.com/fursonek/smooth).
Original authors: fursonek and contributors. Smooth and these derived tables are
licensed under GPL-3.0-only.

The packing format mirrors Smooth `core/build.rs` (sorted .txt filenames,
first-seen unique English keys, trimmed values aligned to `keys`, `<code>.head`
from leading `@` lines). Streams use raw DEFLATE level 9 so Tidebar can decode
them in pure Blood with `std.compress.deflate.inflate_raw`.
"""

from __future__ import annotations

import argparse
import shutil
import zlib
from pathlib import Path

# Same order as Smooth core/src/i18n.rs `languages!(...)`.
LOCALES = (
    "en", "cs", "de", "es", "fr", "it", "hu", "pl",
    "pt", "vi", "tr", "ru", "ja", "zh-cn", "zh-tw", "ko",
)

def raw_deflate(data: bytes, level: int = 9) -> bytes:
    obj = zlib.compressobj(level, zlib.DEFLATED, -15)
    return obj.compress(data) + obj.flush()


def parse_texts(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        if line.startswith("@") or " = " not in line:
            continue
        key, value = line.split(" = ", 1)
        out.append((key, value))
    return out


def head_text(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        if not line.startswith("@"):
            break
        lines.append(line)
    return "\n".join(lines)


def blood_escape(value: str) -> str:
    out = []
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "$":
            out.append("\\$")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20:
            out.append(f"\\u{{{ord(ch):x}}}")
        else:
            out.append(ch)
    return "".join(out)


def emit_hex_fn(fn_name: str, data: bytes, public: bool = False) -> str:
    hexed = data.hex()
    vis = "pub " if public else "priv "
    lines = [f"{vis}fn {fn_name}() -> str {{", '    let s = ""']
    chunk = 4096
    for i in range(0, len(hexed), chunk):
        lines.append(f'    s.push("{hexed[i:i + chunk]}")')
    lines.append("    s")
    lines.append("}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang-dir", type=Path, default=None,
                        help="Optional upstream Smooth core/src/lang directory to refresh res/lang/ from")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="Tidebar repository root")
    args = parser.parse_args()
    repo: Path = args.repo
    res_lang = repo / "res" / "lang"
    if args.lang_dir is not None:
        src_dir = args.lang_dir.resolve()
        res_lang_resolved = res_lang.resolve()
        res_lang.mkdir(parents=True, exist_ok=True)
        if src_dir != res_lang_resolved:
            for code in LOCALES:
                shutil.copyfile(src_dir / f"{code}.txt", res_lang / f"{code}.txt")

    # Pack from the repository's own res/lang so builds and reproductions never
    # depend on a local upstream checkout path.
    src_dir = res_lang

    # Mirror Smooth core/build.rs: sort by file name and collect unique keys in first-seen order.
    txt_files = sorted(src_dir.glob("*.txt"), key=lambda p: p.name)
    file_texts = [(p.stem, p.read_text(encoding="utf-8")) for p in txt_files]
    keys: list[str] = []
    seen: set[str] = set()
    for _, content in file_texts:
        for key, _ in parse_texts(content):
            if key not in seen:
                seen.add(key)
                keys.append(key)
    keys_text = "\n".join(keys)
    keys_bytes = keys_text.encode("utf-8")
    keys_packed = raw_deflate(keys_bytes)

    heads: dict[str, str] = {}
    texts_packed: dict[str, bytes] = {}
    texts_sizes: dict[str, int] = {}
    for code in LOCALES:
        content = (src_dir / f"{code}.txt").read_text(encoding="utf-8")
        head = head_text(content)
        if "$" in head:
            raise ValueError(f"unexpected $ in {code} head")
        heads[code] = head
        own = dict(parse_texts(content))
        lines = [own.get(k, "").strip() for k in keys]
        raw = "\n".join(lines).encode("utf-8") if own else b""
        texts_sizes[code] = len(raw)
        texts_packed[code] = raw_deflate(raw) if own else b""

    out_lines = [
        "// SPDX-License-Identifier: GPL-3.0-only",
        "// Embedded Smooth language tables (`crates/core/src/lang/*.txt`) packed following",
        "// Smooth `core/build.rs` and `core/src/i18n.rs` at upstream commit",
        "// 1f8b2cc07c88b0a524974bae6487ce537c1d9786 (https://github.com/fursonek/smooth).",
        "// Original authors: fursonek and contributors. Upstream and this file are GPL-3.0-only.",
        "// Generated by tools/pack_languages.py — do not edit by hand.",
        "namespace tidebar.i18n",
        "",
        f"pub const PACKED_KEY_COUNT: u64 = {len(keys)}",
        "",
        emit_hex_fn("packed_keys_hex", keys_packed, public=True),
        "",
        f"pub fn packed_keys_size() -> u64 {{ {len(keys_bytes)} }}",
        "",
        "pub fn locale_head(idx: u8) -> str {",
        "    match idx {",
    ]
    for i, code in enumerate(LOCALES):
        out_lines.append(f'        {i} => "{blood_escape(heads[code])}"')
    out_lines += [
        '        _ => ""',
        "    }",
        "}",
        "",
        f"pub fn locale_texts_size(idx: u8) -> u64 {{",
        "    match idx {",
    ]
    for i, code in enumerate(LOCALES):
        if texts_sizes[code]:
            out_lines.append(f"        {i} => {texts_sizes[code]}")
    out_lines += [
        "        _ => 0",
        "    }",
        "}",
        "",
    ]
    for i, code in enumerate(LOCALES):
        if texts_packed[code]:
            out_lines.append(emit_hex_fn(f"packed_texts_hex_{i}", texts_packed[code]))
            out_lines.append("")
    out_lines += [
        "pub fn packed_texts_hex(idx: u8) -> str {",
        "    match idx {",
    ]
    for i, code in enumerate(LOCALES):
        if texts_packed[code]:
            out_lines.append(f"        {i} => packed_texts_hex_{i}()")
    out_lines += [
        '        _ => ""',
        "    }",
        "}",
        "",
    ]
    out_path = repo / "src" / "i18n_data.blood"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out_lines), encoding="utf-8", newline="\n")
    action = "refreshed and packed" if args.lang_dir is not None else "packed from res/lang"
    print(f"{action}: {len(keys)} keys -> {out_path} ({out_path.stat().st_size} bytes); {len(LOCALES)} .txt files in {res_lang}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

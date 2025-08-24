#!/usr/bin/env python

import argparse
import csv
import json
import re
import sys


def parse_range(expr: str) -> list[int]:
    """Parse a range expression like 'U+F000-U+F0FF' or '61440-61695' into a list of codepoints"""
    if "-" in expr:
        parts = expr.split("-", 1)
        start = parse_single_code(parts[0])
        end = parse_single_code(parts[1])
        return list(range(start, end + 1))
    else:
        return [parse_single_code(expr)]


def parse_single_code(expr: str) -> int:
    """Parse a single codepoint expression like '61572', 'U+F084', or '0xF084'"""
    expr = expr.strip().upper()
    if expr.startswith("U+"):
        return int(expr[2:], 16)
    elif expr.startswith("0X"):
        return int(expr[2:], 16)
    else:
        return int(expr)


def to_utf8_escape(codepoint: int) -> str:
    """Converts a character code to a string like \\xEF\\x82\\xA4"""
    char = chr(codepoint)
    utf8_bytes = char.encode("utf-8")
    return "".join(f"\\x{b:02X}" for b in utf8_bytes)


def from_utf8_escape(escape_str: str) -> int:
    """Converts an escape sequence like '\xef\x82\xa4' to a Unicode code point."""
    # Normalize input: remove spaces and non-hex characters
    clean_str = re.sub(r"[^0-9A-Fa-f]", "", escape_str.upper())
    if not clean_str:
        raise ValueError("Empty hex string")

    # Convert to bytes
    byte_values = bytes.fromhex(clean_str)

    # Decode to character and get code point
    char = byte_values.decode("utf-8")
    return ord(char)


def save_output(data: str, out_file: str):
    """Saves a string to a file."""
    with open(out_file, "w", encoding="utf-8", newline="") as f:
        f.write(data)


def main():
    parser = argparse.ArgumentParser(
        description="Converts between Unicode code points (decimal, U+hex, or ranges) "
        "and UTF-8 escape sequences."
    )
    parser.add_argument(
        "codes",
        nargs="+",
        help="Input values. In normal mode: character codes (e.g., 61572, U+F084, U+F000-U+F0FF). "
        "In reverse mode: UTF-8 escape sequences (e.g., '\\xEF\\x82\\xA4' or 'EF82A4').",
    )
    parser.add_argument(
        "--reverse",
        "-r",
        action="store_true",
        help="Reverse mode: convert UTF-8 escape sequences to Unicode code points.",
    )
    parser.add_argument(
        "--c-string",
        action="store_true",
        help='Output as a C string (e.g., "\\xEF\\x82\\xA4").',
    )
    parser.add_argument(
        "--table",
        action="store_true",
        help="Output as a ready-to-use C string array.",
    )
    parser.add_argument(
        "--table-name",
        default="icons",
        help="Array name for --table (default: 'icons').",
    )
    parser.add_argument(
        "--hex",
        action="store_true",
        help="Show Unicode code in hex (e.g., 0xF084).",
    )
    parser.add_argument(
        "--char",
        action="store_true",
        help="Include the actual character (if displayable).",
    )
    parser.add_argument("--json", action="store_true", help="Output in JSON format.")
    parser.add_argument("--csv", action="store_true", help="Output in CSV format.")
    parser.add_argument(
        "--fields",
        type=str,
        help="Comma-separated list of fields to output (e.g., unicode,escape,char). "
        "Available: codepoint,hex,unicode,escape,c_string,char",
    )
    parser.add_argument(
        "--out",
        metavar="FILE",
        help="Save output to file. Format determined by extension (.json, .csv, .c, .txt).",
    )
    args = parser.parse_args()

    results = []

    if args.reverse:
        # Reverse mode: convert escape sequences to code points
        for expr in args.codes:
            try:
                codepoint = from_utf8_escape(expr)
                entry = {
                    "codepoint": codepoint,
                    "hex": f"0x{codepoint:04X}",
                    "unicode": f"U+{codepoint:04X}",
                    "escape": to_utf8_escape(codepoint),
                    "c_string": f'"{to_utf8_escape(codepoint)}"',
                    "char": chr(codepoint) if args.char else "",
                }
                results.append(entry)
            except Exception as e:
                print(f"Error processing '{expr}': {e}", file=sys.stderr)
    else:
        # Normal mode: convert code points to escape sequences
        for expr in args.codes:
            try:
                for codepoint in parse_range(expr):
                    result = to_utf8_escape(codepoint)
                    entry = {
                        "codepoint": codepoint,
                        "hex": f"0x{codepoint:04X}",
                        "unicode": f"U+{codepoint:04X}",
                        "escape": result,
                        "c_string": f'"{result}"',
                        "char": chr(codepoint) if args.char else "",
                    }
                    results.append(entry)
            except ValueError:
                print(f"Error: cannot parse '{expr}'", file=sys.stderr)

    # Field selection
    selected_fields = None
    if args.fields:
        selected_fields = [f.strip() for f in args.fields.split(",")]

    output = ""
    # JSON output
    if args.json or (args.out and args.out.lower().endswith(".json")):
        if selected_fields:
            filtered = [{f: r[f] for f in selected_fields if f in r} for r in results]
            output = json.dumps(filtered, ensure_ascii=False, indent=2)
        else:
            output = json.dumps(results, ensure_ascii=False, indent=2)

    # CSV output
    elif args.csv or (args.out and args.out.lower().endswith(".csv")):
        from io import StringIO

        buf = StringIO()
        fields = (
            selected_fields
            if selected_fields
            else ["codepoint", "hex", "unicode", "escape", "c_string", "char"]
        )
        writer = csv.DictWriter(
            buf, fieldnames=fields, delimiter=";", quoting=csv.QUOTE_MINIMAL
        )
        writer.writeheader()
        for r in results:
            writer.writerow({f: r.get(f, "") for f in fields})
        output = buf.getvalue()

    # C array
    elif args.table or (args.out and args.out.lower().endswith(".c")):
        lines = [f"const char *{args.table_name}[] = {{"]
        for r in results:
            comment = (
                f"/* {r['hex']}"
                + (f" {r['char']}" if args.char and r["char"] else "")
                + " */"
            )
            lines.append(f'    {comment} "{r["escape"]}",')
        lines.append("};")
        output = "\n".join(lines)

    # Plain text
    else:
        fields = (
            selected_fields
            if selected_fields
            else (
                ["unicode", "escape"] if not args.c_string else ["unicode", "c_string"]
            )
        )
        lines = []
        for r in results:
            row = " ".join(str(r[f]) for f in fields if f in r)
            lines.append(row)
        output = "\n".join(lines)

    # Write to file or stdout
    if args.out:
        save_output(output, args.out)
    else:
        print(output)


if __name__ == "__main__":
    main()

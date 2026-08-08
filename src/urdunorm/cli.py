"""Command line interface.

The contract from the project plan is::

    urdunorm --mode eval < in.txt > out.txt

Everything else is a convenience on top of that. JSONL support is here because
every manifest and hypothesis file in the ASR pipeline is JSONL, and shelling out
per line would be absurd.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from typing import IO

from . import __version__
from .modes import MODES, Protocol, apply_protocol, get_protocol
from .segment import default_repairer


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="urdunorm",
        description=(
            "Normalize Urdu text under an explicit protocol. "
            "Reads stdin and writes stdout unless told otherwise."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  urdunorm --mode eval < ref.txt > ref.norm.txt\n"
            "  urdunorm --mode lums-compat --jsonl-field text < hyp.jsonl\n"
            "  echo 'کیلئے' | urdunorm --explain\n"
        ),
    )
    parser.add_argument(
        "--mode",
        default="eval",
        choices=MODES,
        help="normalization protocol (default: eval)",
    )
    parser.add_argument(
        "-i",
        "--input",
        default="-",
        help="input file, or - for stdin (default: -)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="-",
        help="output file, or - for stdout (default: -)",
    )
    parser.add_argument(
        "--jsonl-field",
        metavar="FIELD",
        help=(
            "treat input as JSONL and normalize only this field, leaving every "
            "other field untouched"
        ),
    )
    parser.add_argument(
        "--numbers-to-words",
        action="store_true",
        help=(
            "spell digit runs out in Urdu. EXPERIMENTAL: the number tables have "
            "not been reviewed by a native speaker"
        ),
    )
    parser.add_argument(
        "--no-space-repair",
        action="store_true",
        help="disable the space-repair lexicon, for ablations",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="report which space-repair rules fire, to stderr, instead of normalizing",
    )
    parser.add_argument(
        "--show-protocol",
        action="store_true",
        help="print the resolved protocol as JSON and exit",
    )
    parser.add_argument(
        "--version", action="version", version=f"urdunorm {__version__}"
    )
    return parser


def _resolve_protocol(args: argparse.Namespace) -> Protocol:
    protocol = get_protocol(args.mode)
    overrides: dict[str, object] = {}
    if args.numbers_to_words:
        overrides["numbers_to_words"] = True
    if args.no_space_repair:
        overrides["repair_spaces"] = False
    return protocol.with_(**overrides) if overrides else protocol


def _open_input(path: str) -> IO[str]:
    if path == "-":
        return sys.stdin
    return open(path, encoding="utf-8")


def _open_output(path: str) -> IO[str]:
    if path == "-":
        return sys.stdout
    return open(path, "w", encoding="utf-8")


def _iter_normalized(
    lines: Iterator[str], protocol: Protocol, jsonl_field: str | None
) -> Iterator[str]:
    if jsonl_field is None:
        for line in lines:
            yield apply_protocol(line.rstrip("\n"), protocol)
        return
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            record = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"line {lineno}: not valid JSON: {exc}") from exc
        if not isinstance(record, dict):
            raise SystemExit(f"line {lineno}: expected a JSON object")
        if jsonl_field not in record:
            raise SystemExit(
                f"line {lineno}: field {jsonl_field!r} missing. "
                f"present: {sorted(record)}"
            )
        value = record[jsonl_field]
        if not isinstance(value, str):
            raise SystemExit(
                f"line {lineno}: field {jsonl_field!r} is "
                f"{type(value).__name__}, expected a string"
            )
        record[jsonl_field] = apply_protocol(value, protocol)
        yield json.dumps(record, ensure_ascii=False)


def main(argv: list[str] | None = None) -> int:
    """Run the CLI.

    Args:
        argv: Argument list, defaulting to ``sys.argv[1:]``.

    Returns:
        Process exit status.
    """
    args = _build_parser().parse_args(argv)
    protocol = _resolve_protocol(args)

    if args.show_protocol:
        print(json.dumps(protocol.__dict__, ensure_ascii=False, indent=2))
        return 0

    stream_in = _open_input(args.input)
    try:
        if args.explain:
            repairer = default_repairer()
            total = 0
            for line in stream_in:
                for variant, canonical, category in repairer.explain(
                    apply_protocol(
                        line.rstrip("\n"), protocol.with_(repair_spaces=False)
                    )
                ):
                    total += 1
                    print(f"{category}\t{variant}\t->\t{canonical}", file=sys.stderr)
            print(f"{total} rules fired", file=sys.stderr)
            return 0

        stream_out = _open_output(args.output)
        try:
            for out_line in _iter_normalized(
                iter(stream_in), protocol, args.jsonl_field
            ):
                stream_out.write(out_line + "\n")
        finally:
            if stream_out is not sys.stdout:
                stream_out.close()
    finally:
        if stream_in is not sys.stdin:
            stream_in.close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

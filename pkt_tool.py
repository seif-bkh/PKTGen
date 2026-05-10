#!/usr/bin/env python3
"""
Thin CLI over vendor/Unpacket decode/encode, plus XML<->JSON/YAML helpers.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
UNPACKET_DIR = REPO_ROOT / "vendor" / "unpacket"
UNPACKET_PY = UNPACKET_DIR / "unpacket.py"
REPACKET_PY = UNPACKET_DIR / "repacket.py"


def _invoke_vendor(script: Path, argv: list[str]) -> int:
    if not UNPACKET_DIR.is_dir():
        sys.stderr.write(
            f"missing submodule: {UNPACKET_DIR} (git submodule update --init)\n"
        )
        return 2
    env = os.environ.copy()
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    cmd = [sys.executable, str(script), *argv]
    r = subprocess.run(cmd, cwd=UNPACKET_DIR, env=env)
    return r.returncode


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Packet Tracer pkt <-> xml (via Unpacket); xml <-> json/yaml "
            "(PT lossless tree). Delegates: arch-to-pkt (see arch_spec_to_pkt.py); "
            "esprit-to-pkt (see esprit_to_pkt.py)."
        )
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("decode", help="Decrypt .pkt to UTF-8 .xml")
    d.add_argument("pkt", type=Path)
    d.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="Output XML path",
    )

    e = sub.add_parser("encode", help="Encrypt .xml back to .pkt")
    e.add_argument("xml", type=Path)
    e.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="Output .pkt path",
    )

    j = sub.add_parser("xml-to-json", help="Convert decrypted XML to lossless JSON tree")
    j.add_argument("xml", type=Path)
    j.add_argument("-o", "--output", type=Path, required=True, help="Output .json path")

    x = sub.add_parser("json-to-xml", help="Rebuild XML from JSON tree (for repacking)")
    x.add_argument("json", type=Path)
    x.add_argument("-o", "--output", type=Path, required=True, help="Output .xml path")
    x.add_argument(
        "--no-indent",
        action="store_true",
        help="Skip pretty-printing (avoids extra whitespace text/tail nodes)",
    )

    yx = sub.add_parser(
        "yaml-to-xml",
        help="Rebuild XML from YAML tree (same schema as JSON; needs PyYAML)",
    )
    yx.add_argument("yaml", type=Path)
    yx.add_argument("-o", "--output", type=Path, required=True, help="Output .xml path")
    yx.add_argument(
        "--no-indent",
        action="store_true",
        help="Skip pretty-printing (avoids extra whitespace text/tail nodes)",
    )

    xy = sub.add_parser(
        "xml-to-yaml",
        help="Convert decrypted XML to YAML tree (needs PyYAML)",
    )
    xy.add_argument("xml", type=Path)
    xy.add_argument("-o", "--output", type=Path, required=True, help="Output .yaml path")

    yp = sub.add_parser(
        "yaml-to-pkt",
        help="YAML tree -> temp XML -> .pkt (needs PyYAML)",
    )
    yp.add_argument("yaml", type=Path)
    yp.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="Output .pkt path",
    )
    yp.add_argument(
        "--no-indent",
        action="store_true",
        help="Skip pretty-printing on the temporary XML (smaller, no indent whitespace)",
    )

    args = parser.parse_args()

    if args.cmd == "decode":
        sys.exit(
            _invoke_vendor(
                UNPACKET_PY,
                [str(args.pkt.resolve()), "-o", str(args.output.resolve())],
            )
        )

    if args.cmd == "encode":
        sys.exit(
            _invoke_vendor(
                REPACKET_PY,
                [str(args.xml.resolve()), "-o", str(args.output.resolve())],
            )
        )

    sys.path.insert(0, str(REPO_ROOT))
    from tools.xml_lossless import (
        json_file_to_xml_file,
        xml_file_to_json_file,
        xml_file_to_yaml_file,
        yaml_file_to_xml_file,
    )

    if args.cmd == "xml-to-json":
        xml_file_to_json_file(str(args.xml.resolve()), str(args.output.resolve()))
        return

    if args.cmd == "json-to-xml":
        json_file_to_xml_file(
            str(args.json.resolve()),
            str(args.output.resolve()),
            indent=not getattr(args, "no_indent", False),
        )
        return

    if args.cmd == "yaml-to-xml":
        try:
            yaml_file_to_xml_file(
                str(args.yaml.resolve()),
                str(args.output.resolve()),
                indent=not getattr(args, "no_indent", False),
            )
        except ImportError as err:
            sys.stderr.write(f"{err}\n")
            sys.exit(2)
        return

    if args.cmd == "xml-to-yaml":
        try:
            xml_file_to_yaml_file(str(args.xml.resolve()), str(args.output.resolve()))
        except ImportError as err:
            sys.stderr.write(f"{err}\n")
            sys.exit(2)
        return

    if args.cmd == "yaml-to-pkt":
        try:
            with tempfile.TemporaryDirectory() as td:
                tmp_xml = Path(td) / "_from_yaml.xml"
                yaml_file_to_xml_file(
                    str(args.yaml.resolve()),
                    str(tmp_xml),
                    indent=not getattr(args, "no_indent", False),
                )
                rc = _invoke_vendor(
                    REPACKET_PY,
                    [str(tmp_xml.resolve()), "-o", str(args.output.resolve())],
                )
                sys.exit(rc)
        except ImportError as err:
            sys.stderr.write(f"{err}\n")
            sys.exit(2)


def _delegate_arch_to_pkt_argv() -> bool:
    if len(sys.argv) >= 2 and sys.argv[1] == "arch-to-pkt":
        rr = str(REPO_ROOT)
        if rr not in sys.path:
            sys.path.insert(0, rr)
        try:
            from tools.arch_spec_to_pkt import main as arch_main
        except ImportError:
            sys.stderr.write("Missing arch_spec_to_pkt companion module.\n")
            sys.exit(2)
        sys.argv[:] = [sys.argv[0], *sys.argv[2:]]
        arch_main()
        return True
    return False


def _delegate_esprit_to_pkt_argv() -> bool:
    if len(sys.argv) >= 2 and sys.argv[1] == "esprit-to-pkt":
        rr = str(REPO_ROOT)
        if rr not in sys.path:
            sys.path.insert(0, rr)
        try:
            from tools.esprit_to_pkt import main as esprit_main
        except ImportError:
            sys.stderr.write("Missing tools/esprit_to_pkt companion module.\n")
            sys.exit(2)
        sys.argv[:] = [sys.argv[0], *sys.argv[2:]]
        esprit_main()
        return True
    return False


if __name__ == "__main__":
    if _delegate_arch_to_pkt_argv():
        sys.exit(0)
    if _delegate_esprit_to_pkt_argv():
        sys.exit(0)
    main()

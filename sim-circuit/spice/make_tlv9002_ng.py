#!/usr/bin/env python3
"""Make TLV9002_ng.lib (the ngspice copy of TI's TLV9002 macro-model) from TI's file.

TI's model is not redistributed here. Download the TLV9002 PSpice model from
TI's TLV9002 product page (Design & development > Design tools & simulation >
PSpice model; the Rev C zip is TI literature number SBOMAL2), extract
TLV9002.lib, then:

    python3 make_tlv9002_ng.py path/to/TLV9002.lib      # writes ./TLV9002_ng.lib

ngspice lacks the PSpice R_NOISELESS model (t_abs is unsupported), so each
`R_NOISELESS <value>` becomes `<value> noisy=0`. Nothing else changes.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def convert(text):
    out = ["* ngspice copy of TI TLV9002 Rev C model: R_NOISELESS resistors -> noisy=0 (t_abs unsupported)"]
    n = 0
    for line in text.replace("\r\n", "\n").split("\n"):
        new, k = (line, 0) if line.lstrip().lower().startswith(".model") else re.subn(r"\bR_NOISELESS\s+(\S+)\s*$", r"\1 noisy=0", line)
        n += k
        out.append(new)
    return "\n".join(out), n


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    text, n = convert(Path(sys.argv[1]).read_text(errors="replace"))
    if n == 0:
        sys.exit("no R_NOISELESS resistors found: is this TI's TLV9002.lib?")
    (HERE / "TLV9002_ng.lib").write_text(text)
    print(f"wrote {HERE / 'TLV9002_ng.lib'} ({n} resistors converted)")


if __name__ == "__main__":
    main()

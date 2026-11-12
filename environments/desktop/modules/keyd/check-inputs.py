"""Compare keyd output with ordinary key input using an upstream keyd checkout.

Run in the devcontainer: python3 check-inputs.py /tmp/keyd
The checkout is only compiled; no daemon is started or configuration installed.
"""

import itertools
from pathlib import Path
import re
import subprocess
import sys
import tempfile


root = Path(sys.argv[1]).resolve()
config = Path(__file__).resolve().parent / "files/default.conf"
with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    # Reuse upstream's parser and keyboard engine, recording their output events.
    source = (root / "t/test-io.c").read_text()
    source = source.replace(
        "output[noutput].code = code;",
        'printf("EVENT %u %u\\n", code, pressed);\n\toutput[noutput].code = code;',
    )
    source = source.replace(
        "if (cmp_events(output, noutput, expected, nexpected))", "if (0)"
    )
    source = source.replace('"../src/keyd.h"', '"keyd.h"')
    runner = work / "runner.c"
    runner.write_text(source)
    binary = work / "runner"
    subprocess.run(
        [
            "cc", '-DDATA_DIR=""', "-iquote", str(root / "src"),
            "-o", str(binary), str(runner),
            *[str(root / "src" / (name + ".c")) for name in (
                "keyboard", "string", "macro", "config", "log", "ini", "keys", "unicode"
            )],
        ],
        check=True,
    )
    identity = work / "identity.conf"
    identity.write_text("[ids]\n*\n[main]\n")

    def events(configuration, sequence):
        fixture = work / "case.t"
        fixture.write_text(
            "\n".join(f"{key} {action}" for key, action in sequence) + "\n\n"
        )
        result = subprocess.run(
            [str(binary), str(configuration), str(fixture)],
            capture_output=True, text=True, check=True,
        )
        if result.stderr:
            raise AssertionError(result.stderr)
        return re.findall(r"EVENT (\d+) (\d+)", result.stdout)

    count = 0

    def check(actual, expected, label):
        global count
        observed = events(config, actual)
        wanted = events(identity, expected)
        if observed != wanted:
            raise AssertionError((label, observed, wanted))
        count += 1

    for modifiers in (
        [], ["leftshift"], ["leftcontrol"], ["leftcontrol", "leftshift"],
        ["leftalt"], ["rightalt"], ["leftmeta"], ["rightcontrol"],
        ["rightshift"], ["rightmeta"], ["leftalt", "leftshift"],
        ["leftcontrol", "leftalt", "leftshift"],
    ):
        for key, arrow in zip("hjkl", ("left", "down", "up", "right")):
            for order in itertools.permutations(["henkan", *modifiers]):
                down = [(k, "down") for k in order]
                up = [(k, "up") for k in reversed(order)]
                check(
                    down + [(key, "down"), (key, "up")] + up,
                    [e for e in down if e[0] != "henkan"]
                    + [(arrow, "down"), (arrow, "up")]
                    + [e for e in up if e[0] != "henkan"],
                    ("navigation", order, key),
                )
        for navigation in ([], ["henkan"]):
            for order in itertools.permutations([*navigation, *modifiers]):
                down = [(k, "down") for k in order]
                up = [(k, "up") for k in reversed(order)]
                output = ["q"] if modifiers or navigation else list("ltu")
                check(
                    down + [("q", "down"), ("q", "up")] + up,
                    [e for e in down if e[0] != "henkan"]
                    + [(k, action) for k in output for action in ("down", "up")]
                    + [e for e in up if e[0] != "henkan"],
                    ("q", order),
                )
    check(
        [("henkan", "down"), ("henkan", "up")],
        [("henkan", "down"), ("henkan", "up")],
        "Henkan tap",
    )
    print(f"PASS: {count} input sequences")

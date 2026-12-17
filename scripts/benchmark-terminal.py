#!/usr/bin/env python3

# リポジトリのルートでウォームアップ 5 回、本計測 30 回。

import argparse
import errno
import json
import os
import pty
import select
import shlex
import signal
import socket
import statistics
import subprocess
import tempfile
import time
from pathlib import Path


def wait_for_output(fd, marker, start):
    deadline = start + 10
    output = b""
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise RuntimeError(f"Timed out waiting for {marker!r}")
        try:
            chunk = os.read(fd, 4096)
        except OSError as error:
            if error.errno != errno.EIO:
                raise
            chunk = b""
        if not chunk:
            raise RuntimeError(f"Process exited before emitting {marker!r}")
        output += chunk
        if marker in output:
            return (time.monotonic() - start) * 1000
        output = output[-len(marker):]


def zsh_startup(env, *flags):
    start = time.monotonic()
    subprocess.run(
        ["zsh", *flags, "-ic", ":"],
        env=env,
        stdout=subprocess.DEVNULL,
        check=True,
        timeout=10,
    )
    return (time.monotonic() - start) * 1000


def zsh_prompt(env):
    start = time.monotonic()
    pid, fd = pty.fork()
    if pid == 0:
        os.execvpe("zsh", ["zsh", "-i"], env)
    try:
        # ZLE enables bracketed paste after writing the first prompt.
        return wait_for_output(fd, b"\x1b[?2004h", start)
    finally:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        os.close(fd)


def kitty_child(config):
    with tempfile.TemporaryDirectory() as directory:
        ready = Path(directory) / "ready"
        os.mkfifo(ready)
        fd = os.open(ready, os.O_RDWR | os.O_NONBLOCK)
        try:
            command = ["kitty"]
            if config is not None:
                command += ["--config", config]
            command += ["sh", "-c", 'printf READY > "$1"; read -r _', "sh", str(ready)]
            start = time.monotonic()
            with subprocess.Popen(command) as process:
                try:
                    return wait_for_output(fd, b"READY", start)
                finally:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
        finally:
            os.close(fd)


def kitty_request(address, command, payload, timeout, no_response=False):
    prefix, suffix = b"\x1bP@kitty-cmd", b"\x1b\\"
    message = json.dumps(
        {"cmd": command, "version": [0, 45, 0], "payload": payload, "no_response": no_response}
    ).encode()
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(timeout)
        connection.connect(address)
        connection.sendall(prefix + message + suffix)
        if no_response:
            return None
        response = bytearray()
        while not response.endswith(suffix):
            chunk = connection.recv(4096)
            if not chunk:
                raise RuntimeError("Kitty closed its remote-control socket before responding")
            response += chunk
    result = json.loads(response[len(prefix):-len(suffix)])
    if not result["ok"]:
        raise RuntimeError(f"Kitty remote control: {result['error']}")
    return result.get("data")


def send_first_command(address, window_id, ready, start):
    match = f"id:{window_id}"
    deadline = start + 10
    while time.monotonic() < deadline:
        try:
            remaining = deadline - time.monotonic()
            layout = json.loads(kitty_request(address, "ls", {}, max(remaining, 0.001)))
            window_ids = {
                window["id"]
                for os_window in layout
                for tab in os_window["tabs"]
                for window in tab["windows"]
            }
            if window_id in window_ids:
                # Queue Enter as soon as Kitty owns the PTY. The marker comes from Zsh.
                line = f" builtin print -r -- READY > {shlex.quote(str(ready))}\r"
                kitty_request(
                    address, "send-text", {"match": match, "data": "text:" + line},
                    max(deadline - time.monotonic(), 0.001), no_response=True,
                )
                return (time.monotonic() - start) * 1000
        except (FileNotFoundError, ConnectionRefusedError):
            pass
        time.sleep(0.005)
    raise RuntimeError(f"Timed out waiting for Kitty window {window_id}")


def kitty_commands(config, overrides, shared, window_count):
    # A private socket and instance group keep all input inside benchmark windows.
    with tempfile.TemporaryDirectory(prefix="moi-kitty-") as directory:
        ready = Path(directory) / "ready"
        os.mkfifo(ready)
        command = ["kitty"]
        if config is not None:
            command += ["--config", config]
        for override in overrides:
            command += ["-o", override]
        command += ["-o", "allow_remote_control=socket-only"]
        if shared:
            command += ["--single-instance", "--instance-group", Path(directory).name]

        fd = os.open(ready, os.O_RDWR | os.O_NONBLOCK)
        processes = []
        samples = []
        try:
            for window_number in range(1, window_count + 1):
                socket_name = "rc" if shared else f"rc-{window_number}"
                address = str(Path(directory) / socket_name)
                window_id = window_number if shared else 1
                start = time.monotonic()
                processes.append(subprocess.Popen(
                    [*command, "--listen-on", f"unix:{address}"], stdin=subprocess.DEVNULL,
                ))
                queued = send_first_command(address, window_id, ready, start)
                completed = wait_for_output(fd, b"READY", start)
                samples.append((queued, completed))
            return samples
        finally:
            for process in reversed(processes):
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            os.close(fd)


def print_samples(name, samples):
    samples = sorted(samples)
    p90 = samples[(9 * len(samples) - 1) // 10]
    print(
        f"{name:<29} median {statistics.median(samples):6.1f} ms  "
        f"p90 {p90:6.1f} ms  min {samples[0]:6.1f} ms  max {samples[-1]:6.1f} ms",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description="Measure terminal startup in milliseconds.")
    parser.add_argument("target", choices=("zsh", "kitty", "first-command"))
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--kitty-config", help="Use this kitty.conf instead of the installed one")
    parser.add_argument("--kitty-override", action="append", default=[], help="Set a first-command Kitty option")
    parser.add_argument("--instance", choices=("both", "separate", "shared"), default="both",
                        help="Which first-command launch modes to measure")
    parser.add_argument("--windows", type=int, choices=(1, 2, 3),
                        help="How many windows to open per first-command trial")
    args = parser.parse_args()
    if args.runs < 1 or args.warmup < 0:
        parser.error("--runs must be positive and --warmup must be nonnegative")

    print(f"{args.runs} runs after {args.warmup} warmups per scenario", flush=True)
    if args.target == "first-command":
        for mode in ("separate", "shared"):
            if args.instance not in ("both", mode):
                continue
            shared = mode == "shared"
            window_count = args.windows or (3 if shared else 1)
            trials = [
                kitty_commands(args.kitty_config, args.kitty_override, shared, window_count)
                for _ in range(args.warmup + args.runs)
            ]
            for window_number, samples in enumerate(zip(*trials[args.warmup:]), start=1):
                name = f"{mode} window {window_number}"
                queued, completed = zip(*samples)
                print_samples(f"{name} (queued)", queued)
                print_samples(f"{name} (ran)", completed)
        return

    if args.target == "zsh":
        env = dict(os.environ, TERM="xterm-kitty")
        scenarios = {
            "zsh -fic :": lambda: zsh_startup(env, "-f"),
            "zsh -ic :": lambda: zsh_startup(env),
            "zsh first prompt": lambda: zsh_prompt(env),
        }
    else:
        scenarios = {"kitty child starts": lambda: kitty_child(args.kitty_config)}

    for name, measure in scenarios.items():
        for _ in range(args.warmup):
            measure()
        print_samples(name, [measure() for _ in range(args.runs)])


if __name__ == "__main__":
    main()

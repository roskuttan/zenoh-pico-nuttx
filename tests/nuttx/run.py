#
# Copyright (c) 2026 ZettaScale Technology
#
# This program and the accompanying materials are made available under the
# terms of the Eclipse Public License 2.0 which is available at
# http://www.eclipse.org/legal/epl-2.0, or the Apache License, Version 2.0
# which is available at https://www.apache.org/licenses/LICENSE-2.0.
#
# SPDX-License-Identifier: EPL-2.0 OR Apache-2.0
#
# Contributors:
#   ZettaScale Zenoh Team, <zenoh@zettascale.tech>
#
"""Runs the Zenoh-Pico examples on NuttX, in the simulator or in QEMU, against a Zenoh router.

The router needs the zenoh/transport_serial feature for the serial scenarios.

  python3 tests/nuttx/run.py --router zenohd --sim /path/to/nuttx/nuttx serial
  python3 tests/nuttx/run.py --router zenohd --qemu /path/to/nuttx/nuttx tcp serial
"""

import argparse
import contextlib
import os
import pathlib
import pty
import re
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tty

EXAMPLES = pathlib.Path("build/examples")
SIM_DEVICE = pathlib.Path("/var/tmp/ttySIM0")  # CONFIG_SIM_UART0_NAME
ROUTER_PORT = 7448
MESSAGES = 5
LARGE_PAYLOAD = "x" * 3000
TIMEOUT = 30


class Process:
    """A process that runs in the background and whose output is recorded."""

    def __init__(self, name, command):
        self.name = name
        self.output = ""
        self.process = subprocess.Popen(
            [str(arg) for arg in command],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        while data := os.read(self.process.stdout.fileno(), 4096):
            self.output += data.decode(errors="replace").replace("\r", "")

    def write(self, line):
        self.process.stdin.write(line.encode() + b"\n")
        self.process.stdin.flush()

    def expect(self, pattern, count=1, start=0, timeout=TIMEOUT):
        """Waits until the output contains the pattern count times, and returns the matches."""
        deadline = time.monotonic() + timeout
        while True:
            matches = re.findall(pattern, self.output[start:])
            if len(matches) >= count:
                return matches
            if time.monotonic() > deadline or not self.reader.is_alive():
                raise AssertionError(f"{self.name}: expected {count} x {pattern!r}, found {len(matches)}")
            time.sleep(0.05)

    def stop(self):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.process.pid, signal.SIGKILL)
        self.process.wait()
        self.reader.join()


class SerialCable:
    """Two connected pseudoterminals: one for the device and one for the router."""

    def __init__(self, directory):
        self.device = directory / "device"
        self.router = directory / "router"
        self.ends = [pty.openpty(), pty.openpty()]
        for (_, end), link in zip(self.ends, (self.device, self.router)):
            tty.setraw(end)
            link.symlink_to(os.ttyname(end))
        threading.Thread(target=self._relay, daemon=True).start()

    def _relay(self):
        peers = {self.ends[0][0]: self.ends[1][0], self.ends[1][0]: self.ends[0][0]}
        while True:
            for source in select.select(list(peers), [], [])[0]:
                data = os.read(source, 4096)
                while data:
                    data = data[os.write(peers[source], data) :]


class Bench:
    def __init__(self, args, link, directory):
        self.args = args
        self.link = link
        self.processes = []
        self.router = None
        self.nuttx = None
        self.cable = SerialCable(directory) if link == "serial" else None
        if link == "tcp":
            self.locator = f"tcp/10.0.2.2:{ROUTER_PORT}"  # Address of the host in the QEMU user network
        elif args.sim:
            self.locator = f"serial/{SIM_DEVICE}#baudrate=115200"
            SIM_DEVICE.unlink(missing_ok=True)
            SIM_DEVICE.symlink_to(self.cable.device)
        else:
            self.locator = "serial//dev/ttyV0#baudrate=115200"

    def start(self, name, command):
        process = Process(name, command)
        self.processes.append(process)
        return process

    def start_router(self):
        command = [self.args.router, "--no-multicast-scouting", "--rest-http-port", "none"]
        command += ["-l", f"tcp/127.0.0.1:{ROUTER_PORT}"]
        if self.cable:
            command += ["-l", f"serial/{self.cable.router}#baudrate=115200"]
        self.router = self.start("router", command)
        self.router.expect(rf"Zenoh can be reached at: tcp/127.0.0.1:{ROUTER_PORT}")

    def start_nuttx(self):
        if self.args.sim:
            command = [self.args.sim]
        else:
            command = ["qemu-system-arm", "-machine", "virt,virtualization=off,gic-version=2", "-cpu", "cortex-a7"]
            command += ["-m", "128", "-nographic", "-global", "virtio-mmio.force-legacy=false"]
            command += ["-netdev", "user,id=net", "-device", "virtio-net-device,netdev=net,bus=virtio-mmio-bus.0"]
            command += ["-device", "virtio-rng-device,bus=virtio-mmio-bus.1"]
            if self.cable:
                command += ["-chardev", f"serial,id=uart,path={self.cable.device}"]
                command += ["-device", "virtio-serial-device,bus=virtio-mmio-bus.2"]
                command += ["-device", "virtconsole,chardev=uart"]
            command += ["-kernel", self.args.qemu]
        self.nuttx = self.start("nuttx", command)
        self.nuttx.expect("nsh> ")

    def run(self, command):
        """Starts a command on NuttX and returns the position of its output."""
        start = len(self.nuttx.output)
        self.nuttx.write(command.replace("LOCATOR", self.locator))
        return start

    def host(self, example, *arguments):
        """Starts an example on the host, connected to the router."""
        command = ["stdbuf", "-oL", EXAMPLES / example, "-m", "client", "-e", f"tcp/127.0.0.1:{ROUTER_PORT}"]
        return self.start(f"host {example}", [*command, *arguments])

    def stop(self):
        for process in reversed(self.processes):
            process.stop()


def received(index):
    return rf"Received \('demo/example/zenoh-pico-pub': '\[ +{index}\]"


def test_publish(bench):
    bench.start_router()
    subscriber = bench.host("z_sub")
    subscriber.expect("Press CTRL-C")
    bench.start_nuttx()
    bench.run(f"z_pub -e LOCATOR -n {MESSAGES}")
    for index in range(MESSAGES):
        subscriber.expect(received(index))


def test_subscribe(bench):
    bench.start_router()
    bench.start_nuttx()
    bench.run("z_sub -e LOCATOR")
    bench.nuttx.expect("Press CTRL-C")
    bench.host("z_pub", "-n", MESSAGES)
    for index in range(MESSAGES):
        bench.nuttx.expect(received(index))
    # Larger than a serial frame and than a batch, hence fragmented
    for _ in range(10):
        put = bench.host("z_put", "-v", LARGE_PAYLOAD)
        put.process.wait(TIMEOUT)
        put.reader.join()
        if "Put has failed" not in put.output:  # z_put drops the message if the session is busy
            break
    bench.nuttx.expect(rf"Received \(.*'{LARGE_PAYLOAD}'")


def test_query(bench):
    bench.start_router()
    queryable = bench.host("z_queryable")
    queryable.expect("Press CTRL-C")
    bench.start_nuttx()
    for _ in range(3):
        start = bench.run("z_get -e LOCATOR")
        bench.nuttx.expect("Received query final notification", start=start)
        bench.nuttx.expect("Received PUT .*Queryable from Pico!", start=start)


def test_queryable(bench):
    bench.start_router()
    bench.start_nuttx()
    bench.run("z_queryable -e LOCATOR")
    bench.nuttx.expect("Press CTRL-C")
    for _ in range(3):
        bench.host("z_get").expect("Received PUT .*Queryable from Pico!")


def test_router_restart(bench):
    """The session must be restored, with its declarations, without any action of the application."""
    bench.start_router()
    bench.start_nuttx()
    bench.run("z_sub -e LOCATOR")
    bench.nuttx.expect("Press CTRL-C")
    bench.router.stop()
    bench.nuttx.expect("Closing session because it has expired|Send keep alive failed")
    bench.start_router()
    bench.host("z_pub", "-n", TIMEOUT)
    bench.nuttx.expect(received(".*"), count=3)


def test_late_router(bench):
    """A serial link cannot tell whether the router is running, so the connection must be retried."""
    bench.start_nuttx()
    bench.run("z_sub -e LOCATOR")
    bench.nuttx.expect("Opening session")
    time.sleep(3)
    bench.start_router()
    bench.nuttx.expect("Press CTRL-C")
    bench.host("z_pub", "-n", MESSAGES)
    bench.nuttx.expect(received(MESSAGES - 1))


def test_reboot(bench):
    """After a reboot during a session, the device must connect again, with another Zenoh ID."""
    bench.start_router()
    ids = []
    for _ in range(2):
        bench.start_nuttx()
        start = bench.run("z_info -e LOCATOR")
        ids += bench.nuttx.expect(r"Own ID: ([0-9a-f]+)", start=start)
        bench.run("z_sub -e LOCATOR")
        bench.nuttx.expect("Press CTRL-C")
        bench.nuttx.stop()
    assert ids[0] != ids[1], f"same Zenoh ID after a reboot: {ids[0]}"


TESTS = {
    "tcp": [test_publish, test_subscribe, test_query, test_queryable, test_router_restart, test_reboot],
    "serial": [
        test_publish,
        test_subscribe,
        test_query,
        test_queryable,
        test_router_restart,
        test_late_router,
        test_reboot,
    ],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--router", required=True, help="path of zenohd")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--sim", help="path of a NuttX simulator executable")
    target.add_argument("--qemu", help="path of a NuttX kernel for the QEMU virt machine")
    parser.add_argument("links", nargs="+", choices=list(TESTS))
    args = parser.parse_args()
    if args.sim and "tcp" in args.links:
        parser.error("the simulator configuration only supports the serial link")

    failures = 0
    for link in args.links:
        for test in TESTS[link]:
            name = f"{link}: {test.__name__}"
            with tempfile.TemporaryDirectory() as directory:
                bench = Bench(args, link, pathlib.Path(directory))
                started = time.monotonic()
                try:
                    test(bench)
                    print(f"PASS {name} ({time.monotonic() - started:.1f} s)", flush=True)
                except AssertionError as error:
                    failures += 1
                    print(f"FAIL {name}: {error}", flush=True)
                    for process in bench.processes:
                        print(f"--- {process.name}\n{process.output[-3000:]}", flush=True)
                finally:
                    bench.stop()
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()

#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Route the four PipeWire mixers according to the built-in display transform."""
import asyncio
import json
import os
import subprocess
import sys


class SpeakerRotation:
    def __init__(self, config):
        self.config = config
        self.node = None
        self.transform = None
        self.applied = None

    def apply(self):
        # Node IDs can be reused. A gain change also generates a monitor event.
        target = (self.node, self.transform)
        if self.node is None or self.transform is None or self.applied == target:
            return
        route = self.config["routes"][str(self.transform * 90)]
        params = []
        for name, source in zip(self.config["mixer_nodes"], route, strict=True):
            for channel in range(4):
                params.extend((f"{name}:Gain {channel + 1}", 1.0 if source == channel else 0.0))
        subprocess.run(
            ["pw-cli", "set-param", str(self.node[0]), "Props",
             json.dumps({"params": params}, separators=(",", ":"))],
            check=True, stdout=subprocess.DEVNULL, timeout=5,
        )
        self.applied = target

    async def watch_transform(self):
        path = os.path.join(os.environ["XDG_RUNTIME_DIR"], "piano-rotation/transform")
        while True:
            try:
                reader, writer = await asyncio.open_unix_connection(path)
                try:
                    while data := await reader.read(32):
                        self.transform = data[-1]
                        self.apply()
                finally:
                    writer.close()
            except (ConnectionError, FileNotFoundError):
                pass
            self.transform = 0
            self.apply()
            await asyncio.sleep(2)

    async def watch_pipewire(self):
        name = self.config["control_node"]
        monitor = await asyncio.create_subprocess_exec(
            "pw-dump", "--monitor", "--no-colors", name, stdout=asyncio.subprocess.PIPE,
        )
        try:
            while True:
                # pw-dump terminates each JSON array with an unindented bracket.
                batch = await monitor.stdout.readuntil(b"\n]\n")
                for obj in json.loads(batch):
                    info = obj.get("info")
                    if info is None:
                        if self.node and self.node[0] == obj["id"]:
                            self.node = None
                        continue
                    props = info.get("props", {})
                    if props.get("node.name") == name:
                        self.node = (obj["id"], props["object.serial"])
                self.apply()
        except asyncio.IncompleteReadError:
            raise SystemExit("PipeWire monitor disconnected") from None
        finally:
            if monitor.returncode is None:
                monitor.terminate()
            await monitor.wait()

    async def run(self):
        await asyncio.gather(self.watch_transform(), self.watch_pipewire())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: speaker-rotation.py CONFIG.json")
    with open(sys.argv[1], encoding="utf-8") as stream:
        rotation = SpeakerRotation(json.load(stream))
    asyncio.run(rotation.run())

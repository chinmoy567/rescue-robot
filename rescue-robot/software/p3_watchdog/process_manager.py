"""
Process launcher + exit-code routing.

Exit codes (contract shared with P1 and P2):
    0   clean exit — another instance probably owns the lock; wait and recheck
    1   generic crash
    2   config / validation error
    3   Arduino handshake failure (P1 only)
    4   device open failure (camera/ALSA for P2, Arduino device for P1)
    100 fatal — do NOT respawn (corrupt .env etc.)

Policy:
  - Code 0        : wait 10 s, check pgrep; spawn only if no instance alive
  - Code 3 / 4    : wait 5 s before respawn (give device time to settle)
  - Code 100      : never respawn; alert only
  - Anything else : respawn immediately (with 500 ms debounce)
"""
from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import time
from dataclasses import dataclass, field
from typing import Literal

from shared.logging_setup import get_logger

log = get_logger(__name__)

ServiceName = Literal["p1", "p2"]


@dataclass
class ServiceSpec:
    name: ServiceName
    module: str                        # e.g. "p1_control_server.main"
    cwd: str                           # software/
    python_bin: str
    health_url: str

    def argv(self) -> list[str]:
        return [self.python_bin, "-m", self.module]


@dataclass
class ManagedProcess:
    spec: ServiceSpec
    proc: subprocess.Popen | None = None
    spawned_at: float = 0.0
    last_respawn_reason: str = ""
    consecutive_health_fails: int = 0
    do_not_respawn: bool = False

    @property
    def uptime_s(self) -> float:
        if self.proc is None or self.spawned_at == 0.0:
            return 0.0
        return time.monotonic() - self.spawned_at

    @property
    def is_alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None


class ProcessManager:
    """Owns P1 and P2 subprocesses. Restart policy lives here, not in main."""

    def __init__(self, specs: list[ServiceSpec]):
        self._specs = {s.name: s for s in specs}
        self._managed: dict[ServiceName, ManagedProcess] = {
            s.name: ManagedProcess(spec=s) for s in specs
        }
        # Last time we *tried* to spawn (not when it succeeded). Debounce.
        self._last_spawn_attempt: dict[ServiceName, float] = {}

    def get(self, name: ServiceName) -> ManagedProcess:
        return self._managed[name]

    def all(self) -> list[ManagedProcess]:
        return list(self._managed.values())

    # ------------------------------------------------------------------
    # Spawning
    # ------------------------------------------------------------------
    def spawn(self, name: ServiceName, reason: str = "initial") -> bool:
        mp = self._managed[name]
        if mp.do_not_respawn:
            log.warning("respawn_blocked", service=name, reason="do_not_respawn flag")
            return False

        # Debounce: never spawn twice within 500 ms (crash loops would otherwise burn CPU)
        now = time.monotonic()
        last = self._last_spawn_attempt.get(name, 0.0)
        if now - last < 0.5:
            return False
        self._last_spawn_attempt[name] = now

        spec = mp.spec
        try:
            env = dict(os.environ)
            proc = subprocess.Popen(
                spec.argv(),
                cwd=spec.cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,   # own process group → signal isolation
            )
        except (OSError, FileNotFoundError) as e:
            log.error("spawn_failed", service=name, err=str(e))
            return False

        mp.proc = proc
        mp.spawned_at = time.monotonic()
        mp.last_respawn_reason = reason
        mp.consecutive_health_fails = 0
        log.info("spawned", service=name, pid=proc.pid, reason=reason)
        return True

    # ------------------------------------------------------------------
    # Liveness check (poll every 5 s)
    # ------------------------------------------------------------------
    async def check_liveness(self) -> None:
        for mp in self._managed.values():
            if mp.proc is None:
                self.spawn(mp.spec.name, reason="was_none")
                continue

            rc = mp.proc.poll()
            if rc is None:
                continue   # still alive

            name = mp.spec.name
            log.warning("process_exited", service=name, rc=rc, uptime_s=mp.uptime_s)

            # Drain any remaining stderr for debugging
            try:
                if mp.proc.stderr is not None:
                    tail = mp.proc.stderr.read(4096)
                    if tail:
                        log.warning("process_stderr_tail", service=name, tail=tail.decode("utf-8", errors="replace")[-1000:])
            except Exception:
                pass

            # Route based on exit code
            if rc == 100:
                mp.do_not_respawn = True
                log.error("fatal_exit_no_respawn", service=name)
                mp.proc = None
                continue

            if rc == 0:
                # Clean exit. Wait 10 s and check if another instance took over.
                await asyncio.sleep(10.0)
                if _is_any_instance_running(mp.spec.module):
                    log.info("duplicate_detected_no_respawn", service=name)
                    mp.proc = None
                    continue
                self.spawn(name, reason="clean_exit_noone_else")
                continue

            if rc in (3, 4):
                await asyncio.sleep(5.0)
                self.spawn(name, reason=f"device_error_rc{rc}")
                continue

            # Generic crash — respawn immediately
            self.spawn(name, reason=f"crash_rc{rc}")

    # ------------------------------------------------------------------
    # Frozen detection — called by health poller after 3 strikes
    # ------------------------------------------------------------------
    async def kill_and_respawn(self, name: ServiceName, reason: str) -> None:
        mp = self._managed[name]
        if mp.proc is None or mp.proc.poll() is not None:
            # Already dead; let liveness check handle it
            return

        log.warning("killing_frozen", service=name, pid=mp.proc.pid, reason=reason)
        try:
            # Send SIGTERM to the whole process group, then SIGKILL after grace
            os.killpg(os.getpgid(mp.proc.pid), signal.SIGTERM)
            try:
                await asyncio.wait_for(self._wait_exit(mp.proc), timeout=3.0)
            except asyncio.TimeoutError:
                os.killpg(os.getpgid(mp.proc.pid), signal.SIGKILL)
                await asyncio.wait_for(self._wait_exit(mp.proc), timeout=2.0)
        except ProcessLookupError:
            pass
        except Exception as e:
            log.warning("kill_exception", service=name, err=str(e))

        mp.proc = None
        await asyncio.sleep(1.0)
        self.spawn(name, reason=reason)

    @staticmethod
    async def _wait_exit(proc: subprocess.Popen) -> None:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, proc.wait)

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------
    async def shutdown(self) -> None:
        for mp in self._managed.values():
            if mp.proc is None or mp.proc.poll() is not None:
                continue
            try:
                os.killpg(os.getpgid(mp.proc.pid), signal.SIGTERM)
            except Exception:
                pass
        # Give them 3 s to quit gracefully
        await asyncio.sleep(3.0)
        for mp in self._managed.values():
            if mp.proc is None or mp.proc.poll() is not None:
                continue
            try:
                os.killpg(os.getpgid(mp.proc.pid), signal.SIGKILL)
            except Exception:
                pass


def _is_any_instance_running(module_name: str) -> bool:
    """Check if any process in the system is running `python -m <module_name>`."""
    try:
        r = subprocess.run(
            ["pgrep", "-f", f"-m {module_name}"],
            capture_output=True,
            timeout=2.0,
        )
        return r.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False

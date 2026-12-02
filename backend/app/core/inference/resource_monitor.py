"""
Product A — AQRM Centralized Resource Monitor.

Single background daemon sampler per worker process monitoring:
  - Host CPU utilization (smoothed over configurable rolling window)
  - Container effective CPU utilization & quota (Linux cgroup v1 / v2)
  - Host system available memory & utilization percentage
  - Container effective memory usage, limits & reclaimable memory handling (Linux cgroup v1 / v2)
  - Process RSS memory

Provides conservative fallback when metrics are unavailable or stale (never reports 0%).
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Deque, Dict, Optional, Tuple

try:
    import psutil
except ImportError:  # pragma: no cover - verified fallback if psutil is missing
    psutil = None  # type: ignore[assignment]


@dataclass(frozen=True)
class ResourceSnapshot:
    sampled_at_monotonic: float
    sampled_at_epoch: float
    host_cpu_percent: float
    effective_cpu_percent: float
    cpu_quota_cores: Optional[float]
    host_ram_percent: float
    effective_ram_percent: float
    available_ram_mb: float
    total_effective_ram_mb: float
    process_rss_mb: float
    cgroup_version: Optional[str] = None
    cgroup_memory_limit_mb: Optional[float] = None
    cgroup_memory_usage_mb: Optional[float] = None
    cpu_metrics_available: bool = True
    ram_metrics_available: bool = True
    monitoring_healthy: bool = True
    is_stale: bool = False
    is_simulated: bool = False
    failure_reason: Optional[str] = None

    def to_metrics_dict(self) -> Dict[str, object]:
        return {
            "host_cpu_percent": round(self.host_cpu_percent, 2),
            "effective_cpu_percent": round(self.effective_cpu_percent, 2),
            "cpu_quota_cores": round(self.cpu_quota_cores, 3) if self.cpu_quota_cores is not None else None,
            "host_ram_percent": round(self.host_ram_percent, 2),
            "effective_ram_percent": round(self.effective_ram_percent, 2),
            "available_ram_mb": round(self.available_ram_mb, 2),
            "total_effective_ram_mb": round(self.total_effective_ram_mb, 2),
            "process_rss_mb": round(self.process_rss_mb, 2),
            "cgroup_version": self.cgroup_version,
            "cpu_metrics_available": self.cpu_metrics_available,
            "ram_metrics_available": self.ram_metrics_available,
            "monitoring_healthy": self.monitoring_healthy,
            "is_stale": self.is_stale,
            "failure_reason": self.failure_reason,
        }


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _parse_kv_file(path: Path) -> Dict[str, int]:
    raw = _read_text(path)
    if not raw:
        return {}
    out: Dict[str, int] = {}
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) == 2:
            try:
                out[parts[0]] = int(parts[1])
            except ValueError:
                pass
    return out


class CgroupReader:
    """
    Reads Linux cgroup v1 / v2 CPU quota and memory limits from configurable root.
    Supports test root directory injection for deterministic cross-platform tests.
    """

    def __init__(self, cgroup_root: str | Path = "/sys/fs/cgroup"):
        self.root = Path(cgroup_root)

    def read_limits(self, host_ram_total_bytes: int) -> Dict[str, Optional[float | int | str]]:
        # cgroup v2 detection: memory.current & cpu.stat
        mem_cur_v2 = _read_text(self.root / "memory.current")
        mem_max_v2 = _read_text(self.root / "memory.max")
        cpu_stat_v2 = _parse_kv_file(self.root / "cpu.stat")

        if mem_cur_v2 is not None or cpu_stat_v2:
            cgroup_invalid = False
            mem_limit_bytes: Optional[int] = None
            if mem_max_v2 is not None and mem_max_v2 != "max":
                try:
                    parsed = int(mem_max_v2)
                    if parsed <= 0:
                        cgroup_invalid = True
                    elif parsed < host_ram_total_bytes * 4:
                        mem_limit_bytes = parsed
                except ValueError:
                    cgroup_invalid = True

            mem_usage_bytes: Optional[int] = None
            if mem_cur_v2 is not None:
                try:
                    raw_usage = int(mem_cur_v2)
                    if raw_usage < 0:
                        cgroup_invalid = True
                    else:
                        stat_v2 = _parse_kv_file(self.root / "memory.stat")
                        reclaimable = stat_v2.get("inactive_file", 0) + stat_v2.get("slab_reclaimable", 0)
                        mem_usage_bytes = max(0, raw_usage - min(raw_usage, reclaimable))
                except ValueError:
                    cgroup_invalid = True

            cpu_quota_cores: Optional[float] = None
            cpu_max = _read_text(self.root / "cpu.max")
            if cpu_max:
                parts = cpu_max.split()
                if len(parts) == 2 and parts[0] != "max":
                    try:
                        quota = int(parts[0])
                        period = int(parts[1])
                        if quota > 0 and period > 0:
                            cpu_quota_cores = quota / float(period)
                        else:
                            cgroup_invalid = True
                    except ValueError:
                        cgroup_invalid = True

            cpu_usage_usec = cpu_stat_v2.get("usage_usec")
            return {
                "version": "v2",
                "cpu_quota_cores": cpu_quota_cores,
                "cpu_usage_ns": cpu_usage_usec * 1000 if cpu_usage_usec is not None else None,
                "mem_limit_bytes": mem_limit_bytes,
                "mem_usage_bytes": mem_usage_bytes,
                "invalid": cgroup_invalid,
            }

        # cgroup v1 fallback
        mem_usage_v1 = _read_text(self.root / "memory" / "memory.usage_in_bytes")
        mem_limit_v1 = _read_text(self.root / "memory" / "memory.limit_in_bytes")
        cpu_acct_v1 = _read_text(self.root / "cpuacct" / "cpuacct.usage")
        if cpu_acct_v1 is None:
            cpu_acct_v1 = _read_text(self.root / "cpu,cpuacct" / "cpuacct.usage")

        if mem_usage_v1 is not None or cpu_acct_v1 is not None:
            cgroup_invalid = False
            mem_limit_bytes = None
            if mem_limit_v1 is not None:
                try:
                    parsed = int(mem_limit_v1)
                    if parsed <= 0:
                        cgroup_invalid = True
                    elif parsed < (1 << 50) and parsed <= host_ram_total_bytes * 2:
                        mem_limit_bytes = parsed
                except ValueError:
                    cgroup_invalid = True

            mem_usage_bytes = None
            if mem_usage_v1 is not None:
                try:
                    raw_usage = int(mem_usage_v1)
                    if raw_usage < 0:
                        cgroup_invalid = True
                    else:
                        stat_v1 = _parse_kv_file(self.root / "memory" / "memory.stat")
                        reclaimable = stat_v1.get("total_inactive_file", 0) or stat_v1.get("inactive_file", 0)
                        mem_usage_bytes = max(0, raw_usage - min(raw_usage, reclaimable))
                except ValueError:
                    cgroup_invalid = True

            cpu_quota_cores = None
            for sub in ("cpu", "cpu,cpuacct"):
                q_txt = _read_text(self.root / sub / "cpu.cfs_quota_us")
                p_txt = _read_text(self.root / sub / "cpu.cfs_period_us")
                if q_txt and p_txt:
                    try:
                        quota = int(q_txt)
                        period = int(p_txt)
                        if quota > 0 and period > 0:
                            cpu_quota_cores = quota / float(period)
                        elif quota == 0 or period <= 0:
                            cgroup_invalid = True
                        break
                    except ValueError:
                        cgroup_invalid = True

            cpu_usage_ns: Optional[int] = None
            if cpu_acct_v1:
                try:
                    cpu_usage_ns = int(cpu_acct_v1)
                    if cpu_usage_ns < 0:
                        cgroup_invalid = True
                except ValueError:
                    cgroup_invalid = True

            return {
                "version": "v1",
                "cpu_quota_cores": cpu_quota_cores,
                "cpu_usage_ns": cpu_usage_ns,
                "mem_limit_bytes": mem_limit_bytes,
                "mem_usage_bytes": mem_usage_bytes,
                "invalid": cgroup_invalid,
            }

        return {
            "version": None,
            "cpu_quota_cores": None,
            "cpu_usage_ns": None,
            "mem_limit_bytes": None,
            "mem_usage_bytes": None,
        }


class ResourceMonitor:
    """
    Single-instance centralized daemon sampler for host and container CPU/RAM metrics.
    """

    def __init__(
        self,
        sample_interval_seconds: float = 1.0,
        smoothing_window_seconds: float = 5.0,
        staleness_threshold_seconds: float = 5.0,
        cgroup_root: str | Path = "/sys/fs/cgroup",
        clock_fn: Optional[Callable[[], float]] = None,
    ):
        self._sample_interval = max(0.1, sample_interval_seconds)
        self._smoothing_window = max(0.5, smoothing_window_seconds)
        self._staleness_threshold = max(self._sample_interval + 0.5, staleness_threshold_seconds)
        self._cgroup = CgroupReader(cgroup_root)
        self._clock = clock_fn or time.monotonic

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        max_samples = max(1, int(round(self._smoothing_window / self._sample_interval)))
        self._cpu_samples: Deque[Tuple[float, float]] = deque(maxlen=max(2, max_samples))
        self._last_cgroup_cpu: Optional[Tuple[float, int]] = None
        self._latest_snapshot: Optional[ResourceSnapshot] = None
        self._simulated_snapshot: Optional[ResourceSnapshot] = None
        self._monitoring_failures = 0

        try:
            self._proc = psutil.Process(os.getpid()) if psutil else None
            if psutil:
                psutil.cpu_percent(interval=None)
        except Exception:
            self._proc = None

    @property
    def monitoring_failures(self) -> int:
        with self._lock:
            return self._monitoring_failures

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            # Perform one synchronous sample before returning so initial requests see fresh metrics.
            try:
                self._sample_once_locked()
            except Exception:
                pass
            self._thread = threading.Thread(
                target=self._run_loop,
                name="aqrm-resource-monitor",
                daemon=True,
            )
            self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        with self._lock:
            th = self._thread
        if th is not None and th.is_alive():
            th.join(timeout=timeout)
        with self._lock:
            self._thread = None

    def set_simulated_snapshot(self, snapshot: Optional[ResourceSnapshot]) -> None:
        """Injects a controlled ResourceSnapshot (pass None to resume real sampling)."""
        with self._lock:
            self._simulated_snapshot = snapshot
            if snapshot is None:
                self._sample_once_locked()

    def _run_loop(self) -> None:
        while not self._stop_event.wait(timeout=self._sample_interval):
            with self._lock:
                if self._simulated_snapshot is not None:
                    continue
                self._sample_once_locked()

    def _read_raw_host_and_cgroup(self, now_mono: float) -> ResourceSnapshot:
        if psutil is None:
            raise RuntimeError("psutil is not installed")

        failures: list[str] = []
        ram_ok = True
        cpu_ok = True
        host_ram_pct = 95.0
        host_avail_mb = -1.0
        host_total_bytes = 0
        try:
            vm = psutil.virtual_memory()
            if vm.total <= 0 or vm.available < 0:
                raise RuntimeError("invalid virtual_memory reading")
            host_ram_pct = float(vm.percent)
            host_avail_mb = vm.available / (1024.0 * 1024.0)
            host_total_bytes = int(vm.total)
        except Exception as exc:
            ram_ok = False
            failures.append(f"ram:{exc}")

        try:
            rss_mb = (self._proc.memory_info().rss / (1024.0 * 1024.0)) if self._proc else 0.0
        except Exception:
            rss_mb = 0.0

        host_cpu = 65.0
        try:
            host_cpu = float(psutil.cpu_percent(interval=None))
        except Exception as exc:
            cpu_ok = False
            failures.append(f"cpu:{exc}")

        cg = self._cgroup.read_limits(host_total_bytes or (1 << 50))
        cg_ver = cg.get("version")  # type: ignore[assignment]
        cg_quota = cg.get("cpu_quota_cores")  # type: ignore[assignment]
        cg_cpu_ns = cg.get("cpu_usage_ns")  # type: ignore[assignment]
        cg_mem_limit = cg.get("mem_limit_bytes")  # type: ignore[assignment]
        cg_mem_usage = cg.get("mem_usage_bytes")  # type: ignore[assignment]
        if cg.get("invalid"):
            ram_ok = False
            cpu_ok = False
            host_avail_mb = -1.0
            failures.append("invalid_cgroup_metrics")

        # Container CPU utilization normalized against effective cgroup CPU quota
        raw_cpu = host_cpu
        if cpu_ok and cg_cpu_ns is not None and cg_quota is not None and float(cg_quota) > 0:
            if self._last_cgroup_cpu is not None:
                prev_mono, prev_ns = self._last_cgroup_cpu
                dt = now_mono - prev_mono
                d_ns = int(cg_cpu_ns) - prev_ns
                if dt > 0.05 and d_ns >= 0:
                    cg_cpu_pct = min(100.0, (d_ns / 1e9) / (dt * float(cg_quota)) * 100.0)
                    raw_cpu = max(0.0, cg_cpu_pct)
            self._last_cgroup_cpu = (now_mono, int(cg_cpu_ns))

        if cpu_ok:
            self._cpu_samples.append((now_mono, raw_cpu))
            cutoff = now_mono - self._smoothing_window
            valid_samples = [val for ts, val in self._cpu_samples if ts >= cutoff]
            smoothed_cpu = sum(valid_samples) / len(valid_samples) if valid_samples else raw_cpu
        else:
            smoothed_cpu = 65.0

        # Container effective memory accounting
        effective_ram_pct = host_ram_pct
        effective_avail_mb = host_avail_mb
        effective_total_mb = (host_total_bytes / (1024.0 * 1024.0)) if host_total_bytes > 0 else 0.0
        cg_limit_mb: Optional[float] = None
        cg_usage_mb: Optional[float] = None

        if ram_ok and cg_mem_limit is not None and int(cg_mem_limit) > 0 and (host_total_bytes == 0 or int(cg_mem_limit) < host_total_bytes):
            cg_limit_mb = int(cg_mem_limit) / (1024.0 * 1024.0)
            effective_total_mb = cg_limit_mb
            if cg_mem_usage is not None:
                cg_usage_mb = int(cg_mem_usage) / (1024.0 * 1024.0)
                if cg_usage_mb > cg_limit_mb * 2.0:
                    ram_ok = False
                    effective_avail_mb = -1.0
                    effective_ram_pct = 95.0
                    failures.append("invalid_cgroup_memory_usage_exceeds_limit")
                else:
                    cg_ram_pct = min(100.0, (cg_usage_mb / cg_limit_mb) * 100.0)
                    cg_avail_mb = max(0.0, cg_limit_mb - cg_usage_mb)
                    effective_ram_pct = max(host_ram_pct, cg_ram_pct)
                    effective_avail_mb = min(host_avail_mb, cg_avail_mb)

        if not ram_ok:
            self._monitoring_failures += 1
        elif not cpu_ok:
            self._monitoring_failures += 1

        return ResourceSnapshot(
            sampled_at_monotonic=now_mono,
            sampled_at_epoch=time.time(),
            host_cpu_percent=raw_cpu,
            effective_cpu_percent=smoothed_cpu,
            cpu_quota_cores=float(cg_quota) if cg_quota is not None else None,
            host_ram_percent=host_ram_pct,
            effective_ram_percent=effective_ram_pct,
            available_ram_mb=effective_avail_mb,
            total_effective_ram_mb=effective_total_mb,
            process_rss_mb=rss_mb,
            cgroup_version=str(cg_ver) if cg_ver else None,
            cgroup_memory_limit_mb=cg_limit_mb,
            cgroup_memory_usage_mb=cg_usage_mb,
            cpu_metrics_available=cpu_ok,
            ram_metrics_available=ram_ok,
            monitoring_healthy=(cpu_ok and ram_ok),
            is_stale=False,
            failure_reason="; ".join(failures) if failures else None,
        )

    def _conservative_fallback_snapshot(self, now_mono: float, reason: str, stale: bool = False) -> ResourceSnapshot:
        """
        Never reports 0% and never fabricates safe free RAM when monitoring fails or is stale.
        Sets ram_metrics_available=False (fail-closed) alongside a >=65% CPU floor.
        """
        return ResourceSnapshot(
            sampled_at_monotonic=now_mono,
            sampled_at_epoch=time.time(),
            host_cpu_percent=65.0,
            effective_cpu_percent=65.0,
            cpu_quota_cores=None,
            host_ram_percent=95.0,
            effective_ram_percent=95.0,
            available_ram_mb=-1.0,
            total_effective_ram_mb=0.0,
            process_rss_mb=0.0,
            cpu_metrics_available=False,
            ram_metrics_available=False,
            monitoring_healthy=False,
            is_stale=stale,
            failure_reason=reason,
        )

    def _sample_once_locked(self) -> ResourceSnapshot:
        now_mono = self._clock()
        try:
            snap = self._read_raw_host_and_cgroup(now_mono)
            self._latest_snapshot = snap
            return snap
        except Exception as exc:
            self._monitoring_failures += 1
            if self._latest_snapshot is not None:
                prev = self._latest_snapshot
                age = now_mono - prev.sampled_at_monotonic
                if age <= self._staleness_threshold:
                    degraded = ResourceSnapshot(
                        **{
                            **prev.__dict__,
                            "monitoring_healthy": False,
                            "failure_reason": str(exc),
                        }
                    )
                    self._latest_snapshot = degraded
                    return degraded
            fallback = self._conservative_fallback_snapshot(now_mono, str(exc), stale=True)
            self._latest_snapshot = fallback
            return fallback

    def sample_once(self) -> ResourceSnapshot:
        with self._lock:
            if self._simulated_snapshot is not None:
                return self._simulated_snapshot
            return self._sample_once_locked()

    def get_snapshot(self) -> ResourceSnapshot:
        """
        Returns cached resource snapshot. If no sample exists or cached sample exceeded staleness
        and background thread isn't updating it, samples cleanly or falls back conservatively.
        """
        with self._lock:
            if self._simulated_snapshot is not None:
                return self._simulated_snapshot
            now_mono = self._clock()
            if self._latest_snapshot is None:
                return self._sample_once_locked()
            age = now_mono - self._latest_snapshot.sampled_at_monotonic
            if age > self._staleness_threshold:
                # If background sampler isn't active (e.g. unit test), try one synchronous sample;
                # if thread IS running and still stale, degrade conservatively.
                if self._thread is None or not self._thread.is_alive():
                    return self._sample_once_locked()
                self._monitoring_failures += 1
                prev = self._latest_snapshot
                return ResourceSnapshot(
                    sampled_at_monotonic=prev.sampled_at_monotonic,
                    sampled_at_epoch=prev.sampled_at_epoch,
                    host_cpu_percent=max(prev.host_cpu_percent, 65.0),
                    effective_cpu_percent=max(prev.effective_cpu_percent, 65.0),
                    cpu_quota_cores=prev.cpu_quota_cores,
                    host_ram_percent=max(prev.host_ram_percent, 95.0),
                    effective_ram_percent=max(prev.effective_ram_percent, 95.0),
                    available_ram_mb=-1.0,
                    total_effective_ram_mb=prev.total_effective_ram_mb,
                    process_rss_mb=prev.process_rss_mb,
                    cgroup_version=prev.cgroup_version,
                    cgroup_memory_limit_mb=prev.cgroup_memory_limit_mb,
                    cgroup_memory_usage_mb=prev.cgroup_memory_usage_mb,
                    cpu_metrics_available=False,
                    ram_metrics_available=False,
                    monitoring_healthy=False,
                    is_stale=True,
                    failure_reason=f"resource metrics stale ({age:.1f}s > {self._staleness_threshold:.1f}s)",
                )
            return self._latest_snapshot

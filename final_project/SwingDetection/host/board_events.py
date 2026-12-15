"""Shared board input types. No GUI, audio or networking dependencies.

device_id is a host-configured stable identity, not the peer's transient IP/port.
generation identifies a TCP connection, not a board reboot or a new event-ID epoch.
All host times use perf_counter milliseconds; wire timestamps stay in board ms.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
import time
from typing import Any


def host_ms() -> float:
    return time.perf_counter() * 1000


class Kind(Enum):
    DON = 'DON'
    KA = 'KA'


class Align(Enum):
    RECEIVE = 'RECEIVE'
    BOARD_CLOCK = 'BOARD_CLOCK'


@dataclass(frozen=True)
class PeakEvent:
    """Epoch-tagged wire event; keeps the existing two-field consumer view."""
    event_id: int
    peak_ms: int
    epoch: int

    def __iter__(self):
        yield self.event_id
        yield self.peak_ms


@dataclass(frozen=True)
class BoardEvent:
    kind: str
    payload: Any
    received_ms: float
    device_id: str = 'single'
    hand: str = 'right'
    generation: int = 0

    def __iter__(self):
        """Compatibility view for existing GUI/recorder consumers: kind, payload."""
        yield self.kind
        yield self.payload


@dataclass(frozen=True)
class BoardHit:
    kind: Kind
    event_id: int
    peak_ms: int
    host_ms: Mapping[Align, float | None]
    device_id: str = 'single'
    hand: str = 'right'
    generation: int = 0
    sample_epoch: int | None = None

    @property
    def dedup_key(self):
        # Reconnects must not replay a strike, so generation is deliberately excluded.
        return self.device_id, self.kind, self.event_id, self.peak_ms

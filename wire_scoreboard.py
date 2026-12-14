"""DS18B20 reset/presence checker; consumes externally observed timestamps.

Time unit: nanoseconds, integer, monotonic. The caller extracts host-drive and
resolved-bus transitions independently. This checks one isolated reset slot
with an externally powered single device, not analog rise time or Read ROM.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Result:
    code: str
    first_failure_ns: int | None = None

def check_presence(host_low_ns, host_release_ns, bus_edges, captured_to_ns):
    if host_release_ns - host_low_ns < 480_000:
        return Result("reset_too_short", host_release_ns)
    latest = host_release_ns + 60_000
    last_t = host_release_ns
    level = 1  # assume the host's release crosses the input threshold first
    fall = None
    for time, new_level in bus_edges:
        if not last_t < time <= captured_to_ns or new_level not in (0,1) or new_level == level:
            raise ValueError("expected ordered, alternating post-release bus edges")
        last_t, level = time, new_level
        if fall is None:
            if time < host_release_ns + 15_000:
                return Result("presence_too_early",time)
            if time > latest:
                return Result("presence_missing_by_deadline",latest)
            fall = time
        else:
            if time - fall < 60_000:
                return Result("presence_too_short",time)
            if time - fall > 240_000:
                return Result("presence_too_long",fall + 240_000)
            return Result("ok")
    if fall is None:
        return (Result("presence_missing_by_deadline",latest)
                if captured_to_ns >= latest else Result("capture_incomplete"))
    return (Result("presence_stuck_low",fall + 240_000)
            if captured_to_ns >= fall + 240_000 else Result("capture_incomplete"))

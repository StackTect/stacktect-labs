"""Machine info stored next to every demo result (so numbers can be traced)."""
import datetime, platform, sqlite3, sys


def info() -> dict:
    cpu = "unknown"
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {"cpu": cpu, "os": platform.platform(), "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version, "date": datetime.datetime.now().isoformat(timespec="seconds")}

from __future__ import annotations

import json
import time
from contextlib import contextmanager
from pathlib import Path


class Run:
    """Satu proses pengerjaan video: folder kerja + catatan waktu per tahap (run.json)."""

    def __init__(self, dir: Path, source: str, stages: dict | None = None):
        self.dir = Path(dir)
        self.source = source
        self.stages: dict[str, dict] = stages or {}

    @classmethod
    def create(cls, root: Path, source: str) -> "Run":
        root = Path(root)
        base = time.strftime("%Y%m%d-%H%M%S")
        n = 0
        while True:
            d = root / (base if n == 0 else f"{base}-{n}")
            try:
                d.mkdir(parents=True)
                break
            except FileExistsError:
                n += 1
        run = cls(d, source)
        run._save()
        return run

    @classmethod
    def load(cls, dir: Path) -> "Run":
        data = json.loads((Path(dir) / "run.json").read_text(encoding="utf-8"))
        return cls(Path(dir), data["source"], data.get("stages", {}))

    def _save(self) -> None:
        (self.dir / "run.json").write_text(
            json.dumps({"source": self.source, "stages": self.stages}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @contextmanager
    def stage(self, name: str):
        t0 = time.perf_counter()
        try:
            yield
        except BaseException as e:
            self.stages[name] = {"seconds": time.perf_counter() - t0, "status": "error", "error": str(e)}
            self._save()
            raise
        else:
            self.stages[name] = {"seconds": time.perf_counter() - t0, "status": "ok"}
            self._save()

    def timings(self) -> dict[str, float]:
        return {k: float(v["seconds"]) for k, v in self.stages.items()}

"""Repeatable Windows x64 kernel benchmarks on a generated 12 MP image."""
import ctypes as ct
from pathlib import Path
import statistics
import subprocess
import sys
import time

from PIL import Image, ImageDraw
import cover
import operations as op


def peak_mib():
    # PROCESS_MEMORY_COUNTERS begins with two DWORDs, then PeakWorkingSetSize.
    counters = (ct.c_size_t * 12)()
    ok = ct.windll.psapi.GetProcessMemoryInfo(
        ct.c_void_p(-1), ct.byref(counters), ct.sizeof(counters))
    return round(counters[1] / 2**20, 1) if ok else "N/A"


def fixture():
    image = Image.new("RGBA", (4000, 3000), "#559bdf")
    pen = ImageDraw.Draw(image)
    pen.ellipse((800, 100, 3200, 3700), fill="#262b4a")
    for i in range(120):
        pen.line((1000+i*15, 1500, 2000+i*5, 2100), fill="#4588c1", width=4)
    return image


def run(name):
    image = fixture()
    cases = {
        "preview": lambda: op.preview(image, (800, 600), True),
        "cutout": lambda: op.cutout(image, (1, 1), 40, 1, local=True),
        "brush": lambda: op.brush(image, image, [(100, 100), (150, 150)], 18, False),
        "mosaic": lambda: cover.patch(image, image, [(1000, 1510), (1370, 1570), (1510, 1500)],
                                       "mosaic", "画笔", 72, 24, "#181b28"),
        "diagonal": lambda: cover.patch(image, image, [(0, 0), (3999, 2999)],
                                         "mosaic", "画笔", 72, 29, "#181b28"),
        "compress": lambda: op.jpeg(image, 85, 500*1024),
    }
    times = []
    for _ in range(5):
        start = time.perf_counter()
        result = cases[name]()
        times.append(1000*(time.perf_counter() - start))
        del result
    print(f"{name:10} {statistics.median(times):8.2f} ms   peak {peak_mib()} MiB")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        for case in ("preview", "cutout", "brush", "mosaic", "diagonal", "compress"):
            subprocess.run([sys.executable, str(Path(__file__).resolve()), case], check=True)
    else:
        run(sys.argv[1])

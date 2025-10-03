import os, time, statistics
from crypto import CPABSE, group                       # your existing module
from crypto import PairingGroup                       # already imported there

# ----- setup once -----------------------------------------------------------
cpabse = CPABSE()
gp, pk, _ = cpabse.setup()            # global + public parameters

def run_once(size_bytes: int) -> float:
    """Return encryption time in **milliseconds** for one run."""
    dummy = os.urandom(size_bytes)    # random payload
    kw    = ['cardio', '2025']        # any 1-2 keywords is enough

    t0 = time.perf_counter()          # high-resolution timer
    cpabse.encrypt_multi(pk, dummy, kw)
    t1 = time.perf_counter()
    return (t1 - t0) * 1_000          # → ms

def bench(size_mb: int, rounds: int = 5) -> None:
    sz = size_mb * 1_048_576          # MB → bytes
    results = [run_once(sz) for _ in range(rounds)]
    avg = statistics.mean(results)
    stdev = statistics.stdev(results) if rounds > 1 else 0
    print(f"{size_mb:>4} MB  ->  {avg:7.1f} ms  (σ={stdev:.1f})")

if __name__ == "__main__":
    for mb in (10, 50, 100, 200):
        bench(mb, rounds=5)

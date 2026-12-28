"""Run the eval harness.  python -m scripts.run_eval [N]   (default N=5)"""
import asyncio
import sys

from app.eval.harness import run_eval

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    asyncio.run(run_eval(n))

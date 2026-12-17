"""Run only this review stage."""
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE),str(BASE.parent/"p1-r10")]

if __name__=="__main__":
    import custody
    import intake
    raise SystemExit(custody.main(intake))

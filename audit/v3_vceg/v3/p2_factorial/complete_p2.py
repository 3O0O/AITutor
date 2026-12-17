"""Run or resume the sealed study and verify the full set of deliverables."""
import fcntl
import io
import unittest
from argparse import Namespace
from runner import HERE,save
from build_factorial_stimuli import build
from run_factorial_judges import main as judge
from analyze_p2_factorial import analyze,report
from verify_p2 import verify
from render_causal_table import render
def run_tests():
    stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.TestLoader().discover(str(HERE/"tests")))
    (HERE/"tests"/"results.txt").write_text(stream.getvalue())
    save("test_receipt.json",dict(passed=result.wasSuccessful(),run=result.testsRun,failures=len(result.failures),errors=len(result.errors)))
    if not result.wasSuccessful():raise RuntimeError("See tests/results.txt")
if __name__=="__main__":
    with (HERE/"pipeline.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            build()
            run_tests()
            judge(Namespace(workers=2,gemini_workers=2,gpt_workers=2))
            report(analyze())
            render()
            run_tests()
        finally:
            status=verify()
        if not (status["logical_judges_complete"] and status["sqlite_integrity"]=="ok" and
                status["http_400"]==0 and status["usage_upper_bound"]<=status["cap"] and len(status["sha256"])==5):
            raise RuntimeError("P2 verification failed")

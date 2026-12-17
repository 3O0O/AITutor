"""A partial or provisional scheduler receipt must never become a paired estimate."""
import pytest

import phase1_report as report


@pytest.mark.parametrize("parent,batch", [
    (("PENDING","0:0"),None),
    (("COMPLETED","0:0"),None),
    (("COMPLETED","0:0"),("RUNNING","0:0")),
    (("COMPLETED","0:0"),("COMPLETED","1:0")),
    (("FAILED","1:0"),("COMPLETED","0:0")),
])
def test_never_publish_unconfirmed_scores(parent, batch, monkeypatch):
    job = report.JOB
    jobs = {job: dict(State=parent[0], ExitCode=parent[1])}
    if batch:
        jobs[job+".batch"] = dict(State=batch[0], ExitCode=batch[1])
    monkeypatch.setattr(report, "snapshot", lambda plan: dict(jobs=jobs))
    monkeypatch.setattr(report, "fetch", lambda *args: pytest.fail("premature download"))
    status, result, files = report.collect({}, True)
    assert status["jobs"] == jobs and result is None and files == []


def test_cache_only_counts_exclude_changes():
    rows = [dict(changed=dict(vceg=v, prompt_only=p),
                 cached={rm:dict(direct=a,teacher=0) for rm in report.RMS})
            for v,p,a in [(True,False,1),(False,True,-1),(False,False,0)]]
    counts = report.identical_outcomes(rows)
    assert counts["native/all/vceg"] == {
        "W->W":0, "T->T":1, "L->L":1, "identical":2, "changed":1}
    assert counts["lrec/edited/prompt_only"] == {
        "W->W":1, "T->T":0, "L->L":0, "identical":1, "changed":0}

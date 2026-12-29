"""The ledger and the rules of the loop, on made-up scores."""
import json

import pytest

from provider_search import ledger
from provider_search.evals.climb import Refused, changed, comparable, judge
from provider_search.pipelines.search import Settings

NOW = {"data": "d1", "questions_hash": "q1", "code": "c1"}


def test_lines_are_added_and_an_edit_shows(tmp_path):
    f = tmp_path / "l.jsonl"
    assert [ledger.add(f, {"line": "plan", "x": i})["run"] for i in range(3)] == [1, 2, 3]
    good = f.read_text()
    assert ledger.add(f, {"run": 2, "line": "correction"})["run"] == 2 and f.read_text().startswith(good)
    lines = f.read_text().splitlines()
    for broken in ([lines[0], lines[1].replace('"x": 1', '"x": 9'), *lines[2:]], [lines[0], *lines[2:]], [lines[1], lines[0], *lines[2:]], [*lines[:3], lines[3][:20]]):
        f.write_text("\n".join(broken) + "\n")
        with pytest.raises(ledger.Broken):
            ledger.read(f)
        with pytest.raises(ledger.Broken):
            ledger.add(f, {"line": "plan"})


def test_the_rule_for_keeping():
    kinds = {f"{t}{i}": t for t in "ab" for i in range(50)}
    old = {q: float(int(q[1:]) < 25) for q in kinds}
    assert not judge(old, old, kinds)["passes"]
    assert judge(old, {q: 1.0 for q in old}, kinds)["passes"]
    assert not judge(old, old | {"a30": 1.0, "a31": 1.0}, kinds)["passes"]                                   # two questions are within the noise
    mixed = judge(old, {q: float(kinds[q] == "a") for q in old} | {f"b{i}": 0.0 for i in range(10, 50)} | {f"b{i}": 1.0 for i in range(10)}, kinds)
    assert mixed["difference"] > 0 and mixed["worse_types"] == ["b"] and not mixed["passes"]                # a clear loss in one type
    with pytest.raises(Refused):
        judge(old, {"a1": 1.0}, kinds)


def test_new_data_or_questions_need_a_baseline():
    comparable({"run": 1, **NOW}, NOW | {"code": "c2"})
    for k in ("data", "questions_hash"):
        with pytest.raises(Refused, match="baseline"):
            comparable({"run": 1, **NOW}, NOW | {k: "other"})


def test_wrong_settings_are_refused():
    assert changed(Settings().dict(), Settings(near_spellings=8).dict()) == ["near_spellings"]
    for bad in ({"near_spellings": True}, {"drop_filler": 1}, {"weights": [1, 2]}, {"new": 1}):
        with pytest.raises((ValueError, TypeError)):
            Settings.of(bad)


@pytest.fixture
def loop(tmp_path, monkeypatch):
    import loop as m
    (tmp_path / "results").mkdir()
    (tmp_path / "results/sets.json").write_text("{}")
    monkeypatch.setattr(m, "HOME", tmp_path), monkeypatch.setattr(m, "LEDGER", tmp_path / "results/ledger.jsonl"), monkeypatch.setattr(m, "CONFIG", tmp_path / "c.json"), monkeypatch.setattr(m, "state", lambda: dict(NOW))
    questions = {f"q{i}": "a" for i in range(40)}
    monkeypatch.setattr(m, "score", lambda s: ({q: float(s["drop_filler"] or int(q[1:]) < 10) for q in questions}, questions))
    m.CONFIG.write_text(json.dumps({"run": None, "settings": {}}))
    monkeypatch.setattr(m, "CLOSED", ())
    return m


def test_changes_are_no_longer_kept_on_the_small_set():
    import loop as m
    for what in ("try", "pair", "simpler", "baseline"):
        with pytest.raises(Refused, match="too few"):
            m.main([what, "near_spellings=5", "a little better"])


@pytest.fixture
def big(monkeypatch):
    """A made-up large set: 2 kinds, 2 groups of 8 states, 5 questions each."""
    from provider_search.evals import big as m
    qs = {f"{form}, {side}: {kind}": [{"id": f"{side}-{kind}-{st}-{i}", "state": f"{side}{st}", "type": kind} for st in range(8) for i in range(5)] for form in m.FORMS for side in m.SIDES for kind in ("name", "field")}
    for f in (m.states, m.kinds):
        f.cache_clear()
    monkeypatch.setattr(m, "batches", lambda: qs)
    yield m
    for f in (m.states, m.kinds):
        f.cache_clear()


def test_a_change_must_also_gain_in_the_untouched_states(big):
    ids = {i: 0.5 for s in big.SIDES for i in big.ids_of(s)}
    old = {f: dict(ids) for f in big.FORMS}

    def new(better=(), worse=()):
        return {f: {i: 0.5 + 0.5 * any(f == a and i.startswith(b) for a, b in better) - 0.5 * any(f == a and i.startswith(b) for a, b in worse) for i in ids} for f in big.FORMS}
    both = [("asked", "tune"), ("asked", "check")]
    assert big.compare(old, new(both))["stays"]
    assert not big.compare(old, new([("asked", "tune")]))["stays"]                                             # only where it was tuned
    assert not big.compare(old, new([("asked", "tune"), ("keywords", "check")]))["stays"]                      # not both in one form
    assert not big.compare(old, new(both, [("keywords", "check-name")]))["stays"]                              # breaks a kind in the other form
    assert not big.compare(old, old)["stays"]


def test_one_change_at_a_time(loop):
    with pytest.raises(Refused, match="baseline"):
        loop.main(["try", "drop_filler=true", "a lot better"])
    loop.main(["baseline", "current", "the first one"])
    base = loop.in_use()
    with pytest.raises(Refused, match="2 settings differ"):
        loop.run("try", base, base["settings"] | {"drop_filler": True, "near_spellings": 8}, "a lot better")
    with pytest.raises(Refused, match="before the run"):
        loop.main(["try", "drop_filler=true", ""])
    with pytest.raises(Refused, match="alone first"):
        loop.main(["pair", "drop_filler=true", "near_spellings=8", "only together"])
    loop.main(["try", "near_spellings=8", "a little better"])
    assert loop.in_use()["run"] == base["run"]                                                              # dropped
    loop.main(["measure", str(base["run"]), "drop_filler=true", "a lot better"])
    assert loop.in_use()["run"] == base["run"]                                                              # measured, never kept
    loop.main(["pair", "drop_filler=true", "near_spellings=8", "only together"])
    assert loop.in_use()["settings"]["near_spellings"] == 8 and loop.in_use()["kind"] == "pair"
    versions = json.loads((loop.HOME / "results/versions.json").read_text())["versions"]
    assert [v["decision"] for v in versions] == ["baseline", "dropped", "measured", "kept"]


def test_a_failed_run_is_recorded(loop, monkeypatch):
    loop.main(["baseline", "current", "the first one"])
    monkeypatch.setattr(loop, "score", lambda s: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        loop.main(["try", "drop_filler=true", "a lot better"])
    lines = ledger.read(loop.LEDGER)
    assert [e["line"] for e in lines] == ["plan", "result"] * 2 and lines[-1]["decision"] == "failed"


def test_changed_code_must_give_the_same_scores_for_the_parent(loop, monkeypatch):
    loop.main(["baseline", "current", "the first one"])
    monkeypatch.setattr(loop, "state", lambda: NOW | {"code": "c2"})
    loop.main(["try", "near_spellings=8", "a little better"])
    monkeypatch.setattr(loop, "score", lambda s: ({f"q{i}": 0.0 for i in range(40)}, {f"q{i}": "a" for i in range(40)}))
    with pytest.raises(Refused, match="new baseline"):
        loop.main(["try", "drop_filler=true", "a lot better"])

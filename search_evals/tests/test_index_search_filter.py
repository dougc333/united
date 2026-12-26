import math

import pytest

from provider_search import adapters
from tests.conftest import make_directory


def found(con, query, **kw):
    return [con.execute("select npi from records where id=?", (i,)).fetchone()[0] for i, _ in adapters.run_search(con, query, **kw)]


def test_copies_become_one_entry_and_bad_rows_stay_out(con):
    assert con.execute("select count(*), sum(printed) from records").fetchone()[:] == (6, 7)
    assert not con.execute("select 1 from records where npi='1000000005'").fetchone()
    assert [tuple(r) for r in con.execute("select path, page from sources join documents on id=document where record=(select id from records where phones='5555550101') order by 1")] == [("a.pdf", 5), ("b.pdf", 7)]


def test_a_list_with_a_problem_row_is_doubtful(con):
    assert ("TX", "ogdenville", "cardiology") in {tuple(r) for r in con.execute("select * from doubtful")}


def test_bm25_score_by_hand(con):
    """'pediatrics' is in 1 of 6 entries. SQLite: k1 = 1.2, b = 0.75, idf = ln((N - n + 0.5) / (n + 0.5))."""
    [(i, score)] = adapters.run_search(con, "pediatrics", version="plain")
    text = [" ".join(map(str, r)) for r in con.execute("select name, specialties || case when specialty like '%/%' then ' cardiologia' else '' end, address, city, state, zip, county, npi, phones, languages from records order by id")]
    lengths = [len(t.replace("(", " ").replace(")", " ").replace(",", " ").replace("/", " ").split()) for t in text]
    norm = 1.2 * (1 - 0.75 + 0.75 * lengths[i - 1] / (sum(lengths) / len(lengths)))
    assert score == pytest.approx(math.log(5.5 / 1.5) * 2.2 / (1 + norm), rel=1e-6)


@pytest.mark.parametrize("query, npi", [("Who is the provider with NPI 1000000002?", "1000000002"), ("Whose number is (555) 555-0104?", "1000000003"),
                                        ("What is the phone number of Anna Testperson in Shelbyville, TX?", "1000000001"),
                                        ("phone number of Carl Samplewcz in Springfield", "1000000002")])
def test_search_puts_the_provider_first(con, query, npi):
    assert found(con, query)[0] == npi


@pytest.mark.parametrize("query", ["Who is the provider with NPI 1999999999?", "???", ""])
def test_nothing_similar_is_offered_for_an_unknown_number(con, query):
    assert found(con, query) == []


def test_filter_counts_providers_not_listings(con):
    r = adapters.run_filter(con, {"specialty": "Cardiology", "state": "tx"})
    assert r["total"] == 2 and [len(p["offices"]) for p in r["providers"]] == [2, 1]
    assert adapters.run_filter(con, {"specialty": "cardiology", "city": "SPRINGFIELD", "accepting": "yes"})["total"] == 1
    assert adapters.run_filter(con, {"specialty": "cardiology"}, limit=1) | {"providers": []} == {"total": 2, "no_npi": 0, "at_least": 2, "shown": 1, "providers": []}


def test_blank_accepting_is_not_an_answer(con):
    [p] = adapters.run_filter(con, {"npi": "1000000003"})["providers"]
    assert p["offices"][0]["accepting"] == "not printed"


@pytest.mark.parametrize("fields", [{}, {"plan": "x"}])
def test_filter_refuses_unknown_fields(con, fields):
    with pytest.raises(ValueError):
        adapters.run_filter(con, fields)


def test_a_failed_build_leaves_no_index(tmp_path):
    source = make_directory(tmp_path / "providers.db")
    import sqlite3
    db = sqlite3.connect(source)
    db.execute("drop table pages")
    db.commit()
    with pytest.raises(sqlite3.Error):
        adapters.run_build_index([source], tmp_path / "index.db")
    assert not (tmp_path / "index.db").exists()


def test_broken_and_cut_specialty_names():
    from provider_search.pipelines.index import specialty_names
    forms, tails = specialty_names([("Internal Medicine / Medicina Interna", 100), ("Interna", 3), ("Surgery", 90), ("Colon Surgery / Cirugia De Colon Surgery", 2), ("Cardiovascular Disease", 50), ("Cardiovascular Disea se", 4), ("Clinic", 5)])
    assert forms["cardiovascular disea se"] == "cardiovascular disease" and forms["clinic"] == "clinic"
    assert tails == {"interna": {"internal medicine"}}


def test_get_provider_gives_all_offices_with_a_page(con):
    p = adapters.run_get_provider(con, "1000000001")
    assert p["offices_total"] == 2 and [o["phones"] for o in p["offices"]] == [["5555550101"], ["5555550102"]]
    assert p["offices"][0]["source"] == {"path": "a.pdf", "page": 5, "plans": ""}
    assert adapters.run_get_provider(con, "1000000009") is None and adapters.run_get_provider(con, "") is None


def test_specialty_names(con):
    assert adapters.run_specialty_names(con, "cardio") == [("cardiology", 3)]


def test_filler_words_go_but_states_stay():
    from provider_search.pipelines.search import content_words, current
    assert content_words("Which cardiology providers in Gary, IN accept new patients?", current()) == ["cardiology", "in", "gary"]
    assert content_words("List all dentists in New York, NY.", current()) == ["dentists", "new", "york", "ny"]
    assert content_words("Whose number is (555) 555-0104?", current()) == ["5555550104"]

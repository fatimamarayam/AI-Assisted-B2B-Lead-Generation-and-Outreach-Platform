from evaluation.evaluate import evaluate, match, read_baseline, write_report


def test_match_rules():
    assert match("country", "UAE", "United Arab Emirates")
    assert match("city", "Abu Dhabi / Dubai", "Dubai")
    assert not match("city", "Sharjah", "Dubai")
    assert match("industry", "Healthcare - Hospital group", "Hospital")
    assert match("employees", "8,000+ (incl. 1,600 doctors)", "8500")
    assert not match("employees", "8,000", "2000")
    assert match("decision_maker", "Dr Raza Siddiqui", "Raza Siddiqui - CEO")
    assert not match("decision_maker", "", "Someone - CEO")


def test_evaluate_and_report(tmp_path):
    from openpyxl import Workbook, load_workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Data Entry"
    ws.append(["#", "Company Name", "Website", "Industry / Category", "Country", "City", "Company Size (employees)",
               "Revenue (estimate)", "C-Level Contact Name"])
    ws.append([1, "A Hospital", "https://a.example.com", "Healthcare - Hospital", "UAE", "Dubai", "1,000", None, "Dr Ali Khan"])
    ws.append([2, "B Clinic", "https://b.example.com", "Clinic", "UAE", "Sharjah", None, None, None])
    src = tmp_path / "base.xlsx"
    wb.save(src)
    base = read_baseline(str(src))
    assert len(base) == 2 and base[0]["website"] == "https://a.example.com"

    def fake(name, domain):
        if name == "A Hospital":
            facts = [{"field": "industry", "value": "Hospital"}, {"field": "country", "value": "United Arab Emirates"},
                     {"field": "city", "value": "Abu Dhabi"}, {"field": "decision_maker", "value": "Ali Khan - CEO"}]
        else:
            facts = [{"field": "employees", "value": "300"}]
        return facts, 1.0, []

    rep = evaluate(base, fake, log=lambda *_: None)
    o = rep.overall()
    # manual filled: A=5 fields, B=3 -> 8; agent filled: 4 + 1 = 5; correct: industry, country, dm = 3
    assert (o.manual, o.agent, o.correct) == (8, 5, 3)
    assert rep.rows[0]["city result"] == "different" and rep.rows[1]["employees result"] == "extra"
    out = tmp_path / "r.xlsx"
    write_report(rep, str(out))
    assert load_workbook(out)["Summary"]["F7"].value == round(3 / 8, 3)

"""Import tests (FR-M04-01..04)."""
import io

from openpyxl import Workbook

from app.modules.leads.importer import guess_mapping, to_int
from tests.conftest import register

CSV = (
    "Company Name,Website,Industry / Category,Country,City,Company Size\n"
    "Sample Hospital Dubai,https://www.sample-hospital.example.com,Hospital,UAE,Dubai,\"1,200\"\n"
    "Sample Clinic,sample-clinic.example.com,Clinic,UAE,Sharjah,200-500\n"
    ",no-name.example.com,Hospital,UAE,Dubai,10\n"
    "Sample Hospital Dubai LLC,,Hospital,UAE,Dubai,1200\n"
).encode()


def upload(client, h, name="leads.csv", content=CSV):
    r = client.post("/api/v1/leads/import", headers=h, files={"file": (name, content)})
    assert r.status_code == 201, r.text
    return r.json()


def test_guess_mapping_and_numbers():
    m = guess_mapping(["Company Name", "Website", "Industry / Category", "Random"])
    assert m == {"Company Name": "name", "Website": "website", "Industry / Category": "industry", "Random": None}
    assert to_int("1,200") == 1200 and to_int("200-500") == 350 and to_int("$90M") == 90_000_000 and to_int("") is None


def test_preview_then_commit(client):
    h = register(client)
    p = upload(client, h)
    assert p["total_rows"] == 4 and len(p["preview"]) == 4
    assert p["suggested_mapping"]["Company Name"] == "name"
    r = client.post(f"/api/v1/leads/import/{p['import_id']}/commit", headers=h,
                    json={"mapping": p["suggested_mapping"]}).json()
    assert r["created"] == 3 and r["skipped"] == 1
    assert r["possible_duplicates"][0]["existing_name"] == "Sample Hospital Dubai"
    leads = client.get("/api/v1/leads", headers=h).json()
    clinic = next(l for l in leads if l["name"] == "Sample Clinic")
    assert clinic["employees"] == 350 and clinic["domain"] == "sample-clinic.example.com"
    assert clinic["origin"] == "Imported"


def test_reimport_merges_by_domain(client):
    h = register(client)
    client.post("/api/v1/leads", headers=h, json={"name": "Sample Clinic", "website": "sample-clinic.example.com"})
    p = upload(client, h)
    r = client.post(f"/api/v1/leads/import/{p['import_id']}/commit", headers=h,
                    json={"mapping": p["suggested_mapping"]}).json()
    assert r["merged"] == 1
    leads = client.get("/api/v1/leads", headers=h).json()
    clinic = next(l for l in leads if l["name"] == "Sample Clinic")
    assert clinic["city"] == "Sharjah"  # empty field filled from the file


def test_name_must_be_mapped_and_no_double_commit(client):
    h = register(client)
    p = upload(client, h)
    bad = client.post(f"/api/v1/leads/import/{p['import_id']}/commit", headers=h, json={"mapping": {"Website": "website"}})
    assert bad.status_code == 422
    ok = client.post(f"/api/v1/leads/import/{p['import_id']}/commit", headers=h, json={"mapping": p["suggested_mapping"]})
    assert ok.status_code == 200
    again = client.post(f"/api/v1/leads/import/{p['import_id']}/commit", headers=h, json={"mapping": p["suggested_mapping"]})
    assert again.status_code == 409


def test_xlsx_and_bad_type(client):
    h = register(client)
    wb = Workbook()
    ws = wb.active
    ws.append(["Company", "Website"])
    ws.append(["Excel Hospital", "excel-hospital.example.com"])
    buf = io.BytesIO()
    wb.save(buf)
    p = upload(client, h, "leads.xlsx", buf.getvalue())
    assert p["total_rows"] == 1 and p["suggested_mapping"]["Company"] == "name"
    r = client.post("/api/v1/leads/import", headers=h, files={"file": ("x.pdf", b"%PDF")})
    assert r.status_code == 400


def test_import_is_tenant_scoped(client):
    h1 = register(client, "a@one.example.com", "One")
    h2 = register(client, "b@two.example.com", "Two")
    p = upload(client, h1)
    r = client.post(f"/api/v1/leads/import/{p['import_id']}/commit", headers=h2, json={"mapping": p["suggested_mapping"]})
    assert r.status_code == 404

import io
import os
import tempfile

os.environ["GROW_DATA_DIR"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.main import app  # noqa: E402


def test_flow():
    with TestClient(app) as c:
        run = c.get("/api/runs").json()[0]
        strain = c.get("/api/strains").json()[0]
        p1 = c.post("/api/plants", json={"run_id": run["id"], "name": "SC 1", "strain_id": strain["id"], "pot_l": 19,
                                          "soaked_on": "2026-10-26", "planted_on": "2026-10-28",
                                          "sprouted_on": "2026-10-30"}).json()
        p2 = c.post("/api/plants", json={"run_id": run["id"], "name": "SC 2", "strain_id": strain["id"],
                                          "planted_on": "2026-10-28", "sprouted_on": "2026-10-30"}).json()
        today = c.get("/api/today").json()
        assert len(today["runs"][0]["plants"]) == 2

        rec = c.post("/api/feeding/recipe", json={"run_id": run["id"], "volumes": {p1["id"]: 0.3, p2["id"]: 0.2}}).json()
        assert len(rec) == 1 and rec[0]["total_l"] == 0.5
        r = c.post("/api/feeding/confirm", json={"run_id": run["id"], "recipe": rec[0], "ph_in": 6.4,
                                                 "ph_down_ml_total": 0.1}).json()
        assert r["created"] == 2
        logs = c.get(f"/api/logs?plant_id={p1['id']}").json()
        assert logs[0]["volume_l"] == 0.3 and logs[0]["ph_down_ml_per_l"] == 0.2

        # Im Gieß-Fenster geändert: Menge reduziert, Produkt weggelassen, eigenes dazu
        edited = dict(rec[0], items=[
            {"key": "x_red", "name": "Reduziert", "unit": "ml", "per_l": 1.0, "planned_per_l": 2.0, "source": "schedule"},
            {"key": "x_man", "name": "Melasse", "unit": "ml", "per_l": 0.5, "source": "manual", "note": "giessen"},
        ], omitted=["Bio-Heaven"])
        c.post("/api/feeding/confirm", json={"run_id": run["id"], "recipe": edited, "text": "KI-Tipp"})
        lg = next(x for x in c.get(f"/api/logs?plant_id={p1['id']}").json() if x["text"])
        assert "Reduziert 2 → 1 ml/l" in lg["text"] and "Bio-Heaven weggelassen" in lg["text"]
        assert "Melasse dazu" in lg["text"] and lg["text"].startswith("KI-Tipp")
        assert lg["products"][0]["planned_per_l"] == 2.0 and lg["products"][0]["amount"] == 0.3
        c.delete(f"/api/logs/{lg['id']}")
        p2_logs = c.get(f"/api/logs?plant_id={p2['id']}").json()
        c.delete(f"/api/logs/{next(x for x in p2_logs if x['text'])['id']}")

        # Messung + Foto + Bearbeiten + Löschen
        m = c.post("/api/logs", json={"plant_id": p1["id"], "type": "measurement", "height_cm": 4}).json()
        buf = io.BytesIO()
        Image.new("RGB", (3000, 2000), (20, 120, 20)).save(buf, "JPEG")
        ph = c.post(f"/api/logs/{m['id']}/photos", files={"file": ("a.jpg", buf.getvalue(), "image/jpeg")}).json()
        assert ph["width"] == 2560
        assert c.get(f"/api/photos/{ph['id']}?thumb=1").status_code == 200
        assert c.patch(f"/api/logs/{m['id']}", json={"height_cm": 5}).json()["height_cm"] == 5
        assert c.delete(f"/api/logs/{m['id']}").json()["ok"]

        assert c.get("/api/light/1").json()["calibrated"]
        assert c.get("/api/schedules").json()[0]["table"]["biobizz_bio_grow"]["veg"] == 2
        t = c.get("/api/tasks").json()[0]
        assert c.post(f"/api/tasks/{t['id']}/done").json()["last_done_on"]
        assert "logentry" in c.get("/api/export").json()


def test_household_limit():
    with TestClient(app) as c:
        assert c.put("/api/household", json={"adults": 1}).json()["plant_limit"] == 3
        run = c.get("/api/runs").json()[0]
        before = c.get("/api/household").json()["living_plants"]
        last = None
        for i in range(4 - before):
            last = c.post("/api/plants", json={"run_id": run["id"], "name": f"L{i}", "planted_on": "2026-10-27"}).json()
        assert "warning" in last
        assert c.put("/api/household", json={"adults": 3}).json()["status"] == "ok"


def test_living_soil_batch():
    with TestClient(app) as c:
        b = c.post("/api/living-soil/batches", json={"recipe_key": "vegan_diy", "volume_l": 66}).json()
        assert b["id"] and b["status"] == "reift" and b["calc"]["bulk"]
        assert any("Ansatz" in t["title"] for t in c.get("/api/tasks").json())
        soil = c.post(f"/api/living-soil/batches/{b['id']}/soil").json()
        assert soil["schedule_type"] == "living_soil"
        c.patch(f"/api/living-soil/batches/{b['id']}", json={"status": "fertig"})
        assert not any("Ansatz" in t["title"] for t in c.get("/api/tasks").json())


def test_living_soil_mode():
    with TestClient(app) as c:
        assert c.get("/api/living-soil").json()["mode"] is None
        c.put("/api/living-soil/mode", json={"mode": "vegan"})
        d = c.get("/api/living-soil").json()
        assert all(r["vegan"] for r in d["recipes"]) and all(i["vegan"] for i in d["ingredients"])
        assert c.post("/api/living-soil/calc", json={"recipe_key": "classic_diy"}).status_code == 400
        c.put("/api/living-soil/mode", json={"mode": "alle"})
        assert any(not r["vegan"] for r in c.get("/api/living-soil").json()["recipes"])


def test_pest_cases():
    with TestClient(app) as c:
        run = c.get("/api/runs").json()[0]
        plants = c.get(f"/api/runs/{run['id']}").json()["plants"]
        pid = plants[0]["id"]
        log = c.post("/api/logs", json={"plant_id": pid, "type": "pest", "text": "Mücken"}).json()
        case = c.post("/api/pests/cases", json={"run_id": run["id"], "pest_key": "trauermuecken", "attach_log_id": log["id"]}).json()
        assert case["scope"] == "zelt" and case["logs"][0]["plant_id"] is None
        nem = next(t for t in case["treatments"] if t["key"] == "nematoden_sf")
        assert nem["allowed"]
        r = c.post(f"/api/pests/cases/{case['id']}/treatment", json={"treatment_key": "nematoden_sf"}).json()
        assert len(r["follow_ups"]) == 1
        case = c.get(f"/api/pests/cases/{case['id']}").json()
        assert case["status"] == "behandlung" and case["tasks"]
        assert any(x["id"] == case["id"] for x in c.get("/api/today").json()["runs"][0]["cases"])
        assert c.get(f"/api/plants/{pid}").json()["cases"]
        m = c.post("/api/pests/cases", json={"run_id": run["id"], "pest_key": "mehltau", "plant_ids": [pid]}).json()
        assert m["scope"] == "pflanzen" and m["plant_ids"] == [pid]
        done = c.patch(f"/api/pests/cases/{case['id']}", json={"status": "erledigt"}).json()
        assert done["closed_on"] and not done["tasks"]


def test_abort_plant_and_restart_run():
    with TestClient(app) as c:
        run = c.get("/api/today").json()["runs"][0]["run"]
        p = c.post("/api/plants", json={"run_id": run["id"], "name": "Abbruch", "planted_on": "2026-10-27"}).json()
        case = c.post("/api/pests/cases", json={"run_id": run["id"], "pest_key": "mehltau", "plant_ids": [p["id"]]}).json()
        a = c.post(f"/api/plants/{p['id']}/abort", json={"reason": "zu tief gesetzt"}).json()
        assert a["status"] == "abgebrochen" and a["ended_on"] and a["end_reason"] == "zu tief gesetzt"
        assert c.get(f"/api/plants/{p['id']}").json()["phase"]["phase"] == "abgebrochen"
        assert c.get(f"/api/pests/cases/{case['id']}").json()["status"] == "erledigt"
        assert c.post(f"/api/plants/{p['id']}/abort", json={}).status_code == 400
        today_ids = [s["plant"]["id"] for s in c.get("/api/today").json()["runs"][0]["plants"]]
        assert p["id"] not in today_ids

        zelt = c.post("/api/pests/cases", json={"run_id": run["id"], "pest_key": "trauermuecken"}).json()
        r = c.post(f"/api/runs/{run['id']}/abort", json={"reason": "Neustart", "restart": {
            "name": "Run 2", "plants": 3, "germ_method": "h2o2", "soaked_at": "2026-10-31T20:00:00"}}).json()
        new = r["new_run"]
        assert new["status"] == "aktiv" and new["setup_id"] == run["setup_id"] and new["light_hours"] == run["light_hours"]
        assert len(r["plants"]) == 3 and r["plants"][0]["soaked_on"] == "2026-10-31"
        old = c.get(f"/api/runs/{run['id']}").json()
        assert old["run"]["status"] == "abgebrochen" and all(x["status"] != "aktiv" for x in old["plants"])
        assert c.get(f"/api/pests/cases/{zelt['id']}").json()["run_id"] == new["id"]
        t = c.get("/api/today").json()["runs"]
        assert [x["run"]["id"] for x in t] == [new["id"]] and len(t[0]["plants"]) == 3
        assert t[0]["tasks"] or c.get("/api/tasks").json()
        assert c.get("/api/household").json()["living_plants"] >= 0


def test_restart_then_seeds_auto_name():
    with TestClient(app) as c:
        run = c.get("/api/today").json()["runs"][0]["run"]
        r = c.post(f"/api/runs/{run['id']}/abort", json={"reason": "Keimt nicht", "restart": True}).json()
        new = r["new_run"]
        assert new["name_auto"] and any(x in new["name"] for x in ("Frühling", "Sommer", "Herbst", "Winter"))
        assert new["name"] != run["name"] and not r["plants"]
        strain = c.get("/api/strains").json()[0]
        out = c.post(f"/api/runs/{new['id']}/seeds", json={"rows": [{"strain_id": strain["id"], "count": 2}],
                                                           "germ_method": "h2o2", "soaked_at": "2026-10-31T18:30:00"}).json()
        assert len(out["plants"]) == 2 and out["run"]["name"].startswith(strain["name"])
        assert out["plants"][1]["name"] == "Pflanze 2" and out["plants"][0]["soaked_at"].startswith("2026-10-31T18:30")
        assert c.post(f"/api/runs/{new['id']}/seeds", json={"rows": []}).status_code == 400
        renamed = c.patch(f"/api/runs/{new['id']}", json={"name": "Mein Grow"}).json()
        assert renamed["name"] == "Mein Grow" and not renamed["name_auto"]
        c.post(f"/api/runs/{new['id']}/seeds", json={"rows": [{"strain_id": strain["id"], "count": 1}]})
        assert c.get(f"/api/runs/{new['id']}").json()["run"]["name"] == "Mein Grow"
        blank = c.post("/api/runs", json={"setup_id": run["setup_id"], "name": ""}).json()
        assert blank["name_auto"] and blank["name"].startswith("Grow – ")


def test_delete_run_moves_open_items():
    with TestClient(app) as c:
        keep = c.get("/api/today").json()["runs"][0]["run"]
        extra = c.post("/api/runs", json={"setup_id": keep["setup_id"], "name": "", "status": "abgebrochen"}).json()
        c.post(f"/api/runs/{extra['id']}/seeds", json={"rows": [{"strain_id": 1, "count": 2}]})
        t = c.post("/api/tasks", json={"title": "Test", "run_id": extra["id"], "interval_days": 7}).json()
        moved = c.delete(f"/api/runs/{extra['id']}").json()["moved_to"]
        assert moved and moved != extra["id"] and c.get(f"/api/runs/{moved}").json()["run"]["status"] == "aktiv"
        assert c.get(f"/api/runs/{extra['id']}").status_code == 404
        assert next(x for x in c.get("/api/tasks").json() if x["id"] == t["id"])["run_id"] == moved


def test_strain_info(monkeypatch):
    from app import strain_info
    raw = """Recherche …
```json
{"name": "White Truffle Auto", "breeder": "Zamnesia Seeds", "auto": true, "genetics": "GG x PBB x Ruderalis",
 "type": "60 % Indica", "thc": "23 %", "seed_to_harvest_days": "63", "max_height_cm": 100, "specials": ["kompakt"],
 "training": [{"key": "lst", "rating": "top", "reason": "buschig"}, {"key": "quatsch", "rating": "top"},
              {"key": "mainlining", "rating": "nein", "reason": "zu kurz"}]}
```"""
    parsed = strain_info.to_strain(strain_info._extract_json(raw), [{"url": "https://x", "title": "X"}], "internet")
    assert parsed["fields"]["seed_to_harvest_days"] == 63 and len(parsed["info"]["training"]) == 2


    async def fake(name, breeder="", auto=None):
        return parsed
    with TestClient(app) as c:
        assert c.post("/api/strains/lookup", json={"name": "White Truffle Auto"}).status_code == 502  # kein Schlüssel
        monkeypatch.setattr(strain_info, "lookup", fake)
        st = c.post("/api/strains", json={"name": "White Truffle Auto", "breeder": "Zamnesia Seeds"}).json()
        d = c.get(f"/api/strains/{st['id']}").json()
        assert d["training"] and d["info"] == {} and d["lookup_available"] is False
        r = c.post(f"/api/strains/{st['id']}/refresh").json()
        assert r["seed_to_harvest_days"] == 63 and r["info"]["thc"] == "23 %"
        assert r["training"][0]["key"] == "lst" and r["training"][-1]["rating"] == "nein"
        assert c.post("/api/strains/lookup", json={"name": "X"}).json()["fields"]["name"] == "White Truffle Auto"


def test_notify_settings_and_push(monkeypatch):
    from app import notify
    sent = []

    async def fake_send(cfg, title, message, priority=3, tags=None, click=None):
        sent.append((cfg["topic_effective"], title, message))
        return True

    monkeypatch.setattr(notify, "send", fake_send)
    with TestClient(app) as c:
        st = c.get("/api/notify").json()
        assert st["tasks_time"] == "08:00" and st["climate_minutes"] == 30
        assert c.post("/api/notify/test").status_code in (200, 400)
        st = c.put("/api/notify", json={"topic": " grow_test ", "tasks_time": "7:5", "climate_minutes": 3}).json()
        assert st["topic_effective"] == "grow_test" and st["tasks_time"] == "07:05" and st["climate_minutes"] == 10
        assert st["ready"]
        assert c.put("/api/notify", json={"tasks_time": "25:00"}).status_code == 400
        assert c.post("/api/notify/test").json()["ok"]
        run = c.get("/api/runs").json()[0]
        c.post("/api/tasks", json={"title": "Gelbtafeln prüfen", "run_id": run["id"], "interval_days": 7,
                                   "due_on": "2026-11-01"})
        assert c.post("/api/notify/test", json={"kind": "tasks"}).json()["ok"]
        assert "Gelbtafeln prüfen" in sent[-1][2]


def test_water_soil_info(monkeypatch):
    from app import material_info
    water = material_info.to_water({"supplier": "Stadtwerke Essen", "supply_area": "WW Überruhr", "analysis_date": "2025",
                                    "conductivity_us_cm": 470, "ph": 7.9, "calcium_mg_l": 52, "magnesium_mg_l": 9.5,
                                    "sodium_mg_l": 0, "hardness_range": "mittel", "notes": ["pH senken"]},
                                   [{"url": "https://w", "title": "W"}])
    assert water["fields"]["ec"] == 0.47 and "na_mg_l" not in water["fields"]
    soil = material_info.to_soil({"product": "Floragard Grow Mix Organic", "fertilization": "vorgedüngt",
                                  "components": [{"name": "Weißtorf", "share": "40 %"}, {"name": ""}],
                                  "n_mg_l": 250, "k2o_mg_l": 0, "nutrient_weeks": 4, "schedule_type": "all_mix",
                                  "feeding_notes": ["ab Woche 4 Bio-Grow"], "fertilizers": [], "specials": []}, [])
    assert soil["info"]["nutrient_weeks"] == 4 and len(soil["info"]["components"]) == 1 and "k2o_mg_l" not in soil["info"]

    async def fake_water(city):
        return water

    async def fake_soil(product, mix=""):
        assert "Wurmhumus" in mix or mix == "" or mix
        return soil
    monkeypatch.setattr(material_info, "water_lookup", fake_water)
    monkeypatch.setattr(material_info, "soil_lookup", fake_soil)
    with TestClient(app) as c:
        w = c.get("/api/waters").json()[0]
        assert c.post(f"/api/waters/{w['id']}/refresh", json={}).status_code == 400  # kein Ort
        r = c.post(f"/api/waters/{w['id']}/refresh", json={"city": "Herne"}).json()
        assert r["city"] == "Herne" and r["ec"] == 0.47 and r["name"] == "Leitungswasser Herne"
        assert r["info"]["supplier"] == "Stadtwerke Essen" and r["source_url"] == "https://w"
        s = c.get("/api/soils").json()[0]
        r = c.post(f"/api/soils/{s['id']}/refresh", json={"product": "Floragard Grow Mix Organic"}).json()
        assert r["product"] == "Floragard Grow Mix Organic" and r["info"]["n_mg_l"] == 250
        assert r["prefertilized_weeks"] == s["prefertilized_weeks"]  # Vorschlag wird nicht automatisch übernommen
        assert c.get("/api/ai/status").json() == {"available": False}


def test_second_tent_and_custom_product():
    with TestClient(app) as c:
        assert c.post("/api/setups", json={"name": " "}).status_code == 400
        t = c.post("/api/setups", json={"name": "Homebox 100", "width_cm": 100, "depth_cm": 100, "height_cm": 200,
                                         "medium": "rdwc", "status": "geplant", "lamp": "Spider Farmer SE5000", "id": 99}).json()
        assert t["id"] != 99 and t["medium"] == "rdwc" and t["sensors"] == []
        assert any(s["name"] == "Homebox 100" and s["status"] == "geplant" for s in c.get("/api/setups").json())
        run = c.post("/api/runs", json={"name": "RDWC Test", "setup_id": t["id"], "start_date": "2026-11-09"}).json()
        assert run["setup_id"] == t["id"]
        assert c.delete(f"/api/setups/{t['id']}").status_code == 400  # Durchgang hängt dran

        p = c.post("/api/products", json={"name": "Flora Gro", "brand": "GHE", "kind": "mineral", "unit": "ml",
                                           "in_stock": False}).json()
        assert p["key"].startswith("custom_") and p["in_stock"] is False
        assert c.delete(f"/api/products/{p['id']}").json() == {"ok": True}
        fixed = next(x for x in c.get("/api/products").json() if not x["key"].startswith("custom_"))
        assert c.delete(f"/api/products/{fixed['id']}").status_code == 400


def test_leaf_offset():
    with TestClient(app) as c:
        s = c.get("/api/setups").json()[0]
        assert s["leaf_offset"] == 1.0
        assert c.patch(f"/api/setups/{s['id']}", json={"leaf_offset": 2.25}).json()["leaf_offset"] == 2.2
        assert c.patch(f"/api/setups/{s['id']}", json={"leaf_offset": 20}).status_code == 400
        assert c.patch(f"/api/setups/{s['id']}", json={"leaf_offset": "x"}).status_code == 400
        live = c.get(f"/api/climate/{s['id']}/live").json()
        assert live["leaf_offset"] == 2.2
        c.patch(f"/api/setups/{s['id']}", json={"leaf_offset": 1.0})


def test_light_level_from_controller(monkeypatch):
    from app.logic import climate
    real = climate.read_live

    async def fake(session, setup_id):
        live = await real(session, setup_id)
        live["light_level"] = 4.0
        return live
    monkeypatch.setattr(climate, "read_live", fake)

    def n_sync(c, rid):
        return sum("laut Controller: 3 → 4" in l["text"] for l in c.get(f"/api/logs?run_id={rid}").json())
    with TestClient(app) as c:
        run = c.get("/api/today").json()["runs"][0]["run"]
        c.patch(f"/api/runs/{run['id']}", json={"light_level": 3})
        before = n_sync(c, run["id"])
        r = next(x for x in c.get("/api/today").json()["runs"] if x["run"]["id"] == run["id"])
        assert r["light"]["level"] == 4 and r["light"]["level_source"] == "controller"
        assert r["run"]["light_level"] == 4
        assert n_sync(c, run["id"]) == before + 1
        c.get("/api/today")  # unverändert → kein weiterer Eintrag
        assert n_sync(c, run["id"]) == before + 1


def test_second_tent_rdwc():
    with TestClient(app) as c:
        prods = {p["key"]: p for p in c.get("/api/products").json()}
        assert prods["canna_aqua_vega_a"]["in_stock"] and not prods["canna_pk_13_14"]["in_stock"]
        s = c.post("/api/setups", json={"name": "Zelt 2", "medium": "rdwc", "light_unit": "prozent",
                                        "width_cm": 100, "depth_cm": 100, "height_cm": 200}).json()
        assert c.post("/api/setups", json={"name": "x", "light_unit": "watt"}).status_code == 400
        e = c.post(f"/api/setups/{s['id']}/equipment", json={"category": "licht", "brand": "Spider Farmer",
                                                             "model": "SE5000", "specs": {"watt": 480}}).json()
        assert c.patch(f"/api/equipment/{e['id']}", json={"notes": "0–10 V"}).json()["notes"] == "0–10 V"
        for d, lv, v in ((45, 25, 301.1), (45, 100, 1125.2), (60, 25, 273.7), (60, 100, 1021.0)):
            c.post(f"/api/light/{s['id']}/calibration", json={"distance_cm": d, "level": lv, "ppfd": v})
        info = c.get(f"/api/light/{s['id']}?hours=18").json()
        assert info["unit"] == "prozent" and info["levels"][-1] == 100 and info["table"][3]["100"] > 1000
        run = c.post("/api/runs", json={"setup_id": s["id"], "light_hours": 18, "light_on_time": "16:00"}).json()
        st = c.get(f"/api/reservoir/{run['id']}").json()
        assert st["stage_suggestion"] == "start" and st["status"]["last_change"] is None
        rec = c.post("/api/reservoir/recipe", json={"stage": "veg1", "liters": 30, "water_ec": 0.44}).json()
        assert rec["items"][0]["total_ml"] == 75
        c.post("/api/logs", json={"run_id": run["id"], "type": "reservoir", "reservoir_action": "wechsel", "volume_l": 30,
                                  "ec_in": 1.5, "ph_in": 6.0, "water_temp": 19.5, "products": rec["items"]})
        st = c.get(f"/api/reservoir/{run['id']}").json()
        assert st["status"]["days_since_change"] == 0 and st["status"]["last"]["water_temp"] == 19.5
        t = next(r for r in c.get("/api/today").json()["runs"] if r["run"]["id"] == run["id"])
        assert t["reservoir"]["volume_l"] == 30 and t["light"]["unit"] == "prozent"
        c.patch(f"/api/runs/{run['id']}", json={"status": "abgeschlossen"})


def test_run_medium_chosen_at_start():
    with TestClient(app) as c:
        s = c.post("/api/setups", json={"name": "Zelt Medium", "medium": "rdwc"}).json()
        # ohne Angabe: Vorauswahl vom Zelt
        r1 = c.post("/api/runs", json={"setup_id": s["id"]}).json()
        assert r1["medium"] == "rdwc"
        c.patch(f"/api/runs/{r1['id']}", json={"status": "abgeschlossen"})
        # Erde im RDWC-Zelt: keine Reservoir-Karte, Medium im Heute-Eintrag
        assert c.post("/api/runs", json={"setup_id": s["id"], "medium": "kokos"}).status_code == 400
        r2 = c.post("/api/runs", json={"setup_id": s["id"], "medium": "erde"}).json()
        t = next(r for r in c.get("/api/today").json()["runs"] if r["run"]["id"] == r2["id"])
        assert t["medium"] == "erde" and t["reservoir"] is None
        # Umstellen auf RDWC: Notiz im Tagebuch, Reservoir erscheint
        assert c.patch(f"/api/runs/{r2['id']}", json={"medium": "rdwc"}).json()["medium"] == "rdwc"
        assert any("Medium geändert auf RDWC" in l["text"] for l in c.get(f"/api/logs?run_id={r2['id']}").json())
        t = next(r for r in c.get("/api/today").json()["runs"] if r["run"]["id"] == r2["id"])
        assert t["medium"] == "rdwc" and t["reservoir"] is not None
        # Neustart nach Abbruch übernimmt das Medium
        new = c.post(f"/api/runs/{r2['id']}/abort", json={"reason": "Test", "restart": True}).json()["new_run"]
        assert new["medium"] == "rdwc"
        c.patch(f"/api/runs/{new['id']}", json={"status": "abgeschlossen"})


def test_nursery_transplant_and_move():
    with TestClient(app) as c:
        assert c.post("/api/setups", json={"name": "X", "kind": "keller"}).status_code == 400
        box = c.post("/api/setups", json={"name": "Anzuchtbox", "kind": "anzucht", "lamp": "AC Infinity Light Kit"}).json()
        nursery = c.post("/api/runs", json={"name": "Anzucht", "setup_id": box["id"], "start_date": "2026-12-11",
                                            "light_hours": 16, "light_on_time": "06:00"}).json()
        tent = c.post("/api/setups", json={"name": "Zelt Ziel"}).json()
        target = c.post("/api/runs", json={"name": "Ziel", "setup_id": tent["id"], "start_date": "2026-12-11"}).json()
        p = c.post("/api/plants", json={"run_id": nursery["id"], "name": "THCV 1", "substrate": "Plagron Light Mix",
                                         "planted_on": "2026-12-12", "sprouted_on": "2026-12-12"}).json()
        c.post("/api/logs", json={"run_id": nursery["id"], "plant_id": p["id"], "type": "observation", "text": "Keimblätter"})

        today = c.get("/api/today").json()
        n = next(r for r in today["runs"] if r["run"]["id"] == nursery["id"])
        assert n["nursery"] is True and n["climate"] is None and n["plants"][0]["location"]["nursery"] is True
        assert any(t["id"] == target["id"] for t in n["targets"])
        assert all(t["id"] != nursery["id"] for t in n["targets"])

        assert c.post(f"/api/plants/{p['id']}/transplant", json={}).status_code == 400
        r = c.post(f"/api/plants/{p['id']}/transplant", json={"pot_l_from": "0,1", "pot_l_to": 0.5}).json()
        assert r["plant"]["pot_l"] == 0.5 and r["log"]["type"] == "transplant" and "0.1 l → 0.5 l" in r["log"]["text"]

        r = c.post(f"/api/plants/{p['id']}/transplant", json={"pot_l_to": 20, "substrate": "Floragard + Wurmhumus",
                                                               "target_run_id": target["id"]}).json()
        assert r["plant"]["run_id"] == target["id"] and r["plant"]["substrate"] == "Floragard + Wurmhumus"
        assert r["log"]["from_run_id"] == nursery["id"] and "Umzug: Anzuchtbox → Zelt Ziel" in r["log"]["text"]
        logs = c.get(f"/api/logs?plant_id={p['id']}").json()
        assert len(logs) == 3 and all(l["run_id"] == target["id"] for l in logs)
        assert c.get(f"/api/logs?run_id={nursery['id']}").json() == []
        assert c.get(f"/api/plants/{p['id']}").json()["location"]["nursery"] is False


def test_plant_patch_run_moves_logs():
    with TestClient(app) as c:
        runs = c.get("/api/runs").json()
        a, b = runs[0]["id"], runs[1]["id"]
        p = c.post("/api/plants", json={"run_id": a, "name": "Korrektur"}).json()
        c.post("/api/logs", json={"run_id": a, "plant_id": p["id"], "type": "note", "text": "x"})
        assert c.patch(f"/api/plants/{p['id']}", json={"run_id": 99999}).status_code == 404
        c.patch(f"/api/plants/{p['id']}", json={"run_id": b})
        assert all(l["run_id"] == b for l in c.get(f"/api/logs?plant_id={p['id']}").json())

# Grow-Tagebuch – Übergabe für neue Sitzungen

Kilians Grow-Tagebuch: organischer Cannabis-Homegrow im Indoor-Zelt, als Home-Assistant-Add-on.
Sprache mit Kilian: Deutsch, direkt, knapp, ehrliche Einschätzungen. **Alles selbst und automatisch ausführen**
(Releases, Updates, Daten in der App) – nicht nachfragen, nicht an Kilian delegieren. Ausnahme: HA-Regeln unten. Spezifikation: `docs/SPEZIFIKATION.md`.

## Aufbau

- `repository.yaml` + `grow_tagebuch/` = HA-Add-on (config.yaml, build.yaml, Dockerfile, run.sh, DOCS.md, CHANGELOG.md).
  Ingress-Port 8099, liest HA nur (SUPERVISOR_TOKEN → http://supervisor/core/api). Daten in `/data` (SQLite `grow.db`, Fotos).
- Backend `grow_tagebuch/backend/app`: FastAPI + SQLModel (pinned: fastapi 0.115.14, sqlmodel 0.0.24), APScheduler (Klima alle 10 min, Verdichtung 03:17).
  Neue Spalten migriert `db._add_missing_columns` automatisch (nur optionale Felder/Defaults anhängen).
  Push über ntfy in `notify.py` (Einstellungen in Setting `notify`, Fallback Add-on-Optionen; Job alle 5 min für die
  tägliche Aufgabenliste, Klima-Alarm hängt am Klima-Job; Alarm-Zustand nur im Speicher). API `GET/PUT /api/notify`, `POST /api/notify/test` (`kind=tasks`).
  Logik in `logic/` (phases, feeding, light, space, climate, training), Kataloge `training_data.py`, `germination_data.py`,
  `living_soil_data.py`, `pest_data.py`; Sorten-Recherche `strain_info.py` (Claude-API, Websuche → Structured Outputs).
  Erde/Wasser-Recherche `material_info.py` (nutzt `_research`/`_extract` aus strain_info): `POST /api/waters/{id}/refresh`
  `{city}` überschreibt Wasserwerte (EC in mS/cm, Versorger-Analyse), `POST /api/soils/{id}/refresh` `{product}` füllt nur
  `info` – Düngeplan-Felder (Wochen, Schema-Typ) ändert nur Kilian per „Übernehmen“. Beide laufen über `_shielded` weiter,
  wenn HA-Ingress trennt (Logs „Wasser-/Erde-Recherche für … gespeichert“). `GET /api/ai/status`.
- KI-Begutachtung/Fragen (0.12.0) in `ai_chat.py`, Modell `claude-opus-5-5` (Preise in `PRICE`), Modelle `AiChat`/`AiMessage`.
  Nur auf Knopfdruck, nie automatisch pro Foto (Kilians Wunsch). `kind=check` (Pflanze, Fotos) oder `frage` (Pflanze oder
  Zelt). Kontext-Snapshot beim Start (`build_context`: Phase, Logs 21 d, Klima 7 d, Erde/Wasser/Lampe, Fälle, Inventar,
  Fazit + Foto des letzten Checks), danach Chat mit Rückfragen; Verlauf per Prompt-Caching. Jede Antwort Structured
  Outputs (`SCHEMA`: reply, ampel, findings, next_steps, comparison, photo_requests, suggestions, summary). Antwort läuft
  im Hintergrund, Frontend pollt `GET /api/ai/chats/{id}` (`busy`). API: `POST /api/ai/chats`, `…/messages`, `…/photos`
  (Foto landet als Beobachtung im Tagebuch), `…/apply` (Vorschlag → Aufgabe/Notiz), `…/retry`, `DELETE`. Check erzeugt
  Log-Typ `ai_check` (Text = Ampel + Fazit, Tag `ai_chat:<id>`). Keine Websuche im Chat (Structured Outputs). KI ändert
  nie selbst etwas. Frontend `/ki/neu?pflanze=…[&art=frage]` bzw. `?zelt=…`, Chat `/ki/:id`.
- Frontend `grow_tagebuch/frontend`: Vue 3 + Vite, Hash-Router, `dist/` wird committed (HA baut ohne Node).
  „Mehr“ (seit 0.10.0) = nur Kachel-Menü in Gruppen; Unterseiten `/mehr/durchgaenge`, `/mehr/sorten`, `/mehr/aufgaben`,
  `/mehr/erde-wasser` (Erde + Wasser bewusst zusammen), `/mehr/zelte` (Zelte + Sensoren je Zelt),
  `/mehr/einstellungen` (Push, Haushalt, Export).
  Mehrere Zelte (0.11.0): `Setup` = Zelt mit `medium` (erde|rdwc), `status` (geplant|aktiv|abgebaut), `lamp`; `POST /api/setups`.
  Medium je Durchgang (0.14.0): maßgeblich ist `Run.medium` (erde|rdwc, beim Start gewählt), `Setup.medium` ist nur
  Vorauswahl. Immer `services.run_medium(run, setup)` benutzen, nie `setup.medium`. `/api/today` liefert `medium` je Eintrag.
  `db.init_db` füllt leere `run.medium` einmalig aus dem Zelt. PATCH mit anderem Medium schreibt Notiz.
  Klima `/klima?zelt=<setup_id>`, Licht `/licht?run=<run_id>` mit Umschalter. Lichtmodell nur aus Messpunkten des eigenen
  Zelts (kein Rückfall auf Ionframe). Eigene Produkte: Key `custom_…`, nur diese per `DELETE /api/products/{id}` löschbar;
  sie tauchen im Gieß-Assistent nur auf, wenn ein Düngeschema ihren Key enthält.
  Gieß-Rezept editierbar (0.14.1, seit 0.15.2 Eingabe pro Liter): In `Water.vue` je Kanne Haken (weglassen), Dosis
  pro Liter (`dose`, Kannenmenge = dose × Liter, nur Anzeige; Kilians Wunsch 17.12.2026), „+ Produkt …“ ebenfalls pro
  Liter (`source: manual`). `feeding/confirm` schreibt Abweichungen (`planned_per_l`, `recipe.omitted`, manual)
  als Zeile „Abweichung vom Rezept: …“ in den Log-Text; `planned_per_l` bleibt im Produkt-Eintrag.
  Neue Bereiche als eigene Kachel/Seite anlegen, nicht wieder alles auf eine Seite.
  Datei-Inputs nie mit `multiple`: Die HA-Android-App liefert bei Mehrfachauswahl aus der Galerie eine leere Liste
  (bis 0.11.0 kam so kein einziges Foto an). Einzeln wählen, Vorschau zeigen; Uploads loggen „Foto … gespeichert“.
- Blatt-VPD (0.12.1): `Setup.leaf_offset` (°C Blatt kühler als Luft, Standard 1,0, erlaubt −5…10), `climate.leaf_offset()`
  liefert ihn für `read_live`, Klima-Alarm, Verlauf (`vpd_leaf`) und KI-Kontext. Sensor-VPD des AC-Infinity-Controllers ist
  Luft-VPD (Controller-Blattoffset in HA nicht verfügbar). Einstellung unter Klima und im Zelt-Formular.
- Lichtstufe (0.12.2): Controller-Stufe (`light_level`-Sensor, > 0) hat Vorrang; `services.sync_light_level` zieht
  `Run.light_level` nach (in `/api/today` und im Klima-Job) und schreibt Notiz „Lichtstufe laut Controller: alt → neu“.
  Im Licht-Formular ist „Stufe“ dann gesperrt, Speichern schickt keine Stufe mit.
- Zelt-Karteikarten (0.13.0): `src/tent.js` (gewähltes Zelt, localStorage `grow.zelt`, `loadTents()`), Komponente
  `TentTabs.vue` oben auf Heute/Gießen/Klima/Licht; Seiten filtern auf `tent.id`. Alte Query-Parameter (`?zelt=`, `?run=`)
  setzen das Zelt und werden entfernt. Karteikarten nur bei ≥ 2 Zelten (Status aktiv oder mit aktivem Durchgang).
- RDWC (0.13.0): `logic/reservoir.py` (CANNA-Aqua-Schema ml/l = Hersteller ml/10 l ÷ 10, Mitte der Spanne; Einrühr-
  Reihenfolge; Ziel-EC = EC+ + Wasser-EC; Status: Wechsel alle 7 d Richtwert, pH 5,8–6,2, Wasser 18–21 °C, Warnung > 22 °C).
  `ensure_products` legt fehlende CANNA-Produkte beim Start an (Key `canna_*`, `cannazym`). API `GET /api/reservoir/schema`,
  `GET /api/reservoir/{run_id}`, `POST /api/reservoir/recipe`. Einträge = `LogEntry` type `reservoir` (run-weit, ohne
  Pflanze) mit `reservoir_action` (wechsel|nachfuellen|messung), `volume_l`, `ec_in`, `ph_in`, `water_temp`, `products`.
  Für RDWC-Durchgänge zeigt `/giessen` die Komponente `Reservoir.vue`, Heute eine Reservoir-Karte, keine Gieß-Hinweise.
  Sensor-Rolle `water_temp` vorbereitet; Push bei Wassertemperatur noch offen (kein Sensor vorhanden).
- Licht-Einheit (0.13.0): `Setup.light_unit` stufe|prozent. `LightModel(points, unit)`, Stufen `UNIT_LEVELS`,
  Tabellenspalten `TABLE_LEVELS`. `ha.num` liest `light.*` als Helligkeit % (aus = 0) und `fan.*` als Drehzahl %.
  Equipment-API `POST /api/setups/{id}/equipment`, `PATCH/DELETE /api/equipment/{id}`, `DELETE /api/light/calibration/{id}`.
- Anzucht (0.15.0): `Setup.kind = "anzucht"` (Anzuchtbox, ohne Sensoren) mit eigenem Dauer-Durchgang; Karteikarte
  „Anzucht“ (immer zuletzt). `services.is_nursery(setup)`. `/api/today` liefert je Eintrag `nursery`, bei Anzucht
  `climate: null`, kein Lichtmodell, `targets` (aktive Zelt-Durchgänge). Klima-Seite zeigt Hinweis, Licht-Seite nur
  Lichtzeiten. `Plant.substrate`, `plant_status.location` (setup_name, nursery).
  Umtopfen/Umzug: `POST /api/plants/{id}/transplant` `{ts, pot_l_from, pot_l_to, pot_height_cm, substrate, target_run_id, text}`
  → Log-Typ `transplant` (Felder `pot_l_from/_to`, `substrate`, `from_run_id`). Umzug setzt `plant.run_id`; Einträge und
  KI-Gespräche folgen immer dem Durchgang der Pflanze (`_follow_run`, auch bei `PATCH /api/plants` mit `run_id`), aus
  pflanzenbezogenen Schädlingsfällen des alten Durchgangs wird sie ausgetragen. Im Eintrags-Formular ist `transplant`
  nicht wählbar (nur über die Pflanze). Reine Datenkorrektur = `PATCH run_id`, kein Umtopf-Ereignis anlegen.
- Dosis je Pflanze/Intervall (0.16.0): `Product.dose_basis` (liter|pflanze), `interval_days`, `min_day` (Tag seit Keimung,
  gilt in Stufe veg). Bei `pflanze` ist der Schema-Wert die Menge je Pflanze und Gabe; `build_recipe` rechnet
  per_l = Dosis × Pflanzen ÷ Kannenliter, Item trägt `per_plant`; fällig nur, wenn keine Pflanze der Gruppe das Produkt
  in den letzten `interval_days` bekam (aus `recent_logs`, 21 d). `feeding/confirm` loggt `per_plant` als Menge, wenn
  die Dosis nicht geändert wurde. `seed.ensure_extras` trägt beim Start fehlende Zusatzprodukte in alle BioBizz-Schemata
  ein (bisher BoostX `supermicrobes_boostx`: 3 g, veg–bloom_8, 14 d, ab Tag 22). „Je Pflanze“ steht nicht wörtlich auf
  dem Etikett (nur „3 g mit Wasser“) – Kilian kann es im Gieß-Fenster ändern.
- Tests: `cd grow_tagebuch/backend && python -m pytest -q` (Stand: 60 grün, Stand 0.16.0). KI-Test heißt `test_zz_ai_chat.py`,
  damit er nach `test_flow` läuft (gemeinsame Test-DB).

## Release-Ablauf (immer so)

1. Version in `grow_tagebuch/config.yaml` und `backend/app/__init__.py` erhöhen, Eintrag oben in `CHANGELOG.md`.
2. Tests, `cd grow_tagebuch/frontend && npx vite build`.
3. Commit als `git -c user.name="Morbilus85" -c user.email="morbilus@googlemail.com" commit …`, push auf `main`.
4. In HA `ha_manage_app action=check_updates`, dann `action=update` – **selbst installieren** (Kilians Wunsch seit 07.11.2026).
   Folgeschritte (z. B. Sorten neu recherchieren) ebenfalls selbst über die API erledigen, nicht an Kilian delegieren.
5. UI-Änderungen vorher lokal mit Playwright prüfen (Server mit `GROW_DATA_DIR=<scratch>` starten, PID merken – kein `pkill -f`).

## Home Assistant

- Add-on-Slug `a5231e4c_grow_tagebuch`. Live-Daten über `ha_manage_app slug=… port=8099 path=/api/…` (GET/POST/PATCH/DELETE).
  Seit 13.12.2026 geht der Ingress-Weg ohne `port` nicht mehr (Fehler COMPONENT_NOT_INSTALLED, HA-MCP ohne
  ha_mcp_tools-Komponente) – direkt über Port 8099 funktioniert.
  Logs über `ha_get_logs source=supervisor slug=…`. `POST /api/strains/{id}/refresh` dauert ca. 1 min →
  Proxy-Timeout nach 30 s ist normal, läuft weiter; Log „Sorten-Recherche für … gespeichert“ abwarten, dann `GET /api/strains` prüfen (`info.updated_at`). In `python_transform` kein `|`-Operator.
  HA-Werkzeuge laufen über Kilians Desktop-App (`mcp__remote-devices__Home_Assistant__*`, per ToolSearch laden) – nur
  erreichbar, wenn der Chat in der Desktop-App offen ist. Der Browser-Bereich taugt für HA nicht (lädt nicht).
- Sorten-Recherche (Structured Outputs, Websuche max. 3): **nur Breeder-Angaben** (Kilians Entscheidung 07.11.2026),
  Seedfinder nur als Ersatz für fehlende Breeder-Punkte. Grower-/Forenwerte, Mitteln und Nachrecherche (0.7.4–0.7.11)
  wurden in 0.8.0 bewusst wieder entfernt – nicht erneut einbauen. Realistischere Werte trägt Kilian ggf. von Hand ein.
- Regeln: App liest HA nur, schaltet nie. Automationen „Growzelt-Heizung“ und „Heizmatte“ hat Kilian bewusst deaktiviert –
  nicht ohne Rückfrage aktivieren. Neue HA-Automationen nur deaktiviert anlegen; größere Änderungen vorher vorschlagen.
- Sensoren Zelt 1: `sensor.homegrow_probe_sensor_sonden_*` (Temperatur, Luftfeuchtigkeit, VPD), Lampe Stufe
  `sensor.homegrow_port_2_aktuelle_leistung`, Lampe an/aus `binary_sensor.homegrow_port_2_zustand`, Abluft Port 1,
  Heizung `switch.steckdose_growzelt_heizung`, Heizmatte `switch.steckdose_heizmatte`, Raum `sensor.sensor_display_grow_room_*`.
- Sensoren Zelt 2 (M5Stack/ESPHome „growzelt-steuerung“): `sensor.growzelt_steuerung_growzelt_temperatur`, `…_luftfeuchte`,
  VPD `sensor.zelt_2_vpd` (Template), Lampe `light.growzelt_steuerung_growzelt_lampe` (0–10 V, Helligkeit = Dimmung %),
  Abluft `fan.growzelt_steuerung_growzelt_abluft` (%). Kein Raumsensor, keine Heizung, kein Wassertemperatur-Sensor.
  HA-Automationen „Abluft Zelt 2 – Grundstufe & Notfall“ und „Growzelt Lichtplan“ steuern – die App liest nur.
- ntfy: Topic `grow_HA_Tagebuxh_App` auf ntfy.sh (so von Kilian vorgegeben, in der App gespeichert). Aufgaben täglich 08:00,
  Klima-Alarm Standard (deutliche Abweichung > 30 min, Wiederholung 3 h), Sensor-Ausfall 30 min. Kein HA-Notify – App bleibt lesend.
- Claude-API-Schlüssel steht in der Add-on-Konfiguration (`anthropic_api_key`), nie im Code. Schlüssel ist auf Workspace „Default“ beschränkt.

## Setup (Stand 01.11.2026)

- Zelt ca. 80×80×180, AC-Infinity-Controller, Lampe Ionframe EVO4 (Stufen 1–10, Port 2), Lichtplan 20/4 für Autos,
  Lichtkalibrierung in `docs/messungen/licht_ionframe_evo4.csv`. Stufe 4 (seit 18.11.), 60 cm.
- 20-l-Stofftöpfe, Floragard Grow Mix Organic + 10–20 % BioBizz Wurmhumus, Pflanzloch mit Light-Mix. Leitungswasser Essen
  (EC 0,47, pH 7,9). Nur organisch, BioBizz + eigene Zusätze. Haushalt 3 Erwachsene → KCanG-Limit 9 Pflanzen.

- Zelt 2 „Abstellraum“: Homebox 100×100×200, Spider Farmer SE5000 (gedimmt per M5Stack DAC2), Abluft Prima Klima
  160 mm EC mit Filter, RDWC Growrilla (3 Töpfe), CANNA Aqua. Lichtplan 18/6 16:00–10:00 (Licht nachts wegen unbeheiztem Abstellraum; 08.–10.12.2026
  testweise 06:00–00:00 → nachts ohne Licht min. 20,0 °C, mit Aus 10–16 Uhr 20,5–21 °C; Kilian: zurück auf nachts). Helfer `input_datetime.growzelt_licht_an/_aus`. Lichtmessung 25.11.2026 in `docs/messungen/licht_se5000.csv` (Mitte 30/45/60 cm × 25/50/75/100 %,
  Rand bei 45 cm/75 %; vorne links bei offenem Reißverschluss ungültig, nicht in der App). Randpunkte: B hinten rechts,
  C vorne rechts, D vorne links, E hinten links. Leitungswasser gemessen EC 0,44.

## Aktueller Stand der Daten

- Durchgang 3 „White Truffle Auto + Blueberry Auto – Herbst 2026“ (ID 3, aktiv, Lampe Stufe 4 / 60 cm, 20/4 ab 06:00):
  - Pflanze 1 (ID 7): White Truffle Auto (Strain-ID 2), eingeweicht 31.10. 23:10, gesetzt 01.11., aufgelaufen 03.11.2026.
  - Pflanze 2 (ID 8) „Keimt nicht“ und Pflanze 3 (ID 9) „Keimling eingegangen“: am 07.11.2026 abgebrochen.
  - Pflanze 4 + 5 (ID 10/11): Blueberry Automatic (Zamnesia, Strain-ID 3), Nachzügler, 3 Blueberry-Samen Reserve, H2O2 eingeweicht
    07.11.2026 17:03/17:05, noch nicht gesetzt. Plan: erst mit Keimwurzel 0,5–1 cm setzen, je Topf den schwächeren später abbrechen.
  - Keine White-Truffle-Samen mehr vorrätig.
- Durchgang 4 „Royal THCV – Herbst 2026“ (ID 4, Zelt 2, aktiv, Start 25.11.2026): am 08.12.2026 auf Medium Erde umgestellt
  (Kilian: mindestens der erste Durchgang in Zelt 2 auf Erde), Erde 1 + Schema 1. Pflanzen 1–3 (ID 15–17): Royal THCV
  (Royal Queen Seeds, Strain-ID 4, feminisiert, photoperiodisch), H2O2 eingeweicht 08.12.2026 ca. 15:30. Topfgröße offen (Kilian entscheidet noch).
  Durchgangs-Notiz auf Erde angepasst (08.12.2026). Seit 13.12.2026 ohne Pflanzen (Royal THCV stehen in der Anzucht).
  Auf Kilians Wunsch seit 13.12.2026 Lampe Zelt 2 aus und HA-Automation „Growzelt Lichtplan“ deaktiviert (Strom sparen)
  sowie Abluft Zelt 2 aus und Automation „Abluft Zelt 2 – Grundstufe & Notfall“ deaktiviert – beim Umzug der Pflanzen
  beides wieder aktivieren. Achtung: Nach M5Stack-Neustart läuft die Abluft per on_boot wieder mit 15 %.
- Anzuchtbox (Setup 3, AC Infinity Anzuchthaus Light Kit, 5×8-Schale, keine Sensoren), Durchgang 5 „Anzucht“ (Dauer-
  Durchgang, Licht 16/8 06:00–22:00, Wasser 1, Schema 1, keine Erde zugeordnet). Pflanzen 15 + 16 Royal THCV (Plagron
  Light Mix, Zelle der 5×8-Schale, Topfgröße leer) – am 13.12. per Korrektur aus Durchgang 4 verschoben; Ziel später
  Zelt 2 (Durchgang 4) per Umzug. Pflanze 17 (dritter Samen, nicht gekeimt) existiert nicht mehr (gelöscht).
- Durchgang 1 „Strawberry Cough Auto – Herbst 2026“: abgebrochen (zu tief gesetzt, kein Trieb), bleibt als Verlauf.
- Schädlingsfall 1 Trauermücken (zeltweit, in Behandlung, Nematoden bestellt), hängt an Durchgang 3.
- Aufgaben: pH-Meter kalibrieren (14 d), Gelbtafeln prüfen (7 d), Töpfe drehen (7 d).

## Offen

- Zelt 2 / RDWC: Wassertemperatur-Sensor fehlt (dann Rolle `water_temp` setzen und Push > 22 °C bauen). Abstand
  Lampe–Spitze im Durchgang eintragen, sobald Pflanzen stehen. Klima-Zielbereiche sind noch nicht RDWC-spezifisch.

- Dosierungen von den Etiketten nachtragen, sobald Kilian Fotos schickt (DiMikro, Rootmax, Ackerschachtelhalm,
  Brennnesselpulver, Aloe-Puder, Neem Cake, CalMag).
- Phase 1b: ntfy-Push erledigt (0.9.0). Topfgewicht-Lernen bewusst erst beim nächsten Durchgang (Kilian 08.11.2026:
  Erde schon feucht, keine Waage; dann Topf mit trockener Erde vor dem ersten Gießen wiegen). Export (CSV) offen.
- Phase 2: Foto-Check + freie Frage erledigt (0.12.0). Offen: KI-Düngeempfehlung gegen Regel-Rezept, Erntefenster
  (Trichome), ggf. Websuche im Chat. Zeltweiter Foto-Check aller Pflanzen bewusst nicht (Kilian 13.11.2026).

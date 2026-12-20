"""Datenmodell Grow-Tagebuch (SQLModel / SQLite)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


# ---------------------------------------------------------------- Stammdaten

class Setup(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    kind: str = "zelt"  # zelt | anzucht (Anzuchtbox, ohne Sensoren) | hochbeet | freiland
    indoor: bool = True
    width_cm: Optional[int] = None
    depth_cm: Optional[int] = None
    height_cm: Optional[int] = None
    lamp_hang_cm: int = 15  # Aufhängung + Lampenkörper, geht von der Höhe ab
    notes: str = ""
    medium: str = "erde"  # erde | rdwc – nur Vorauswahl für neue Durchgänge, maßgeblich ist Run.medium
    status: str = "aktiv"  # geplant | aktiv | abgebaut
    lamp: str = ""  # z. B. „Spider Farmer SE5000“
    leaf_offset: Optional[float] = 1.0  # Blatt so viel °C kühler als Luft (negativ = wärmer), für Blatt-VPD
    light_unit: str = "stufe"  # stufe (1–10, AC Infinity) | prozent (Dimmung 0–100 %, z. B. SE5000 über 0–10 V)


class Equipment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    setup_id: int = Field(foreign_key="setup.id")
    category: str  # zelt, licht, abluft, filter, umluft, controller, heizmatte, heizung, topf, messgeraet, sonstiges
    brand: str = ""
    model: str = ""
    specs: dict = Field(default_factory=dict, sa_column=Column(JSON))
    notes: str = ""


class SensorMapping(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    setup_id: int = Field(foreign_key="setup.id")
    role: str  # temp, rh, vpd, light_level, light_on, exhaust_level, heater_switch, heatmat_switch, room_temp, room_rh
    entity_id: str


class SoilProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    schedule_type: str = "all_mix"  # all_mix (vorgedüngt) | light_mix
    prefertilized_weeks: int = 4
    worm_humus_pct: int = 0
    components: list = Field(default_factory=list, sa_column=Column(JSON))
    notes: str = ""
    product: str = ""  # Handelsname für die Recherche, z. B. „Floragard Grow Mix Organic“
    info: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # Steckbrief aus dem Internet


class WaterProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    source: str = "leitung"
    ec: Optional[float] = None
    ph: Optional[float] = None
    ca_mg_l: Optional[float] = None
    mg_mg_l: Optional[float] = None
    na_mg_l: Optional[float] = None
    k_mg_l: Optional[float] = None
    cl_mg_l: Optional[float] = None
    so4_mg_l: Optional[float] = None
    no3_mg_l: Optional[float] = None
    acid_capacity_mmol: Optional[float] = None
    hardness_dh: Optional[float] = None
    carbonate_hardness_dh: Optional[float] = None
    measured_on: Optional[date] = None
    source_url: str = ""
    city: str = ""  # Ort/Stadtteil für die Recherche
    info: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # Versorger, Analyse, Quellen


class Product(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)  # z. B. biobizz_bio_grow
    name: str
    brand: str = ""
    kind: str  # base, stimulant, root, microbial, carbs, amendment, plant_protection, ph, calmag
    form: str = "fluessig"  # fluessig | pulver | fest
    unit: str = "ml"  # ml | g | Tropfen
    application: list = Field(default_factory=list, sa_column=Column(JSON))  # giessen, spray, einmischen, topdress
    label_dose_min: Optional[float] = None  # pro Liter Gießwasser
    label_dose_max: Optional[float] = None
    effect_group: str = ""  # Doppelungswarnung
    in_stock: bool = True
    notes: str = ""
    # Gabe je Pflanze statt je Liter (z. B. Mikrobenpulver „3 g alle 2 Wochen“); Schema-Dosis = Menge je Pflanze
    dose_basis: str = "liter"  # liter | pflanze
    interval_days: Optional[int] = None  # nur alle n Tage geben
    min_day: Optional[int] = None  # frühestens ab Tag n nach Keimung (Wachstumsphase)


class FeedingSchedule(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    brand: str
    name: str
    schedule_type: str  # all_mix | light_mix
    version: str = ""
    source_url: str = ""
    retrieved_on: Optional[date] = None


class ScheduleEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    schedule_id: int = Field(foreign_key="feedingschedule.id")
    stage: str  # seedling, veg, bloom_1..bloom_8
    product_key: str
    dose_per_l: float


class Strain(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    breeder: str = ""
    auto: bool = True
    seed_to_harvest_days: Optional[int] = None  # Autos
    flowering_days: Optional[int] = None  # Photos
    max_height_cm: Optional[int] = None
    genetics: str = ""
    notes: str = ""
    info: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # Steckbrief (Typ, THC, Ertrag, Training, Quellen …)


class LightCalibration(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    setup_id: int = Field(foreign_key="setup.id")
    measured_on: date
    distance_cm: int
    level: int
    point: str = "A"  # A = Mitte, B-E = Rand
    ppfd: float


# ---------------------------------------------------------------- Runs

class Run(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    setup_id: int = Field(foreign_key="setup.id")
    soil_id: Optional[int] = Field(default=None, foreign_key="soilprofile.id")
    water_id: Optional[int] = Field(default=None, foreign_key="waterprofile.id")
    schedule_id: Optional[int] = Field(default=None, foreign_key="feedingschedule.id")
    medium: Optional[str] = None  # erde | rdwc, beim Start gewählt (leer = vom Zelt, nur Altbestand)
    start_date: date
    status: str = "aktiv"  # geplant, aktiv, ernte, trocknung, curing, abgeschlossen, abgebrochen
    ended_on: Optional[date] = None
    end_reason: str = ""
    name_auto: bool = False  # Name wird aus Sorte + Saison erzeugt, bis er von Hand geändert wird
    light_hours: float = 20
    light_on_time: str = "06:00"
    light_level: Optional[int] = None
    lamp_distance_cm: Optional[int] = None  # Lampe -> Pflanzenspitze (bzw. Erde bei Keimling)
    notes: str = ""


class Plant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="run.id")
    strain_id: Optional[int] = Field(default=None, foreign_key="strain.id")
    name: str
    pot_l: Optional[float] = None
    pot_height_cm: int = 30
    substrate: str = ""  # aktuelles Substrat, z. B. „Plagron Light Mix“ (Umtopfen setzt es)
    germ_method: Optional[str] = None  # Schlüssel aus germination_data
    soaked_at: Optional[datetime] = None  # genauer Startzeitpunkt des Einweichens
    soaked_on: Optional[date] = None
    planted_on: Optional[date] = None
    sprouted_on: Optional[date] = None
    preflower_on: Optional[date] = None  # bestätigt
    flip_on: Optional[date] = None  # Photos: Umstellung 12/12
    harvested_on: Optional[date] = None
    status: str = "aktiv"  # aktiv, geerntet, eingegangen, abgebrochen
    ended_on: Optional[date] = None
    end_reason: str = ""
    feed_factor: float = 1.0  # manueller Stärkefaktor (wirkt auf das Schema)
    mg_deficiency_flag: bool = False
    notes: str = ""


class PestCase(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="run.id", index=True)
    pest_key: str
    name: str
    scope: str = "zelt"  # zelt | pflanzen
    plant_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    status: str = "offen"  # offen | behandlung | erledigt
    severity: int = 1  # 1 leicht, 2 mittel, 3 stark
    started_on: date
    closed_on: Optional[date] = None
    notes: str = ""


class LogEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    plant_id: Optional[int] = Field(default=None, foreign_key="plant.id", index=True)
    run_id: int = Field(foreign_key="run.id", index=True)
    ts: datetime = Field(default_factory=now, index=True)
    type: str  # transplant, watering, feeding, foliar, top_dress, training, defoliation, observation, problem, pest, measurement, phase, harvest, note
    text: str = ""
    tags: list = Field(default_factory=list, sa_column=Column(JSON))
    # Gießen
    volume_l: Optional[float] = None
    ph_in: Optional[float] = None
    ec_in: Optional[float] = None
    runoff_l: Optional[float] = None
    ph_runoff: Optional[float] = None
    ec_runoff: Optional[float] = None
    pot_weight_kg: Optional[float] = None
    ph_down_ml_per_l: Optional[float] = None
    # Messung
    height_cm: Optional[float] = None
    lamp_distance_cm: Optional[float] = None
    nodes: Optional[int] = None  # Anzahl Nodien am Haupttrieb
    # Training
    technique_key: Optional[str] = None
    # Umtopfen / Umzug (type=transplant)
    pot_l_from: Optional[float] = None
    pot_l_to: Optional[float] = None
    substrate: Optional[str] = None
    from_run_id: Optional[int] = None  # Umzug: vorheriger Durchgang (kein FK, nur Verweis)
    # Produkte: [{product_key, amount, unit, per_l, application}]
    products: list = Field(default_factory=list, sa_column=Column(JSON))
    # RDWC-Reservoir (type=reservoir)
    reservoir_action: Optional[str] = None  # wechsel | nachfuellen | messung
    water_temp: Optional[float] = None
    # Schädlinge / Probleme
    severity: Optional[int] = None  # 1-3
    case_id: Optional[int] = Field(default=None, foreign_key="pestcase.id", index=True)


class Photo(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    log_id: int = Field(foreign_key="logentry.id", index=True)
    filename: str
    taken_at: datetime = Field(default_factory=now)
    width: Optional[int] = None
    height: Optional[int] = None


class ClimateSample(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    setup_id: int = Field(foreign_key="setup.id", index=True)
    ts: datetime = Field(index=True)
    temp: Optional[float] = None
    rh: Optional[float] = None
    vpd: Optional[float] = None
    temp_min: Optional[float] = None
    temp_max: Optional[float] = None
    rh_min: Optional[float] = None
    rh_max: Optional[float] = None
    light_level: Optional[float] = None
    heater_on: Optional[bool] = None
    heatmat_on: Optional[bool] = None
    aggregated: bool = False


class SoilBatch(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    recipe_key: str
    volume_l: float
    choices: dict = Field(default_factory=dict, sa_column=Column(JSON))
    calc: dict = Field(default_factory=dict, sa_column=Column(JSON))  # Rezept-Snapshot mit Mengen
    started_on: date
    ready_on: Optional[date] = None
    status: str = "reift"  # reift | fertig | verwendet
    soil_id: Optional[int] = Field(default=None, foreign_key="soilprofile.id")
    notes: str = ""


class Task(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: Optional[int] = Field(default=None, foreign_key="run.id")
    batch_id: Optional[int] = Field(default=None, foreign_key="soilbatch.id")
    case_id: Optional[int] = Field(default=None, foreign_key="pestcase.id")
    title: str
    interval_days: Optional[int] = None  # None = einmalig
    due_on: date
    last_done_on: Optional[date] = None
    active: bool = True
    notes: str = ""


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: dict = Field(default_factory=dict, sa_column=Column(JSON))


class TrainingTechnique(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    name: str
    aka: str = ""
    category: str  # lst | hst | schnitt | methode
    stress: str  # sehr_niedrig | niedrig | mittel | hoch
    auto: str  # empfohlen | bedingt | abraten
    photo: str  # empfohlen | bedingt | abraten
    goal: str = ""
    summary: str = ""
    when: str = ""
    auto_note: str = ""
    steps: list = Field(default_factory=list, sa_column=Column(JSON))
    mistakes: list = Field(default_factory=list, sa_column=Column(JSON))
    tools: list = Field(default_factory=list, sa_column=Column(JSON))
    combines_with: list = Field(default_factory=list, sa_column=Column(JSON))
    window: dict = Field(default_factory=dict, sa_column=Column(JSON))  # Regeln für die Bewertung
    recovery_days: int = 0
    height_control: bool = False
    builtin: bool = True
    my_notes: str = ""


# ---------------------------------------------------------------- KI-Gespräche

class AiChat(SQLModel, table=True):
    """Begutachtung („check“, mit Fotos) oder freie Frage („frage“) – an einer Pflanze oder einem Zelt."""
    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = "check"  # check | frage
    plant_id: Optional[int] = Field(default=None, foreign_key="plant.id", index=True)
    setup_id: Optional[int] = Field(default=None, foreign_key="setup.id", index=True)
    run_id: Optional[int] = Field(default=None, foreign_key="run.id")
    title: str = ""
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)
    ampel: str = ""  # unauffaellig | beobachten | handeln
    summary: str = ""  # Fazit, Vergleichsbasis für den nächsten Check
    busy: bool = False
    error: str = ""
    cost_usd: float = 0.0
    log_id: Optional[int] = Field(default=None, foreign_key="logentry.id")  # Eintrag im Zeitstrahl (nur Checks)
    context: dict = Field(default_factory=dict, sa_column=Column(JSON))  # Eingabe-Snapshot der ersten Anfrage


class AiMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    chat_id: int = Field(foreign_key="aichat.id", index=True)
    role: str  # user | assistant
    ts: datetime = Field(default_factory=now)
    text: str = ""
    photo_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    data: dict = Field(default_factory=dict, sa_column=Column(JSON))  # strukturierte Antwort
    usage: dict = Field(default_factory=dict, sa_column=Column(JSON))

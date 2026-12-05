import os
import re
import time
import hashlib
import urllib3
from datetime import datetime, timedelta, timezone
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- NASTAVENIA PRE HELMCORE S.R.O. (V5 FINAL - AUTO MODEL DISCOVERY) ---
MIN_VALUE_EUR = 5000.0
MAX_AGE_DAYS = 21

GEMINI_API_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
SUPABASE_URL = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
SUPABASE_SERVICE_KEY = (os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
    "Accept-Language": "sk-SK,sk;q=0.9,en;q=0.8"
}

PRIMARY_ELECTRO = [
    "elektroinštal", "elektromontáž", "rozvádzač", "silnoprúd", "slaboprúd",
    "bleskozvod", "hvi ", "uzemnen", "fotovolt", "ftv", "solárn", "menič",
    "eps", "požiarna signalizácia", "hlasová signalizácia", "hsp",
    "cbs", "centrálny batériový", "núdzové osvetlenie",
    "ezs", "zabezpečovac", "poplachov", "kamerov", "cctv", "videovrátnik", "prístupový systém",
    "dali", "ampio", "knx", "inteligentná elektro", "smart elektro",
    "štruktúrovaná kabeláž", "šks", "optick", "optika", "metalick", "datové rozvody",
    "revízi", "opaos", "vtz elektrick", "odborná prehliadka",
    "nn prípojk", "prípojka nn", "vsd", "trafostanic", "kompenzáci",
    "meranie a regulácia", "mar ", "verejné osvetlenie", "rekonštrukcia osvetlenia",
    "led osvetlen", "nabíjacia stanica", "wallbox", "elektromobil"
]

SECONDARY_BUILDING = [
    "výrobná hala", "skladová hala", "priemyselná hala", "logistik", "bytový dom",
    "rekonštrukcia objektu", "rekonštrukcia budovy", "stavebné úpravy", "zateplenie",
    "zníženie energetickej náročnosti", "modernizácia budovy", "novostavba", "nadstavba",
    "rekonštrukcia základnej školy", "rekonštrukcia materskej školy", "domov sociálnych služieb",
    "pavilón", "nemocnic", "poliklinik", "kultúrny dom", "obecný úrad", "športová hala"
]

EXCLUDE_KEYWORDS = [
    "oprava výtlkov", "vodorovné dopravné značenie", "kosenie", "zimná údržba",
    "dodávka potravín", "stravovanie", "upratovacie služby", "kancelársky papier",
    "poistenie", "právne služby", "odvoz odpadu", "osobný automobil",
    "dodávka elektrickej energie", "združená dodávka elektriny", "dodávka plynu",
    "toner", "zdravotnícky materiál", "lieky", "strážna služba", "autobus", "palivové drevo"
]

EAST_LOCATIONS = {
    "košic": "Košice", "kosic": "Košice", "šaca": "Košice-Šaca", "saca": "Košice-Šaca",
    "valalik": "Valaliky (KE)", "kechnec": "Kechnec (KE)", "hanisk": "Haniska (KE)",
    "čaňa": "Čaňa (KE)", "cana": "Čaňa (KE)", "bidovc": "Bidovce (KE)", "ždaňa": "Ždaňa (KE)",
    "veľká ida": "Veľká Ida (KE)", "velka ida": "Veľká Ida (KE)", "seniakovc": "Seniakovce",
    "moldav": "Moldava nad Bodvou", "jasov": "Jasov (KE)", "medzev": "Medzev (KE)",
    "slaneck": "Slanec (KE)", "družstevná": "Družstevná pri Hornáde", "rozhanovc": "Rozhanovce (KE)",
    "prešov": "Prešov", "presov": "Prešov", "veľký šariš": "Veľký Šariš", "ľubotic": "Ľubotice (PO)",
    "poprad": "Poprad", "spišsk": "Spišská Nová Ves", "spissk": "Spišská Nová Ves",
    "michalov": "Michalovce", "humenn": "Humenné", "trebišov": "Trebišov",
    "trebisov": "Trebišov", "rožňav": "Rožňava", "roznava": "Rožňava",
    "bardejov": "Bardejov", "sabinov": "Sabinov", "vranov": "Vranov nad Topľou",
    "svidník": "Svidník", "svidnik": "Svidník", "kežmar": "Kežmarok",
    "kezmar": "Kežmarok", "stará ľubov": "Stará Ľubovňa", "stara lubov": "Stará Ľubovňa",
    "snin": "Snina", "gelnica": "Gelnica", "stropkov": "Stropkov",
    "krompach": "Krompachy", "sečovc": "Sečovce", "strážsk": "Strážske",
    "veľké kapušan": "Veľké Kapušany", "kráľovský chlmec": "Kráľovský Chlmec",
    "čierna nad tisou": "Čierna nad Tisou", "sobranc": "Sobrance",
    "medzilaborc": "Medzilaborce", "lipan": "Lipany", "giraltovc": "Giraltovce",
    "hanušovc": "Hanušovce nad Topľou", "svit": "Svit", "vysoké tatry": "Vysoké Tatry",
    "levoča": "Levoča", "levoca": "Levoča", "dobšin": "Dobšiná",
    "košický kraj": "Košický kraj", "kosicky kraj": "Košický kraj",
    "prešovský kraj": "Prešovský kraj", "presovsky kraj": "Prešovský kraj",
    "košický samosprávny": "Košický kraj (KSK)", "prešovský samosprávny": "Prešovský kraj (PSK)",
    "tuke": "Košice (TUKE)", "upjš": "Košice (UPJŠ)", "unlp": "Košice (UNLP)",
    "letisko košice": "Letisko Košice", "východoslovensk": "Východné Slovensko",
    "vvs, a.s.": "Východné Slovensko (VVS)", "teko": "Košice (TEKO)", "dpmk": "Košice (DPMK)", "bpmk": "Košice (BPMK)"
}

WEST_CENTRAL_CITIES = [
    "bratislava", "trnava", "trenčín", "nitra", "žilina", "banská bystrica",
    "zvolen", "martin", "prievidza", "piešťany", "komárno", "nové zámky",
    "levice", "lučenec", "rimavská sobota", "čadca", "ružomberok", "liptovský mikuláš",
    "dubnica", "považská bystrica", "senec", "pezinok", "malacky", "skalica",
    "topoľčany", "topolčany", "hlohovec", "sládkovičovo", "sliač", "dunajská streda",
    "galanta", "šaľa", "partizánske", "handlová", "brezno", "detva", "kysucké nové mesto"
]


class SingleEvaluation(BaseModel):
    index: int
    is_relevant: bool
    opportunity_type: str = Field(description="PRIAMA_ZAKAZKA | SUBDODAVKA_B2B | SUKROMNY_INVESTOR")
    score: int = Field(description="0 až 100")
    tags: list[str] = Field(description="Štítky z: ROZVÁDZAČE, ELEKTRO / NN, PRÍPOJKY, BLESKOZVOD / HVI, EPS / HSP, CBS, AJAX / EZS, CCTV / VTO, FTV, OPTIKA / ŠKS, SMART / DALI, REVÍZIE, SUBDODÁVKA")
    estimated_value_eur: float
    location: str
    partner_name: str = Field(description="Názov obstarávateľa alebo víťaznej stavebnej firmy / investora")
    summary: str
    helmcore_advantage: str
    red_flags: list[str] = Field(description="Výkričníky/riziká alebo prázdny zoznam")
    deadline_text: str
    deadline_iso: str = Field(description="Dátum uzávierky YYYY-MM-DD alebo prázdny reťazec")


class BatchEvaluation(BaseModel):
    items: list[SingleEvaluation]


# --- SUPABASE DATABÁZOVÁ VRSTVA ---
def sb_headers(prefer: str = "") -> dict:
    h = {
        "apikey": SUPABASE_SERVICE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
        "Content-Type": "application/json"
    }
    if prefer:
        h["Prefer"] = prefer
    return h


def load_seen_ids() -> set:
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        raise RuntimeError("Chýba SUPABASE_URL alebo SUPABASE_SERVICE_ROLE_KEY v GitHub Secrets!")
    seen = set()
    for table in ("radar_seen_ids", "radar_tenders"):
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/{table}?select=id&limit=10000",
            headers=sb_headers(),
            timeout=20
        )
        if resp.status_code == 200:
            for row in resp.json():
                seen.add(row["id"])
        else:
            print(f"⚠️ Upozornenie pri čítaní {table} ({resp.status_code}): {resp.text[:180]}")
    return seen


def save_seen_ids_batch(new_ids: list[str]):
    if not new_ids:
        return
    payload = [{"id": tid} for tid in new_ids]
    resp = requests.post(
        f"{SUPABASE_URL}/rest/v1/radar_seen_ids?on_conflict=id",
        headers=sb_headers("resolution=ignore-duplicates,return=minimal"),
        json=payload,
        timeout=20
    )
    if resp.status_code not in (200, 201, 204):
        print(f"⚠️ Chyba zápisu seen_ids ({resp.status_code}): {resp.text[:180]}")


def insert_tenders_to_supabase(records: list[dict]) -> bool:
    if not records:
        return True
    resp = requests.post(
        f"{SUPABASE_URL}/rest/v1/radar_tenders?on_conflict=id",
        headers=sb_headers("resolution=ignore-duplicates,return=minimal"),
        json=records,
        timeout=25
    )
    if resp.status_code not in (200, 201, 204):
        print(f"❌ Chyba zápisu do Supabase ({resp.status_code}): {resp.text[:300]}")
        return False
    print(f"✅ Do Supabase úspešne uložených {len(records)} nových príležitostí.")
    return True


def cleanup_expired_tenders():
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        return
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)).isoformat()
    seen_cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()

    try:
        requests.delete(
            f"{SUPABASE_URL}/rest/v1/radar_tenders?status=in.(new,ignored)&deadline_iso=lt.{today_iso}",
            headers=sb_headers(),
            timeout=15
        )
        requests.delete(
            f"{SUPABASE_URL}/rest/v1/radar_tenders?status=in.(new,ignored)&found_at=lt.{cutoff_iso}",
            headers=sb_headers(),
            timeout=15
        )
        requests.delete(
            f"{SUPABASE_URL}/rest/v1/radar_seen_ids?seen_at=lt.{seen_cutoff}",
            headers=sb_headers(),
            timeout=15
        )
    except Exception as e:
        print(f"⚠️ Upozornenie pri čistení starých záznamov: {e}")


# --- AUTOMATICKÁ DETEKCIA DOSTUPNÝCH GEMINI MODELOV (0% ŠANCA NA 404) ---
def discover_working_gemini_models(client: genai.Client) -> list[str]:
    preferred_order = [
        "gemini-3-flash-preview",
        "gemini-3.1-flash-lite-preview",
        "gemini-3.1-pro-preview",
        "gemini-flash-latest",
        "gemini-2.5-flash",
    ]
    available = []
    try:
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            actions = getattr(m, "supported_actions", None) or []
            if "gemini" not in name.lower():
                continue
            if any(bad in name.lower() for bad in ["embedding", "imagen", "veo", "tts", "audio", "vision"]):
                continue
            if actions and "generateContent" not in actions:
                continue
            available.append(name)
    except Exception as e:
        print(f"⚠️ Nepodarilo sa načítať zoznam modelov ({e}), použijem predvolené poradie.")
        return preferred_order

    ordered = [m for m in preferred_order if m in available]
    for m in available:
        if "flash" in m.lower() and m not in ordered:
            ordered.append(m)
    for m in available:
        if "pro" in m.lower() and m not in ordered:
            ordered.append(m)

    final_list = ordered[:4] if ordered else preferred_order
    print(f"🤖 Aktívne AI modely pre tento API kľúč: {final_list}")
    return final_list


# --- POMOCNÉ FUNKCIE ---
def make_id(source: str, title: str, url: str) -> str:
    clean_url = url.split("?")[0].strip().rstrip("/")
    raw = f"{source}:{title.strip().lower()[:100]}:{clean_url}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def detect_east_location(text: str) -> str | None:
    t = text.lower()
    for key, label in EAST_LOCATIONS.items():
        if key in t:
            return label
    return None


def should_skip_by_region(text: str) -> bool:
    if detect_east_location(text):
        return False
    t = text.lower()
    return any(city in t for city in WEST_CENTRAL_CITIES)


def parse_eur_amount(text: str) -> float:
    m = re.search(r"(\d[\d\s\xa0]{1,12}(?:,\d{1,2})?)\s*(?:€|EUR)", text, re.IGNORECASE)
    if not m:
        return 0.0
    cleaned = m.group(1).replace(" ", "").replace("\xa0", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def extract_dates(text: str) -> tuple[str, str]:
    m = re.search(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(202\d)(?:\s+(\d{1,2}:\d{2}))?", text)
    if not m:
        return ("Otvorené / Podľa portálu", "")
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    time_part = f" {m.group(4)}" if m.group(4) else ""
    try:
        iso_str = f"{year:04d}-{month:02d}-{day:02d}"
        datetime.strptime(iso_str, "%Y-%m-%d")
        return (f"{day}.{month}.{year}{time_part}", iso_str)
    except ValueError:
        return ("Otvorené / Podľa portálu", "")


# --- ZBER DÁT (5 ZDROJOVÝCH PILIEROV) ---
def fetch_uvo_evo() -> list:
    results = []
    print("1/5 Sťahujem ÚVO a IS EVO (elektro CPV + stavebné CPV na Východe)...")
    electro_cpvs = [
        "45310000-3", "45311000-0", "45312000-7", "45314000-1",
        "45315000-8", "45316000-5", "45317000-2", "09331200-0",
        "45231400-9", "31210000-1", "50711000-2"
    ]
    building_subcontract_cpvs = ["45210000-2", "45453000-7"]

    seen_urls = set()
    session = requests.Session()
    session.headers.update(HEADERS)

    for cpv in electro_cpvs + building_subcontract_cpvs:
        is_building_only = cpv in building_subcontract_cpvs
        try:
            url = f"https://www.uvo.gov.sk/vyhladavanie/vyhladavanie-zakaziek?cpv={cpv}"
            resp = session.get(url, timeout=16)
            time.sleep(0.35)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for row in soup.select("table tbody tr"):
                cols = [c.get_text(" ", strip=True) for c in row.find_all("td")]
                link_el = row.find("a", href=True)
                if len(cols) >= 2 and link_el:
                    href = link_el["href"]
                    full_url = href if href.startswith("http") else f"https://www.uvo.gov.sk{href}"
                    if full_url in seen_urls:
                        continue
                    joined = " | ".join(cols)
                    if is_building_only and not detect_east_location(joined):
                        continue
                    if should_skip_by_region(joined):
                        continue
                    seen_urls.add(full_url)
                    src = "IS EVO" if "EVO" in joined.upper() else "ÚVO Vestník"
                    results.append({
                        "source": src,
                        "title": cols[0][:180],
                        "raw_text": joined[:550],
                        "url": full_url
                    })
        except Exception:
            continue
    print(f"   -> ÚVO / IS EVO: {len(results)}")
    return results


def fetch_dynamic_portals_playwright() -> list:
    results = []
    print("2/5 Sťahujem JOSEPHINE, EKS Trhovisko, TenderArena, eZakazky a Tendernet...")
    seen = set()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(user_agent=HEADERS["User-Agent"], ignore_https_errors=True)
            page = context.new_page()

            try:
                page.goto("https://josephine.proebiz.com/sk/public-tenders/all", timeout=25000, wait_until="domcontentloaded")
                page.wait_for_timeout(3500)
                for a in page.query_selector_all("a[href]"):
                    href = a.get_attribute("href") or ""
                    txt = a.inner_text().strip()
                    if ("tender" in href or "/sk/" in href) and any(ch.isdigit() for ch in href) and len(txt) > 8:
                        full_url = href if href.startswith("http") else f"https://josephine.proebiz.com{href}"
                        if full_url in seen:
                            continue
                        row_txt = a.evaluate("el => (el.closest('tr, li, div.row, article') || el).innerText") or txt
                        if not should_skip_by_region(row_txt):
                            seen.add(full_url)
                            results.append({
                                "source": "JOSEPHINE",
                                "title": txt[:180],
                                "raw_text": " ".join(row_txt.split())[:500],
                                "url": full_url
                            })
            except Exception as e:
                print(f"   Upozornenie JOSEPHINE: {e}")

            try:
                page.goto("https://www.eks.sk/VerejneZakazky", timeout=25000, wait_until="domcontentloaded")
                page.wait_for_timeout(3500)
                for a in page.query_selector_all("a[href]"):
                    href = a.get_attribute("href") or ""
                    txt = a.inner_text().strip()
                    if len(txt) > 10 and ("zakazk" in href.lower() or "detail" in href.lower() or "opisnyformular" in href.lower()):
                        full_url = href if href.startswith("http") else f"https://www.eks.sk/{href.lstrip('/')}"
                        if full_url in seen:
                            continue
                        row_txt = a.evaluate("el => (el.closest('tr, li, div.row, article') || el).innerText") or txt
                        combined = f"{txt} {row_txt}".lower()
                        if should_skip_by_region(combined):
                            continue
                        if any(k in combined for k in PRIMARY_ELECTRO + SECONDARY_BUILDING) or detect_east_location(combined):
                            seen.add(full_url)
                            results.append({
                                "source": "EKS Trhovisko",
                                "title": txt[:180],
                                "raw_text": " ".join(row_txt.split())[:500],
                                "url": full_url
                            })
            except Exception as e:
                print(f"   Upozornenie EKS: {e}")

            extra_portals = [
                ("eZakazky.sk", "https://www.ezakazky.sk/", "https://www.ezakazky.sk/"),
                ("TenderArena", "https://www.tenderarena.sk/zakazky", "https://www.tenderarena.sk/"),
                ("Tendernet", "https://www.tendernet.sk/zakazky", "https://www.tendernet.sk/")
            ]
            for label, p_url, base in extra_portals:
                try:
                    page.goto(p_url, timeout=20000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2500)
                    for a in page.query_selector_all("a[href]"):
                        href = a.get_attribute("href") or ""
                        txt = a.inner_text().strip()
                        if len(txt) > 12 and any(w in href.lower() for w in ["zakazk", "detail", "tender", "vyzv"]):
                            full_url = href if href.startswith("http") else f"{base}{href.lstrip('/')}"
                            if full_url in seen:
                                continue
                            row_txt = a.evaluate("el => (el.closest('tr, li, div.row, article') || el).innerText") or txt
                            if not should_skip_by_region(f"{txt} {row_txt}"):
                                seen.add(full_url)
                                results.append({
                                    "source": label,
                                    "title": txt[:180],
                                    "raw_text": " ".join(row_txt.split())[:450],
                                    "url": full_url
                                })
                except Exception:
                    continue

            browser.close()
    except Exception as e:
        print(f"   Chyba Playwright: {e}")

    print(f"   -> Dynamické portály spolu: {len(results)}")
    return results


def fetch_crz_b2b_subcontracts() -> list:
    results = []
    print("3/5 Sťahujem CRZ (čerstvo podpísané stavebné a elektro zmluvy v KE/PO na subdodávky)...")
    search_queries = [
        ("elektroinštalácia Košice", 10000),
        ("elektroinštalácia Prešov", 10000),
        ("rekonštrukcia Košice Zmluva o dielo", 35000),
        ("rekonštrukcia Prešov Zmluva o dielo", 35000),
        ("rekonštrukcia Poprad Zmluva o dielo", 35000),
        ("rekonštrukcia Michalovce Zmluva o dielo", 35000),
        ("stavebné práce Košice Zmluva o dielo", 45000),
        ("stavebné práce Prešov Zmluva o dielo", 45000),
        ("zníženie energetickej náročnosti Košice", 50000),
        ("zníženie energetickej náročnosti Prešov", 50000),
        ("fotovoltika Košice", 10000),
        ("bleskozvod Košice", 5000),
    ]
    seen = set()
    for term, min_sum in search_queries:
        try:
            url = (
                f"https://www.crz.gov.sk/2171273-sk/centralny-register-zmluv/"
                f"?art_zs2=&art_predmet={requests.utils.quote(term)}&art_ico=&art_suma_zmluva_od={min_sum}"
            )
            resp = requests.get(url, timeout=16, headers=HEADERS, verify=False)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for row in soup.select("table tr"):
                cols = [c.get_text(" ", strip=True) for c in row.find_all("td")]
                link_el = row.find("a", href=True)
                if len(cols) >= 4 and link_el:
                    href = link_el["href"]
                    if "/zmluva/" not in href:
                        continue
                    full_url = href if href.startswith("http") else f"https://www.crz.gov.sk{href}"
                    if full_url in seen:
                        continue
                    row_joined = " | ".join(cols)
                    if any(ex in row_joined.lower() for ex in EXCLUDE_KEYWORDS):
                        continue
                    if should_skip_by_region(row_joined):
                        continue
                    seen.add(full_url)
                    subject = link_el.get_text(" ", strip=True)[:150]
                    supplier_hint = cols[3] if len(cols) > 3 else ""
                    customer_hint = cols[4] if len(cols) > 4 else ""
                    results.append({
                        "source": "CRZ – Subdodávka B2B",
                        "title": f"[SUBDODÁVKA] {subject}",
                        "raw_text": (
                            f"Víťazný dodávateľ stavby: {supplier_hint} | Objednávateľ: {customer_hint} | "
                            f"Záznam CRZ: {row_joined[:450]}"
                        ),
                        "url": full_url
                    })
        except Exception:
            continue
    print(f"   -> CRZ B2B stavebné príležitosti: {len(results)}")
    return results


def fetch_enviroportal_investments() -> list:
    results = []
    print("4/5 Sťahujem Enviroportál EIA (nové súkromné haly, FTV parky a developerov v KE/PO)...")
    seen = set()
    urls = [
        ("Košický kraj", "https://www.enviroportal.sk/eia/detail-zoznam?kraj=8"),
        ("Prešovský kraj", "https://www.enviroportal.sk/eia/detail-zoznam?kraj=7"),
    ]
    for kraj_lbl, url in urls:
        try:
            resp = requests.get(url, timeout=16, headers=HEADERS, verify=False)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"]
                txt = a.get_text(" ", strip=True)
                if "/eia/detail/" in href and len(txt) > 10:
                    low = txt.lower()
                    if any(k in low for k in ["hala", "park", "fotovolt", "slnečn", "obytn", "polyfunkčn", "priemyseln", "centrum", "sklad", "výrob", "rezidenc"]):
                        full_url = href if href.startswith("http") else f"https://www.enviroportal.sk{href}"
                        if full_url in seen:
                            continue
                        seen.add(full_url)
                        results.append({
                            "source": "Súkromný investor (EIA)",
                            "title": f"[INVESTOR] {txt[:160]}",
                            "raw_text": f"Pripravovaná investícia ({kraj_lbl}) – osloviť investora/generálneho dodávateľa: {txt}",
                            "url": full_url
                        })
        except Exception:
            continue
    print(f"   -> Súkromné investície (EIA): {len(results)}")
    return results


def fetch_eastern_municipal_profiles() -> list:
    results = []
    print("5/5 Kontrolujem priame profily kľúčových obstarávateľov na Východe (KSK, PSK, KE, PO)...")
    profile_urls = [
        ("KSK Košice", "https://www.uvo.gov.sk/vyhladavanie/vyhladavanie-profilov/detail/4284"),
        ("Mesto Košice", "https://www.uvo.gov.sk/vyhladavanie/vyhladavanie-profilov/detail/2809"),
        ("UNLP Košice", "https://www.uvo.gov.sk/vyhladavanie/vyhladavanie-profilov/detail/4644"),
        ("PSK Prešov", "https://www.uvo.gov.sk/vyhladavanie/vyhladavanie-profilov/detail/4289"),
    ]
    seen = set()
    for org_name, url in profile_urls:
        try:
            resp = requests.get(url, timeout=14, headers=HEADERS)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"]
                txt = a.get_text(" ", strip=True)
                if "/zakazka/" in href and len(txt) > 10:
                    low = txt.lower()
                    if any(k in low for k in PRIMARY_ELECTRO + SECONDARY_BUILDING) and not any(ex in low for ex in EXCLUDE_KEYWORDS):
                        full_url = href if href.startswith("http") else f"https://www.uvo.gov.sk{href}"
                        if full_url not in seen:
                            seen.add(full_url)
                            results.append({
                                "source": f"Profil – {org_name}",
                                "title": txt[:180],
                                "raw_text": f"Obstarávateľ: {org_name} | Zákazka: {txt}",
                                "url": full_url
                            })
        except Exception:
            continue
    print(f"   -> Lokálne profily Východ: {len(results)}")
    return results


def enrich_detail_text(item: dict) -> str:
    try:
        resp = requests.get(item["url"], timeout=8, headers=HEADERS, verify=False)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            return soup.get_text(" ", strip=True)[:3000]
    except Exception:
        pass
    return item["raw_text"]


# --- VYHODNOCOVANIE (AI X-RAY + ZÁLOŽNÝ LOKÁLNY FILTER) ---
def infer_local_tags(text: str, source: str) -> list[str]:
    t = text.lower()
    tags = []
    mapping = [
        ("ROZVÁDZAČE", ["rozvádzač"]),
        ("BLESKOZVOD / HVI", ["bleskozvod", "hvi ", "uzemnen"]),
        ("EPS / HSP", ["eps", "požiarna signalizácia", "hlasová signalizácia", "hsp"]),
        ("CBS", ["cbs", "centrálny batériový", "núdzové osvetlenie"]),
        ("AJAX / EZS", ["ezs", "zabezpečovac", "poplachov", "alarm"]),
        ("CCTV / VTO", ["kamerov", "cctv", "videovrátnik", "prístupový"]),
        ("FTV", ["fotovolt", "ftv", "solárn"]),
        ("OPTIKA / ŠKS", ["optick", "optika", "štruktúrovaná kabeláž", "šks", "datové"]),
        ("SMART / DALI", ["dali", "ampio", "knx", "smart"]),
        ("PRÍPOJKY", ["nn prípojk", "prípojka nn"]),
        ("REVÍZIE", ["revízi", "opaos", "odborná prehliadka"]),
        ("ELEKTRO / NN", ["elektroinštal", "elektromontáž", "silnoprúd", "osvetlen"]),
    ]
    for label, kws in mapping:
        if any(k in t for k in kws):
            tags.append(label)
    if "crz" in source.lower() or "investor" in source.lower():
        tags.append("SUBDODÁVKA")
    return tags[:5] or ["ELEKTRO / NN"]


def smart_local_evaluation(batch: list[dict]) -> list[SingleEvaluation]:
    print("⚙️ Používam záložný lokálny technický filter HelMcore...")
    evals = []
    for idx, item in enumerate(batch):
        full_txt = f"{item['title']} {item['raw_text']} {item['detail']}"
        low = full_txt.lower()
        if any(ex in low for ex in EXCLUDE_KEYWORDS):
            continue
        loc = detect_east_location(low)
        if not loc:
            continue

        has_primary = any(kw in low for kw in PRIMARY_ELECTRO)
        has_secondary = any(kw in low for kw in SECONDARY_BUILDING)
        is_crz = "crz" in item["source"].lower()
        is_eia = "investor" in item["source"].lower()

        if not (has_primary or has_secondary or is_crz or is_eia):
            continue

        opp_type = "SUBDODAVKA_B2B" if is_crz else ("SUKROMNY_INVESTOR" if is_eia else "PRIAMA_ZAKAZKA")
        dl_text, dl_iso = extract_dates(full_txt)
        flags = []
        if "22 kv" in low or "vn " in low or "trafostanic" in low:
            flags.append("Pozor: pravdepodobne obsahuje VN 22 kV")
        if "iso 9001" in low or "iso 14001" in low:
            flags.append("Overiť podmienku ISO certifikátu")
        if "zábezpek" in low:
            flags.append("Vyžaduje sa zábezpeka")

        evals.append(SingleEvaluation(
            index=idx,
            is_relevant=True,
            opportunity_type=opp_type,
            score=90 if has_primary else 78,
            tags=infer_local_tags(low, item["source"]),
            estimated_value_eur=parse_eur_amount(full_txt),
            location=loc,
            partner_name="Pozri detail záznamu",
            summary=item["raw_text"][:280],
            helmcore_advantage=(
                "Priama zákazka pre vlastnú partiu (§ 23, VTZ E2/A, výroba NN rozvádzačov, EPS/EZS/bleskozvody/optika)."
                if has_primary else
                "Osloviť víťaznú stavebnú firmu / investora s B2B subdodávkou elektro, rozvádzačov a slaboprúdu v režime prenesenia DPH."
            ),
            red_flags=flags,
            deadline_text=dl_text,
            deadline_iso=dl_iso
        ))
    return evals


def evaluate_batch_with_gemini(client: genai.Client, models_to_try: list[str], batch: list[dict]) -> list[SingleEvaluation]:
    system_prompt = """
    Si hlavný technický a obchodný analytik pre elektroinštalačnú firmu HelMcore s.r.o. (Košice, IČO 57475393, platca DPH).
    Kapacity HelMcore: § 23 vyhl. 508/2009 Z.z., oprávnenie VTZ E2/A, registrácia EVO, vlastná výroba NN rozvádzačov s kusovou skúškou,
    kompletné silnoprúdové elektroinštalácie, NN prípojky, bleskozvody (aj izolované HVI), fotovoltika (FTV),
    EPS (Aritech), HSP, núdzové osvetlenie CBS, alarmy EZS (Ajax), CCTV (Dahua), videovrátniky, smart elektro (Ampio, DALI) a zváranie/zafukovanie optiky.

    Prísne pravidlá filtrovania:
    1. REGIÓN: Iba Východné Slovensko (Košický a Prešovský kraj). Rozhoduje miesto realizácie stavby. Ak je stavba na západnom/strednom Slovensku, vráť is_relevant = false.
    2. ODPAD: Nákup komoditnej elektriny/plynu, autá, kosenie, potraviny, kancelárske potreby, bežné opravy výtlkov bez osvetlenia -> is_relevant = false.
    3. SKÓRE A TYP:
       - PRIAMA_ZAKAZKA (skóre 85-99): Priame zákazky na elektro, rozvádzače, bleskozvody, EPS/HSP/CBS, EZS/CCTV, FTV, optiku, verejné osvetlenie.
       - SUBDODAVKA_B2B (skóre 75-88): Čerstvo podpísané zmluvy v CRZ alebo veľké stavebné zákazky budov/hál/škôl v KE/PO kraji. Do partner_name vytiahni presný názov víťaznej stavebnej firmy (Dodávateľa).
       - SUKROMNY_INVESTOR (skóre 74-86): Nové haly, FTV parky a developerské projekty z EIA. Do partner_name vytiahni názov investora.
    4. RED FLAGS: Upozorni v red_flags, ak text spomína VN 22 kV / trafostanicu, požiadavku na ISO 9001/14001, vysokú finančnú zábezpeku alebo extrémne krátky termín dodania.
    5. DEADLINE: Ak nájdeš dátum uzávierky, vráť ho v deadline_text (napr. '18.12.2026 10:00') aj v deadline_iso ('2026-12-18'). Pri CRZ/EIA nechaj deadline_iso ''.
    """

    entries = [
        f"[{idx}] ZDROJ: {item['source']} | NÁZOV: {item['title']} | DETAIL: {item['detail']}"
        for idx, item in enumerate(batch)
    ]
    user_prompt = "Vyhodnoť tieto príležitosti pre HelMcore s.r.o.:\n\n" + "\n---\n".join(entries)

    for attempt, model_name in enumerate(models_to_try):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_schema=BatchEvaluation,
                    temperature=0.1,
                ),
            )
            parsed = BatchEvaluation.model_validate_json(response.text)
            print(f"🧠 AI röntgen úspešný cez {model_name} ({len(parsed.items)} položiek).")
            return parsed.items
        except Exception as e:
            err_str = str(e)
            print(f"⚠️ Pokus {attempt + 1}/{len(models_to_try)} ({model_name}) zlyhal: {err_str[:150]}")
            if "429" in err_str or "503" in err_str:
                time.sleep(5)
            else:
                time.sleep(1)

    return smart_local_evaluation(batch)


def main():
    print("=== HELMCORE RADAR V5 FINAL (AUTO-MODEL + SUPABASE CRM) ===")
    cleanup_expired_tenders()
    seen_ids = load_seen_ids()
    print(f"V databáze evidovaných {len(seen_ids)} predošlých záznamov.")

    client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
    working_models = discover_working_gemini_models(client) if client else []

    sources_lists = [
        fetch_uvo_evo()[:45],
        fetch_dynamic_portals_playwright()[:45],
        fetch_crz_b2b_subcontracts()[:30],
        fetch_enviroportal_investments()[:20],
        fetch_eastern_municipal_profiles()[:20],
    ]

    candidates = []
    seen_urls = set()
    for src_list in sources_lists:
        for c in src_list:
            if c["url"] in seen_urls:
                continue
            seen_urls.add(c["url"])
            tid = make_id(c["source"], c["title"], c["url"])
            if tid in seen_ids:
                continue
            if should_skip_by_region(f"{c['title']} {c['raw_text']}"):
                continue
            c["id"] = tid
            candidates.append(c)

    print(f"🔍 Nových kandidátov na hĺbkový AI röntgen: {len(candidates)}")
    if not candidates:
        print("Žiadne nové zákazky od poslednej kontroly.")
        return

    to_analyze = candidates[:60]
    for item in to_analyze:
        item["detail"] = enrich_detail_text(item)

    new_records = []
    processed_ids = [item["id"] for item in to_analyze]

    for start in range(0, len(to_analyze), 20):
        batch = to_analyze[start:start + 20]
        if client and working_models:
            evals = evaluate_batch_with_gemini(client, working_models, batch)
        else:
            evals = smart_local_evaluation(batch)

        for ev in evals:
            if 0 <= ev.index < len(batch) and ev.is_relevant and ev.score >= 72:
                if 0 < ev.estimated_value_eur < MIN_VALUE_EUR:
                    continue
                item = batch[ev.index]
                new_records.append({
                    "id": item["id"],
                    "source": item["source"],
                    "opportunity_type": ev.opportunity_type or "PRIAMA_ZAKAZKA",
                    "title": item["title"],
                    "url": item["url"],
                    "score": ev.score,
                    "tags": ev.tags or ["ELEKTRO / NN"],
                    "estimated_value_eur": ev.estimated_value_eur,
                    "location": item.get("location_override") or ev.location,
                    "partner_name": ev.partner_name,
                    "summary": ev.summary,
                    "helmcore_advantage": ev.helmcore_advantage,
                    "red_flags": ev.red_flags or [],
                    "deadline_text": ev.deadline_text,
                    "deadline_iso": ev.deadline_iso if re.match(r"^\d{4}-\d{2}-\d{2}$", ev.deadline_iso or "") else None,
                    "status": "new"
                })

    saved_ok = insert_tenders_to_supabase(new_records)
    if saved_ok:
        save_seen_ids_batch(processed_ids)
        print(f"🏁 Hotovo! Schválených a uložených {len(new_records)} z {len(to_analyze)} analyzovaných kandidátov.")
    else:
        raise RuntimeError("Zápis do Supabase zlyhal! Skontroluj SQL GRANT práva a SUPABASE_SERVICE_ROLE_KEY.")


if __name__ == "__main__":
    main()

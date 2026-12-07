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

# --- NASTAVENIA PRE HELMCORE S.R.O. (V6.2 - ANTI-FREEZE + OPRAVENÝ MODEL & DÁTUMY) ---
MIN_VALUE_EUR = 5000.0
MAX_AGE_DAYS = 21
CRZ_MAX_DAYS_OLD = 14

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
    "štruktúrovaná kabeláž", "šks", "optick", "optika", "datové rozvody",
    "revízi", "opaos", "vtz elektrick", "odborná prehliadka",
    "nn prípojk", "prípojka nn", "verejné osvetlenie", "rekonštrukcia osvetlenia",
    "led osvetlen", "nabíjacia stanica", "wallbox"
]

SECONDARY_BUILDING = [
    "výrobná hala", "skladová hala", "priemyselná hala", "logistik", "bytový dom",
    "rekonštrukcia objektu", "rekonštrukcia budovy", "stavebné úpravy", "zateplenie",
    "zníženie energetickej náročnosti", "modernizácia budovy", "novostavba", "nadstavba",
    "základnej školy", "materskej školy", "strednej školy", "domov sociálnych služieb",
    "pavilón", "nemocnic", "poliklinik", "kultúrny dom", "obecný úrad", "športová hala",
    "internát", "fakult"
]

EXCLUDE_KEYWORDS = [
    "oprava výtlkov", "vodorovné dopravné značenie", "kosenie", "zimná údržba",
    "dodávka potravín", "stravovanie", "upratovacie služby", "kancelársky papier",
    "poistenie", "právne služby", "odvoz odpadu", "osobný automobil", "nákladný automobil",
    "dodávka elektrickej energie", "združená dodávka elektriny", "dodávka plynu",
    "toner", "zdravotnícky materiál", "lieky", "strážna služba", "autobus", "palivové drevo",
    "kancelársky nábytok", "čistiace prostriedky", "tlačiarenské", "audítorské", "úver"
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
    "košický": "Košický kraj", "kosicky": "Košický kraj",
    "prešovský": "Prešovský kraj", "presovsky": "Prešovský kraj",
    "technická univerzita v košiciach": "Košice (TUKE)", "tuke": "Košice (TUKE)",
    "šafárika": "Košice (UPJŠ)", "upjš": "Košice (UPJŠ)",
    "prešovská univerzita": "Prešov (UNIPO)", "veterinárskeho": "Košice (UVLF)",
    "pasteura": "Košice (UNLP)", "unlp": "Košice (UNLP)",
    "reiman": "Prešov (FNsP)", "vusch": "Košice (VÚSCH)",
    "letisko košice": "Letisko Košice", "východoslovensk": "Východné Slovensko",
    "sk041": "Prešovský kraj", "sk042": "Košický kraj"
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
    partner_name: str = Field(description="Presný názov obstarávateľa (napr. UNLP Košice) alebo pri subdodávke názov víťaznej stavebnej firmy / investora")
    summary: str = Field(description="Konkrétny vecný popis čo sa ide robiť/stavať a aká elektročast sa tam nachádza")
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
        raise RuntimeError("Chýba SUPABASE_URL alebo SUPABASE_SERVICE_ROLE_KEY!")

    t_check = requests.get(
        f"{SUPABASE_URL}/rest/v1/radar_tenders?select=id&limit=1",
        headers=sb_headers(),
        timeout=15
    )
    if t_check.status_code == 200 and len(t_check.json()) == 0:
        print("🔄 Tabuľka zákaziek je prázdna – automaticky nulujem seen_ids pre kompletný sken...")
        requests.delete(
            f"{SUPABASE_URL}/rest/v1/radar_seen_ids?id=neq.0",
            headers=sb_headers(),
            timeout=15
        )
        return set()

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
    return seen


def save_seen_ids_batch(new_ids: list[str]):
    if not new_ids:
        return
    payload = [{"id": tid} for tid in new_ids]
    requests.post(
        f"{SUPABASE_URL}/rest/v1/radar_seen_ids?on_conflict=id",
        headers=sb_headers("resolution=ignore-duplicates,return=minimal"),
        json=payload,
        timeout=20
    )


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
            headers=sb_headers(), timeout=15
        )
        requests.delete(
            f"{SUPABASE_URL}/rest/v1/radar_tenders?status=in.(new,ignored)&found_at=lt.{cutoff_iso}",
            headers=sb_headers(), timeout=15
        )
        requests.delete(
            f"{SUPABASE_URL}/rest/v1/radar_seen_ids?seen_at=lt.{seen_cutoff}",
            headers=sb_headers(), timeout=15
        )
    except Exception:
        pass


# --- OVERENIE FUNKČNÉHO GEMINI MODELU PRI ŠTARTE ---
def get_verified_gemini_model(client: genai.Client) -> str | None:
    candidates = [
        "gemini-3.1-flash-lite",
        "gemini-3-flash",
        "gemini-3.1-pro",
    ]
    try:
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            low = name.lower()
            if not low.startswith("gemini-3"):
                continue
            if any(bad in low for bad in ["image", "tts", "audio", "vision", "embedding", "veo", "imagen"]):
                continue
            if name not in candidates:
                candidates.append(name)
    except Exception:
        pass

    for model_name in candidates:
        try:
            client.models.generate_content(
                model=model_name,
                contents="OK",
                config=types.GenerateContentConfig(max_output_tokens=5),
            )
            print(f"✅ Overený funkčný AI model: {model_name}")
            return model_name
        except Exception as e:
            err = str(e)
            if "429" in err:
                print(f"✅ Model {model_name} existuje (krátka pauza kvôli limitu)...")
                time.sleep(6)
                return model_name
            continue

    print("⚠️ Žiadny Gemini model neodpovedal, použije sa lokálny technický filter.")
    return None


# --- POMOCNÉ FUNKCIE A OPRAVENÉ ČÍTANIE UZÁVIERKY ---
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


def has_relevant_keywords(text: str) -> bool:
    t = text.lower()
    if any(ex in t for ex in EXCLUDE_KEYWORDS):
        return False
    return any(k in t for k in PRIMARY_ELECTRO + SECONDARY_BUILDING)


def parse_eur_amount(text: str) -> float:
    m = re.search(r"(\d[\d\s\xa0]{1,12}(?:,\d{1,2})?)\s*(?:€|EUR)", text, re.IGNORECASE)
    if not m:
        return 0.0
    cleaned = m.group(1).replace(" ", "").replace("\xa0", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_sk_date(text: str) -> datetime | None:
    m = re.search(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(202\d)", text)
    if not m:
        return None
    try:
        return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), tzinfo=timezone.utc)
    except ValueError:
        return None


def extract_best_deadline(text: str, known_iso: str = "") -> tuple[str, str]:
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if known_iso and re.match(r"^202\d-\d{2}-\d{2}$", known_iso):
        y, m, d = known_iso.split("-")
        return (f"{int(d)}.{int(m)}.{y}", known_iso)

    found_isos = []
    for m in re.finditer(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(202\d)", text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            iso = f"{y:04d}-{mo:02d}-{d:02d}"
            datetime.strptime(iso, "%Y-%m-%d")
            found_isos.append(iso)
        except ValueError:
            continue

    for m in re.finditer(r"(202\d-\d{2}-\d{2})", text):
        iso = m.group(1)
        try:
            datetime.strptime(iso, "%Y-%m-%d")
            found_isos.append(iso)
        except ValueError:
            continue

    future_dates = sorted([d for d in found_isos if d >= today_iso])
    if future_dates:
        best = future_dates[-1]
        y, mo, d = best.split("-")
        return (f"{int(d)}.{int(mo)}.{y}", best)

    return ("Otvorené / Pozri detail výzvy", "")


# --- 1. OFICIÁLNE EURÓPSKE TED API (SK041 PREŠOVSKÝ + SK042 KOŠICKÝ KRAJ) ---
def fetch_ted_eu_east_slovakia() -> list:
    results = []
    print("1/3 Sťahujem živé súťaže z oficiálneho EÚ TED API pre Východ (SK041 + SK042)...")
    today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    expert_query = (
        f"(place-of-performance IN (SK041, SK042)) "
        f"AND (classification-cpv IN (45310000, 45311000, 45312000, 45314000, 45315000, "
        f"45316000, 45317000, 09331200, 31210000, 50711000, 45231400, 45210000, 45453000)) "
        f"AND (deadline-receipt-tender-date-lot >= {today_str})"
    )
    payload = {
        "query": expert_query,
        "fields": [
            "publication-number",
            "notice-title",
            "buyer-name",
            "buyer-city",
            "description-lot",
            "estimated-value-lot",
            "deadline-receipt-tender-date-lot"
        ],
        "limit": 45,
        "page": 1
    }
    try:
        resp = requests.post(
            "https://api.ted.europa.eu/v3/notices/search",
            json=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            timeout=18
        )
        if resp.status_code == 200:
            data = resp.json()
            for n in data.get("notices", []):
                pub_no = n.get("publication-number", "")
                if not pub_no:
                    continue

                def flat(val) -> str:
                    if isinstance(val, dict):
                        return " ".join(str(v) for v in val.values())
                    if isinstance(val, list):
                        return " ".join(flat(x) for x in val)
                    return str(val or "")

                title = flat(n.get("notice-title"))[:180] or f"Verejná súťaž {pub_no}"
                buyer = flat(n.get("buyer-name"))[:120]
                city = flat(n.get("buyer-city"))[:60]
                desc = flat(n.get("description-lot"))[:650]
                val_raw = flat(n.get("estimated-value-lot"))
                dl_raw = flat(n.get("deadline-receipt-tender-date-lot"))
                iso_m = re.search(r"(202\d-\d{2}-\d{2})", dl_raw)
                known_dl = iso_m.group(1) if iso_m else ""

                url = f"https://ted.europa.eu/sk/notice/-/detail/{pub_no}"
                raw_summary = (
                    f"Miesto plnenia: Východné Slovensko ({city or 'KE/PO kraj'}) | "
                    f"Obstarávateľ: {buyer} | Uzávierka ponúk: {known_dl or dl_raw} | "
                    f"Hodnota: {val_raw} EUR | Popis: {desc}"
                )
                results.append({
                    "source": "ÚVO / TED Vestník",
                    "title": title,
                    "raw_text": raw_summary,
                    "detail": raw_summary,
                    "url": url,
                    "known_deadline_iso": known_dl,
                    "default_location": detect_east_location(f"{city} {title} {desc}") or city or "Východné Slovensko",
                    "default_partner": buyer
                })
        else:
            print(f"   Upozornenie TED API ({resp.status_code}): {resp.text[:140]}")
    except Exception as e:
        print(f"   Chyba TED API: {e}")

    print(f"   -> Otvorené súťaže TED / ÚVO Východ: {len(results)}")
    return results


# --- 2. REÁLNY PREHLIADAČ PLAYWRIGHT (ANTI-FREEZE REŽIM BEZ NETWORKIDLE) ---
def fetch_all_live_portals_playwright() -> list:
    results = []
    print("2/3 Spúšťam reálny prehliadač pre ÚVO, IS EVO, JOSEPHINE, EKS, UNLP/TUKE/UPJŠ a EIA...")
    seen = set()

    def add_candidate(source: str, title: str, context_txt: str, url: str, default_loc: str = "", default_partner: str = ""):
        if not url or url in seen or len(title.strip()) < 8:
            return
        combined = f"{title} {context_txt}"
        if any(ex in combined.lower() for ex in EXCLUDE_KEYWORDS):
            return
        if not default_loc and should_skip_by_region(combined):
            return
        seen.add(url)
        results.append({
            "source": source,
            "title": " ".join(title.split())[:180],
            "raw_text": " ".join(context_txt.split())[:650],
            "url": url,
            "default_location": default_loc,
            "default_partner": default_partner
        })

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=HEADERS["User-Agent"],
                locale="sk-SK",
                ignore_https_errors=True
            )
            page = context.new_page()
            # Tvrdá poistka proti zamrznutiu na akomkoľvek preťaženom štátnom portáli
            page.set_default_navigation_timeout(15000)
            page.set_default_timeout(10000)

            # A) ÚVO živé vyhľadávanie elektro CPV
            uvo_cpvs = ["45310000-3", "45311000-0", "45312000-7", "09331200-0", "31210000-1", "45316000-5"]
            for cpv in uvo_cpvs:
                try:
                    page.goto(
                        f"https://www.uvo.gov.sk/vyhladavanie/vyhladavanie-zakaziek?cpv={cpv}",
                        timeout=15000, wait_until="domcontentloaded"
                    )
                    try:
                        page.wait_for_selector('table tbody tr, a[href*="/zakazka/"]', timeout=4000)
                    except Exception:
                        page.wait_for_timeout(1500)
                    rows = page.evaluate("""() => {
                        return Array.from(document.querySelectorAll('table tbody tr, a[href*="/zakazka/"]')).map(el => {
                            const a = el.tagName === 'A' ? el : el.querySelector('a[href]');
                            const row = el.closest('tr, div, li') || el;
                            return a ? { href: a.href, title: a.innerText, text: row.innerText } : null;
                        }).filter(Boolean);
                    }""")
                    for r in rows:
                        src = "IS EVO" if "EVO" in r["text"].upper() else "ÚVO Vestník"
                        add_candidate(src, r["title"], r["text"], r["href"])
                except Exception:
                    continue

            # B) Kľúčoví obstarávatelia na Východe (UNLP, TUKE, UPJŠ, KSK, PSK, Košice, Prešov)
            east_buyers = [
                ("UNLP Košice", "Košice (UNLP)", "Univerzitná nemocnica L. Pasteura Košice"),
                ("TUKE Košice", "Košice (TUKE)", "Technická univerzita v Košiciach"),
                ("UPJŠ Košice", "Košice (UPJŠ)", "Univerzita Pavla Jozefa Šafárika"),
                ("KSK Košice", "Košický kraj (KSK)", "Košický samosprávny kraj"),
                ("PSK Prešov", "Prešovský kraj (PSK)", "Prešovský samosprávny kraj"),
                ("Mesto Košice", "Košice", "Mesto Košice"),
                ("Mesto Prešov", "Prešov", "Mesto Prešov"),
                ("FNsP Prešov", "Prešov (FNsP)", "Fakultná nemocnica s poliklinikou J. A. Reimana Prešov"),
            ]
            for short_lbl, loc_lbl, buyer_query in east_buyers:
                try:
                    q_enc = requests.utils.quote(buyer_query)
                    page.goto(
                        f"https://www.uvo.gov.sk/vyhladavanie/vyhladavanie-zakaziek?obstaravatel={q_enc}",
                        timeout=15000, wait_until="domcontentloaded"
                    )
                    try:
                        page.wait_for_selector('table tbody tr, a[href*="/zakazka/"]', timeout=3500)
                    except Exception:
                        page.wait_for_timeout(1200)
                    rows = page.evaluate("""() => {
                        return Array.from(document.querySelectorAll('table tbody tr, a[href*="/zakazka/"]')).slice(0, 15).map(el => {
                            const a = el.tagName === 'A' ? el : el.querySelector('a[href]');
                            const row = el.closest('tr, div, li') || el;
                            return a ? { href: a.href, title: a.innerText, text: row.innerText } : null;
                        }).filter(Boolean);
                    }""")
                    for r in rows:
                        if has_relevant_keywords(f"{r['title']} {r['text']}"):
                            add_candidate(
                                f"ÚVO – {short_lbl}",
                                r["title"],
                                f"Obstarávateľ: {short_lbl} ({loc_lbl}) | {r['text']}",
                                r["href"],
                                default_loc=loc_lbl,
                                default_partner=short_lbl
                            )
                except Exception:
                    continue

            # C) JOSEPHINE
            try:
                page.goto("https://josephine.proebiz.com/sk/public-tenders/all", timeout=18000, wait_until="domcontentloaded")
                page.wait_for_timeout(2800)
                j_rows = page.evaluate("""() => {
                    return Array.from(document.querySelectorAll('a[href*="tender"], a[href*="/sk/"]')).map(a => {
                        const row = a.closest('tr, li, .row, article, div') || a;
                        return { href: a.href, title: a.innerText, text: row.innerText };
                    });
                }""")
                for r in j_rows:
                    if any(ch.isdigit() for ch in r["href"]) and has_relevant_keywords(f"{r['title']} {r['text']}"):
                        add_candidate("JOSEPHINE", r["title"], r["text"], r["href"])
            except Exception as e:
                print(f"   Upozornenie JOSEPHINE: {e}")

            # D) EKS Elektronické trhovisko
            try:
                page.goto("https://www.eks.sk/VerejneZakazky", timeout=18000, wait_until="domcontentloaded")
                page.wait_for_timeout(2800)
                eks_rows = page.evaluate("""() => {
                    return Array.from(document.querySelectorAll('a[href]')).map(a => {
                        const row = a.closest('tr, li, .row, article, div') || a;
                        return { href: a.href, title: a.innerText, text: row.innerText };
                    });
                }""")
                for r in eks_rows:
                    low_h = r["href"].lower()
                    if any(w in low_h for w in ["zakazk", "detail", "opisnyformular"]) and has_relevant_keywords(f"{r['title']} {r['text']}"):
                        add_candidate("EKS Trhovisko", r["title"], r["text"], r["href"])
            except Exception as e:
                print(f"   Upozornenie EKS: {e}")

            # E) eZakazky + TenderArena + Tendernet
            for label, p_url in [
                ("eZakazky.sk", "https://www.ezakazky.sk/"),
                ("TenderArena", "https://www.tenderarena.sk/zakazky"),
                ("Tendernet", "https://www.tendernet.sk/zakazky")
            ]:
                try:
                    page.goto(p_url, timeout=15000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2000)
                    p_rows = page.evaluate("""() => {
                        return Array.from(document.querySelectorAll('a[href]')).map(a => {
                            const row = a.closest('tr, li, .row, article, div') || a;
                            return { href: a.href, title: a.innerText, text: row.innerText };
                        });
                    }""")
                    for r in p_rows:
                        if any(w in r["href"].lower() for w in ["zakazk", "detail", "tender", "vyzv"]) and has_relevant_keywords(f"{r['title']} {r['text']}"):
                            add_candidate(label, r["title"], r["text"], r["href"])
                except Exception:
                    continue

            # F) Enviroportál EIA (nová výstavba v KE a PO kraji)
            for kraj_lbl, eia_url in [
                ("Košický kraj", "https://www.enviroportal.sk/eia/detail-zoznam?kraj=8"),
                ("Prešovský kraj", "https://www.enviroportal.sk/eia/detail-zoznam?kraj=7")
            ]:
                try:
                    page.goto(eia_url, timeout=16000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2000)
                    eia_rows = page.evaluate("""() => {
                        return Array.from(document.querySelectorAll('a[href*="/eia/detail/"]')).map(a => {
                            const row = a.closest('tr, li, div') || a;
                            return { href: a.href, title: a.innerText, text: row.innerText };
                        });
                    }""")
                    for r in eia_rows[:25]:
                        low = f"{r['title']} {r['text']}".lower()
                        if any(k in low for k in ["hala", "park", "fotovolt", "slnečn", "obytn", "polyfunkčn", "priemyseln", "centrum", "sklad", "výrob", "rezidenc", "bytov"]):
                            add_candidate(
                                "Nová výstavba (EIA)",
                                f"[VÝSTAVBA] {r['title']}",
                                f"Pripravovaná nová stavba ({kraj_lbl}) – osloviť investora: {r['text']}",
                                r["href"],
                                default_loc=kraj_lbl
                            )
                except Exception:
                    continue

            browser.close()
    except Exception as e:
        print(f"   Chyba Playwright: {e}")

    print(f"   -> Živé portály a výstavba cez prehliadač: {len(results)}")
    return results


# --- 3. PRÍSNE FILTROVANÉ CRZ (IBA ČERSTVÉ ZMLUVY ZA POSLEDNÝCH 14 DNÍ) ---
def fetch_fresh_crz_subcontracts() -> list:
    results = []
    print(f"3/3 Sťahujem CRZ (výhradne čerstvé Zmluvy o dielo za posledných {CRZ_MAX_DAYS_OLD} dní v KE/PO)...")
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=CRZ_MAX_DAYS_OLD)

    search_queries = [
        ("elektroinštalácia Košice", 10000),
        ("elektroinštalácia Prešov", 10000),
        ("Zmluva o dielo rekonštrukcia Košice", 60000),
        ("Zmluva o dielo rekonštrukcia Prešov", 60000),
        ("Zmluva o dielo stavebné práce Košice", 80000),
        ("Zmluva o dielo stavebné práce Prešov", 80000),
        ("fotovoltika Košice", 15000),
    ]
    seen = set()
    for term, min_sum in search_queries:
        try:
            url = (
                f"https://www.crz.gov.sk/2171273-sk/centralny-register-zmluv/"
                f"?art_zs2=&art_predmet={requests.utils.quote(term)}&art_ico=&art_suma_zmluva_od={min_sum}"
            )
            resp = requests.get(url, timeout=12, headers=HEADERS, verify=False)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for row in soup.select("table tr"):
                cols = [c.get_text(" ", strip=True) for c in row.find_all("td")]
                link_el = row.find("a", href=True)
                if len(cols) < 4 or not link_el:
                    continue
                href = link_el["href"]
                if "/zmluva/" not in href:
                    continue

                pub_dt = parse_sk_date(cols[0])
                if not pub_dt or pub_dt < cutoff_dt:
                    continue

                full_url = href if href.startswith("http") else f"https://www.crz.gov.sk{href}"
                if full_url in seen:
                    continue

                row_joined = " | ".join(cols)
                if "dodatok" in row_joined.lower() or not has_relevant_keywords(row_joined):
                    continue
                loc = detect_east_location(row_joined)
                if not loc or should_skip_by_region(row_joined):
                    continue

                seen.add(full_url)
                subject = link_el.get_text(" ", strip=True)[:150]
                supplier_hint = cols[3] if len(cols) > 3 else ""
                customer_hint = cols[4] if len(cols) > 4 else ""
                results.append({
                    "source": "CRZ – Čerstvá stavba (B2B)",
                    "title": f"[SUBDODÁVKA] {subject}",
                    "raw_text": (
                        f"Dátum podpisu: {cols[0]} | Víťazná stavebná firma (osloviť!): {supplier_hint} | "
                        f"Investor: {customer_hint} | Záznam: {row_joined[:420]}"
                    ),
                    "url": full_url,
                    "default_location": loc,
                    "default_partner": supplier_hint
                })
        except Exception:
            continue

    print(f"   -> Čerstvé CRZ stavby na oslovenie (posledných {CRZ_MAX_DAYS_OLD} dní): {len(results)}")
    return results


def enrich_detail_text(item: dict) -> str:
    if item.get("detail"):
        return item["detail"]
    try:
        resp = requests.get(item["url"], timeout=5, headers=HEADERS, verify=False)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            txt = soup.get_text(" ", strip=True)
            if len(txt) > 120:
                return f"{item['raw_text']} || DETAIL: {txt[:2600]}"
    except Exception:
        pass
    return item["raw_text"]


# --- VYHODNOTENIE CEZ OVERENÝ GEMINI MODEL + OPRAVENÝ ZÁLOŽNÝ FILTER ---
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
    if "crz" in source.lower() or "výstavba" in source.lower():
        tags.append("SUBDODÁVKA")
    return tags[:5] or ["ELEKTRO / NN"]


def smart_local_evaluation(batch: list[dict]) -> list[SingleEvaluation]:
    print("   ⚙️ Používam záložný lokálny technický filter HelMcore...")
    evals = []
    for idx, item in enumerate(batch):
        full_txt = f"{item['title']} {item['raw_text']} {item.get('detail', '')}"
        low = full_txt.lower()
        if any(ex in low for ex in EXCLUDE_KEYWORDS):
            continue
        loc = detect_east_location(low) or item.get("default_location")
        if not loc:
            continue

        has_primary = any(kw in low for kw in PRIMARY_ELECTRO)
        has_secondary = any(kw in low for kw in SECONDARY_BUILDING)
        is_eia = "eia" in item["source"].lower()
        if not (has_primary or has_secondary or is_eia):
            continue

        is_crz = "crz" in item["source"].lower()
        opp_type = "SUBDODAVKA_B2B" if (is_crz or (has_secondary and not has_primary)) else (
            "SUKROMNY_INVESTOR" if is_eia else "PRIAMA_ZAKAZKA"
        )
        dl_text, dl_iso = extract_best_deadline(full_txt, item.get("known_deadline_iso", ""))

        evals.append(SingleEvaluation(
            index=idx,
            is_relevant=True,
            opportunity_type=opp_type,
            score=91 if has_primary else 80,
            tags=infer_local_tags(low, item["source"]),
            estimated_value_eur=parse_eur_amount(full_txt),
            location=loc,
            partner_name=item.get("default_partner") or "Pozri detail zákazky",
            summary=item["raw_text"][:280],
            helmcore_advantage=(
                "Priama súťaž pre HelMcore (§ 23, VTZ E2/A, výroba NN rozvádzačov, bleskozvody, EPS/EZS, FTV, optika)."
                if opp_type == "PRIAMA_ZAKAZKA" else
                "Osloviť stavebného dodávateľa / investora s ponukou na kompletné elektro, rozvádzače a slaboprúd."
            ),
            red_flags=[],
            deadline_text=dl_text,
            deadline_iso=dl_iso
        ))
    return evals


def evaluate_batch_with_gemini(client: genai.Client, verified_model: str, batch: list[dict]) -> list[SingleEvaluation]:
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    system_prompt = f"""
    Dnešný dátum je {today_iso}. Si obchodno-technický analytik pre elektroinštalačnú firmu HelMcore s.r.o. (Košice, IČO 57475393, platca DPH).
    Naše kapacity: § 23 vyhl. 508/2009 Z.z., VTZ E2/A, registrácia EVO, vlastná výroba NN rozvádzačov, kompletné silnoprúdové elektroinštalácie, NN prípojky, bleskozvody (aj HVI), fotovoltika (FTV), EPS (Aritech), HSP, CBS, EZS (Ajax), CCTV (Dahua), videovrátniky, smart elektro (Ampio, DALI) a optika/ŠKS.

    TVOJA ÚLOHA: Vybrať iba skutočné obchodné príležitosti v Košickom a Prešovskom kraji a vyhodiť všetok balast.

    KEDY NASTAVIŤ is_relevant = false:
    1. Stavba je mimo Košického a Prešovského kraja.
    2. Ide o nákup tovarov, áut, potravín, liekov, kancelárskych potrieb, kosenia, čistenia, právnych/IT služieb alebo komoditnej elektriny/plynu.
    3. Ide o verejnú súťaž, ktorej lehota na predkladanie ponúk (nie dátum vyhlásenia!) už reálne uplynula pred {today_iso}.
    4. Ide o čisté maliarske, stolárske alebo cestárske opravy výtlkov bez elektroinštalácie, rozvádzačov, bleskozvodu či slaboprúdu.

    KEDY NASTAVIŤ is_relevant = true:
    - PRIAMA_ZAKAZKA (skóre 85-99): Otvorená súťaž/výzva na elektroinštaláciu, rozvádzače, osvetlenie, bleskozvod, EPS, EZS, CCTV, FTV, optiku alebo revízie.
    - SUBDODAVKA_B2B (skóre 76-89): Veľká otvorená stavebná súťaž (škola, nemocnica UNLP, internát TUKE/UPJŠ, hala, bytovka) alebo čerstvo podpísaná Zmluva o dielo z CRZ v KE/PO kraji s elektročasťou. Do partner_name napíš názov stavebnej firmy alebo obstarávateľa.
    - SUKROMNY_INVESTOR (skóre 76-88): Pripravovaná nová výstavba z EIA v KE/PO kraji (hala, priemyselný park, FTV park, bytový dom).

    POZOR NA DÁTUM: Do deadline_iso a deadline_text dávaj VÝHRADNE lehotu na predkladanie ponúk (uzávierku), NIKDY nie dátum vyhlásenia súťaže! Ak uzávierka v texte nie je, nechaj deadline_iso "".
    """

    entries = [
        f"[{idx}] ZDROJ: {item['source']} | NÁZOV: {item['title']} | TEXT: {item['detail']}"
        for idx, item in enumerate(batch)
    ]
    user_prompt = "Vyfiltruj a vyhodnoť tieto zákazky pre HelMcore s.r.o.:\n\n" + "\n---\n".join(entries)

    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=verified_model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_schema=BatchEvaluation,
                    temperature=0.05,
                ),
            )
            parsed = BatchEvaluation.model_validate_json(response.text)
            print(f"   🧠 AI röntgen úspešný cez {verified_model} ({len(parsed.items)} položiek).")
            return parsed.items
        except Exception as e:
            err_str = str(e)
            print(f"   ⚠️ Pokus {attempt + 1}/2 ({verified_model}): {err_str[:140]}")
            if "429" in err_str:
                time.sleep(10)
            else:
                break

    return smart_local_evaluation(batch)


def main():
    print("=== ŠTART HELMCORE RADAR V6.2 (ANTI-FREEZE + OVERENÝ GEMINI) ===")
    cleanup_expired_tenders()
    seen_ids = load_seen_ids()
    print(f"V databáze evidovaných {len(seen_ids)} už videných záznamov.")

    client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
    verified_model = get_verified_gemini_model(client) if client else None

    sources_lists = [
        fetch_ted_eu_east_slovakia(),
        fetch_all_live_portals_playwright(),
        fetch_fresh_crz_subcontracts()[:20],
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
            if not c.get("default_location") and should_skip_by_region(f"{c['title']} {c['raw_text']}"):
                continue
            c["id"] = tid
            candidates.append(c)

    print(f"🔍 Nových reálnych kandidátov na AI kontrolu: {len(candidates)}")
    if not candidates:
        print("Žiadne nové zákazky od poslednej kontroly.")
        return

    to_analyze = candidates[:45]
    for item in to_analyze:
        item["detail"] = enrich_detail_text(item)

    new_records = []
    processed_ids = [item["id"] for item in to_analyze]
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for start in range(0, len(to_analyze), 15):
        batch = to_analyze[start:start + 15]
        if client and verified_model:
            evals = evaluate_batch_with_gemini(client, verified_model, batch)
        else:
            evals = smart_local_evaluation(batch)

        for ev in evals:
            if not (0 <= ev.index < len(batch) and ev.is_relevant and ev.score >= 75):
                continue
            if 0 < ev.estimated_value_eur < MIN_VALUE_EUR:
                continue

            item = batch[ev.index]
            known_dl = item.get("known_deadline_iso", "")
            raw_dl = known_dl or (ev.deadline_iso if re.match(r"^202\d-\d{2}-\d{2}$", ev.deadline_iso or "") else "")
            if raw_dl and raw_dl < today_iso:
                _, raw_dl = extract_best_deadline(item["detail"], known_dl)

            dl_iso = raw_dl if raw_dl else None
            dl_text = ev.deadline_text
            if dl_iso and (not dl_text or "202" not in dl_text):
                y, mo, d = dl_iso.split("-")
                dl_text = f"{int(d)}.{int(mo)}.{y}"

            new_records.append({
                "id": item["id"],
                "source": item["source"],
                "opportunity_type": ev.opportunity_type or "PRIAMA_ZAKAZKA",
                "title": item["title"],
                "url": item["url"],
                "score": ev.score,
                "tags": ev.tags or ["ELEKTRO / NN"],
                "estimated_value_eur": ev.estimated_value_eur,
                "location": ev.location or item.get("default_location") or "Východné Slovensko",
                "partner_name": ev.partner_name or item.get("default_partner") or "Pozri detail súťaže",
                "summary": ev.summary,
                "helmcore_advantage": ev.helmcore_advantage,
                "red_flags": ev.red_flags or [],
                "deadline_text": dl_text or "Otvorené / Pozri detail",
                "deadline_iso": dl_iso,
                "status": "new"
            })
        time.sleep(3)

    saved_ok = insert_tenders_to_supabase(new_records)
    if saved_ok and (len(new_records) > 0 or verified_model is not None):
        save_seen_ids_batch(processed_ids)
        print(f"🏁 Hotovo! Uložených {len(new_records)} preverených zákaziek/stavieb z {len(to_analyze)} kandidátov.")
    elif not saved_ok:
        raise RuntimeError("Zápis do Supabase zlyhal!")


if __name__ == "__main__":
    main()

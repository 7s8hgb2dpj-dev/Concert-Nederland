import json
import re
import urllib.request
import urllib.error
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, date, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

# Concerten Nederland - automatische controle 2026 en 2027

with open("artists.json", encoding="utf-8") as file:
    artist_list = json.load(file)

ARTISTS = {
    artist["name"]: artist.get("official", "")
    for artist in artist_list
}
# Eerder gevonden concerten bewaren bij tijdelijke bronstoringen.
try:
    with open("concerts.json", encoding="utf-8") as file:
        previous_data = json.load(file)

    PREVIOUS_EVENTS = {
        artist["name"]: artist.get("events", [])
        for artist in previous_data.get("artists", [])
    }
except (OSError, ValueError, TypeError):
    PREVIOUS_EVENTS = {}

# Alleen officiële artiesten-/labelpagina's. Deze worden gecontroleerd
# op gestructureerde concertgegevens (schema.org JSON-LD).
OFFICIAL_EVENT_PAGES = {
    "Icon for Hire": "https://iconforhire.net/",
    "Lindsey Stirling": "https://www.lindseystirling.com/tour/",
    "Lily Allen": "https://www.lilyallenmusic.com/tour/",
    "Shakira": "https://www.shakira.com/tour-hub/",
    "Ado": "https://www.universal-music.co.jp/ado/news/cat/live/",
    "Stratovarius": "https://stratovarius.com/live",
    "HANABIE.": "https://hanabie.jp/live/",
}
SONGKICK_PAGES = {
    "S3RL": "https://www.songkick.com/artists/840418-s3rl/calendar",
    "Icon for Hire": "https://www.songkick.com/artists/3689176-icon-for-hire",
    "Lindsey Stirling": "https://www.songkick.com/artists/5429218-lindsey-stirling/calendar",
    "Lily Allen": "https://www.songkick.com/artists/425814-lily-allen",
}
BANDSINTOWN_PAGES = {
    "Lily Allen": "https://www.bandsintown.com/a/53025-lily-allen",
}
LIVE_NATION_PAGES = {
    "Lily Allen": "https://www.livenation.nl/lily-allen-tickets-adp11025",
    "Lindsey Stirling": "https://www.livenation.nl/lindsey-stirling-tickets-adp376064",
    "Shakira": "https://www.livenation.nl/shakira-tickets-adp41381",
    "Ado": "https://www.livenation.nl/en/ado-tickets-adp1416505",
}

# Dit concert is handmatig gecontroleerd op de officiële website van 013.
# Laat dit blok staan, zodat het concert niet verdwijnt bij een lege zoekronde.
CONFIRMED_EVENTS = {
    "Stratovarius": [
        {
            "date": "2027-05-14",
            "venue": "013 Poppodium",
            "city": "Tilburg",
            "title": "Stratovarius + Fabio Lione's Dawn of Victory",
            "url": "https://www.013.nl/programma/163906/stratovarius-fabio-liones-dawn-of-victory",
            "source": "Officiële website 013"
        }
            ],
    "DragonForce": [
        {
            "date": "2027-04-11",
            "venue": "013 Poppodium",
            "city": "Tilburg",
            "title": "DragonForce + Visions of Atlantis + Wings of Steel",
            "url": "https://www.013.nl/programma/157445/dragonforce",
            "source": "Officiële website 013"
        }
    ]
}

START_DATE = date(2026, 1, 1)
END_DATE = date(2027, 12, 31)
USER_AGENT = "Mozilla/5.0 (compatible; ConcertenNederland/1.0)"





def fetch_page(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        }
    )

    for attempt in range(3):
        try:
            print(f"Bron ophalen (poging {attempt + 1}/3): {url}")

            with urllib.request.urlopen(request, timeout=25) as response:
                print(f"Bron succesvol opgehaald: {url}")
                return response.read().decode("utf-8", errors="replace")

        except urllib.error.HTTPError as error:
            print(f"HTTP-fout bij {url}: {error.code}")
            if 400 <= error.code < 500 and error.code != 429:
                raise
            if attempt == 2:
                raise

            if error.code == 429:
                retry_after = error.headers.get("Retry-After", "30")
                try:
                    wait_time = min(int(retry_after), 60)
                except ValueError:
                    wait_time = 30
            else:
                wait_time = 5 * (attempt + 1)

            print(f"Opnieuw proberen over {wait_time} seconden.")
            time.sleep(wait_time)

        except Exception as error:
            print(f"Poging {attempt + 1}/3 mislukt voor {url}: {error}")

            if attempt == 2:
                raise

            time.sleep(5 * (attempt + 1))

    raise RuntimeError(f"Bron kon niet worden opgehaald: {url}")


def in_date_range(value):
    try:
        if not isinstance(value, str) or len(value) < 10:
            return False

        event_date = date.fromisoformat(value[:10])
        return START_DATE <= event_date <= END_DATE
    except (TypeError, ValueError):
        return False

def normalize_country(value):
    if isinstance(value, dict):
        value = value.get("name") or value.get("identifier") or ""
    return " ".join(str(value).strip().casefold().replace("_", " ").split())
def is_netherlands(value):
    return normalize_country(value) in {
        "nl", "nld", "netherlands", "the netherlands", "nederland"
    }
def is_nearby_country(value):
    return normalize_country(value) in {
        "be", "bel", "belgium", "belgië",
        "de", "deu", "germany", "duitsland"
    }


def event_types(data):
    value = data.get("@type", [])
    if isinstance(value, str):
        return [value.lower()]
    if isinstance(value, list):
        return [str(item).lower() for item in value]
    return []


def collect_json_events(data, artist, source_name, source_url, country_check=is_netherlands):
    found = []

    def walk(item):
        if isinstance(item, list):
            for child in item:
                walk(child)
            return

        if not isinstance(item, dict):
            return

        types = event_types(item)
        if any("event" in event_type for event_type in types):
            location = item.get("location") or {}
            if isinstance(location, list):
                location = location[0] if location else {}
            if not isinstance(location, dict):
                location = {}

            address = location.get("address") or {}
            if isinstance(address, str):
                address = {"addressCountry": address}
            if not isinstance(address, dict):
                address = {}

            country = address.get("addressCountry", "")
            if not country:
                country = location.get("addressCountry", "")

            start = str(item.get("startDate", ""))[:10]
            venue = location.get("name", "")
            city = (
                address.get("addressLocality")
                or address.get("addressRegion")
                or ""
            )
            event_url = item.get("url") or item.get("@id") or ""

            if isinstance(event_url, str) and event_url.strip():
                resolved_event_url = urllib.parse.urljoin(
                    source_url, event_url.strip()
                )
            else:
                resolved_event_url = source_url

            if (
                country_check(country)
                and in_date_range(start)
                and venue
                and city
                and resolved_event_url.startswith("https://")
            ):
                found.append({
                    "date": start,
                    "venue": str(venue).strip(),
                    "city": str(city).strip(),
                    "title": item.get("name") or artist,
                    "url": resolved_event_url,
                    "source": source_name
                })

        # Ook @graph en geneste schema.org-objecten doorzoeken.
        for value in item.values():
            if isinstance(value, (dict, list)):
                walk(value)

    walk(data)
    return found


class EventLinkParser(HTMLParser):
    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.links = []
        self.current_href = None
        self.current_text = ""
        self.current_position = 0
        self.text_parts = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)

        if tag == "a":
            self.current_href = attributes.get("href")
            self.current_text = (
                attributes.get("aria-label", "")
                + " "
                + attributes.get("title", "")
            )

        elif tag == "img" and self.current_href:
            self.current_text += (
                " "
                + attributes.get("alt", "")
                + " "
                + attributes.get("title", "")
            )

    def handle_data(self, data):
        self.text_parts.append(data)
        self.current_position += len(data) + 1
        if self.current_href:
            self.current_text += data

    def handle_endtag(self, tag):
        if tag == "a" and self.current_href:
            self.links.append({
                "position": self.current_position,
                "text": self.current_text.strip(),
                "url": urllib.parse.urljoin(
                    self.base_url, self.current_href
                )
            })
            self.current_href = None
            self.current_text = ""
            
def discover_official_event_pages(official_url, artist):
    """Zoek relevante tour- en livepagina's op het officiële domein."""
    parsed_home = urllib.parse.urlparse(official_url)
    if parsed_home.scheme != "https" or not parsed_home.netloc:
        raise ValueError(
            f"Ongeldig adres van de officiële website: {official_url}"
        )

    try:
        homepage = fetch_page(official_url)
    except Exception as error:
        raise RuntimeError(
            f"Officiële startpagina niet bereikbaar: {error}"
        ) from error
    parser = EventLinkParser(official_url)
    parser.feed(homepage)

    keywords = (
        "tour", "live", "event", "concert", "show", "shows",
        "dates", "agenda", "upcoming", "出演", "公演", "ライブ"
    )

    candidates = [(0, official_url)]
    def normalize_url(url):
        parsed = urllib.parse.urlparse(url)
        return urllib.parse.urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/") or "/",
            parsed.params,
            parsed.query,
            ""
        ))

    seen = {normalize_url(official_url)}

    for link in parser.links:
        target = link.get("url", "")
        parsed_target = urllib.parse.urlparse(target)

        if (
            parsed_target.scheme != "https"
            or parsed_target.netloc.lower() != parsed_home.netloc.lower()
        ):
            continue

        searchable = (
            link.get("text", "")
            + " "
            + parsed_target.path
            + " "
            + parsed_target.query
        ).lower()

        score = sum(1 for word in keywords if word in searchable)

        normalized_target = normalize_url(target)

        if score and normalized_target not in seen:
            seen.add(normalized_target)
            candidates.append((score, target))

    candidates.sort(key=lambda item: item[0], reverse=True)

    if len(candidates) == 1:
        print(
            f"{artist}: geen aparte tour- of livepagina gevonden; "
            "alleen de officiële startpagina wordt gecontroleerd."
        )

    selected_urls = [url for _, url in candidates[:10]]

    print(
        f"{artist}: {len(selected_urls)} officiële pagina('s) "
        "geselecteerd voor controle."
    )

    return selected_urls

def official_event_search(
    artist,
    country_check=is_netherlands,
    errors=None,
    error_label="Officiële website:"
):
    if errors is None:
        errors = [] 
    # Bestaande handmatige koppelingen blijven leidend.
    # Nieuwe artiesten krijgen automatische pagina-ontdekking.
    if artist in OFFICIAL_EVENT_PAGES:
        page_urls = [OFFICIAL_EVENT_PAGES[artist]]
    else:
        official_url = ARTISTS.get(artist, "")

        if not official_url:
            print(
                f"{artist} heeft geen officiële website ingesteld; "
                "officiële controle overgeslagen."
            )
            return []

        page_urls = discover_official_event_pages(official_url, artist)

    if not page_urls:
        print(
            f"{artist} geen officiële tour- of livepagina gevonden; "
            "deze bron levert geen concertresultaten."
        )
        return []

    events = []
    page_errors = []
    successful_pages = 0

    for page_url in page_urls:
        try:
            html = fetch_page(page_url)
        except Exception as error:
            message = (
                f"{error_label} gedeeltelijk: pagina overgeslagen "
                f"({page_url}): {error}"
            )
            page_errors.append(message)
            print(f"WAARSCHUWING: {artist} {message}")
            continue
        successful_pages += 1
        scripts = re.findall(
            r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            html,
            re.DOTALL | re.IGNORECASE
        )

        for script in scripts:
            try:
                events.extend(
                    collect_json_events(
                        json.loads(script),
                        artist,
                        "Officiële website",
                        page_url,
                        country_check=country_check
                    )
                )
            except (ValueError, TypeError):
                continue

        # Bestaande speciale controle voor Stratovarius behouden.
        if (
            artist == "Stratovarius"
            and page_url == OFFICIAL_EVENT_PAGES.get(artist)
            and country_check("Netherlands")
        ):
            parser = EventLinkParser(page_url)
            parser.feed(html)
            page_text = " ".join(parser.text_parts)

            pattern = (
                r"([A-Z][a-z]+ \d{1,2}, \d{4})\s*\|\s*"
                r"([^|]+?)\s*\|\s*([^,|]+),\s*Netherlands"
            )

            for match in re.finditer(pattern, page_text):
                try:
                    event_date = datetime.strptime(
                        match.group(1), "%B %d, %Y"
                    ).date().isoformat()
                except ValueError:
                    continue

                if not in_date_range(event_date):
                    continue

                ticket_url = ""
                nearby_links = sorted(
                    (
                        link for link in parser.links
                        if link["position"] >= match.end()
                        and link["url"].startswith("https://")
                        and any(
                            word in link["text"].lower()
                            for word in ("ticket", "tickets", "buy")
                        )
                    ),
                    key=lambda link: link["position"]
                )

                if nearby_links:
                    ticket_url = nearby_links[0]["url"]

                if not ticket_url:
                    continue

                events.append({
                    "date": event_date,
                    "venue": match.group(2).strip(),
                    "city": match.group(3).strip(),
                    "title": "Stratovarius",
                    "url": ticket_url,
                    "source": "Officiële Stratovarius-website"
                })
    if page_errors and successful_pages == 0:
        raise RuntimeError(
            "Alle officiële pagina's onbereikbaar: "
            + "; ".join(page_errors)
        )

    errors.extend(page_errors)
    if not events:
        print(
            f"{artist} na controle geen passende "
            "concertgegevens gevonden."
        )

    return unique_events(events)

def songkick_search(artist, country_check=is_netherlands):
    page_url = SONGKICK_PAGES.get(artist)
    if not page_url:
        return []

    html = fetch_page(page_url)
    events = []

    scripts = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.DOTALL | re.IGNORECASE
    )

    for script in scripts:
        try:
            events.extend(
                collect_json_events(json.loads(script), artist,
                    "Songkick", page_url, country_check=country_check)
            )
        except (ValueError, TypeError):
            continue

    return unique_events(events)

def bandsintown_search(artist, country_check=is_netherlands):
    page_url = BANDSINTOWN_PAGES.get(artist)
    if not page_url:
        return []

    html = fetch_page(page_url)
    events = []

    scripts = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.DOTALL | re.IGNORECASE
    )

    for script in scripts:
        try:
            events.extend(
                collect_json_events(
                    json.loads(script),
                    artist,
                    "Bandsintown (niet officieel bevestigd)",
                    page_url,
                    country_check=country_check
                )
            )
        except (ValueError, TypeError):
            continue
    return unique_events(events)
def live_nation_search(artist, country_check=is_netherlands):
    page_url = LIVE_NATION_PAGES.get(artist)
    if not page_url:
        return []

    html = fetch_page(page_url)
    events = []

    scripts = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.DOTALL | re.IGNORECASE
    )

    for script in scripts:
        try:
            events.extend(
                collect_json_events(
                    json.loads(script),
                    artist,
                    "Live Nation (officiële ticketbron)",
                    page_url,
                    country_check=country_check
                )
            )
        except (ValueError, TypeError):
            continue

    return unique_events(events)

def unique_events(events):
    unique = {}
    for event in events:
        try:
            event_date = date.fromisoformat(
                str(event.get("date", ""))[:10]
            ).isoformat()
        except ValueError:
            continue
        venue = " ".join(str(event.get("venue", "")).split()).casefold()
        city = " ".join(str(event.get("city", "")).split()).casefold()

        if not event_date or not venue or not city:
            continue

        key = (event_date, venue, city)
        existing = unique.get(key)

        if existing is None:
            unique[key] = event
        else:
            for field, value in event.items():
                if value and not existing.get(field):
                    existing[field] = value
    return list(unique.values())


def google_news_search(artist):
    # Alleen aanvullende signalen voor handmatige controle.
    # Google News-resultaten worden NOOIT automatisch bevestigd.
    query = (
        f'"{artist}" (Netherlands OR Nederland OR Amsterdam OR Rotterdam '
        f'OR Utrecht OR Tilburg OR Eindhoven OR Groningen OR "Den Haag") '
        f'(concert OR tour OR live) after:2025-12-31 before:2028-01-01'
    )
    url = (
        "https://news.google.com/rss/search?q="
        + urllib.parse.quote(query)
        + "&hl=nl&gl=NL&ceid=NL:nl"
    )

    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                xml_data = response.read()
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    root = ET.fromstring(xml_data)
    results = []
    for item in root.findall(".//item"):
        results.append({
            "title": item.findtext("title", ""),
            "link": item.findtext("link", ""),
            "date": item.findtext("pubDate", "")
        })
    return results[:10]



def recent_rumour(article, months=12):
    published = article.get("date", "")

    if not published:
        return False

    try:
        published_date = parsedate_to_datetime(published)

        if published_date.tzinfo is None:
            published_date = published_date.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=months * 30)

        return cutoff <= published_date <= now

    except (TypeError, ValueError, OverflowError):
        return False
def europe_tour_search(artist, official_url):
    # Zoek ook naar worldtours waarbij Europese data worden aangekondigd.
    # Dit blijft altijd een gerucht, nooit een bevestigd Nederlands concert.

    if artist == "Ado":
        artist_query = '"Ado" (singer OR Japanese OR singer-songwriter)'
    else:
        artist_query = f'"{artist}"'

    query = (
        f'{artist_query} '
        '("Europe tour" OR "European tour" OR "Europe dates" '
        'OR "European dates" OR "European leg" '
        'OR "Europe 2027" OR "UK and Europe" '
        'OR "world tour" OR "Europe leg" '
        'OR "European dates soon" OR "dates coming soon" '
        'OR "more dates soon" OR "European dates announced") '
        'after:2025-12-31 before:2028-01-01'
    )
    url = (
        "https://news.google.com/rss/search?q="
        + urllib.parse.quote(query)
        + "&hl=en&gl=US&ceid=US:en"
    )

    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                xml_data = response.read()
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))

    root = ET.fromstring(xml_data)
    results = []

    trusted_domains = (
        "billboard.com",
        "nme.com",
        "pollstar.com",
        "consequence.net",
        "kerrang.com",
        "metalhammer.com",
        "loudersound.com",
        "festileaks.com",
        "rollingstone.com",
    )

    official_domain = (
        urllib.parse.urlparse(official_url).netloc.lower()
        .removeprefix("www.")
    )

    for item in root.findall(".//item"):
        title = item.findtext("title", "")
        description = item.findtext("description", "")
        link = item.findtext("link", "")
        article_text = (title + " " + description).lower()

        source_element = item.find("source")
        source = source_element.text if source_element is not None else ""
        source_url = (
            source_element.get("url", "")
            if source_element is not None else ""
        )

        source_domain = (
            urllib.parse.urlparse(source_url).netloc.lower()
            .removeprefix("www.")
        )

        trusted = any(
            source_domain == domain
            or source_domain.endswith("." + domain)
            for domain in trusted_domains
        )
            

        europe_mentioned = any(
            phrase in article_text
            for phrase in (
                "europe",
                "european",
                "across europe",
                "throughout europe",
                "european dates",
                "european leg",
            )
        )
        tour_mentioned = any(
            phrase in article_text
            for phrase in (
                "europe tour",
                "european tour",
                "europe dates",
                "european dates",
                "european leg",
                "world tour",
                "touring europe",
                "tour dates",
            )
        )

        artist_mentioned = bool(
            re.search(
                rf"(?<!\w){re.escape(artist.casefold())}(?!\w)",
                article_text.casefold()
            )
        )

        tour_hint_mentioned = any(
            phrase in article_text
            for phrase in (
                "european dates coming soon",
                "europe dates coming soon",
                "european leg coming soon",
                "european dates to be announced",
                "europe dates to be announced",
                "european leg to be announced",
                "european dates confirmed",
                "europe dates announced",
            )
        )
        if (
            trusted
            and europe_mentioned
            and (tour_mentioned or tour_hint_mentioned)
            and artist_mentioned
            and link
        ):
            results.append({
                "title": title,
                "link": link,
                "date": item.findtext("pubDate", ""),
                "source": source,
                "source_url": source_url,
                "type": "Europese tour"
            })

    return results[:10]

def valid_event(event):
    return (
        in_date_range(event.get("date"))
        and bool(event.get("venue"))
        and bool(event.get("city"))
        and isinstance(event.get("url"), str)
        and event["url"].startswith("https://")
        and bool(urllib.parse.urlparse(event["url"]).netloc)
    )

def main():
    results = []

    for artist, official_url in ARTISTS.items():
        all_events = list(CONFIRMED_EVENTS.get(artist, []))
        nearby_events = []
        official_results = []
        songkick_results = []
        live_nation_results = []
        bandsintown_results = []
        nearby_songkick_results = []
        articles = []
        errors = []

        try:
            official_results = official_event_search(
                artist,
                errors=errors,
                error_label="Officiële website:"
            )
            print(f"{artist} officiële website gevonden: {len(official_results)}")
        except Exception as error:
            errors.append("Officiële website: " + str(error))
            print(f"{artist} officiële website controle mislukt: {error}")
        try:
            nearby_events = official_event_search(
                artist,
                country_check=is_nearby_country,
                errors=errors,
                error_label="België/Duitsland:"
            )
            print(
                f"{artist} België/Duitsland gevonden: "
                f"{len(nearby_events)}"
            )
        except Exception as error:
            errors.append("België/Duitsland: " + str(error))
            print(
                f"{artist} België/Duitsland controle mislukt: {error}"
            )
        try:
            songkick_results = songkick_search(artist)
            print(f"{artist} Songkick gevonden: {len(songkick_results)}")
        except Exception as error:
            errors.append("Songkick: " + str(error))
            print(f"{artist} Songkick controle mislukt: {error}")
        try:
            live_nation_results = live_nation_search(artist)
            print(
                f"{artist} Live Nation gevonden: "
                f"{len(live_nation_results)}"
            )
        except Exception as error:
            errors.append("Live Nation: " + str(error))
            print(f"{artist} Live Nation mislukt: {error}")
        try:
            nearby_live_nation = live_nation_search(
                artist, country_check=is_nearby_country
            )
            nearby_events.extend(nearby_live_nation)
            print(
                f"{artist} Live Nation België/Duitsland gevonden: "
                f"{len(nearby_live_nation)}"
            )
        except Exception as error:
            errors.append(
                "Live Nation België/Duitsland: " + str(error)
            )
            print(
                f"{artist} Live Nation België/Duitsland mislukt: {error}"
            )
        try:
            bandsintown_results = bandsintown_search(artist)
            print(
                f"{artist} Bandsintown gevonden: "
                f"{len(bandsintown_results)}"
            )
        except Exception as error:
            bandsintown_results = []
            errors.append("Bandsintown: " + str(error))
            print(
                f"WAARSCHUWING: {artist} Bandsintown is tijdelijk niet bereikbaar: "
                f"{error}. De overige controles gaan door."
            )
        try:
            nearby_songkick_results = songkick_search(
                artist, country_check=is_nearby_country
            )
            print(
                f"{artist} Songkick België/Duitsland gevonden: "
                f"{len(nearby_songkick_results)}"
            )
        except Exception as error:
            errors.append("Songkick België/Duitsland: " + str(error))
            print(f"{artist} Songkick België/Duitsland mislukt: {error}")

        
        # Nederlandse nieuwsberichten en Europese touraankondigingen.
        europe_articles = []

        if artist == "Ado":
            print("Google News overgeslagen voor Ado (naamverwarring).")
        else:
            try:
                articles = [
                    article for article in google_news_search(artist)
                    if artist.casefold() in article.get("title", "").casefold()
                ]
            except Exception as error:
                errors.append("Google News: " + str(error))
                print(f"{artist} Google News niet beschikbaar: {error}")

        try:
            europe_articles = europe_tour_search(artist, official_url)
            print(
                f"{artist} Europese tourberichten gevonden: "
                f"{len(europe_articles)}"
            )
        except Exception as error:
            errors.append("Europese tourcontrole: " + str(error))
            print(f"{artist} Europese tourcontrole mislukt: {error}")

        # Alleen duidelijke Nederlandse concertberichten tonen.
        concert_words = (
            "concert", "tour", "live", "festival",
            "optreden", "show"
        )
        netherlands_words = (
            "nederland", "netherlands", "amsterdam",
            "rotterdam", "utrecht", "tilburg",
            "eindhoven", "groningen", "den haag", "the hague",
            "maastricht", "nijmegen", "arnhem",
            "haarlem", "leiden", "breda",
            "alkmaar", "zwolle", "leeuwarden",
            "enschede", "apeldoorn", "delft"
        )

        artist_name = artist.casefold()

        dutch_rumours = [
            article for article in articles
            if re.search(
                rf"(?<!\w){re.escape(artist_name)}(?!\w)",
                article.get("title", "").casefold()
            )
            and any(word in article.get("title", "").lower()
                    for word in concert_words)
            and any(word in article.get("title", "").lower()
                    for word in netherlands_words)
        ]

        # Europese tourberichten toevoegen aan dezelfde geruchtenlijst.
        possible_results = []
        seen_links = set()

        for article in dutch_rumours + europe_articles:
            if not recent_rumour(article):
                continue
            link = article.get("link", "")
            if link and link not in seen_links:
                possible_results.append(article)
                seen_links.add(link)


        # Alleen officiële bronnen mogen automatisch bevestigen.
        # Songkick is uitsluitend een extra controlebron.
        automatic_events = [
            event for event in official_results if valid_event(event)
        ]

        if any(
            error.startswith("Officiële website:")
            for error in errors
        ):
            for event in PREVIOUS_EVENTS.get(artist, []):
                if (
                    valid_event(event)
                    and date.fromisoformat(event["date"][:10]) >= date.today()
                ):
                    automatic_events.append(event)

        for event in automatic_events:
            event_date = str(event.get("date", ""))[:10]
            event_city = " ".join(
                str(event.get("city", "")).split()
            ).casefold()
            event_venue = " ".join(
                str(event.get("venue", "")).split()
            ).casefold()

            duplicate = any(
                str(existing.get("date", ""))[:10] == event_date
                and " ".join(
                    str(existing.get("city", "")).split()
                ).casefold() == event_city
                and (
                    " ".join(
                        str(existing.get("venue", "")).split()
                    ).casefold() == event_venue
                    or (
                        "013" in event_venue
                        and "013" in " ".join(
                            str(existing.get("venue", "")).split()
                        ).casefold()
                    )
                )
                for existing in all_events
            )
            if not duplicate:
                all_events.append(event)
        # Geruchten verwijderen wanneer datum en locatie al bevestigd zijn.
        filtered_rumours = []

        for article in possible_results:
            title = " ".join(
                str(article.get("title", "")).casefold().split()
            )
            already_confirmed = False

            for event in all_events:
                try:
                    event_date = datetime.strptime(
                        str(event.get("date", ""))[:10], "%Y-%m-%d"
                    )
                except (TypeError, ValueError):
                    continue
                month_names = {
                    1: ("January", "januari"),
                    2: ("February", "februari"),
                    3: ("March", "maart"),
                    4: ("April", "april"),
                    5: ("May", "mei"),
                    6: ("June", "juni"),
                    7: ("July", "juli"),
                    8: ("August", "augustus"),
                    9: ("September", "september"),
                    10: ("October", "oktober"),
                    11: ("November", "november"),
                    12: ("December", "december")
                }

                date_markers = [
                    f"{event_date.day} {month}".lower()
                    for month in month_names[event_date.month]
                ] + [
                    f"{month} {event_date.day}".lower()
                    for month in month_names[event_date.month]
                ]

                locations = [
                    " ".join(
                        str(event.get("city", "")).casefold().split()
                    ),
                    " ".join(
                        str(event.get("venue", "")).casefold().split()
                    )
                ]

                if (
                    any(
                        re.search(
                            rf"(?<!\w){re.escape(marker)}(?!\w)",
                            title
                        )
                        for marker in date_markers
                    )
                    and any(
                        location and location in title
                        for location in locations
                    )
                ):
                    already_confirmed = True
                    break

            if not already_confirmed:
                filtered_rumours.append(article)

        possible_results = filtered_rumours
        nearby_events = unique_events([
            event for event in nearby_events
            if valid_event(event)
        ])

        status = "Bevestigd" if all_events else "Nog niet bevestigd"
        
        # Europese tourberichten zijn een aanvullende nieuwsbron.
        # Tijdelijke fouten (zoals HTTP 429) mogen de hoofdcontrole
        # niet laten mislukken.
        warning_errors = [
            error for error in errors
            if error.startswith((
                "Europese tourcontrole:",
                "Bandsintown:",
                "Google News:"
            ))
            or error.startswith((
                "Officiële website: gedeeltelijk:",
                "België/Duitsland: gedeeltelijk:"
            ))
            or (
                artist == "Lily Allen"
                and error.startswith((
                    "Officiële website:",
                    "België/Duitsland:"
                ))
            )
            or (
                artist == "Stratovarius"
                and error.startswith((
                    "Officiële website:",
                    "België/Duitsland:"
                ))
            )
            or (
                artist == "Lady Gaga"
                and error.startswith((
                    "Officiële website:",
                    "België/Duitsland:"
                ))
            )
        ]


        blocking_errors = [
            error for error in errors
            if error not in warning_errors
        ]

        if blocking_errors:
            control_status = "Niet gelukt: " + " | ".join(blocking_errors)
        elif warning_errors:
            control_status = "Gelukt met waarschuwing: " + " | ".join(warning_errors)
        else:
            control_status = "Gelukt"

        if errors:
            print(f"WAARSCHUWING: {artist} heeft mislukte controles.")

        results.append({
            "name": artist,
            "status": status,
            "official": official_url,
            "events": all_events,
            "nearby_events": nearby_events,
            "google_results": articles,
            "possible_results": possible_results,
            "official_results": official_results,
            "songkick_results": songkick_results,
            "live_nation_results": live_nation_results,
            "bandsintown_results": bandsintown_results,
            "nearby_songkick_results": nearby_songkick_results,
            "ticketmaster_results": [],
            "control": control_status
        })

        print(f"{artist}: {status}")

    output = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "artists": results
    }

    with open("concerts.json", "w", encoding="utf-8") as file:
        json.dump(output, file, ensure_ascii=False, indent=2)

    print("Concertgegevens opgeslagen.")


if __name__ == "__main__":
    main()
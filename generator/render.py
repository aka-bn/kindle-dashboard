"""Render a calendar + weather dashboard PNG for a Kindle Paperwhite 4 (1072x1448, 8-bit grayscale).

Configuration via environment variables:
  ICS_URLS        One or more iCal URLs (Google Calendar "secret address in iCal format"),
                  separated by whitespace or commas. Leave empty with --demo for sample events.
  LAT, LON        Weather location (default: Alfter, 53347).
  PLACE_NAME      Label shown next to the weather (default: Alfter).
  TZ_NAME         Time zone (default: Europe/Berlin).
  DAYS_AHEAD      How many days of events to list (default: 5).
  WASTE_ICS       Optional waste collection calendar for the own street (iCal URL or path to an
                  .ics file). Collections of the current week are shown as their own section.
  FONT_REGULAR / FONT_BOLD   Optional explicit TTF paths.

Usage:
  python render.py --out dashboard.png [--demo]
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import os
import re
import sys
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1072, 1448
MARGIN = 56
BLACK, DARK, MID, LIGHT, WHITE = 0, 60, 120, 200, 255

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WEEKDAYS_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]

# WMO weather code -> (German description, icon kind)
WMO = {
    0: ("Klar", "sun"), 1: ("Überwiegend klar", "sun"), 2: ("Teils bewölkt", "partly"),
    3: ("Bedeckt", "cloud"), 45: ("Nebel", "fog"), 48: ("Reifnebel", "fog"),
    51: ("Leichter Niesel", "drizzle"), 53: ("Niesel", "drizzle"), 55: ("Starker Niesel", "drizzle"),
    56: ("Gefrierender Niesel", "sleet"), 57: ("Gefrierender Niesel", "sleet"),
    61: ("Leichter Regen", "rain"), 63: ("Regen", "rain"), 65: ("Starker Regen", "rain"),
    66: ("Gefrierender Regen", "sleet"), 67: ("Gefrierender Regen", "sleet"),
    71: ("Leichter Schnee", "snow"), 73: ("Schnee", "snow"), 75: ("Starker Schnee", "snow"),
    77: ("Schneegriesel", "snow"), 80: ("Regenschauer", "rain"), 81: ("Regenschauer", "rain"),
    82: ("Heftige Schauer", "rain"), 85: ("Schneeschauer", "snow"), 86: ("Schneeschauer", "snow"),
    95: ("Gewitter", "storm"), 96: ("Gewitter mit Hagel", "storm"), 99: ("Gewitter mit Hagel", "storm"),
}

# Waste calendar event title (regex, case-insensitive) -> bin colour, in display order
WASTE_BINS = [
    (r"rest|schwarz|grau", "schwarze"),
    (r"gelb|wertstoff|verpackung|lvp", "gelbe"),
    (r"bio|braun", "braune"),
    (r"papier|blau|ppk", "blaue"),
]


# --------------------------------------------------------------------------- fonts
def _find_font(candidates: list[str]) -> str:
    for path in candidates:
        if path and os.path.exists(path):
            return path
    raise SystemExit(f"No usable font found. Tried: {candidates}")


FONT_REGULAR = _find_font([
    os.environ.get("FONT_REGULAR", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
])
FONT_BOLD = _find_font([
    os.environ.get("FONT_BOLD", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
])


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REGULAR, size)


# --------------------------------------------------------------------------- data
@dataclass
class Event:
    start: dt.datetime
    end: dt.datetime
    title: str
    all_day: bool
    location: str = ""


def fetch_weather(lat: float, lon: float, tz: str) -> dict:
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat, "longitude": lon, "timezone": tz,
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m",
            "hourly": "temperature_2m,weather_code,precipitation_probability",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                     "precipitation_sum,sunrise,sunset",
            "forecast_days": 4,
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def fetch_events(urls: list[str], tz: ZoneInfo, start: dt.datetime, end: dt.datetime) -> list[Event]:
    import icalendar
    import recurring_ical_events

    events: list[Event] = []
    for url in urls:
        if re.match(r"(?i)https?://", url):
            r = requests.get(url, timeout=30)
            r.raise_for_status()
            data = r.content
        else:  # local .ics file
            with open(url, "rb") as fh:
                data = fh.read()
        cal = icalendar.Calendar.from_ical(data)
        for comp in recurring_ical_events.of(cal).between(start, end):
            if str(comp.get("STATUS", "")).upper() == "CANCELLED":
                continue
            s = comp.get("DTSTART").dt
            e = comp.get("DTEND").dt if comp.get("DTEND") else None
            all_day = not isinstance(s, dt.datetime)
            if all_day:
                s_dt = dt.datetime.combine(s, dt.time.min, tz)
                e_dt = dt.datetime.combine(e, dt.time.min, tz) if e else s_dt + dt.timedelta(days=1)
            else:
                s_dt = s.astimezone(tz) if s.tzinfo else s.replace(tzinfo=tz)
                if e is None:
                    e_dt = s_dt
                else:
                    e_dt = e.astimezone(tz) if e.tzinfo else e.replace(tzinfo=tz)
            events.append(Event(s_dt, e_dt, str(comp.get("SUMMARY", "(ohne Titel)")).strip(),
                                all_day, str(comp.get("LOCATION", "")).strip()))
    events.sort(key=lambda ev: (ev.start, not ev.all_day, ev.title))
    return events


def demo_events(now: dt.datetime) -> list[Event]:
    d0 = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def at(day: int, h: int, m: int = 0) -> dt.datetime:
        return d0 + dt.timedelta(days=day, hours=h, minutes=m)

    return [
        Event(d0, d0 + dt.timedelta(days=1), "2. Advent", True),
        Event(at(0, 10), at(0, 11, 30), "Frühstück mit Familie", False, "Zuhause"),
        Event(at(0, 15), at(0, 17), "Weihnachtsmarkt Bonn", False, "Münsterplatz"),
        Event(at(1, 9), at(1, 9, 30), "Daily Stand-up", False, "Teams"),
        Event(at(1, 13), at(1, 14), "Sprint Review", False),
        Event(at(1, 18, 30), at(1, 20), "Sport", False, "Fitnessstudio"),
        Event(at(2, 16), at(2, 17), "Zahnarzt", False, "Dr. Beispiel"),
        Event(at(3, 0), at(4, 0), "Geburtstag Oma", True),
        Event(at(4, 19), at(4, 22), "Weihnachtsfeier", False, "Restaurant"),
    ]


def week_bounds(now: dt.datetime) -> tuple[dt.datetime, dt.datetime]:
    """Monday 00:00 to next Monday 00:00 of the current week."""
    monday = now.date() - dt.timedelta(days=now.weekday())
    start = dt.datetime.combine(monday, dt.time.min, now.tzinfo)
    return start, start + dt.timedelta(days=7)


def group_waste(events: list[Event], start: dt.datetime, end: dt.datetime) -> dict[dt.date, list[str]]:
    waste: dict[dt.date, list[str]] = {}
    for ev in events:
        if start <= ev.start < end:
            waste.setdefault(ev.start.date(), []).append(ev.title)
    return dict(sorted(waste.items()))


def demo_waste(now: dt.datetime) -> dict[dt.date, list[str]]:
    monday = now.date() - dt.timedelta(days=now.weekday())
    return {monday: ["Restabfall", "Gelbe Tonne"], monday + dt.timedelta(days=3): ["Bioabfall"]}


def waste_text(titles: list[str]) -> str:
    """["Restabfall", "Gelbe Tonne"] -> "schwarze Tonne, gelbe Tonne"; unknown titles are kept as they are."""
    bins, other = [], []
    for title in titles:
        colour = next((c for pattern, c in WASTE_BINS if re.search(pattern, title, re.I)), None)
        if colour is None:
            other.append(title)
        elif colour not in bins:
            bins.append(colour)
    bins.sort(key=[c for _, c in WASTE_BINS].index)
    return ", ".join([f"{c} Tonne" for c in bins] + other)


# --------------------------------------------------------------------------- drawing helpers
def text_w(d: ImageDraw.ImageDraw, s: str, f: ImageFont.FreeTypeFont) -> int:
    return int(d.textlength(s, font=f))


def ellipsize(d: ImageDraw.ImageDraw, s: str, f: ImageFont.FreeTypeFont, max_w: int) -> str:
    if text_w(d, s, f) <= max_w:
        return s
    while s and text_w(d, s + "…", f) > max_w:
        s = s[:-1]
    return s.rstrip() + "…"


def draw_icon(d: ImageDraw.ImageDraw, kind: str, cx: int, cy: int, size: int) -> None:
    """Simple vector weather icons that render crisply on e-ink."""
    s = size / 100.0
    lw = max(2, int(6 * s))

    def sun(x: float, y: float, r: float) -> None:
        d.ellipse([x - r, y - r, x + r, y + r], outline=BLACK, width=lw)
        for i in range(8):
            a = i * math.pi / 4
            d.line([x + math.cos(a) * r * 1.45, y + math.sin(a) * r * 1.45,
                    x + math.cos(a) * r * 1.9, y + math.sin(a) * r * 1.9], fill=BLACK, width=lw)

    def cloud(x: float, y: float, w: float, fill: int = WHITE) -> None:
        h = w * 0.55
        parts = [
            (x - w * 0.5, y - h * 0.1, x - w * 0.05, y + h * 0.45),
            (x - w * 0.25, y - h * 0.55, x + w * 0.2, y + h * 0.25),
            (x + w * 0.0, y - h * 0.35, x + w * 0.5, y + h * 0.45),
        ]
        for p in parts:
            d.ellipse(p, fill=BLACK)
        d.rectangle([x - w * 0.28, y + h * 0.05, x + w * 0.28, y + h * 0.45], fill=BLACK)
        inset = lw
        for p in parts:
            d.ellipse([p[0] + inset, p[1] + inset, p[2] - inset, p[3] - inset], fill=fill)
        d.rectangle([x - w * 0.28, y + h * 0.05, x + w * 0.28, y + h * 0.45 - inset], fill=fill)

    if kind == "sun":
        sun(cx, cy, 24 * s)
    elif kind == "partly":
        sun(cx + 14 * s, cy - 14 * s, 18 * s)
        cloud(cx - 6 * s, cy + 12 * s, 70 * s)
    elif kind == "cloud":
        cloud(cx, cy, 86 * s)
    elif kind == "fog":
        cloud(cx, cy - 12 * s, 72 * s)
        for i in range(3):
            y = cy + (22 + i * 11) * s
            d.line([cx - 40 * s, y, cx + 40 * s, y], fill=BLACK, width=lw)
    elif kind in ("rain", "drizzle", "sleet", "snow", "storm"):
        cloud(cx, cy - 14 * s, 80 * s)
        for i in range(3):
            x = cx + (-22 + i * 22) * s
            y = cy + 22 * s
            if kind == "snow" or (kind == "sleet" and i == 1):
                r = 4 * s
                d.ellipse([x - r, y + 6 * s - r, x + r, y + 6 * s + r], fill=BLACK)
                d.ellipse([x - 6 * s - r, y + 20 * s - r, x - 6 * s + r, y + 20 * s + r], fill=BLACK)
            elif kind == "storm" and i == 1:
                d.line([(x + 6 * s, y), (x - 6 * s, y + 16 * s), (x + 6 * s, y + 16 * s),
                        (x - 6 * s, y + 32 * s)], fill=BLACK, width=lw)
            else:
                length = 14 if kind == "drizzle" else 26
                d.line([x, y, x - 8 * s, y + length * s], fill=BLACK, width=lw)
    else:
        cloud(cx, cy, 86 * s)


# --------------------------------------------------------------------------- layout
def render(now: dt.datetime, weather: dict | None, events: list[Event], place: str,
           days_ahead: int, error: str = "", waste: dict[dt.date, list[str]] | None = None) -> Image.Image:
    img = Image.new("L", (WIDTH, HEIGHT), WHITE)
    d = ImageDraw.Draw(img)
    x0, x1 = MARGIN, WIDTH - MARGIN
    y = MARGIN - 8

    # Header: weekday + date
    d.text((x0, y), WEEKDAYS[now.weekday()], font=font(92, True), fill=BLACK)
    y += 108
    d.text((x0, y), f"{now.day}. {MONTHS[now.month - 1]} {now.year}", font=font(46), fill=DARK)
    kw = f"KW {now.isocalendar().week}"
    d.text((x1 - text_w(d, kw, font(40)), y + 6), kw, font=font(40), fill=MID)
    y += 76
    d.line([x0, y, x1, y], fill=BLACK, width=4)
    y += 28

    # Weather
    if weather:
        cur = weather["current"]
        daily = weather["daily"]
        desc, kind = WMO.get(int(cur["weather_code"]), ("–", "cloud"))
        draw_icon(d, kind, x0 + 95, y + 100, 190)
        temp = f"{round(cur['temperature_2m'])}°"
        d.text((x0 + 220, y - 10), temp, font=font(150, True), fill=BLACK)
        tx = x0 + 220 + text_w(d, temp, font(150, True)) + 30
        d.text((tx, y + 18), desc, font=font(42, True), fill=BLACK)
        d.text((tx, y + 72), f"gefühlt {round(cur['apparent_temperature'])}°  ·  {place}",
               font=font(32), fill=DARK)
        d.text((tx, y + 116),
               f"↓ {round(daily['temperature_2m_min'][0])}°   ↑ {round(daily['temperature_2m_max'][0])}°   "
               f"Regen {daily['precipitation_probability_max'][0] or 0}%",
               font=font(36), fill=BLACK)
        d.text((tx, y + 162),
               f"Wind {round(cur['wind_speed_10m'])} km/h  ·  "
               f"Sonne {daily['sunrise'][0][-5:]}–{daily['sunset'][0][-5:]}",
               font=font(30), fill=DARK)
        y += 230

        # Hourly strip: next 12 hours in 3h steps
        times = weather["hourly"]["time"]
        start_idx = next((i for i, t in enumerate(times) if t >= now.strftime("%Y-%m-%dT%H:00")), 0)
        slots = [start_idx + i * 3 for i in range(1, 6) if start_idx + i * 3 < len(times)]
        col_w = (x1 - x0) / max(1, len(slots))
        box_top = y
        d.rounded_rectangle([x0, box_top, x1, box_top + 170], radius=18, outline=LIGHT, width=3)
        for n, i in enumerate(slots):
            cx = int(x0 + col_w * (n + 0.5))
            hh = times[i][-5:-3] + " Uhr"
            d.text((cx - text_w(d, hh, font(28)) // 2, box_top + 12), hh, font=font(28), fill=DARK)
            k = WMO.get(int(weather["hourly"]["weather_code"][i]), ("", "cloud"))[1]
            draw_icon(d, k, cx, box_top + 82, 62)
            t = f"{round(weather['hourly']['temperature_2m'][i])}°"
            pp = weather["hourly"]["precipitation_probability"][i] or 0
            label = f"{t}  {pp}%" if pp >= 20 else t
            d.text((cx - text_w(d, label, font(32, True)) // 2, box_top + 120), label,
                   font=font(32, True), fill=BLACK)
        y = box_top + 170 + 22

        # Next days
        n_days = min(3, len(daily["time"]) - 1)
        col_w = (x1 - x0) / n_days
        for n in range(n_days):
            i = n + 1
            day = dt.date.fromisoformat(daily["time"][i])
            cx = int(x0 + col_w * n + 20)
            k = WMO.get(int(daily["weather_code"][i]), ("", "cloud"))[1]
            draw_icon(d, k, cx + 34, y + 36, 64)
            d.text((cx + 84, y + 4), WEEKDAYS_SHORT[day.weekday()], font=font(32, True), fill=BLACK)
            d.text((cx + 84, y + 42),
                   f"{round(daily['temperature_2m_min'][i])}° / {round(daily['temperature_2m_max'][i])}°",
                   font=font(30), fill=DARK)
        y += 96
    else:
        d.text((x0, y), "Wetter derzeit nicht verfügbar", font=font(40), fill=DARK)
        y += 70

    d.line([x0, y, x1, y], fill=BLACK, width=4)
    y += 22
    today = now.date()

    # Waste collection: one line, remaining days of the current week
    if waste is not None:
        label = "Müllabfuhr: "
        d.text((x0, y), label, font=font(36, True), fill=BLACK)
        parts = []
        for day, titles in waste.items():
            if day < today:
                continue
            when = {today: "heute", today + dt.timedelta(days=1): "morgen"}.get(day, WEEKDAYS_SHORT[day.weekday()])
            parts.append(f"{when} {waste_text(titles)}")
        tx = x0 + text_w(d, label, font(36, True))
        rest = "  ·  ".join(parts) if parts else "keine Abholung mehr diese Woche"
        size = 36  # shrink to fit several pickup days before cutting off
        while size > 26 and text_w(d, rest, font(size)) > x1 - tx:
            size -= 2
        d.text((tx, y + (36 - size)), ellipsize(d, rest, font(size), x1 - tx), font=font(size),
               fill=BLACK if parts else MID)
        y += 58
        d.line([x0, y, x1, y], fill=BLACK, width=4)
        y += 22

    # Calendar
    footer_h = 56
    bottom = HEIGHT - MARGIN - footer_h
    for offset in range(days_ahead):
        day = today + dt.timedelta(days=offset)
        day_start = dt.datetime.combine(day, dt.time.min, now.tzinfo)
        day_end = day_start + dt.timedelta(days=1)
        todays = [e for e in events if e.start < day_end and e.end > day_start
                  and not (offset == 0 and not e.all_day and e.end <= now)]
        if not todays and offset > 1:
            continue
        if y + 60 > bottom:
            break
        if offset == 0:
            label = "Heute"
        elif offset == 1:
            label = "Morgen"
        else:
            label = f"{WEEKDAYS[day.weekday()]}, {day.day}.{day.month}."
        d.text((x0, y), label, font=font(40, True), fill=BLACK)
        y += 58
        if not todays:
            d.text((x0 + 24, y), "Keine Termine", font=font(34), fill=MID)
            y += 52
        for ev in todays:
            if y + 50 > bottom:
                break
            if ev.all_day:
                d.rounded_rectangle([x0 + 14, y + 2, x0 + 176, y + 44], radius=10, fill=BLACK)
                d.text((x0 + 95 - text_w(d, "ganztägig", font(26, True)) // 2, y + 7), "ganztägig",
                       font=font(26, True), fill=WHITE)
            else:
                d.text((x0 + 24, y), ev.start.strftime("%H:%M"), font=font(36, True), fill=BLACK)
            tx = x0 + 200
            main = ellipsize(d, ev.title, font(36), x1 - tx)
            d.text((tx, y), main, font=font(36), fill=BLACK)
            if ev.location:
                lx = tx + text_w(d, main, font(36)) + 16
                loc = ellipsize(d, "· " + ev.location, font(30), max(0, x1 - lx))
                if lx < x1 - 60:
                    d.text((lx, y + 5), loc, font=font(30), fill=MID)
            y += 54
        y += 14

    # Footer
    d.line([x0, HEIGHT - MARGIN - footer_h + 10, x1, HEIGHT - MARGIN - footer_h + 10], fill=LIGHT, width=2)
    foot = f"Aktualisiert {now.strftime('%d.%m. %H:%M')}"
    if error:
        foot += f"  ·  {error}"
    d.text((x0, HEIGHT - MARGIN - 28), ellipsize(d, foot, font(26), x1 - x0), font=font(26), fill=MID)
    return img


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dashboard.png")
    ap.add_argument("--demo", action="store_true", help="use sample events instead of ICS_URLS")
    args = ap.parse_args()

    tz_name = os.environ.get("TZ_NAME", "Europe/Berlin")
    tz = ZoneInfo(tz_name)
    lat = float(os.environ.get("LAT", "50.73333"))
    lon = float(os.environ.get("LON", "7.01667"))
    place = os.environ.get("PLACE_NAME", "Alfter")
    days_ahead = int(os.environ.get("DAYS_AHEAD", "5"))
    now = dt.datetime.now(tz)

    errors: list[str] = []
    weather = None
    try:
        weather = fetch_weather(lat, lon, tz_name)
    except Exception as exc:  # keep rendering with what we have
        errors.append("Wetter")
        print(f"weather failed: {exc}", file=sys.stderr)

    urls = [u for u in re.split(r"[\s,]+", os.environ.get("ICS_URLS", "")) if u]
    events: list[Event] = []
    if args.demo:
        events = demo_events(now)
    elif urls:
        start = dt.datetime.combine(now.date(), dt.time.min, tz)
        try:
            events = fetch_events(urls, tz, start, start + dt.timedelta(days=days_ahead))
        except Exception as exc:
            errors.append("Kalender")
            print(f"calendar failed: {type(exc).__name__}", file=sys.stderr)  # never log the URL
    else:
        errors.append("kein Kalender konfiguriert")

    waste_src = os.environ.get("WASTE_ICS", "").strip()
    waste: dict[dt.date, list[str]] | None = None
    if args.demo:
        waste = demo_waste(now)
    elif waste_src:
        week_start, week_end = week_bounds(now)
        try:
            waste = group_waste(fetch_events([waste_src], tz, week_start, week_end), week_start, week_end)
        except Exception as exc:
            errors.append("Müllkalender")
            print(f"waste calendar failed: {type(exc).__name__}", file=sys.stderr)  # never log the URL

    img = render(now, weather, events, place, days_ahead,
                 error=", ".join(errors) + " nicht erreichbar" if errors and errors != ["kein Kalender konfiguriert"]
                 else ", ".join(errors), waste=waste)
    img.save(args.out, optimize=True)
    print(f"wrote {args.out} ({img.size[0]}x{img.size[1]}, mode {img.mode})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

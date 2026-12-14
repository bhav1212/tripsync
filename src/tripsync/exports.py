import hashlib
import io
from datetime import UTC, datetime, timedelta
from xml.sax.saxutils import escape

from icalendar import Calendar, Event
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def euros(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def outputs(cfg, plan, start, source):
    places = cfg["places"]
    lines = ["Group itinerary", source]
    cal = Calendar()
    cal.add("prodid", "-//TripSync//EN")
    cal.add("version", "2.0")
    for row in plan["days"]:
        day = start + timedelta(days=row["day"] - 1)
        base = places[row["base"]]["base"]
        stops = ", ".join(places[k]["name"] for k in row["stops"]) or "Rest day"
        text = (
            f"{day}: {stops}. Drive {row['drive']} min. "
            + ("Overnight: " if row["overnight"] else "Finish: ")
            + base
        )
        lines.append(text)
        e = Event()
        e.add("uid", hashlib.sha256(text.encode()).hexdigest() + "@tripsync.local")
        e.add("dtstamp", datetime.now(UTC))
        e.add("dtstart", day)
        e.add("dtend", day + timedelta(days=1))
        e.add("summary", stops)
        e.add("description", text)
        cal.add_component(e)
    lines += ["Booking checklist"] + [
        "Confirm lodging in "
        + places[r["base"]]["base"]
        + " for night "
        + str(r["day"])
        for r in plan["days"]
        if r["overnight"]
    ]
    lines += [
        "Confirm meals: " + (", ".join(plan["food"]) or "no declared dietary needs"),
        "Check opening hours and actual routing before travel.",
        "Estimated costs (EUR)",
        f"Group lodging: {euros(plan['lodging'])}",
        f"Tickets per person: {euros(plan['tickets_each'])} x {len(plan['shares'])}",
        f"Extra shared costs: {euros(plan['shared'])}",
        f"Group total: {euros(plan['total'])}",
        "Estimated cost split (EUR)",
    ] + [f"{name}: {euros(cents)}" for name, cents in plan["shares"].items()]
    out = io.BytesIO()
    styles = getSampleStyleSheet()
    story = []
    for line in lines:
        story.extend([Paragraph(escape(line), styles["BodyText"]), Spacer(1, 8)])
    SimpleDocTemplate(out).build(story)
    return lines, out.getvalue(), cal.to_ical()


def route_map(cfg, plan):
    keys = [cfg["start"]] + [k for d in plan["days"] for k in d["stops"]]
    places = cfg["places"]
    lats = [places[k]["lat"] for k in keys]
    lons = [places[k]["lon"] for k in keys]

    def xy(k):
        p = places[k]
        return (
            25 + 350 * (p["lon"] - min(lons)) / (max(lons) - min(lons) or 1),
            25 + 185 * (max(lats) - p["lat"]) / (max(lats) - min(lats) or 1),
        )

    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in map(xy, keys))
    marks = "".join(
        f'<circle cx="{xy(k)[0]:.1f}" cy="{xy(k)[1]:.1f}" r="6" fill="#204766"><title>{escape(places[k]["name"])}</title></circle>'
        for k in dict.fromkeys(keys)
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 240" role="img" aria-label="North-up schematic of trip stops"><rect width="400" height="240" fill="#eaf3f6"/><polyline fill="none" stroke="#367f84" stroke-width="3" points="{points}"/>{marks}</svg>'

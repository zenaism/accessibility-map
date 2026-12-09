"""The team dashboard page (data/map/dashboard.html): one page for every city where the team reads the
problems people reported on the map and the feedback testers sent about the app, and exports them.

The page holds no data: it asks the database for it with the team key of the device
(supabase/team_dashboard.sql). Built on the shared foundation (atlas.ui_foundation) and the vendored Leaflet,
like the map pages.

    python -m atlas.dashboard_page        # writes data/map/dashboard.html
"""

from pathlib import Path

from . import leaflet, regions
from . import ui_foundation as ui
from .map_app import _json, _ratecfg

WEB = Path(__file__).with_name("web") / "dashboard"
OUT = Path(__file__).resolve().parents[2] / "data" / "map" / "dashboard.html"
NO_INDEX = '<meta name="robots" content="noindex">'   # for the team: search engines should not list the page


# USPS codes: the catalog writes the state out in full, a city tag reads "Cincinnati, OH"
_STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL",
    "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
    "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
    "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH",
    "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
    "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}


def city_label(name: str) -> str:
    """'Cincinnati, Ohio' -> 'Cincinnati, OH'; a name with no known state keeps only its city."""
    city, _, state = name.partition(",")
    code = _STATES.get(state.strip())
    return f"{city.strip()}, {code}" if code else city.strip()


def _regions() -> dict:
    """City id -> name with its state, centre and zoom: the name on a city tag, where the map opens."""
    return {
        r["id"]: {"name": city_label(r["name"]), "center": r["center"], "zoom": r["zoom"]}
        for r in regions.catalog()
    }


def render() -> str:
    cfg = f"window.__RATECFG={_json(_ratecfg())};window.__DASHREGIONS={_json(_regions())};"
    body = (
        leaflet.head()
        + '<div id="dash"></div>'
        + '<noscript><p style="padding:24px">The team dashboard needs JavaScript.</p></noscript>'
    )
    html = ui.page(
        "Team dashboard · Accessibility Map",
        body,
        extra_css=(WEB / "dashboard.css").read_text(encoding="utf-8"),
        extra_js=cfg + "\n" + (WEB / "dashboard.js").read_text(encoding="utf-8"),
    )
    return html.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + NO_INDEX, 1)


def write(path: Path | None = None) -> Path:
    path = path or OUT
    path.write_text(render(), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write())

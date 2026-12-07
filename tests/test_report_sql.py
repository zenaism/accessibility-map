"""The database script for problem reports: it parses, it is locked down, and it agrees with the form."""

import re
from pathlib import Path

import pglast
import pytest

from atlas.report_ui import JS

SQL = (Path(__file__).resolve().parents[1] / "supabase" / "problem_reports.sql").read_text()


def test_script_parses_as_postgres():
    assert len(pglast.parse_sql(SQL)) >= 14


def test_browsers_cannot_touch_the_table_or_the_review_view():
    assert "alter table public.problem_reports enable row level security" in SQL
    assert "revoke all on public.problem_reports from anon, authenticated" in SQL
    assert "revoke all on public.problem_reports_review from anon, authenticated" in SQL
    assert not re.search(r"grant\s+(select|insert|update|delete|all)\s+on\s+public\.problem_reports", SQL)


def test_the_only_public_doors_are_the_six_functions():
    grants = re.findall(r"grant execute on function public\.(\w+) to anon", SQL)
    assert sorted(grants) == [
        "delete_problem_report",
        "place_report_photo",
        "place_reports",
        "publish_report",
        "report_ping",
        "submit_problem_report",
    ]
    assert (
        "revoke all on function public.purge_old_reports from public, anon, authenticated" in SQL
    )  # retention is the team's tool
    assert re.search(r"security definer set search_path = public", SQL)


def test_categories_match_the_form():
    sql_cats = set(
        re.findall(
            r"'(\w+)'",
            re.search(r"category\s+text not null check \(category in\s*\((.*?)\)\)", SQL, re.S).group(1),
        )
    )
    js_cats = set(re.findall(r"\['(\w+)', '", JS.split("REPORT_KINDS = [")[1].split("];")[0]))
    assert sql_cats == js_cats and len(js_cats) == 5


def test_limits_match_the_form():
    assert (
        "char_length(description) between 5 and 1000" in SQL
        and 'maxlength="1000"' in JS
        and "t.length < 5" in JS
    )
    assert (
        "octet_length(v_photo) > 250000" in SQL and "blob.size <= 200000" in JS
    )  # the browser aims below the server's limit
    assert "\\xffd8ff" in SQL  # only JPEG data is accepted


@pytest.mark.parametrize(
    "word",
    [
        "p_website",
        "on conflict (id) do nothing",
        "interval '1 day'",
        "interval '1 hour') >= 200",
        "pg_advisory_xact_lock",
    ],
)
def test_abuse_and_retry_protection_is_present(word):
    assert word in SQL


# ---- the new "Rate or report" form (src/atlas/web/report/report.js) must agree with both SQL scripts -------------------

RATINGS_SQL = (Path(__file__).resolve().parents[1] / "supabase" / "ratings.sql").read_text()
FORM_JS = (Path(__file__).resolve().parents[1] / "src" / "atlas" / "web" / "report" / "report.js").read_text()


def _params(sql: str, fn: str) -> set[str]:
    sig = re.search(rf"function public\.{fn}\((.*?)\)\s*returns", sql, re.S).group(1)
    return set(re.findall(r"\b(p_\w+)\b", sig))


def test_ratings_script_parses():
    assert len(pglast.parse_sql(RATINGS_SQL)) >= 8


def test_form_sends_exactly_the_parameters_the_functions_take():
    sent_rating = set(
        re.findall(
            r"\b(p_\w+):",
            FORM_JS.split("async function sendRating")[1].split("async function sendProblem")[0],
        )
    )
    assert sent_rating == _params(RATINGS_SQL, "submit_rating")
    sent_problem = set(
        re.findall(r"\b(p_\w+):", FORM_JS.split("async function sendProblem")[1].split("const kindOf")[0])
    )
    assert sent_problem == _params(SQL, "submit_problem_report")
    assert set(
        re.findall(r"\b(p_\w+):", FORM_JS.split("rpc('delete_problem_report', {")[1].split("}")[0])
    ) == _params(SQL, "delete_problem_report")


def test_form_categories_profiles_and_regions_are_allowed_by_the_database():
    cats = set(
        re.findall(
            r"'(\w+)'",
            re.search(r"category\s+text not null check \(category in\s*\((.*?)\)\)", SQL, re.S).group(1),
        )
    )
    chips = re.findall(r"\['(?:blocked|lift|wrong|other)', '[^']+', '(\w+)', '\w+'\]", FORM_JS)
    assert len(chips) == 4 and set(chips) <= cats
    profiles = set(
        re.findall(
            r"'(\w+)'",
            re.search(r"profile\s+text\s+check \(profile in\s*\((.*?)\)\)", RATINGS_SQL, re.S).group(1),
        )
    )
    who = set(
        re.findall(r"\['(\w+)', '[^']+'\](?:,|\];)", FORM_JS.split("const WHO = ")[1].split("];")[0] + "];")
    )
    assert who == profiles
    regions = set(re.findall(r"'(\w+)'", re.search(r"check \(region in \((.*?)\)\)", RATINGS_SQL).group(1)))
    assert set(re.findall(r"'(\w+)'", FORM_JS.split("const RATING_REGIONS = [")[1].split("]")[0])) == regions


def test_form_limits_match_the_database():
    assert "char_length(comment) <= 500" in RATINGS_SQL and "R.stars > 0 ? 500 : 1000" in FORM_JS
    assert (
        "between 1 and 5" in RATINGS_SQL
        and "R.parts[k] === v" in FORM_JS
        and 'data-v="5"' in FORM_JS
        and 'data-v="1"' in FORM_JS
    )
    assert (
        ">= 40" in RATINGS_SQL and ">= 10" in SQL and ">= 200" in SQL
    )  # the three limit messages in the form quote these
    for words in ("You rated 40 places today", "You sent 10 problems today", "very busy right now"):
        assert words in FORM_JS
    assert "octet_length(v_photo) > 250000" in SQL and "blob.size <= 200000" in FORM_JS
    assert "'-01'" in FORM_JS  # the visit month is the first day of the month


def _fn(name):
    return SQL.split(f"create or replace function public.{name}(", 1)[1].split("$$;", 1)[0]


def test_the_public_list_gives_type_date_and_a_public_note_and_never_the_contact():
    body = _fn("place_reports")
    assert (
        "returns table (link_id text, ref text, category text, created_at timestamptz, note text, has_photo boolean)"
        in body
    )
    assert body.startswith("p_region text)")  # asked per city, never per place
    select = body.split("select", 1)[1].split("from problem_reports", 1)[0]
    for private in ("contact", "device_id", "page_url", "user_agent", "team_notes", "place_name"):
        assert private not in select
    # the note and the photo only when the report is public; the short code, never the whole id
    assert "case when r.is_public" in select and "r.photo is not null and r.is_public" in select
    assert select.count("r.description") == 2 and "left(r.description, 600)" in select
    assert "r.id::text, 1, 8" in select
    for rule in ("status not in ('fixed', 'wont_fix', 'duplicate')", "interval '180 days'", "limit 500"):
        assert rule in body


def test_severity_is_optional_stored_with_the_report_and_seen_by_the_team():
    assert (
        "add column if not exists severity text\n  check (severity is null or severity in ('low', 'moderate', 'high'))"
        in SQL
    )
    assert set(
        re.findall(r"\['(\w+)', '\w+'\]", FORM_JS.split("const LEVELS = [")[1].split("];")[0] + "]")
    ) == {
        "low",
        "moderate",
        "high",
    }
    submit = _fn("submit_problem_report")
    assert "p_severity text default null" in submit and "nullif(trim(p_severity), '')" in submit
    # the function without p_severity is removed first, or every call would match two functions
    old = "drop function if exists public.submit_problem_report(uuid, uuid" + ", text" * 10 + ");"
    assert old in SQL and SQL.index(old) < SQL.index(
        "create or replace function public.submit_problem_report("
    )
    assert "is_public, severity\nfrom public.problem_reports" in SQL  # the team's view, added at the end
    assert "severity" not in _fn("place_reports")  # not on the public place card


def test_i_use_none_is_allowed_in_a_table_made_before_it():
    assert "alter table public.ratings drop constraint if exists ratings_profile_check;" in RATINGS_SQL
    widened = RATINGS_SQL.split("add constraint ratings_profile_check check (profile in", 1)[1].split(";", 1)[
        0
    ]
    assert set(re.findall(r"'(\w+)'", widened)) == {
        "wheelchair",
        "mobility_aid",
        "blind_low_vision",
        "deaf_hoh",
        "other",
        "companion",
        "none",
    }


@pytest.mark.parametrize(
    "note,shown",
    [
        ("The door on the north side does not open.", True),
        ("Room 204, lift broken for 3 days", True),
        ("Ramp is 2 inches too high and has 12 steps beside it", True),
        ("call me 513-555-0142", False),
        ("Call (513) 555 0142 for the key", False),
        ("see www.example.com", False),
        ("photos at https://example.com/x", False),
        ("mail a.b@miamioh.edu", False),
    ],
)
def test_a_note_with_a_web_address_email_or_phone_number_is_kept_back(note, shown):
    pattern = re.search(r"r\.description !~\* '(.*)'\n", _fn("place_reports")).group(1)
    assert (re.search(pattern, note, re.I) is None) == shown


def test_a_note_or_photo_is_public_only_when_the_form_said_so():
    assert (
        "add column if not exists is_public boolean not null default false" in SQL
    )  # old reports stay private
    photo = _fn("place_report_photo")
    assert "r.is_public" in photo and "status not in ('fixed', 'wont_fix', 'duplicate')" in photo
    assert "interval '180 days'" in photo and "r.link_id = p_link_id" in photo
    publish = _fn("publish_report")
    assert "id = p_report_id and device_id = p_device_id" in publish  # only the browser that sent it
    assert "link_id is not null" in publish
    # sending a report does not make it public by itself: the insert never names the column
    assert "is_public" not in _fn("submit_problem_report")

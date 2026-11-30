from atlas import supabase_backup as sb


def fake_server(tables):
    def fetch(url, key, table, since, order="updated_at"):
        return [dict(r) for r in tables.get(table, []) if since is None or r["updated_at"] >= since]

    return fetch


def test_second_run_adds_only_what_is_new(tmp_path, monkeypatch):
    rating = {"id": 1, "link_id": "a", "region": "oxford", "device_id": "d", "overall": 4, "comment": None,
              "created_at": "2026-11-01T10:00:00+00:00",
              "updated_at": "2026-11-01T10:00:00+00:00"}  # fmt: skip
    report = {"id": "abcdef12-0000-0000-0000-000000000000", "created_at": "2026-11-02T10:00:00+00:00",
              "updated_at": "2026-11-02T10:00:00+00:00", "status": "new", "category": "other",
              "description": "ramp blocked", "photo": "\\xffd8ffaa"}  # fmt: skip
    tables = {"ratings": [rating], "problem_reports": [report]}
    monkeypatch.setattr(sb, "fetch_changed", fake_server(tables))
    s1 = sb.backup("u", "k", tmp_path)
    assert s1["ratings"] == {"new": 1, "updated": 0, "total": 1}
    assert s1["reports"]["new"] == 1 and (tmp_path / "photos" / "ABCDEF12.jpg").exists()

    tables["ratings"].append({**rating, "id": 2, "updated_at": "2026-11-05T10:00:00+00:00"})
    tables["ratings"][0] = {
        **rating,
        "overall": 2,
        "updated_at": "2026-11-06T10:00:00+00:00",
    }  # edited rating
    s2 = sb.backup("u", "k", tmp_path)
    assert s2["ratings"] == {"new": 1, "updated": 1, "total": 2}
    assert s2["reports"]["new"] == 0 and s2["reports"]["total"] == 1
    assert (
        "\n1," in (tmp_path / "ratings.csv").read_text() and ",2," in (tmp_path / "ratings.csv").read_text()
    )


def test_row_removed_on_server_stays_in_backup(tmp_path, monkeypatch):
    r = {"id": 1, "link_id": "a", "region": "oxford", "device_id": "d", "overall": 5,
         "created_at": "2026-11-01T00:00:00+00:00", "updated_at": "2026-11-01T00:00:00+00:00"}  # fmt: skip
    tables = {"ratings": [r], "problem_reports": []}
    monkeypatch.setattr(sb, "fetch_changed", fake_server(tables))
    sb.backup("u", "k", tmp_path)
    tables["ratings"].clear()
    assert sb.backup("u", "k", tmp_path)["ratings"]["total"] == 1


def test_route_feedback_is_backed_up_too(tmp_path, monkeypatch):
    row = {"id": 1, "feedback_id": "f-1", "device_id": "d", "region": "oxford", "link_id": "a", "score": 4,
           "route_source": "graph", "route_feet": 900, "created_at": "2026-11-01T00:00:00+00:00",
           "updated_at": "2026-11-01T00:00:00+00:00"}  # fmt: skip
    tables = {"ratings": [], "problem_reports": [], "route_feedback": [row]}
    monkeypatch.setattr(sb, "fetch_changed", fake_server(tables))
    assert sb.backup("u", "k", tmp_path)["route_feedback"] == {"new": 1, "updated": 0, "total": 1}
    assert "f-1" in (tmp_path / "route_feedback.csv").read_text()

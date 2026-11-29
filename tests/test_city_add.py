"""`crawler add`: the region block and the source registration (no network)."""

from __future__ import annotations

import yaml

from atlas import city, regions


def test_register_sources_adds_the_city_only_where_all_limited_cities_are_served(tmp_path, monkeypatch):
    src = tmp_path / "sources.yaml"
    src.write_text(
        "osm:   # all\n  type: overpass\n  regions: [cincinnati, dc, dayton]   # kept\n  license: x\n"
        "gtfs:\n  type: gtfs\n  regions: [cincinnati]\n"
    )
    regs = {
        "cincinnati": {"tier": "full"},
        "dc": {"tier": "limited"},
        "dayton": {"tier": "limited"},
        "newtown": {"tier": "limited"},
    }
    monkeypatch.setattr(city, "SOURCES_FILE", src)

    def cfg(name):
        return yaml.safe_load(src.read_text()) if name == "sources" else regs

    monkeypatch.setattr(city, "config", cfg)
    monkeypatch.setattr(city.config, "cache_clear", lambda: None, raising=False)
    assert city.register_sources("newtown") == ["osm"]
    text = src.read_text()
    assert "regions: [cincinnati, dc, dayton, newtown]   # kept" in text
    assert "regions: [cincinnati]\n" in text  # a city-specific source is left alone


def test_set_map_switches_one_region_and_keeps_comments(tmp_path, monkeypatch):
    f = tmp_path / "regions.yaml"
    f.write_text("# top\na:\n  map: true\nb:\n  map: false   # note\n")
    monkeypatch.setattr(regions, "FILE", f)
    monkeypatch.setattr(regions, "config", lambda name: yaml.safe_load(f.read_text()))
    monkeypatch.setattr(regions.config, "cache_clear", lambda: None, raising=False)
    regions.set_map("b", True)
    assert f.read_text() == "# top\na:\n  map: true\nb:\n  map: true\n"

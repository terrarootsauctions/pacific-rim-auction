"""The built-in lead sources must be valid and must actually produce leads from a real row shape.
lead_worker imports the database layer, so the source list is read from the file without importing it."""
import ast
import pathlib
import re

from app.services import lead_engine, public_sources

SRC = pathlib.Path(__file__).resolve().parents[1] / "app/services/lead_worker.py"


def _default_sources():
    for node in ast.parse(SRC.read_text()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "DEFAULT_SOURCES" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("DEFAULT_SOURCES not found")


def test_every_default_source_is_a_valid_public_portal_with_a_unique_name():
    srcs = _default_sources()
    assert len({s["name"] for s in srcs}) == len(srcs) >= 3
    for s in srcs:
        public_sources.validate_portal(s["domain"], s["dataset_id"])
        assert s["flags"] == "tax_delinquent" and s["timezone"]


def test_default_sources_cover_more_than_one_time_zone_so_the_sun_is_followed():
    assert {"America/New_York", "America/Los_Angeles"} <= {s["timezone"] for s in _default_sources()}


def test_sonoma_row_in_its_real_shape_becomes_a_scored_lead():
    src = next(s for s in _default_sources() if s["name"] == "sonoma-ca-defaulted-tax")
    row = {"assessment_number": "001011005000", "taxyear": "2022", "billednetvalue": "487688", "defaultamt": "30049",
           "location_address": "611 N Cloverdale Blvd", "location_city_state": "Cloverdale CA",
           "mailaddress1": "8955 McCoy Avenue", "flags": "tax_delinquent"}
    lead, why = lead_engine.normalize_record(row, src["mapping"])
    assert why is None
    assert lead["parcel_id"] == "001011005000" and lead["amount_owed"] == 30049.0 and lead["assessed_value"] == 487688.0
    assert "tax_delinquent" in lead["flags"] and lead["score"] >= 25
    # a row with neither an address nor a parcel id is refused, with a reason
    assert lead_engine.normalize_record({"taxyear": "2022"}, src["mapping"])[0] is None


def test_rows_for_the_same_parcel_in_two_tax_years_merge_into_one_lead_keeping_the_larger_amount():
    src = next(s for s in _default_sources() if s["name"] == "sonoma-ca-defaulted-tax")
    a = {"assessment_number": "001011005000", "defaultamt": "30049", "location_address": "611 N Cloverdale Blvd", "flags": "tax_delinquent"}
    b = {"assessment_number": "001011005000", "defaultamt": "0", "location_address": "611 N Cloverdale Blvd", "flags": "tax_delinquent"}
    leads, rejected = lead_engine.normalize_batch([a, b], src["mapping"])
    assert rejected == [] and len(leads) == 1 and leads[0]["amount_owed"] == 30049.0

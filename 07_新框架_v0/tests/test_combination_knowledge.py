from __future__ import annotations

import re

from nw.atomic_trope_playbooks import CURATED_COMBO_SYNERGY, assemble_combo_design_block
from nw.creation_knowledge import STAGES, method_for_step
from nw.creation_knowledge.combinations import additions, combination_for_step, combinations, match_combination
from nw.studio.combo_taxonomy import (
    ATOMIC_TYPE_MAP, CURATED_TROPE_COMBOS, TROPE_MAP, curated_catalog_specs,
    filter_tropes_and_combos, normalize_combo_spec, taxonomy_payload,
)


def test_all_entries_have_authored_methods_and_visible_sources() -> None:
    entries = combinations()
    assert len(CURATED_TROPE_COMBOS) == 42 and len(additions()) == 17
    assert set(entries) == {p["id"] for p in (*CURATED_TROPE_COMBOS, *additions())}
    assert len({entry.summary for entry in entries.values()}) == len(entries)
    for entry in entries.values():
        assert re.search(r"\]\(https?://[^)]+\)", entry.sources)
        assert {"立项", "大纲", "卷纲", "章纲", "细纲"} <= entry.methods.keys()
        assert all("http" not in text for text in entry.methods.values())
    for row in CURATED_TROPE_COMBOS:
        key = row["id"]
        assert entries[key].summary == row["desc"] == CURATED_COMBO_SYNERGY[key]["synergy"]
        for atom in row["match_any"]:
            eligible = filter_tropes_and_combos(row["channel"], atom)["eligible_tropes"]
            assert set(row["tropes"]) <= {t["id"] for t in eligible}
            variants = [k for k in entries[key].methods if k.endswith("·" + ATOMIC_TYPE_MAP[atom]["name"])]
            assert len(row["match_any"]) == 1 or variants
            cp = dict(channel=row["channel"], main_type=atom, tropes=row["tropes"])
            assert match_combination(cp)["id"] == key
            for stage in STAGES:
                expected = [entries[key].methods.get(stage, "")]
                expected += [entries[key].methods[v] for v in variants if v.startswith(stage + "·")]
                assert combination_for_step(cp, stage) == "\n".join(filter(None, expected))


def test_catalog_and_explicit_supplements() -> None:
    rows = curated_catalog_specs()
    assert len({r["id"] for r in rows}) == len(rows)
    for spec in rows:
        assert normalize_combo_spec(spec)["id"] == spec["id"]
        assert match_combination(spec)["id"] == spec["preset_id"]
        assert set(spec["tropes"]) <= TROPE_MAP.keys()
    assert len(taxonomy_payload()["additional_combinations"]) == 17
    for entry in additions():
        types = entry["example"]
        cp = dict(channel=entry["channel"] or "male", main_type=types[0], sub_types=types[1:],
                  tropes=entry["tropes"], methods=entry["methods"])
        assert match_combination(cp)["id"] == entry["id"]
        if entry["methods"]:
            assert not match_combination(dict(cp, methods=[]))
        else:
            assert entry["id"] in {r["preset_id"] for r in rows}


def test_empty_partial_or_unrelated_selection_never_borrows_a_combination() -> None:
    for types, tropes in [
        (["AT_XIANXIA"], ["TR_FANREN", "TR_NIXI"]),
        (["AT_DUSHI", "AT_XITONG"], ["TR_QIANDAO", "TR_WUDI"]),
        (["AT_XUANHUAN", "AT_XITONG"], ["TR_XITONG", "TR_SHENHAO"]),
        (["AT_DUSHI"], ["TR_SHENGJI", "TR_TIANFU"]),
        (["AT_DUSHI"], []),
    ]:
        cp = dict(channel="male", main_type=types[0], sub_types=types[1:], tropes=tropes)
        assert match_combination(cp) is None
        assert not combination_for_step(cp, "章纲")
    cp = dict(channel="male", main_type="AT_XUANHUAN", tropes=["TR_NIXI", "TR_SHENGJI"])
    assert match_combination(cp)["id"] == "P_M_XH_01"
    assert "废柴" not in combination_for_step(cp, "1A")
    assert "P_M_DS_04" not in {c["preset_id"] for c in filter_tropes_and_combos("male", "AT_DUSHI")["recommended_combos"]}


def test_concrete_type_and_different_stages_get_different_material() -> None:
    cp = dict(channel="male", main_type="AT_DUSHI", sub_types=["AT_GAOWU", "AT_CHONGSHENG"],
              tropes=["TR_TIANFU", "TR_SHENGJI"])
    assert match_combination(cp)["id"] == "C_HW_GIFT"
    assert match_combination(dict(cp, tropes=[]))["id"] == "C_HW_AGAIN"
    assert match_combination(dict(cp, tropes=["TR_SHENGJI"]))["id"] == "C_HW_PRACTICE"
    steps = ["1A", "1B", "3A", "3U", "3B", "4B"]
    parts = {stage: combination_for_step(cp, stage) for stage in steps}
    assert len(set(parts.values())) == len(parts) and all(parts.values())
    for stage, text in parts.items():
        assert text in assemble_combo_design_block("step" + stage[0], substep=stage, combo_profile=cp)
        assert text != method_for_step([cp["main_type"], *cp["sub_types"], *cp["tropes"]], stage)
    assert not assemble_combo_design_block("step5", substep="5B", combo_profile=cp)
    assert combination_for_step(cp, "3C") == parts["3B"]
    assert "C_HW_GIFT" == filter_tropes_and_combos("male", "AT_DUSHI", cp["sub_types"])["recommended_combos"][0]["preset_id"]
    generic = dict(cp, sub_types=["AT_GAOWU"])
    game = dict(cp, main_type="AT_YOUXI", sub_types=[])
    assert match_combination(generic)["id"] == match_combination(game)["id"] == "P_M_XH_09"
    assert combination_for_step(game, "2A") != combination_for_step(generic, "2A")
    assert combination_for_step(game, "章纲") != combination_for_step(generic, "章纲")
    inquiry = dict(channel="male", main_type="AT_TUILI", tropes=["TR_TANAN"])
    assert match_combination(inquiry)["id"] == "C_INQUIRY"
    assert "怪谈" not in combination_for_step(inquiry, "卷纲")

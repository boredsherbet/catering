"""Unit tests for shared.convert_menu.ddb_to_json (pure function, no AWS).

Input rows are built in the order DynamoDB returns them for a tenant:
sort key ``typeAndKey`` ascending means CAT# rows, then GMOD# rows, then
ITEM# rows. ddb_to_json relies on that ordering (GMODs must be seen before
the ITEMs that reference them) -- see the sort-key note in convert_menu.py.

Deliberately NOT covered here (per project decisions):
- dietary handling (field shape may be redesigned later)
- tenant isolation (this function receives one tenant's pre-queried rows;
  scoping is proven at the query layer in the manage_menu/handler tests)
"""

from shared.convert_menu import ddb_to_json


def cat(entity_id, **extra):
    row = {"typeAndKey": f"CAT#{entity_id}", "name": f"Category {entity_id}"}
    row.update(extra)
    return row


def gmod(entity_id, **extra):
    row = {"typeAndKey": f"GMOD#{entity_id}", "name": f"Modifier {entity_id}"}
    row.update(extra)
    return row


def item(entity_id, **extra):
    row = {"typeAndKey": f"ITEM#{entity_id}", "name": f"Item {entity_id}"}
    row.update(extra)
    return row


def test_empty_items_compiles_to_empty_menu():
    assert ddb_to_json([]) == {"menu": [], "modifiers": {}}


def test_categories_sorted_by_sort_order():
    result = ddb_to_json(
        [
            cat("b", sortOrder=2),
            cat("a", sortOrder=1),
            cat("c", sortOrder=3),
        ]
    )
    assert [c["id"] for c in result["menu"]] == ["a", "b", "c"]


def test_category_without_sort_order_defaults_to_zero():
    result = ddb_to_json([cat("b", sortOrder=5), cat("a")])
    assert result["menu"][0]["id"] == "a"
    assert result["menu"][0]["sortOrder"] == 0


def test_category_with_no_items_compiles_to_empty_list():
    result = ddb_to_json([cat("a", sortOrder=1)])
    assert result["menu"] == [
        {"id": "a", "name": "Category a", "sortOrder": 1, "items": []}
    ]


def test_item_assigned_to_its_category():
    result = ddb_to_json(
        [
            cat("a", sortOrder=1),
            cat("b", sortOrder=2),
            item("i1", categoryId="b"),
            item("i2", categoryId="a"),
        ]
    )
    by_id = {c["id"]: c for c in result["menu"]}
    assert [i["id"] for i in by_id["a"]["items"]] == ["i2"]
    assert [i["id"] for i in by_id["b"]["items"]] == ["i1"]


def test_item_with_unknown_category_id_is_dropped():
    result = ddb_to_json(
        [
            cat("a", sortOrder=1),
            item("i1", categoryId="does-not-exist"),
        ]
    )
    assert result["menu"][0]["items"] == []


def test_item_without_category_id_is_dropped():
    # categoryId omitted entirely: item has nowhere to compile into.
    result = ddb_to_json([cat("a", sortOrder=1), item("i1")])
    assert result["menu"][0]["items"] == []


def test_modifier_group_resolved_onto_item():
    result = ddb_to_json(
        [
            cat("a", sortOrder=1),
            gmod(
                "g1",
                name="Extras",
                minSelect=0,
                maxSelect=2,
                options=[{"id": "o1", "name": "Cheese", "priceCents": 50}],
            ),
            item("i1", categoryId="a", modSetIds=["g1"]),
        ]
    )
    resolved = result["menu"][0]["items"][0]["modifierGroups"]
    assert resolved == [
        {
            "id": "g1",
            "name": "Extras",
            "minSelect": 0,
            "maxSelect": 2,
            "options": [{"id": "o1", "name": "Cheese", "priceCents": 50}],
            "optionshash": None,
        }
    ]
    # ...and the group is also exported top-level for the frontend.
    assert result["modifiers"]["g1"]["name"] == "Extras"


def test_modifier_groups_preserve_mod_set_order():
    result = ddb_to_json(
        [
            cat("a", sortOrder=1),
            gmod("g1"),
            gmod("g2"),
            item("i1", categoryId="a", modSetIds=["g2", "g1"]),
        ]
    )
    resolved = result["menu"][0]["items"][0]["modifierGroups"]
    assert [g["id"] for g in resolved] == ["g2", "g1"]


def test_item_without_mod_set_ids_gets_empty_modifier_groups():
    result = ddb_to_json([cat("a", sortOrder=1), item("i1", categoryId="a")])
    assert result["menu"][0]["items"][0]["modifierGroups"] == []


def test_unknown_modifier_id_is_silently_omitted():
    result = ddb_to_json(
        [
            cat("a", sortOrder=1),
            gmod("g1"),
            item("i1", categoryId="a", modSetIds=["g1", "ghost"]),
        ]
    )
    resolved = result["menu"][0]["items"][0]["modifierGroups"]
    assert [g["id"] for g in resolved] == ["g1"]


def test_gmod_without_options_defaults_to_empty_list():
    result = ddb_to_json([gmod("g1")])
    assert result["modifiers"]["g1"]["options"] == []


def test_unknown_type_prefix_ignored():
    result = ddb_to_json(
        [
            cat("a", sortOrder=1),
            {"typeAndKey": "WIDGET#x", "name": "Widget"},
            item("i1", categoryId="a"),
        ]
    )
    assert [c["id"] for c in result["menu"]] == ["a"]
    assert [i["id"] for i in result["menu"][0]["items"]] == ["i1"]


def test_entity_id_containing_hash_preserved():
    # split("#", 1): only the first # separates type from id.
    result = ddb_to_json(
        [
            cat("a#b", sortOrder=1),
            item("i#1", categoryId="a#b"),
        ]
    )
    assert result["menu"][0]["id"] == "a#b"
    assert result["menu"][0]["items"][0]["id"] == "i#1"

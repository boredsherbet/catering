import json
import os

# edit environment in infra/env/dev/lambda_declare.tf
MENU_RANGE_KEY = os.environ["MENU_RANGE_KEY"]


def ddb_to_json(items):
    """
    Converts DDB rows into a list of categories by sortOrder.
    Each category is a python dict, jsondump list before response.
    """
    categories_map = {}
    modifiers_map = {}

    for i in items:
        item_type, entity_id = i[MENU_RANGE_KEY].split("#", 1)

        if item_type == "CAT":
            # sort resolves so the first a items are type CAT
            if i.get("archived", False):
                # yes this check is redundant, but it keeps the code dry if i reuse this.
                continue
            categories_map[entity_id] = {
                "id": entity_id,
                "name": i.get("name"),
                "sortOrder": i.get("sortOrder", 0),
                "items": [],
            }

        elif item_type == "GMOD":
            # sortkey resolves so the b items after the first a items are GMOD
            # also that's why it's `G`MOD
            if i.get("archived", False):
                # yes this check is redundant, but it keeps the code dry if i reuse this.
                continue
            # store all the modiifers
            modifiers_map[entity_id] = {
                "id": entity_id,
                "name": i.get("name"),
                "minSelect": i.get("minSelect"),
                "maxSelect": i.get("maxSelect"),
                "options": i.get("options", []),
                "optionshash": i.get("optionshash"),
            }
        elif item_type == "ITEM":
            if i.get("archived", False):
                # yes this check is redundant, but it keeps the code dry if i reuse this.
                continue

            # dynamically apply the modifiers based on the mods in modsetIds
            mod_set_ids = i.get("modSetIds", [])
            resolved_modifiers = [
                modifiers_map[mod_id]
                for mod_id in mod_set_ids
                if mod_id in modifiers_map
            ]

            # map in all the attributes
            item_obj = {
                "id": entity_id,
                "name": i.get("name"),
                "description": i.get("description"),
                "priceCents": i.get("priceCents"),
                "imageUrl": i.get("imageUrl"),
                "available": i.get("available"),
                "dietary": list(i.get("dietary", [])),
                "modifierGroups": resolved_modifiers,
                "itemhash": i.get("itemhash"),
            }

            # add the item to it's category
            cat_id = i.get("categoryId")
            if cat_id in categories_map:
                categories_map[cat_id]["items"].append(item_obj)

    # Sort categories by sortOrder and return as list of json objects.
    return {
        "menu": sorted(categories_map.values(), key=lambda c: c["sortOrder"]),
        "modifiers": modifiers_map,
    }

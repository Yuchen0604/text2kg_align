"""
Usage example:
   python src/AE_get_wikipedia_id.py entity_list_part_3.json
"""


import json
import os
from pathlib import Path
import argparse

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Define file names assuming execution from the root folder (V3)
# ENTITY_LIST_FILE = "entity_list_part_1.json"
WIKIDATA_MAP_FILE = BASE_DIR / "wikidata_page_id_map.tsv"

def load_wikidata_map(map_filepath):
    """
    Loads the TSV map file into a dictionary mapping wikidata_id to wikipedia_id.
    
    The TSV format is: wikipedia_id <tab> wikidata_id
    """
    print(f"Loading Wikidata map from: {map_filepath}")
    wikidata_to_wikipedia = {}
    
    try:
        with open(map_filepath, 'r', encoding='utf8') as f:
            for line in f:
                # TSV files usually use tabs, but strip() handles extra whitespace
                parts = line.strip().split('\t')
                if len(parts) == 2:
                    wikipedia_id = parts[0].strip()
                    wikidata_id = parts[1].strip()
                    wikidata_to_wikipedia[wikidata_id] = wikipedia_id
        print(f"Successfully loaded {len(wikidata_to_wikipedia)} entries into the map.")
        return wikidata_to_wikipedia
    except FileNotFoundError:
        print(f"Error: Map file not found at {map_filepath}")
        return None
    except Exception as e:
        print(f"An error occurred while loading the map file: {e}")
        return None

def update_entity_list(entity_list_filepath, wikidata_map):
    """
    Reads the entity list, updates each entity with the Wikipedia ID, and saves it back.
    """
    if not wikidata_map:
        print("Cannot process entity list because the Wikidata map failed to load.")
        return

    print(f"Loading entity list from: {entity_list_filepath}")
    try:
        with open(entity_list_filepath, 'r', encoding='utf8') as f:
            entities = json.load(f)
    except FileNotFoundError:
        print(f"Error: Entity list file not found at {entity_list_filepath}")
        return
    except json.JSONDecodeError:
        print(f"Error: Could not parse JSON from {entity_list_filepath}")
        return
    except Exception as e:
        print(f"An error occurred while loading the entity list: {e}")
        return

    updated_count = 0
    total_count = len(entities)

    print(f"Processing {total_count} entities...")
    for entity in entities:
        # Check if the entity has the required key
        if "wikidata_id" in entity:
            wikidata_id = entity["wikidata_id"]
            
            # Look up the corresponding Wikipedia ID
            wikipedia_id = wikidata_map.get(wikidata_id)
            
            if wikipedia_id is not None:
                # Add the new field
                entity["wikipedia_id"] = wikipedia_id
                updated_count += 1
            else:
                # Optional: Add it as null or "N/A" if not found for schema consistency
                entity["wikipedia_id"] = None

    print(f"Finished processing. Updated {updated_count} out of {total_count} entities.")

    # Write the updated data back to the same file
    print(f"Writing updated data back to {entity_list_filepath}")
    try:
        with open(entity_list_filepath, 'w', encoding='utf8') as f:
            # Use indent=2 for human-readable output
            json.dump(entities, f, indent=2, ensure_ascii=False)
        print("File successfully updated.")
    except Exception as e:
        print(f"An error occurred while writing the file: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "entity_list_file",
        help="Entity list JSON file name (e.g. entity_list_part_1.json)"
    )
    args = parser.parse_args()

    entity_list_path = Path(args.entity_list_file)

    wikidata_map = load_wikidata_map(WIKIDATA_MAP_FILE)
    if wikidata_map:
        update_entity_list(entity_list_path, wikidata_map)
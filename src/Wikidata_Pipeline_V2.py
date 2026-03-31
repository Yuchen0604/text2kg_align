from SPARQLWrapper import SPARQLWrapper, JSON
import json
from collections import Counter
import os


def get_entity_triples(wikidata_id, output_dir):


    output_file = os.path.join(output_dir, f"{wikidata_id}_triples.json")

    endpoint = SPARQLWrapper("https://query.wikidata.org/sparql")
    query = f"""
    SELECT distinct ?property ?propertyLabel ?object ?objectLabel WHERE {{
      wd:{wikidata_id} rdfs:label ?subjectLabel .
      wd:{wikidata_id} ?prop ?object .
      ?property wikibase:directClaim ?prop .
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
       }}
    """
    endpoint.setQuery(query)
    endpoint.setReturnFormat(JSON)
    results = endpoint.query().convert()

    triples = []
    for result in results["results"]["bindings"]:
        predicate_id = result["property"]["value"].split('/')[-1]
        predicate_label = result["propertyLabel"]["value"]
        object_id = result["object"].get("value", "").split('/')[-1] if "object" in result and result["object"].get("type") == "uri" else None
        object_label = result["objectLabel"]["value"]
        triples.append({
            "subject_id": wikidata_id,
            "predicate_id": predicate_id,
            "predicate_label": predicate_label,
            "object_id": object_id,
            "object_label": object_label
        })

    # Save to JSON file
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(triples, f, ensure_ascii=False, indent=2)

    return triples

def manual_filter_triples(wikidata_id, output_dir):

    input_file = os.path.join(output_dir, f"{wikidata_id}_triples.json")
    output_file = os.path.join(output_dir, f"{wikidata_id}_triples_filtered_manual.json")
    log_file = os.path.join(output_dir, f"{wikidata_id}_filter_log.txt")

    # Load triples
    with open(input_file, "r", encoding="utf-8") as f:
        triples = json.load(f)

    total_before = len(triples)
    unique_predicates_before = set((t["predicate_id"], t["predicate_label"]) for t in triples)

    # Define unwanted predicate keywords, exact labels, and predicate IDs
    exclude_keywords = ["ID", "identifier", "entry", "code", "image", "logo", "media", "URL", "website", "coordinates", "audio", "tag", "Commons", "term", "Google", "URI", "Wikimedia", "WikiProject" ]
    exclude_predicates = ["demonym", "exact match", "nighttime view", "3D model", "Dewey Decimal Classification"]  
    exclude_predicate_ids = ["P4896", "P1036", "P1889", "P373", "P910", "P1213", "P213", "P898", "P1343", "P1559", "P734", "P735", "P2021", "P1477"]

    # Store filtered out predicates
    filtered_out_predicates = set()

    # Filter triples
    filtered = []
    for t in triples:
        label = t["predicate_label"].lower()
        predicate_id = t["predicate_id"]
        object_id = t.get("object_id", "") or ""
        object_label = t.get("object_label", "") or ""
        if (
            predicate_id in exclude_predicate_ids
            or any(k.lower() in label for k in exclude_keywords)
            or label in exclude_predicates
            or object_id.endswith(".svg")
            or object_label.endswith(".html")
            or object_label.strip().startswith("Q")
        ):
            filtered_out_predicates.add((predicate_id, t["predicate_label"]))
            continue
        filtered.append(t)

    total_after = len(filtered)
    unique_predicates_after = set((t["predicate_id"], t["predicate_label"]) for t in filtered)

    # Count triples per kept predicate
    predicate_counter = Counter((t["predicate_id"], t["predicate_label"]) for t in filtered)

    # Save filtered triples
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(filtered, f, ensure_ascii=False, indent=2)

    # Write log file
    with open(log_file, "w", encoding="utf-8") as log:
        log.write(f"Total triples before filtering: {total_before}\n")
        log.write(f"Total predicates before filtering: {len(unique_predicates_before)}\n")
        log.write(f"Total triples after filtering: {total_after}\n")
        log.write(f"Total predicates after filtering: {len(unique_predicates_after)}\n")
        log.write(f"Total predicates filtered out: {len(filtered_out_predicates)}\n\n")
        log.write("\nKept predicates (ID, label, count):\n")
        for (pid, label), count in predicate_counter.most_common():
            log.write(f"{pid}: {label} ({count})\n")
        log.write("\n\nFiltered predicates (ID and label):\n")
        for pid, label in sorted(filtered_out_predicates):
            log.write(f"{pid}: {label}\n")

    print(f"Filtering complete. See {output_file} and {log_file} for results.")
    return filtered
"""
def add_subject_label(wikidata_id, subject_label, output_dir):

    input_file = os.path.join(output_dir, f"{wikidata_id}_triples_filtered_manual.json")

    with open(input_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    for item in data:
        item["subject_label"] = subject_label

    # Overwrite the same file
    with open(input_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Added subject_label to all triples in {input_file}")
    return data
"""
def triple_to_sentence(subject, predicate, obj):
    predicate_template_map = {
        # for Earth
        "instance of": "simple",
        "part of": "natural_approx",
        "capital": "natural_approx",
        "continent": "default",
        "country": "inverse",
        "geography of topic": "natural_approx",
        "mass": "natural_approx",
        "orbital period": "natural_approx",
        "discovered by": "inverse",
        "located in": "inverse",
        "named after": "inverse",
        "has characteristic": "simple",
        # for Person
        "instance of": "passive",
        "part of": "passive",
        "doctoral student": "inverse",
        "nominated for": "passive",
        "student": "inverse",
        "mother": "inverse",
        "spouse": "inverse",
        "doctoral advisor": "inverse",
        "father": "inverse",
        "participant in": "simple", 
        "described by source": "passive", 
        "member of": "passive",
    }


    predicate_lc = predicate.lower()
    style = predicate_template_map.get(predicate_lc, "default")

    if style == "default":
        return f"{subject} has {predicate} {obj}."
    elif style == "passive":
        return f"{subject} is {predicate} of {obj}."
    elif style == "inverse":
        return f"{obj} is the {predicate} of {subject}."
    elif style == "simple":
        return f"{subject} {predicate} {obj}."
    elif style == "natural_approx":
        return f"The {predicate} of {subject} is {obj}."
    else:
        raise ValueError("Unsupported style")


def convert_triples_to_sentences(wikidata_id, output_dir):

    input_file = os.path.join(output_dir, f"{wikidata_id}_triples_filtered_manual.json")
    output_file = os.path.join(output_dir, f"{wikidata_id}_triple_sentences_rule_based.json")

    with open(input_file, "r", encoding="utf-8") as f:
        triples = json.load(f)

    output = []
    for i, triple in enumerate(triples):
        sentence = triple_to_sentence(triple["subject_label"], triple["predicate_label"], triple["object_label"])
        output.append({
            "index": i,
            "subject_id": triple["subject_id"],
            "predicate_id": triple["predicate_id"],
            "object_id": triple["object_id"],
            "subject_label": triple["subject_label"],
            "predicate_label": triple["predicate_label"],
            "object_label": triple["object_label"],
            "sentence": sentence
        })

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"Saved converted triples and sentences to {output_file}")
    return output


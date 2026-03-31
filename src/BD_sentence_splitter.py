import os
import json
import csv
import spacy

nlp = spacy.load("en_core_web_sm")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data-2", "data-docs")
LOG_PATH = os.path.join(ROOT_DIR, "data-2", "logs", "sentence_slicing.txt")
STAT_DIR = os.path.join(ROOT_DIR, "data-2", "statistics")
ENTITY_PATH = os.path.join(ROOT_DIR, "entity_list_part_2.json")

os.makedirs(STAT_DIR, exist_ok=True)


def load_entity_map():
    with open(ENTITY_PATH, "r", encoding="utf8") as f:
        data = json.load(f)

    out = {}
    for item in data:
        wikidata_id = item.get("wikidata_id")
        name = item.get("name")
        if wikidata_id:
            out[wikidata_id] = name
    return out


def get_wikidata_id_from_folder(folder_name):
    parts = folder_name.split("_")
    return parts[0] if parts else folder_name


def word_count(sentence):
    return len(sentence.split())


def convert_file(jsonl_path, wikidata_id, name, writer, log_file):
    print(f"  reading: {jsonl_path}")

    extracted = 0
    filtered = 0
    kept = 0

    results = []
    filtered_sentences = []

    base_dir = os.path.dirname(jsonl_path)
    filtered_file_path = os.path.join(base_dir, "filtered_sentences.txt")

    with open(jsonl_path, "r", encoding="utf8") as f:
        for line in f:
            obj = json.loads(line)
            chunk_id = obj.get("chunk_id", 0)
            paragraph = obj.get("output", "").strip()

            if not paragraph:
                continue

            doc = nlp(paragraph)

            for idx, sent in enumerate(doc.sents):
                sentence = sent.text.strip()
                extracted += 1

                if word_count(sentence) < 2:
                    filtered += 1
                    filtered_sentences.append(sentence)
                    continue

                kept += 1
                results.append({
                    "chunk_index": chunk_id,
                    "sentence_index": f"{chunk_id}_{idx}",
                    "sentence": sentence
                })

    # save filtered sentences
    with open(filtered_file_path, "w", encoding="utf8") as f:
        for s in filtered_sentences:
            f.write(s + "\n")

    # save kept sentences
    out_path = jsonl_path.replace("coref_result.jsonl", "sentences.jsonl")
    with open(out_path, "w", encoding="utf8") as f:
        for item in results:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    # log
    log_file.write(
        f"{wikidata_id} {name}: extracted {extracted}, filtered {filtered}, kept {kept}\n"
    )

    # statistics
    writer.writerow([wikidata_id, name, extracted, filtered, kept])

    print(f"  done: extracted {extracted}, filtered {filtered}, kept {kept}\n")



def main():
    entity_map = load_entity_map()
    print("=== start sentence extraction ===\n")

    with open(LOG_PATH, "w", encoding="utf8") as log_file, \
         open(os.path.join(STAT_DIR, "sentence_stats.csv"), "w", newline="", encoding="utf8") as stat_file:

        writer = csv.writer(stat_file)
        writer.writerow(["wikidata_id", "name", "extracted", "filtered", "kept"])

        for sub in os.listdir(DATA_DIR):
            sub_path = os.path.join(DATA_DIR, sub)
            if not os.path.isdir(sub_path):
                continue

            wikidata_id = get_wikidata_id_from_folder(sub)
            name = entity_map.get(wikidata_id, "")

            print(f"processing entity: {wikidata_id}  name: {name}")

            jsonl_path = os.path.join(sub_path, "coref_result.jsonl")
            if not os.path.exists(jsonl_path):
                print("  coref_result.jsonl not found, skip\n")
                continue

            convert_file(jsonl_path, wikidata_id, name, writer, log_file)

    print("=== all done ===")


if __name__ == "__main__":
    main()

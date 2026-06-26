"""
scan_label_duplicates.py

Scans re_data/{category}.jsonl for two data quality issues:
  1. Label-level duplicate triples: distinct (s_id, p_id, o_id) QID triples
     that collapse to the same (subject_label, predicate_label, object_label).
  2. Self-referential triples: subject_label == object_label.

Outputs:
  scan_output/label_dup_summary.tsv     -- per-category summary
  scan_output/label_dup_audit.jsonl     -- one record per unique label triple
                                           that has duplicates, with all QID
                                           combinations and hop info
  scan_output/selfref_summary.tsv       -- per-category self-reference summary
  scan_output/selfref_audit.jsonl       -- top self-ref examples with context

Usage:
  python scan_label_duplicates.py --re_data_dir re_data --output_dir scan_output
"""

import argparse
import json
import os
from collections import defaultdict


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]


def scan_category(category, re_data_dir):
    """
    Scan one category file and return statistics dicts.

    Returns:
        cat_stats: dict with category-level counts
        dup_label_triples: dict mapping label_triple -> list of records
            each record: {qid_combo, hop, sentence_id, entity, sentence}
        selfref_records: list of dicts for self-referential triples
    """
    filepath = os.path.join(re_data_dir, f"{category}.jsonl")
    if not os.path.exists(filepath):
        print(f"  [SKIP] {filepath} not found")
        return None, None, None

    # For audit: label_triple -> audit record built strictly from per-sentence duplicates
    # label_triple -> {
    #   unique_qid_combos: set of (s_id, p_id, o_id) seen in dup sentences only,
    #   hops_present: set of hops seen in dup sentences only,
    #   dup_sentence_count: number of sentences where this lt is duplicated,
    #   example_sentences: up to 5 sentences where duplication occurs (with all qid combos),
    # }
    dup_label_triples_audit = defaultdict(lambda: {
        "unique_qid_combos": set(),
        "hops_present": set(),
        "dup_sentence_count": 0,
        "example_sentences": [],
    })

    affected_sentences = set()
    total_triples = 0
    total_redundant = 0

    dup_within_1hop = 0
    dup_within_2hop = 0
    dup_cross_hop = 0

    selfref_records = []
    selfref_total = 0
    selfref_sentences = set()
    selfref_by_predicate = defaultdict(int)

    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            sentence_id = record["sentence_id"]
            entity = record["entity"]
            sentence = record["sentence"]
            triples = record.get("triples", [])

            total_triples += len(triples)

            # Pass 1: find which label triples are duplicated within this sentence
            lt_to_qid_combos = defaultdict(list)  # lt -> [(qid_combo, hop), ...]
            for triple in triples:
                s_label = triple.get("subject_label", "")
                p_label = triple.get("predicate_label", "")
                o_label = triple.get("object_label", "")
                s_id = triple.get("subject_id", "")
                p_id = triple.get("predicate_id", "")
                o_id = triple.get("object_id", "")
                hop = triple.get("hop", 1)
                lt = (s_label, p_label, o_label)
                lt_to_qid_combos[lt].append(((s_id, p_id, o_id), hop))

                # Self-reference check
                if s_label and s_label == o_label:
                    selfref_total += 1
                    selfref_sentences.add(sentence_id)
                    selfref_by_predicate[p_label] += 1
                    selfref_records.append({
                        "category": category,
                        "entity": entity,
                        "sentence_id": sentence_id,
                        "sentence": sentence,
                        "subject_label": s_label,
                        "predicate_label": p_label,
                        "object_label": o_label,
                        "subject_id": s_id,
                        "predicate_id": p_id,
                        "object_id": o_id,
                        "hop": hop,
                    })

            # Pass 2: for each lt with >1 occurrence in this sentence, record stats
            seen_label_triples = {}  # lt -> first hop seen
            for triple in triples:
                s_label = triple.get("subject_label", "")
                p_label = triple.get("predicate_label", "")
                o_label = triple.get("object_label", "")
                hop = triple.get("hop", 1)
                lt = (s_label, p_label, o_label)

                if lt in seen_label_triples:
                    affected_sentences.add(sentence_id)
                    total_redundant += 1
                    first_hop = seen_label_triples[lt]
                    if first_hop == 1 and hop == 1:
                        dup_within_1hop += 1
                    elif first_hop == 2 and hop == 2:
                        dup_within_2hop += 1
                    else:
                        dup_cross_hop += 1
                else:
                    seen_label_triples[lt] = hop

            # Pass 3: update audit records for duplicated lts in this sentence
            for lt, combos in lt_to_qid_combos.items():
                if len(combos) <= 1:
                    continue
                audit = dup_label_triples_audit[lt]
                for qid_combo, hop in combos:
                    audit["unique_qid_combos"].add(qid_combo)
                    audit["hops_present"].add(hop)
                audit["dup_sentence_count"] += 1
                if len(audit["example_sentences"]) < 5:
                    audit["example_sentences"].append({
                        "category": category,
                        "entity": entity,
                        "sentence_id": sentence_id,
                        "sentence": sentence,
                        "qid_combos_in_sentence": [
                            {
                                "subject_id": c[0],
                                "predicate_id": c[1],
                                "object_id": c[2],
                                "hop": h,
                            }
                            for c, h in combos
                        ],
                    })

    unique_dup_label_triples_in_any_sentence = set(dup_label_triples_audit.keys())

    # Build final dup_label_triples dict for output
    dup_label_triples = {}
    for lt, audit in dup_label_triples_audit.items():
        unique_qid_combos = list(audit["unique_qid_combos"])
        dup_label_triples[lt] = {
            "label_triple": {
                "subject_label": lt[0],
                "predicate_label": lt[1],
                "object_label": lt[2],
            },
            "unique_qid_combo_count": len(unique_qid_combos),
            "unique_qid_combos": [
                {"subject_id": c[0], "predicate_id": c[1], "object_id": c[2]}
                for c in unique_qid_combos
            ],
            "hops_present": sorted(audit["hops_present"]),
            "dup_sentence_count": audit["dup_sentence_count"],
            "example_sentences": audit["example_sentences"],
        }

    total_sentences = 0
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                total_sentences += 1

    cat_stats = {
        "category": category,
        "total_sentences": total_sentences,
        "total_triples": total_triples,
        # Label dup stats
        "dup_affected_sentences": len(affected_sentences),
        "dup_affected_sentences_pct": round(
            100 * len(affected_sentences) / total_sentences, 2
        ) if total_sentences else 0,
        "dup_redundant_triples": total_redundant,
        "dup_redundant_triples_pct": round(
            100 * total_redundant / total_triples, 2
        ) if total_triples else 0,
        "dup_unique_label_triples": len(unique_dup_label_triples_in_any_sentence),
        "dup_within_1hop": dup_within_1hop,
        "dup_within_2hop": dup_within_2hop,
        "dup_cross_hop": dup_cross_hop,
        # Self-ref stats
        "selfref_total": selfref_total,
        "selfref_total_pct": round(
            100 * selfref_total / total_triples, 2
        ) if total_triples else 0,
        "selfref_affected_sentences": len(selfref_sentences),
        "selfref_top_predicates": sorted(
            selfref_by_predicate.items(), key=lambda x: -x[1]
        )[:10],
    }

    return cat_stats, dup_label_triples, selfref_records


def write_summary(all_stats, output_dir):
    summary_path = os.path.join(output_dir, "label_dup_summary.tsv")
    selfref_path = os.path.join(output_dir, "selfref_summary.tsv")

    dup_fields = [
        "category", "total_sentences", "total_triples",
        "dup_affected_sentences", "dup_affected_sentences_pct",
        "dup_redundant_triples", "dup_redundant_triples_pct",
        "dup_unique_label_triples",
        "dup_within_1hop", "dup_within_2hop", "dup_cross_hop",
    ]
    selfref_fields = [
        "category", "total_sentences", "total_triples",
        "selfref_total", "selfref_total_pct",
        "selfref_affected_sentences", "selfref_top_predicates",
    ]

    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("\t".join(dup_fields) + "\n")
        for s in all_stats:
            f.write("\t".join(str(s[k]) for k in dup_fields) + "\n")

    with open(selfref_path, "w", encoding="utf-8") as f:
        f.write("\t".join(selfref_fields) + "\n")
        for s in all_stats:
            row = [str(s[k]) for k in selfref_fields]
            f.write("\t".join(row) + "\n")

    print(f"\nSummary written to {summary_path}")
    print(f"Self-ref summary written to {selfref_path}")


def write_audit(all_dup_label_triples, all_selfref_records, output_dir):
    audit_path = os.path.join(output_dir, "label_dup_audit.jsonl")
    selfref_audit_path = os.path.join(output_dir, "selfref_audit.jsonl")

    # Sort dup audit by total occurrences descending
    all_dups = []
    for cat, dup_dict in all_dup_label_triples.items():
        for lt_key, record in dup_dict.items():
            record["category"] = cat
            all_dups.append(record)
    all_dups.sort(key=lambda x: -x["dup_sentence_count"])

    with open(audit_path, "w", encoding="utf-8") as f:
        for record in all_dups:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # Sort selfref audit by predicate frequency (already grouped, just write all)
    with open(selfref_audit_path, "w", encoding="utf-8") as f:
        for record in all_selfref_records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"Label dup audit written to {audit_path} ({len(all_dups)} unique label triples)")
    print(f"Self-ref audit written to {selfref_audit_path} ({len(all_selfref_records)} records)")


def print_console_summary(all_stats):
    print("\n" + "=" * 80)
    print("LABEL DUPLICATE SUMMARY")
    print("=" * 80)
    print(f"{'Category':<20} {'Sents':>7} {'Triples':>8} "
          f"{'DupSents':>9} {'DupSents%':>10} "
          f"{'RedundTrip':>11} {'RedundTrip%':>12} "
          f"{'UniqDupLT':>10} "
          f"{'1h':>5} {'2h':>5} {'X':>5}")
    print("-" * 105)
    for s in all_stats:
        print(
            f"{s['category']:<20} {s['total_sentences']:>7} {s['total_triples']:>8} "
            f"{s['dup_affected_sentences']:>9} {s['dup_affected_sentences_pct']:>9.1f}% "
            f"{s['dup_redundant_triples']:>11} {s['dup_redundant_triples_pct']:>11.1f}% "
            f"{s['dup_unique_label_triples']:>10} "
            f"{s['dup_within_1hop']:>5} {s['dup_within_2hop']:>5} {s['dup_cross_hop']:>5}"
        )

    print("\n" + "=" * 80)
    print("SELF-REFERENCE SUMMARY")
    print("=" * 80)
    print(f"{'Category':<20} {'SelfRefTrip':>12} {'SelfRef%':>9} "
          f"{'AffectedSents':>14}  Top predicates")
    print("-" * 80)
    for s in all_stats:
        top_preds = ", ".join(
            f"{p}({n})" for p, n in s["selfref_top_predicates"][:3]
        )
        print(
            f"{s['category']:<20} {s['selfref_total']:>12} {s['selfref_total_pct']:>8.1f}% "
            f"{s['selfref_affected_sentences']:>14}  {top_preds}"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument("--output_dir", default="scan_output")
    parser.add_argument(
        "--categories", nargs="+", default=CATEGORIES,
        help="Categories to scan (default: all 12)"
    )
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    all_stats = []
    all_dup_label_triples = {}
    all_selfref_records = []

    for category in args.categories:
        print(f"Scanning {category}...")
        cat_stats, dup_label_triples, selfref_records = scan_category(
            category, args.re_data_dir
        )
        if cat_stats is None:
            continue
        all_stats.append(cat_stats)
        all_dup_label_triples[category] = dup_label_triples
        all_selfref_records.extend(selfref_records)

    print_console_summary(all_stats)
    write_summary(all_stats, args.output_dir)
    write_audit(all_dup_label_triples, all_selfref_records, args.output_dir)


if __name__ == "__main__":
    main()
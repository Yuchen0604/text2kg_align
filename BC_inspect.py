import os
import json
from collections import Counter, defaultdict

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT         = "."
RE_DIR       = os.path.join(ROOT, "re_data")
INSPECT_DIR  = os.path.join(ROOT, "re_inspect_cleaned")

TOP_N = 10

# ── Helpers ────────────────────────────────────────────────────────────────────

def distribution_summary(triple_counts: list[int]) -> dict:
    """Bucket counts into 0, 1, 2, 3, 4, 5+ and compute percentiles."""
    buckets = Counter()
    for c in triple_counts:
        key = str(c) if c <= 4 else "5+"
        buckets[key] += 1

    sorted_counts = sorted(triple_counts)

    def percentile(p):
        if not sorted_counts:
            return 0
        idx = int(len(sorted_counts) * p / 100)
        idx = min(idx, len(sorted_counts) - 1)
        return sorted_counts[idx]

    return {
        "buckets": {k: buckets[k] for k in ["0", "1", "2", "3", "4", "5+"] if k in buckets},
        "percentiles": {
            "p50": percentile(50),
            "p75": percentile(75),
            "p90": percentile(90),
            "p95": percentile(95),
            "p99": percentile(99),
        }
    }


def split_by_hop(triples: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split a sentence's triples into (1-hop, 2-hop). Missing hop counts as 1-hop."""
    t1 = [t for t in triples if t.get("hop", 1) == 1]
    t2 = [t for t in triples if t.get("hop", 1) == 2]
    return t1, t2


def predicate_diversity(triples: list[dict]) -> dict:
    """Summarise predicate distribution for a sentence's triples."""
    pred_counts = Counter(t["predicate_label"] for t in triples)
    return {
        "unique_predicates": len(pred_counts),
        "predicate_counts": dict(pred_counts.most_common()),
    }


def triple_tag(t: dict) -> str:
    """Short tag for displaying a triple's origin."""
    if t.get("hop", 1) == 2:
        return "2hop"
    idx = t.get("triple_index")
    return f"1hop #{idx}" if idx is not None else "1hop"


def render_distribution(lines: list[str], title: str, dist: dict, with_zero: bool = False):
    lines.append("")
    lines.append(f"[ {title} ]")
    lines.append("")
    total = sum(dist["buckets"].values())
    bucket_keys = (["0"] if with_zero else []) + ["1", "2", "3", "4", "5+"]
    for bucket in bucket_keys:
        count = dist["buckets"].get(bucket, 0)
        pct   = round(100 * count / total, 1) if total else 0
        bar   = "█" * int(pct / 2)
        lines.append(f"  {bucket:>3} triple(s): {count:>6}  ({pct:>5.1f}%)  {bar}")
    lines.append("")
    lines.append("  Percentiles: " + "  ".join(
        f"{label}={val}" for label, val in dist["percentiles"].items()
    ))


def format_report(category: str, all_entries: list[dict]) -> str:
    lines = []
    lines.append("=" * 70)
    lines.append(f"INSPECTION REPORT — {category.upper()}")
    lines.append("=" * 70)

    # ── Per-sentence counts ───────────────────────────────────────────────────
    counts_total = []
    counts_1hop  = []
    counts_2hop  = []
    for e in all_entries:
        t1, t2 = split_by_hop(e["triples"])
        counts_total.append(len(e["triples"]))
        counts_1hop.append(len(t1))
        counts_2hop.append(len(t2))

    n_sentences        = len(all_entries)
    n_triples_total    = sum(counts_total)
    n_triples_1hop     = sum(counts_1hop)
    n_triples_2hop     = sum(counts_2hop)
    n_sent_with_2hop   = sum(1 for c in counts_2hop if c > 0)
    n_sent_1hop_zero   = sum(1 for c in counts_1hop if c == 0)

    # ── Augmentation summary ──────────────────────────────────────────────────
    lines.append("")
    lines.append("[ AUGMENTATION SUMMARY ]")
    lines.append("")
    lines.append(f"  Sentences                 : {n_sentences}")
    lines.append(f"  Triples total             : {n_triples_total}")
    lines.append(f"  Triples 1-hop             : {n_triples_1hop}")
    lines.append(f"  Triples 2-hop             : {n_triples_2hop}")
    if n_triples_1hop:
        lines.append(f"  Augmentation gain         : +{100 * n_triples_2hop / n_triples_1hop:.1f}% triples vs 1-hop only")
    pct_aug = 100 * n_sent_with_2hop / n_sentences if n_sentences else 0
    lines.append(f"  Sentences with >=1 2-hop  : {n_sent_with_2hop} ({pct_aug:.1f}%)")
    lines.append(f"  Avg triples/sentence (1h) : {n_triples_1hop / n_sentences:.2f}" if n_sentences else "")
    lines.append(f"  Avg triples/sentence (all): {n_triples_total / n_sentences:.2f}" if n_sentences else "")
    if n_sent_1hop_zero:
        lines.append(f"  !! Sentences with ZERO 1-hop triples: {n_sent_1hop_zero} (should be 0 by design)")

    # ── Distributions ─────────────────────────────────────────────────────────
    render_distribution(lines, "TRIPLE COUNT DISTRIBUTION (1-HOP + 2-HOP)",
                        distribution_summary(counts_total))
    render_distribution(lines, "TRIPLE COUNT DISTRIBUTION (1-HOP ONLY)",
                        distribution_summary(counts_1hop))
    render_distribution(lines, "2-HOP TRIPLES PER SENTENCE",
                        distribution_summary(counts_2hop), with_zero=True)

    # ── Predicate label space by hop ──────────────────────────────────────────
    preds_1hop = Counter()
    preds_2hop = Counter()
    for e in all_entries:
        t1, t2 = split_by_hop(e["triples"])
        preds_1hop.update(t["predicate_label"] for t in t1)
        preds_2hop.update(t["predicate_label"] for t in t2)

    set_1hop = set(preds_1hop)
    set_2hop = set(preds_2hop)
    new_preds = set_2hop - set_1hop

    lines.append("")
    lines.append("[ PREDICATE LABEL SPACE ]")
    lines.append("")
    lines.append(f"  Unique predicates (1-hop)        : {len(set_1hop)}")
    lines.append(f"  Unique predicates (2-hop)        : {len(set_2hop)}")
    lines.append(f"  Unique predicates (combined)     : {len(set_1hop | set_2hop)}")
    lines.append(f"  New predicates introduced by 2hop: {len(new_preds)}")

    lines.append("")
    lines.append("  Top 15 predicates (1-hop):")
    for pred, cnt in preds_1hop.most_common(15):
        lines.append(f"    {cnt:>7}  {pred}")
    lines.append("")
    lines.append("  Top 15 predicates (2-hop):")
    for pred, cnt in preds_2hop.most_common(15):
        lines.append(f"    {cnt:>7}  {pred}")
    if new_preds:
        lines.append("")
        lines.append("  Top 15 predicates ONLY in 2-hop:")
        new_pred_counts = [(p, preds_2hop[p]) for p in new_preds]
        for pred, cnt in sorted(new_pred_counts, key=lambda x: -x[1])[:15]:
            lines.append(f"    {cnt:>7}  {pred}")

    # ── Duplicate (s, p, o) check ─────────────────────────────────────────────
    dup_sentences = 0
    for e in all_entries:
        spo_list = [(t["subject_id"], t["predicate_id"], t["object_id"]) for t in e["triples"]]
        if len(spo_list) != len(set(spo_list)):
            dup_sentences += 1
    lines.append("")
    lines.append("[ SANITY CHECKS ]")
    lines.append("")
    lines.append(f"  Sentences with duplicate (s,p,o): {dup_sentences} (should be 0)")

    # ── Top-N sentences (overall) ─────────────────────────────────────────────
    top_sentences = sorted(all_entries, key=lambda e: len(e["triples"]), reverse=True)[:TOP_N]
    append_top_sentences(lines, f"TOP {TOP_N} SENTENCES BY TOTAL TRIPLE COUNT", top_sentences)

    # ── Top-N sentences by 2-hop count ────────────────────────────────────────
    top_2hop = sorted(all_entries, key=lambda e: len(split_by_hop(e["triples"])[1]), reverse=True)[:TOP_N]
    top_2hop = [e for e in top_2hop if split_by_hop(e["triples"])[1]]
    if top_2hop:
        append_top_sentences(lines, f"TOP {len(top_2hop)} SENTENCES BY 2-HOP TRIPLE COUNT", top_2hop)

    lines.append("")
    return "\n".join(lines) + "\n"


def append_top_sentences(lines: list[str], title: str, entries: list[dict]):
    lines.append("")
    lines.append(f"[ {title} ]")

    for rank, entry in enumerate(entries, 1):
        t1, t2 = split_by_hop(entry["triples"])
        n   = len(entry["triples"])
        div = predicate_diversity(entry["triples"])
        lines.append("")
        lines.append(f"  ── Rank {rank} | {n} triples ({len(t1)} 1-hop, {len(t2)} 2-hop) "
                     f"| entity: {entry['entity']} | sentence_id: {entry['sentence_id']}")
        lines.append(f"  Sentence: {entry['sentence'][:300].strip()}")
        if len(entry["sentence"]) > 300:
            lines.append(f"            [... truncated, total {len(entry['sentence'])} chars]")
        lines.append(f"  Predicate diversity: {div['unique_predicates']} unique predicate(s)")
        for pred, cnt in div["predicate_counts"].items():
            lines.append(f"    - {pred}: {cnt} triple(s)")
        lines.append(f"  Triples:")
        for t in entry["triples"]:
            lines.append(f"    [{triple_tag(t)}] ({t['predicate_label']})  "
                         f"{t['subject_label']}  →  {t['object_label']}")


# ── Main ───────────────────────────────────────────────────────────────────────

def inspect():
    os.makedirs(INSPECT_DIR, exist_ok=True)

    categories = sorted(
        os.path.splitext(f)[0]
        for f in os.listdir(RE_DIR)
        if f.endswith(".jsonl")
    )

    for category in categories:
        re_path = os.path.join(RE_DIR, f"{category}.jsonl")
        print(f"Inspecting {category}...")

        all_entries: list[dict] = []

        with open(re_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                all_entries.append(json.loads(line))

        if not all_entries:
            print(f"  No data found, skipping.")
            continue

        report = format_report(category, all_entries)
        out_path = os.path.join(INSPECT_DIR, f"{category}_inspect.txt")
        with open(out_path, "w", encoding="utf-8") as out_f:
            out_f.write(report)

        print(f"  Written to {out_path}")

    print(f"\nDone. Inspection reports in: {INSPECT_DIR}/")


if __name__ == "__main__":
    inspect()
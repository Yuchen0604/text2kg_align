import os
import json
import logging
from sentence_transformers import SentenceTransformer, util

def match_triples_with_sentences(root_dir: str, setup_entity_logging=True):
    logging.info(f"Starting matching triples to sentences in: {root_dir}")

    for entity_id in os.listdir(root_dir):
        entity_path = os.path.join(root_dir, entity_id)
        if not os.path.isdir(entity_path):
            continue

        text_path = os.path.join(entity_path, f"{entity_id}_text_output", f"{entity_id}_sentences.json")
        triple_path = os.path.join(entity_path, f"{entity_id}_triple_output", f"{entity_id}_triple_sentences_rule_based.json")
        output_dir = os.path.join(entity_path, f"{entity_id}_align_output")
        output_path = os.path.join(output_dir, f"{entity_id}_triple_sentence_match.json")
        log_path = os.path.join(output_dir, f"{entity_id}_match_logging.txt")

        if not (os.path.exists(text_path) and os.path.exists(triple_path)):
            logging.warning(f"Missing input files for {entity_id}, skipping.")
            continue

        # Set up entity-specific logging if requested
        if setup_entity_logging:
            os.makedirs(output_dir, exist_ok=True)
            logger = logging.getLogger()
            logger.handlers.clear()
            logger.setLevel(logging.INFO)
            formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            fh = logging.FileHandler(log_path, mode='w', encoding='utf-8')
            fh.setFormatter(formatter)
            ch = logging.StreamHandler()
            ch.setFormatter(formatter)
            logger.addHandler(fh)
            logger.addHandler(ch)

        try:
            with open(triple_path, "r", encoding="utf-8") as f:
                triples = json.load(f)

            with open(text_path, "r", encoding="utf-8") as f:
                sentence_entries = json.load(f)

            results = []
            count_at_least_one = 0
            count_more_than_one = 0
            count_zero_match = 0
            more_than_10_matches = []

            for idx, triple in enumerate(triples):
                object_label = triple.get("object_label", "")
                subject_label = triple.get("subject_label", "")
                predicate_label = triple.get("predicate_label", "")
                triple_sentence = triple.get("sentence", "")

                matched_sentences = [
                    {
                        "sentence_index": s["sentence_index"],
                        "sentence": s["sentence"]
                    }
                    for s in sentence_entries if object_label.lower() in s["sentence"].lower()
                ]

                if matched_sentences:
                    count_at_least_one += 1
                    if len(matched_sentences) > 1:
                        count_more_than_one += 1
                    if len(matched_sentences) > 10:
                        more_than_10_matches.append(idx)

                    result = {
                        "index": idx,
                        "subject_id": triple["subject_id"],
                        "subject_label": subject_label,
                        "predicate_id": triple["predicate_id"],
                        "predicate_label": predicate_label,
                        "object_id": triple["object_id"],
                        "object_label": object_label,
                        "triple_sentence": triple_sentence,
                        "matched_sentences": matched_sentences
                    }
                    results.append(result)
                else:
                    count_zero_match += 1

            # Save results
            os.makedirs(output_dir, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)

            # Logging summary
            total_triples = len(triples)
            logging.info(f"Total triples: {total_triples}")
            logging.info(f"Triples with at least one match: {count_at_least_one} ({count_at_least_one / total_triples:.2%})")
            logging.info(f"Triples with more than one match: {count_more_than_one} ({count_more_than_one / total_triples:.2%})")
            logging.info(f"Triples with zero matches: {count_zero_match} ({count_zero_match / total_triples:.2%})")
            logging.info(f"Triples with more than 10 matches: {len(more_than_10_matches)} ({len(more_than_10_matches) / total_triples:.2%})")
            logging.info(f"Indexes of triples with more than 10 matches: {more_than_10_matches}")
            logging.info(f"Saved {len(results)} matched triples to {output_path}")

        except Exception as e:
            logging.error(f"Failed to process {entity_id}: {e}")



def similarity_ranker(root_dir: str, model_name="all-MiniLM-L6-v2"):
    use_openai = model_name == "text-embedding-3-small"

    if use_openai:
        from openai import OpenAI
        client = OpenAI()

    if not use_openai:
        model = SentenceTransformer(model_name)

    for entity_id in os.listdir(root_dir):
        entity_path = os.path.join(root_dir, entity_id)
        if not os.path.isdir(entity_path):
            continue

        data_dir = os.path.join(entity_path, f"{entity_id}_align_output")
        if not os.path.exists(data_dir):
            logging.warning(f"Missing alignment output for {entity_id}, skipping.")
            continue

        input_file = os.path.join(data_dir, f"{entity_id}_triple_sentence_match.json")
        output_file = os.path.join(data_dir, f"{entity_id}_triple_sentence_rank_{model_name}.json")

        if not os.path.exists(input_file):
            logging.warning(f"Missing input file for {entity_id}, skipping.")
            continue

        try:
            with open(input_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            for item in data:
                query = item.get("triple_sentence", "")
                matched_entries = item.get("matched_sentences", [])

                if not matched_entries:
                    continue

                matched_texts = [entry["sentence"] for entry in matched_entries]

                if use_openai:
                    try:
                        # Call OpenAI API to get embedding for the query
                        query_response = client.embeddings.create(
                            input=query,
                            model=model_name
                        )
                        query_emb = query_response.data[0].embedding

                        matched_embs = []
                        for sent in matched_texts:
                            try:
                                response = client.embeddings.create(
                                    input=sent,
                                    model=model_name
                                )
                                matched_embs.append(response.data[0].embedding)
                            except Exception as e:
                                logging.error(f"Failed to fetch embedding for sentence: '{sent[:60]}...' — {e}")
                                matched_embs.append(None)  # Optional: append None to keep alignment

                        # Filter out failed (None) embeddings and sentences
                        valid_pairs = [
                            (sent, emb) for sent, emb in zip(matched_texts, matched_embs) if emb is not None
                        ]

                        if not valid_pairs:
                            logging.warning(f"No valid matched embeddings for triple: '{query[:60]}...'")
                            continue

                        matched_texts, matched_embs = zip(*valid_pairs)

                        from numpy import dot
                        from numpy.linalg import norm

                        scores = [
                            dot(query_emb, emb) / (norm(query_emb) * norm(emb))
                            for emb in matched_embs
                        ]
                    except Exception as e:
                        logging.error(f"Failed to fetch embedding for query: '{query[:60]}...' — {e}")
                        continue  # Skip this item and move on

                else:
                    # Local model inference
                    embeddings = model.encode([query] + matched_texts, convert_to_tensor=True)
                    query_emb = embeddings[0]
                    matched_embs = embeddings[1:]
                    scores = util.cos_sim(query_emb, matched_embs)[0].tolist()

                sentence_score_pairs = list(zip(matched_entries, scores))
                sentence_score_pairs.sort(key=lambda x: x[1], reverse=True)

                top_k = sentence_score_pairs[:10]
                item["matched_sentences_ranked"] = [
                    {
                        "sentence": entry["sentence"],
                        "sentence_index": entry["sentence_index"],
                        "score": round(score, 4)
                    }
                    for entry, score in top_k
                ]

                del item["matched_sentences"]

            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            logging.info(f"Saved ranked output to {output_file}")

        except Exception as e:
            logging.error(f"Failed to process {entity_id}: {e}")

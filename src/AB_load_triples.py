#!/usr/bin/env python3
"""
Usage examples

Windows PowerShell
python .\src\AB_load_triples.py batch --entities .\entity_list_part_3.json --out-dir .\data-3 --sleep 10 --timeout 60
python .\triples_fetch.py single --wikidata-id Q95 --subject-label "Google" --timeout 30

"""
from __future__ import annotations
"""
TODO (next round optimization notes):

1. 拆分下载与过滤逻辑
   - 目前 fetch_triples_for_entity 同时做下载 + 过滤
   - 建议先完整保存原始 triples，再单独运行一个过滤脚本
   - 便于复用与调试
"""

import sys
import json
import time
import logging
import argparse
import re
import csv
from pathlib import Path
from typing import Optional, List, Dict, Tuple
from SPARQLWrapper import SPARQLWrapper, JSON
import yaml

QID_LIKE = re.compile(r"^Q\d+$")  # 用于过滤“非自然语言”标签

# -------------------- 全局配置 --------------------
def load_config(config_path: Path) -> dict:
    if not config_path.exists():
        logging.warning("配置文件缺失 使用默认空配置 %s", str(config_path))
        return {}
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

CONFIG = load_config(Path(__file__).parent.parent / "config.yaml")
project_config = CONFIG.get("project", {}) # 假设 project 键存在，否则返回空字典
USER_AGENT = project_config.get("user_agent")


# ============== Logging ==============
def setup_logging(root_dir: Path) -> None:
    log_dir = root_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # 主日志
    main_log = log_dir / "fetch_triples.log"
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"
    )

    fh = logging.FileHandler(main_log, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # 仅 >= WARNING 的日志
    warn_log = log_dir / "fetch_triples_warnings.log"
    wfh = logging.FileHandler(warn_log, mode="a", encoding="utf-8")
    wfh.setFormatter(fmt)
    wfh.setLevel(logging.WARNING)
    logger.addHandler(wfh)

    logging.info("日志写入 %s", str(main_log))
    logging.info("警告与错误另存为 %s", str(warn_log))


# ============== Helpers ==============
def sanitize_folder_name(name: str) -> str:
    # 仅保留字母数字 空格 下划线 连字符
    safe = re.sub(r"[^\w\s\-]+", "_", name, flags=re.UNICODE).strip()
    safe = re.sub(r"\s+", "_", safe)
    return safe or "Unknown"


def build_query(qid: str, limit: Optional[int]) -> str:
    limit_clause = f"\nLIMIT {limit}\n" if limit and limit > 0 else ""
    return f"""
        SELECT DISTINCT ?subject ?subjectLabel ?property ?propertyLabel ?object ?objectLabel WHERE {{
        VALUES ?subject {{ wd:{qid} }}
        ?subject ?prop ?object .
        ?property wikibase:directClaim ?prop .
        SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
        }}{limit_clause}
    """.strip()


def load_entities(path: Path) -> List[Dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = [data]
    return data


def read_ids_and_input_labels(entities_path: Path) -> List[Dict]:
    """返回形如 [{'wikidata_id': 'Qxx', 'input_label': '...'}, ...]"""
    items = load_entities(entities_path)
    out: List[Dict] = []
    for it in items:
        wid = it.get("wikidata_id") or it.get("qid") or it.get("id")
        input_label = it.get("name") or it.get("label")
        if wid:
            out.append({"wikidata_id": wid, "input_label": input_label})
    return out


def fetch_triples_for_entity(
    wid: str, *, limit: Optional[int], timeout: int
) -> Tuple[List[Dict], int]:
    endpoint = SPARQLWrapper("https://query.wikidata.org/sparql", agent=USER_AGENT)
    try:
        endpoint.addCustomHttpHeader("User-Agent", USER_AGENT)
    except Exception:
        pass

    endpoint.setReturnFormat(JSON)
    endpoint.setTimeout(timeout)
    endpoint.setQuery(build_query(wid, limit))

    try:
        results = endpoint.query().convert()
    except Exception as e:
        msg = str(e).lower()
        if "timed out" in msg or "timeout" in msg:
            raise TimeoutError(f"Query timeout for {wid}") from e
        raise

    bindings = results.get("results", {}).get("bindings", [])
    triples: List[Dict] = []
    raw_count = 0

    for r in bindings:
        raw_count += 1

        subject_label = r.get("subjectLabel", {}).get("value", "")
        predicate_label = r.get("propertyLabel", {}).get("value", "")
        object_label = r.get("objectLabel", {}).get("value", "")

        # 细化过滤原因
        # 1 subjectLabel 为 QID 样式
        if QID_LIKE.fullmatch(subject_label):
            logging.warning(
                "过滤：subjectLabel 为 QID 样式 wid=%s subj='%s' pred='%s' obj='%s'",
                wid,
                subject_label,
                predicate_label,
                object_label,
            )
            continue

        # 2 objectLabel 为 QID 样式
        if QID_LIKE.fullmatch(object_label):
            logging.warning(
                "过滤：objectLabel 为 QID 样式 wid=%s subj='%s' pred='%s' obj='%s'",
                wid,
                subject_label,
                predicate_label,
                object_label,
            )
            continue

        # 3 predicateLabel 包含 keyword 'identifier'
        if "identifier" in predicate_label.lower():
            logging.warning(
                "过滤：predicateLabel 包含 keyword 'identifier' wid=%s subj='%s' pred='%s' obj='%s'",
                wid,
                subject_label,
                predicate_label,
                object_label,
            )
            continue

        predicate_id = r["property"]["value"].split("/")[-1]

        obj = r.get("object")
        if obj and obj.get("type") == "uri":
            object_id = obj["value"].split("/")[-1]
        else:
            object_id = None

        triples.append(
            {
                "subject_id": wid,
                "subject_label": subject_label,
                "predicate_id": predicate_id,
                "predicate_label": predicate_label,
                "object_id": object_id,
                "object_label": object_label,
            }
        )

    return triples, raw_count


def save_triples(
    wid: str, triples: List[Dict], out_root: Path, folder_label_from_input: str | None
) -> Path:
    display_label = folder_label_from_input if folder_label_from_input else "NONE"
    folder = f"{wid}_{sanitize_folder_name(display_label)}"
    out_dir = out_root / folder
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{wid}_triples.json"
    out_file.write_text(
        json.dumps(triples, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out_file


def append_stats_csv(csv_path: Path, rows: List[Tuple[str, str, int, int]]) -> None:
    """
    追加写入统计 CSV。列为:
    qid, subject_name, total_raw, total_kept
    """
    write_header = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(["qid", "subject_name", "total_raw", "total_kept"])
        for row in rows:
            w.writerow(row)


def log_deleted_empty_triples(
    out_file: Path, wid: str, input_label: str, base_dir: Path
) -> None:
    """
    记录并删除“全部被过滤”的空 triples 文件和目录
    """
    log_dir = base_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    del_log = log_dir / "deleted_empty_triples.log"

    # 写删除日志
    try:
        with del_log.open("a", encoding="utf-8") as f:
            f.write(f"{wid}\t{input_label}\t{out_file.as_posix()}\n")
    except Exception:
        logging.exception(
            "记录删除空 triples 日志失败 wid=%s file=%s", wid, str(out_file)
        )

    # 删除文件和可能的空目录
    try:
        if out_file.exists():
            out_file.unlink()
        parent = out_file.parent
        try:
            if parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
        except OSError:
            # 目录非空或删除失败 不再抛出
            pass
    except Exception:
        logging.exception("删除空 triples 文件失败 wid=%s file=%s", wid, str(out_file))


# ============== CLI ==============
def cmd_single(args: argparse.Namespace) -> None:
    base_dir = Path.cwd()
    root_dir = base_dir / "data"
    root_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(base_dir)

    wid = args.wikidata_id
    input_label = args.subject_label or "NONE"
    if args.subject_label is None:
        logging.warning("单实体模式未提供 --subject-label 输出目录与统计将使用 NONE")

    logging.info("=" * 10 + f" 实体 {wid} " + "=" * 10)
    try:
        triples, raw_count = fetch_triples_for_entity(
            wid, limit=args.limit, timeout=args.timeout
        )
    except TimeoutError:
        logging.warning("超时 跳过 %s 超时时间为 %ss", wid, args.timeout)
        return
    except Exception:
        logging.exception("查询失败 实体 %s", wid)
        return

    out_file = save_triples(wid, triples, root_dir, input_label)
    kept = len(triples)

    if kept == 0:
        # 升级为 WARNING 并删除空文件
        logging.warning(
            "实体 %s 过滤后保留 0 条三元组 初始写入 %s 随后删除该空文件",
            wid,
            str(out_file),
        )
        log_deleted_empty_triples(out_file, input_label, input_label, base_dir)
    else:
        logging.info(
            "实体 %s 过滤后保留 %d 条三元组 保存至 %s",
            wid,
            kept,
            str(out_file),
        )

    # 写统计 CSV 不论 kept 是否为 0 都记录
    stats_dir = base_dir / "statistics"
    stats_dir.mkdir(parents=True, exist_ok=True)
    csv_path = stats_dir / "triple_statistics.csv"
    append_stats_csv(csv_path, [(wid, input_label, raw_count, kept)])
    logging.info("统计已更新到 %s", str(csv_path))


def cmd_batch(args: argparse.Namespace) -> None:
    entities_path = args.entities.resolve()
    
    if args.out_dir:
        # If --out-dir is provided, use it as the base directory
        # The command uses `..\` which resolves to the parent of the current directory.
        base_dir = args.out_dir.resolve()
    else:
        # If no --out-dir, use the directory of the entities file (original behavior)
        base_dir = entities_path.parent

    root_dir = base_dir / "data-triples"
    root_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(base_dir)

    try:
        pairs = read_ids_and_input_labels(entities_path)
    except Exception:
        logging.exception("读取实体列表失败 %s", str(entities_path))
        return

    logging.info("从 %s 读取到 %d 个实体", str(entities_path), len(pairs))

    total = 0
    skipped: List[str] = []
    failed: List[str] = []
    stats_rows: List[Tuple[str, str, int, int]] = []

    for i, rec in enumerate(pairs, 1):
        wid = rec["wikidata_id"]
        input_label = rec.get("input_label") or "NONE"
        if rec.get("input_label") is None:
            logging.warning(
                "批处理实体 %s 缺少输入 subject label 输出目录与统计将使用 NONE", wid
            )

        logging.info("=" * 10 + f" {i}/{len(pairs)} 实体 {wid} " + "=" * 10)
        try:
            triples, raw_count = fetch_triples_for_entity(
                wid, limit=args.limit, timeout=args.timeout
            )
        except TimeoutError:
            logging.warning("超时 跳过 %s 超时时间为 %ss", wid, args.timeout)
            skipped.append(wid)
            if i < len(pairs):
                time.sleep(args.sleep)
            continue
        except Exception:
            logging.exception("查询失败 实体 %s", wid)
            failed.append(wid)
            if i < len(pairs):
                time.sleep(args.sleep)
            continue

        out_file = save_triples(wid, triples, root_dir, input_label)
        kept = len(triples)
        total += kept

        if kept == 0:
            # 升级为 WARNING 并删除空文件
            logging.warning(
                "实体 %s 过滤后保留 0 条三元组 初始写入 %s 随后删除该空文件",
                wid,
                str(out_file),
            )
            log_deleted_empty_triples(out_file, wid, input_label, base_dir)
        else:
            logging.info(
                "实体 %s 过滤后保留 %d 条三元组 保存至 %s",
                wid,
                kept,
                str(out_file),
            )

        stats_rows.append((wid, input_label, raw_count, kept))

        if i < len(pairs):
            time.sleep(args.sleep)

    # 写统计 CSV
    stats_dir = root_dir.parent / "statistics"
    stats_dir.mkdir(parents=True, exist_ok=True)
    csv_path = stats_dir / "triple_statistics.csv"
    append_stats_csv(csv_path, stats_rows)
    logging.info("统计已写入 %s 共新增 %d 行", str(csv_path), len(stats_rows))

    # 汇总
    logging.info("=" * 20 + " 汇总 " + "=" * 20)
    logging.info(
        "成功处理实体数 %d 累计写入三元组 %d",
        len(pairs) - len(skipped) - len(failed),
        total,
    )
    if skipped:
        logging.warning("超时跳过实体 %s", ", ".join(skipped))
    if failed:
        logging.error("查询失败实体 %s", ", ".join(failed))
    if not skipped and not failed:
        logging.info("全部实体处理完成")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Fetch triples for Wikidata entities")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("single", help="单实体模式")
    ps.add_argument("--wikidata-id", required=True, help="Wikidata QID 如 Q76")
    ps.add_argument(
        "--subject-label",
        default=None,
        help="用于输出目录命名与统计的 subject name 建议传入英文名",
    )
    ps.add_argument(
        "--limit",
        type=int,
        default=500,
        help="每个实体的最大三元组条数 默认 500 传 0 表示不加限制",
    )
    ps.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="每次查询的超时时间 秒 默认 30",
    )
    ps.add_argument(
    "--out-dir",
    type=Path,
    default=None,
    help="自定义输出根目录（可选）"
    )

    ps.set_defaults(func=cmd_single)

    pb = sub.add_parser("batch", help="批处理模式 从 JSON 列表读取实体")
    pb.add_argument(
        "--entities",
        type=Path,
        required=True,
        help="entity_list.json 路径 记录需含 name 或 label",
    )
    pb.add_argument(
        "--limit",
        type=int,
        default=1000,
        help="每个实体的最大三元组条数 默认 1000 传 0 表示不加限制",
    )
    pb.add_argument(
        "--sleep", type=float, default=10.0, help="两次查询间隔秒 默认 10"
    )
    pb.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="每次查询的超时时间 秒 默认 30",
    )
    pb.add_argument(
    "--out-dir",
    type=Path,
    default=None,
    help="自定义输出根目录（可选）"
    )

    pb.set_defaults(func=cmd_batch)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

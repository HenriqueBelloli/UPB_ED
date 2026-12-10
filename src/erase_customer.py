"""Executa o apagamento de um cliente na raw, nos marts e nos exports.

Uso, a partir da raiz do repositório:

    python src/erase_customer.py CUSTOMER_ID --dry-run
    python src/erase_customer.py CUSTOMER_ID

O identificador recebido é usado apenas para localizar o pedido de apagamento.
Depois da confirmação, os identificadores originais são substituídos por um
token aleatório sem tabela de correspondência. A chave HMAC vem de
NORTHMART_HASH_KEY e nunca é escrita no repositório.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

import duckdb


REPO = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO / "data" / "northmart_pa2.duckdb"


def keyed_hash(value: str, key: bytes) -> str:
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()


def read_key() -> bytes:
    value = os.environ.get("NORTHMART_HASH_KEY", "").strip()
    if not value:
        raise RuntimeError("NORTHMART_HASH_KEY é obrigatória para a eliminação")
    if len(value) < 32:
        raise RuntimeError("NORTHMART_HASH_KEY deve ter pelo menos 32 caracteres")
    return value.encode("utf-8")


def count_query(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any]) -> int:
    return int(con.execute(sql, params).fetchall()[0][0])


def raw_json_files(repo: Path) -> list[Path]:
    return sorted((repo / "data" / "raw").glob("**/page_*.json"))


def json_matches(files: list[Path], customer_ids: set[str]) -> int:
    matches = 0
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        matches += sum(
            1 for item in payload.get("items", []) if item.get("customer_id") in customer_ids
        )
    return matches


def parquet_count_old_keys(
    con: duckdb.DuckDBPyConnection, path: Path, old_keys: list[int]
) -> int:
    if not path.exists() or not old_keys:
        return 0
    placeholders = ", ".join("?" for _ in old_keys)
    if path.is_file():
        source = f"read_parquet('{path.as_posix()}')"
    else:
        source = f"read_parquet('{(path / '*' / '*.parquet').as_posix()}', hive_partitioning=true)"
    return count_query(
        con,
        f"select count(*) from {source} where customer_key in ({placeholders})",
        old_keys,
    )


def collect_impact(con: duckdb.DuckDBPyConnection, customer_id: str, key: bytes) -> dict[str, Any]:
    row = con.execute(
        "select customer_unique_id from raw_customers where customer_id = ?",
        [customer_id],
    ).fetchall()
    if not row:
        raise ValueError(f"customer_id não encontrado: {customer_id}")

    unique_id = row[0][0]
    customer_ids = {
        r[0]
        for r in con.execute(
            "select customer_id from raw_customers where customer_unique_id = ?",
            [unique_id],
        ).fetchall()
    }
    order_ids = {
        r[0]
        for r in con.execute(
            "select order_id from raw_orders where customer_id in (select customer_id from raw_customers where customer_unique_id = ?)",
            [unique_id],
        ).fetchall()
    }
    old_hashes = [keyed_hash(value, key) for value in sorted(customer_ids)]
    placeholders = ", ".join("?" for _ in old_hashes)
    old_dim_keys = [
        int(r[0])
        for r in con.execute(
            f"select customer_key from dim_customer where customer_hash in ({placeholders})",
            old_hashes,
        ).fetchall()
    ] if old_hashes else []

    return {
        "customer_ids": customer_ids,
        "order_ids": order_ids,
        "old_hashes": old_hashes,
        "old_dim_keys": old_dim_keys,
        "unique_id": unique_id,
    }


def counts(
    con: duckdb.DuckDBPyConnection,
    impact: dict[str, Any],
    files: list[Path],
    repo: Path,
) -> dict[str, int]:
    ids = sorted(impact["customer_ids"])
    orders = sorted(impact["order_ids"])
    hashes = impact["old_hashes"]
    keys = impact["old_dim_keys"]
    id_marks = ", ".join("?" for _ in ids) or "NULL"
    order_marks = ", ".join("?" for _ in orders) or "NULL"
    hash_marks = ", ".join("?" for _ in hashes) or "NULL"
    key_marks = ", ".join("?" for _ in keys) or "NULL"
    result = {
        "raw_customers": count_query(con, f"select count(*) from raw_customers where customer_id in ({id_marks})", ids),
        "raw_orders": count_query(con, f"select count(*) from raw_orders where customer_id in ({id_marks})", ids),
        "raw_api_orders": count_query(con, f"select count(*) from raw_api_orders where customer_id in ({id_marks})", ids),
        "raw_reviews": count_query(con, f"select count(*) from raw_reviews where order_id in ({order_marks})", orders),
        "dim_customer": count_query(con, f"select count(*) from dim_customer where customer_hash in ({hash_marks})", hashes),
        "fact_sales": count_query(con, f"select count(*) from fact_sales where customer_key in ({key_marks})", keys),
        "raw_json_items": json_matches(files, set(ids)),
        "curated_parquet": 0,
        "curated_parquet_partitioned": 0,
    }
    result["curated_parquet"] = parquet_count_old_keys(
        con, repo / "data" / "curated" / "fact_sales.parquet", keys
    )
    result["curated_parquet_partitioned"] = parquet_count_old_keys(
        con, repo / "data" / "curated" / "fact_sales_partitioned", keys
    )
    return result


def rewrite_json(files: list[Path], customer_ids: set[str], replacement: str) -> None:
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        changed = False
        for item in payload.get("items", []):
            if item.get("customer_id") in customer_ids:
                item["customer_id"] = replacement
                changed = True
        if changed:
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(path)


def rewrite_parquet(
    con: duckdb.DuckDBPyConnection,
    path: Path,
    old_keys: list[int],
    replacement_key: int,
) -> None:
    if not path.exists() or not old_keys:
        return
    # Troca só a customer_key; o REPLACE mantém as colunas na ordem original.
    key_marks = ",".join("?" for _ in old_keys)
    new_key = f"case when customer_key in ({key_marks}) then ? else customer_key end as customer_key"
    # A pasta temporária fica ao lado do arquivo (mesmo disco), para o
    # rename final funcionar também no WSL (/tmp e /mnt/c são discos diferentes).
    with tempfile.TemporaryDirectory(prefix="northmart_erasure_", dir=path.parent) as temp_name:
        temp = Path(temp_name)
        if path.is_file():
            destination = temp / path.name
            con.execute(
                f"copy (select * replace ({new_key}) from read_parquet(?)) to ? (format parquet)",
                [*old_keys, replacement_key, str(path), str(destination)],
            )
            destination.replace(path)
        else:
            # Lê as partições (year_month vem do nome da pasta) e grava de novo
            # com o mesmo PARTITION_BY do export da PA1.
            destination = temp / path.name
            con.execute(
                f"copy (select * replace ({new_key}) from read_parquet(?, hive_partitioning=true)) "
                "to ? (format parquet, partition_by (year_month))",
                [*old_keys, replacement_key, str(path / "*" / "*.parquet"), str(destination)],
            )
            shutil.rmtree(path)
            destination.replace(path)


def totals(con: duckdb.DuckDBPyConnection, repo: Path) -> dict[str, Any]:
    """Totais que NÃO podem mudar: a exclusão apaga a pessoa, não as vendas."""
    curated = repo / "data" / "curated"
    fact = con.execute(
        "select count(*), round(sum(total_value), 2) from fact_sales"
    ).fetchone()
    parquet = con.execute(
        "select count(*), round(sum(total_value), 2) from read_parquet(?)",
        [str(curated / "fact_sales.parquet")],
    ).fetchone()
    partitioned = con.execute(
        "select count(*), round(sum(total_value), 2) from read_parquet(?, hive_partitioning=true)",
        [str(curated / "fact_sales_partitioned" / "*" / "*.parquet")],
    ).fetchone()
    return {
        "fact_sales_linhas": fact[0],
        "fact_sales_receita": fact[1],
        "dim_customer_linhas": count_query(con, "select count(*) from dim_customer", []),
        "parquet_linhas": parquet[0],
        "parquet_receita": parquet[1],
        "parquet_particionado_linhas": partitioned[0],
        "parquet_particionado_receita": partitioned[1],
    }


def execute(repo: Path, db_path: Path, customer_id: str, dry_run: bool) -> dict[str, Any]:
    key = read_key()
    files = raw_json_files(repo)
    con = duckdb.connect(str(db_path))
    try:
        impact = collect_impact(con, customer_id, key)
        before = counts(con, impact, files, repo)
        if dry_run:
            return {"dry_run": True, "before": before, "customer_ids_count": len(impact["customer_ids"])}

        # Token aleatório novo, sem nenhuma tabela que o ligue ao id antigo
        replacement = f"erased_{uuid.uuid4().hex}"
        replacement_hash = keyed_hash(replacement, key)
        old_keys = impact["old_dim_keys"]
        max_key = count_query(con, "select coalesce(max(customer_key), 0) from dim_customer", [])
        replacement_key = max_key + 1
        order_ids = sorted(impact["order_ids"])
        totals_before = totals(con, repo)

        # Parâmetros do sql/erase_customer.sql, em tabelas temporárias
        con.execute("create temp table erase_ids (customer_id varchar)")
        con.executemany("insert into erase_ids values (?)", [[i] for i in sorted(impact["customer_ids"])])
        con.execute("create temp table erase_orders (order_id varchar)")
        con.executemany("insert into erase_orders values (?)", [[o] for o in order_ids])
        con.execute("create temp table erase_old (customer_hash varchar, customer_key integer)")
        con.executemany(
            "insert into erase_old select customer_hash, customer_key from dim_customer where customer_hash = ?",
            [[h] for h in impact["old_hashes"]],
        )
        con.execute(
            "create temp table erase_new as select ? as token, ? as token_hash, "
            "cast(? as integer) as customer_key, cast(? as integer) as orders_affected",
            [replacement, replacement_hash, replacement_key, len(order_ids)],
        )

        # A parte relacional (raw e marts), numa transação
        try:
            con.execute((repo / "sql" / "erase_customer.sql").read_text(encoding="utf-8"))
        except Exception:
            con.execute("rollback")
            raise

        # Os arquivos: JSON da raw e Parquet dos exports
        rewrite_json(files, impact["customer_ids"], replacement)
        rewrite_parquet(con, repo / "data" / "curated" / "fact_sales.parquet", old_keys, replacement_key)
        rewrite_parquet(con, repo / "data" / "curated" / "fact_sales_partitioned", old_keys, replacement_key)
        after = counts(con, impact, files, repo)
        return {
            "dry_run": False,
            "customer_ids_count": len(impact["customer_ids"]),
            "orders_affected": len(order_ids),
            "replacement_customer_key": replacement_key,
            "before": before,
            "after": after,
            "totals_before": totals_before,
            "totals_after": totals(con, repo),
        }
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Apaga um cliente nos dados NorthMart")
    parser.add_argument("customer_id")
    parser.add_argument("--db", type=Path, default=Path(os.environ.get("NORTHMART_DB", DEFAULT_DB)))
    parser.add_argument("--repo-root", type=Path, default=REPO)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    result = execute(args.repo_root.resolve(), args.db.resolve(), args.customer_id, args.dry_run)
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()

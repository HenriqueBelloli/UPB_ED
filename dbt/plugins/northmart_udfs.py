"""
northmart_udfs.py

PA3, Tarefa 2: plugin do dbt-duckdb que regista no DuckDB a função
keyed_hash(texto), usada pelos modelos para trocar o customer_id por um hash.

keyed_hash é um HMAC-SHA256: um hash calculado com uma chave secreta. Sem a
chave, não dá para calcular o hash de um id conhecido e comparar, então o
hash não revela quem é o cliente.

A chave vem da variável de ambiente NORTHMART_HASH_KEY (o pa2_env.sh lê-a
de ~/.northmart/hash_key). Ela nunca aparece no SQL, nos modelos nem no banco.

Ligado no profiles.yml (module_paths: [plugins] e plugins: - module: northmart_udfs).
"""

import hashlib
import hmac
import os

import duckdb
from dbt.adapters.duckdb.plugins import BasePlugin


class Plugin(BasePlugin):

    def initialize(self, plugin_config):
        # Lê a chave quando o dbt começa. Sem chave, o dbt para aqui, antes
        # de construir qualquer modelo.
        chave = os.environ.get("NORTHMART_HASH_KEY", "").strip()
        if not chave:
            raise RuntimeError("Falta a chave NORTHMART_HASH_KEY (rode: source pa2_env.sh)")
        self.chave = chave.encode("utf-8")

    def configure_connection(self, conn):
        # Chamado pelo dbt em cada conexão ao DuckDB: regista a função.
        # Um valor NULL devolve NULL sem chamar a função (padrão do DuckDB).
        chave = self.chave

        def keyed_hash(texto):
            return hmac.new(chave, texto.encode("utf-8"), hashlib.sha256).hexdigest()

        conn.create_function("keyed_hash", keyed_hash,
                             [duckdb.sqltypes.VARCHAR], duckdb.sqltypes.VARCHAR)

import json
import re
import sqlite3
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS vagas (
    id TEXT PRIMARY KEY,
    fonte TEXT,
    titulo TEXT,
    empresa TEXT,
    local TEXT,
    url TEXT,
    descricao TEXT,
    publicada TEXT,
    chave TEXT,
    nota INTEGER,
    analise TEXT,
    status TEXT DEFAULT 'nova',
    log TEXT DEFAULT '[]',
    coletada_em REAL,
    atualizada_em REAL
);
CREATE INDEX IF NOT EXISTS idx_status ON vagas(status);
CREATE INDEX IF NOT EXISTS idx_chave ON vagas(chave);
CREATE TABLE IF NOT EXISTS candidaturas (
    chave TEXT PRIMARY KEY,
    fonte TEXT,
    empresa TEXT,
    titulo TEXT,
    etapa TEXT,
    status TEXT,
    acao_pendente TEXT,
    quando TEXT,
    url TEXT,
    vaga_id TEXT,
    historico TEXT DEFAULT '[]',
    verificada_em REAL,
    mudou_em REAL
);
CREATE TABLE IF NOT EXISTS empresas (
    chave TEXT PRIMARY KEY,
    nome TEXT,
    dossie TEXT,
    atualizada_em REAL
);
"""

# nova -> triada -> aprovada -> enviada
#              \-> rejeitada / descartada / pulada / erro
STATUS = ["nova", "triada", "aprovada", "enviada", "rejeitada", "descartada", "pulada", "erro"]


@dataclass
class Vaga:
    id: str
    fonte: str
    titulo: str
    url: str
    empresa: str | None = None
    local: str | None = None
    descricao: str | None = None
    publicada: str | None = None


def normalizar(txt: str | None) -> str:
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", txt.lower()).strip()


def chave_de(titulo, empresa) -> str | None:
    """Mesma vaga publicada em sites diferentes (ex.: Gupy e LinkedIn) vira uma só."""
    if not titulo or not empresa:
        return None
    return f"{normalizar(titulo)}|{normalizar(empresa)}"


class Banco:
    def __init__(self, caminho):
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(caminho, timeout=30)  # painel e busca podem usar o banco ao mesmo tempo
        self.con.row_factory = sqlite3.Row
        self.con.executescript(ESQUEMA)

    def inserir(self, v: Vaga) -> bool:
        chave = chave_de(v.titulo, v.empresa)
        if chave and self.con.execute("SELECT 1 FROM vagas WHERE chave=?", (chave,)).fetchone():
            return False
        agora = time.time()
        cur = self.con.execute(
            "INSERT OR IGNORE INTO vagas (id, fonte, titulo, empresa, local, url, descricao, publicada,"
            " chave, coletada_em, atualizada_em) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (v.id, v.fonte, v.titulo, v.empresa, v.local, v.url, v.descricao, v.publicada, chave, agora, agora),
        )
        self.con.commit()
        return cur.rowcount == 1

    def atualizar(self, id, **campos):
        if "analise" in campos and not isinstance(campos["analise"], str):
            campos["analise"] = json.dumps(campos["analise"], ensure_ascii=False)
        if "titulo" in campos or "empresa" in campos:
            atual = self.get(id)
            campos["chave"] = chave_de(campos.get("titulo", atual["titulo"]), campos.get("empresa", atual["empresa"]))
        campos["atualizada_em"] = time.time()
        sets = ", ".join(f"{k}=?" for k in campos)
        self.con.execute(f"UPDATE vagas SET {sets} WHERE id=?", (*campos.values(), id))
        self.con.commit()

    def registrar(self, id, item: dict):
        log = json.loads(self.get(id)["log"] or "[]")
        log.append({"em": time.strftime("%Y-%m-%d %H:%M"), **item})
        self.atualizar(id, log=json.dumps(log, ensure_ascii=False))

    def get(self, id):
        return self.con.execute("SELECT * FROM vagas WHERE id=?", (id,)).fetchone()

    def por_status(self, *status, nota_min=None):
        sql = f"SELECT * FROM vagas WHERE status IN ({','.join('?' * len(status))})"
        args = list(status)
        if nota_min is not None:
            sql += " AND COALESCE(nota, 0) >= ?"
            args.append(nota_min)
        sql += " ORDER BY COALESCE(nota, -1) DESC, coletada_em DESC"
        return self.con.execute(sql, args).fetchall()

    def contagem(self) -> dict:
        return dict(self.con.execute("SELECT status, COUNT(*) FROM vagas GROUP BY status").fetchall())

    # ------------------------------------------------------------ empresas
    def empresa(self, nome):
        r = self.con.execute("SELECT * FROM empresas WHERE chave=?", (normalizar(nome),)).fetchone()
        return json.loads(r["dossie"]) | {"_atualizada_em": r["atualizada_em"]} if r else None

    def salvar_empresa(self, nome, dossie: dict):
        self.con.execute(
            "INSERT INTO empresas (chave, nome, dossie, atualizada_em) VALUES (?,?,?,?) "
            "ON CONFLICT(chave) DO UPDATE SET nome=excluded.nome, dossie=excluded.dossie, atualizada_em=excluded.atualizada_em",
            (normalizar(nome), nome, json.dumps(dossie, ensure_ascii=False), time.time()),
        )
        self.con.commit()

    def empresas_recentes(self, n=15):
        """Dossiês mais recentes (as empresas das vagas que você aprovou)."""
        return self.con.execute(
            "SELECT nome, dossie FROM empresas ORDER BY atualizada_em DESC LIMIT ?", (n,)).fetchall()

    # ------------------------------------------------------------ candidaturas
    def candidaturas(self):
        """Pendências primeiro, depois em andamento, depois o resto; mais recentes em cima."""
        return self.con.execute(
            "SELECT * FROM candidaturas ORDER BY CASE status WHEN 'acao pendente' THEN 0 WHEN 'em andamento' THEN 1 "
            "WHEN 'aprovado' THEN 2 ELSE 3 END, mudou_em DESC").fetchall()

    def candidatura_da_vaga(self, vaga_id):
        return self.con.execute("SELECT * FROM candidaturas WHERE vaga_id=?", (vaga_id,)).fetchone()

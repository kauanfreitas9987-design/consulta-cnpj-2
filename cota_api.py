"""Cota compartilhada por processos no mesmo disco. Falha fechada sem histórico."""

import os
import json
import math
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

MINUTO = 60
DIA = 86400


class CotaIndisponivel(Exception):
    def __init__(self, segundos):
        self.segundos = max(1, int(segundos + 0.999))
        super().__init__(f"Aguarde {self.segundos} segundos.")


class CotaAPI:
    def __init__(self, caminho=None, relogio=time.time):
        self.caminho = Path(caminho or os.environ.get(
            "CNAE_RATE_LIMIT_DB", str(Path(tempfile.gettempdir()) / "consulta_cnpj_quota.sqlite3")))
        self.relogio = relogio

    def _abrir(self):
        db = sqlite3.connect(self.caminho, timeout=10, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS controle (id INTEGER PRIMARY KEY, desconhecido REAL, bloqueado REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS chamadas (instante REAL NOT NULL)")
            db.execute("INSERT OR IGNORE INTO controle VALUES (1, ?, 0)", (self.relogio() + DIA + 1,))
            return db
        except Exception:
            db.close()
            raise

    def _espera(self, db, agora):
        desconhecido, bloqueado = db.execute(
            "SELECT desconhecido, bloqueado FROM controle WHERE id=1").fetchone()
        espera = max(0, desconhecido - agora, bloqueado - agora)
        for janela, limite in ((MINUTO, 20), (DIA, 300)):
            # Um segundo adicional evita liberar uma chamada na borda da janela.
            total, mais_antiga = db.execute(
                "SELECT count(*), min(instante) FROM chamadas WHERE instante > ?",
                (agora - janela - 1,)).fetchone()
            if total >= limite:
                espera = max(espera, mais_antiga + janela + 1 - agora)
        return espera

    def reservar(self):
        with closing(self._abrir()) as db:
            try:
                agora = self.relogio()
                db.execute("DELETE FROM chamadas WHERE instante <= ?", (agora - DIA - 1,))
                espera = self._espera(db, agora)
                if espera > 0:
                    db.commit()
                    raise CotaIndisponivel(espera)
                db.execute("INSERT INTO chamadas VALUES (?)", (agora,))
                db.commit()
            except Exception:
                db.rollback()
                raise

    def espera(self):
        with closing(self._abrir()) as db:
            espera = self._espera(db, self.relogio())
            db.commit()
            return espera

    def bloquear(self, segundos):
        with closing(self._abrir()) as db:
            db.execute("UPDATE controle SET bloqueado=max(bloqueado, ?) WHERE id=1",
                       (self.relogio() + max(1, segundos),))
            db.commit()

    def desconhecido(self):
        with closing(self._abrir()) as db:
            limite = db.execute("SELECT desconhecido FROM controle WHERE id=1").fetchone()[0]
            db.commit()
            return limite > self.relogio()

    def exportar(self):
        with closing(self._abrir()) as db:
            agora = self.relogio()
            desconhecido, bloqueado = db.execute(
                "SELECT desconhecido, bloqueado FROM controle WHERE id=1").fetchone()
            if desconhecido > agora:
                db.commit()
                raise ValueError("O histórico ainda é desconhecido.")
            chamadas = [r[0] for r in db.execute(
                "SELECT instante FROM chamadas WHERE instante > ?", (agora - DIA - 1,))]
            db.commit()
            return json.dumps({"versao": 1, "gerado_em": agora, "bloqueado": bloqueado,
                               "chamadas": chamadas}).encode("utf-8")

    def restaurar(self, conteudo):
        """Exige confirmação do operador de que o histórico é o mais recente."""
        dados = json.loads(conteudo)
        agora = self.relogio()
        if (not isinstance(dados, dict) or dados.get("versao") != 1
                or not isinstance(dados.get("gerado_em"), (int, float))
                or not math.isfinite(dados["gerado_em"])
                or dados["gerado_em"] > agora
                or not isinstance(dados.get("bloqueado"), (int, float))
                or not math.isfinite(dados["bloqueado"])
                or not isinstance(dados.get("chamadas"), list)):
            raise ValueError("Histórico inválido.")
        chamadas = dados["chamadas"]
        if (len(chamadas) > 300 or any(not isinstance(t, (int, float)) or not math.isfinite(t)
                or t > dados["gerado_em"] or t < 0 for t in chamadas)):
            raise ValueError("Histórico inválido.")
        with closing(self._abrir()) as db:
            try:
                desconhecido = db.execute("SELECT desconhecido FROM controle WHERE id=1").fetchone()[0]
                total = db.execute("SELECT count(*) FROM chamadas").fetchone()[0]
                if desconhecido <= agora or total:
                    raise ValueError("Só é possível restaurar um histórico desconhecido e vazio.")
                db.executemany("INSERT INTO chamadas VALUES (?)",
                               [(t,) for t in chamadas if t > agora - DIA - 1])
                db.execute("UPDATE controle SET desconhecido=0, bloqueado=max(bloqueado, ?) WHERE id=1",
                           (dados["bloqueado"],))
                db.commit()
            except Exception:
                db.rollback()
                raise

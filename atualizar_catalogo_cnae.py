"""Atualiza manualmente as descrições CNAE a partir do IBGE."""

import datetime
import json
import re
from pathlib import Path

import requests

FONTE = "https://servicodados.ibge.gov.br/api/v2/cnae/subclasses"


def main():
    resposta = requests.get(FONTE, timeout=60)
    resposta.raise_for_status()
    dados = resposta.json()
    if not isinstance(dados, list) or not dados:
        raise ValueError("Catálogo do IBGE inválido.")
    catalogo = {}
    for item in dados:
        codigo, descricao = item.get("id"), item.get("descricao")
        if not isinstance(codigo, str) or not re.fullmatch(r"[0-9]{7}", codigo) or not descricao:
            raise ValueError("Subclasse inválida no catálogo.")
        catalogo[codigo] = descricao
    destino = Path(__file__).with_name("cnae_subclasses_ibge.json")
    temporario = destino.with_suffix(".tmp")
    temporario.write_text(json.dumps({"fonte": FONTE, "coletado_em": datetime.date.today().isoformat(),
                                     "subclasses": catalogo}, ensure_ascii=False,
                                    sort_keys=True, indent=2), encoding="utf-8")
    temporario.replace(destino)
    print(f"Catálogo atualizado com {len(catalogo)} subclasses.")


if __name__ == "__main__":
    main()

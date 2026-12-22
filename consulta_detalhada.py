"""Consulta individual e comparação dos campos cadastrais das duas fontes."""

import io
import re
import unicodedata

import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from cnae import codigo_cnae

URLS = {
    "BrasilAPI": "https://brasilapi.com.br/api/cnpj/v1/{}",
    "OpenCNPJ": "https://kitana.opencnpj.com/cnpj/{}",
}
STATUS = {
    "1": "NULA", "01": "NULA", "2": "ATIVA", "02": "ATIVA",
    "3": "SUSPENSA", "03": "SUSPENSA", "4": "INAPTA", "04": "INAPTA",
    "8": "BAIXADA", "08": "BAIXADA", "ATIVO": "ATIVA", "ATIVA": "ATIVA",
    "NULO": "NULA", "NULA": "NULA", "SUSPENSO": "SUSPENSA", "SUSPENSA": "SUSPENSA",
    "INAPTO": "INAPTA", "INAPTA": "INAPTA", "BAIXADO": "BAIXADA", "BAIXADA": "BAIXADA",
}


def normalizar_entrada(valor):
    valor = str(valor).strip().upper()
    if re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", valor):
        return valor
    if re.fullmatch(r"[A-Z0-9]{2}\.[A-Z0-9]{3}\.[A-Z0-9]{3}/[A-Z0-9]{4}-[0-9]{2}", valor):
        return re.sub(r"[^A-Z0-9]", "", valor)
    raise ValueError("Informe um CNPJ com 14 caracteres válidos.")


def texto(valor):
    if not isinstance(valor, str):
        return None
    return " ".join(valor.split()) or None


def equivalente(valor):
    if isinstance(valor, str):
        return "".join(c for c in unicodedata.normalize("NFKD", valor.casefold())
                       if not unicodedata.combining(c))
    if isinstance(valor, (list, tuple)):
        return tuple(equivalente(v) for v in valor)
    return valor


def atividade(codigo, descricao):
    codigo = codigo_cnae(codigo)
    return {"codigo": codigo, "descricao": texto(descricao)} if codigo else None


def lista_atividades(valor, chave):
    if not isinstance(valor, list):
        return None
    itens = []
    for item in valor:
        if not isinstance(item, dict):
            return None
        atividade_item = atividade(item.get(chave), item.get("descricao"))
        if not atividade_item:
            return None
        itens.append(atividade_item)
    return itens


def normalizar_fonte(fonte, dados, solicitado):
    if not isinstance(dados, dict):
        return {}
    cnpj = texto(dados.get("cnpj"))
    if cnpj:
        try:
            cnpj = normalizar_entrada(cnpj)
        except ValueError:
            return {}
        if cnpj != solicitado:
            return {}
    if fonte == "BrasilAPI":
        situacao = dados.get("descricao_situacao_cadastral") or dados.get("situacao_cadastral")
        principal = atividade(dados.get("cnae_fiscal"), dados.get("cnae_fiscal_descricao"))
        secundarios = lista_atividades(dados.get("cnaes_secundarios"), "codigo")
        todos = ([principal] + secundarios) if principal and secundarios is not None else None
        razao = dados.get("razao_social")
    else:
        situacao = dados.get("situacaoCadastral")
        razao = dados.get("razaoSocial")
        # A lista da OpenCNPJ não identifica a posição principal.
        principal = secundarios = None
        todos = lista_atividades(dados.get("cnaes"), "cnae")
    situacao = STATUS.get(str(situacao).strip().upper()) if situacao is not None else None
    return {"cnpj": cnpj, "razao": texto(razao), "situacao": situacao,
            "principal": principal, "secundarios": secundarios, "todos": todos}


def consultar_fontes(cnpj, obter=requests.get):
    cnpj = normalizar_entrada(cnpj)
    fontes, avisos = {}, {}
    for nome, url in URLS.items():
        try:
            resposta = obter(url.format(cnpj), timeout=20, allow_redirects=False)
            if resposta.status_code != 200:
                avisos[nome] = f"Consulta indisponível (HTTP {resposta.status_code})."
                fontes[nome] = {}
                continue
            dados = resposta.json()
            if nome == "OpenCNPJ":
                dados = dados.get("data") if isinstance(dados, dict) and dados.get("success") is True else None
            fontes[nome] = normalizar_fonte(nome, dados, cnpj)
            if not fontes[nome]:
                avisos[nome] = "Resposta sem dados cadastrais válidos."
        except (requests.RequestException, ValueError, TypeError):
            fontes[nome] = {}
            avisos[nome] = "Não foi possível consultar esta fonte."
    return montar_resultado(cnpj, fontes, avisos)


def comparar(a, b):
    if a is None and b is None:
        return "SEM DADOS"
    if a is None or b is None:
        return "FONTE ÚNICA"
    return "CONFERIDO" if equivalente(a) == equivalente(b) else "DIVERGÊNCIA"


def codigos(itens):
    return tuple(sorted({i["codigo"] for i in itens})) if itens is not None else None


def montar_resultado(cnpj, fontes, avisos=None):
    brasil = fontes.get("BrasilAPI") or {}
    open_cnpj = fontes.get("OpenCNPJ") or {}
    linhas = []

    def campo(nome, a, b):
        linhas.append({"Campo": nome, "BrasilAPI": a, "OpenCNPJ": b,
                       "Situação": comparar(a, b)})

    campo("CNPJ", brasil.get("cnpj"), open_cnpj.get("cnpj"))
    campo("Razão social", brasil.get("razao"), open_cnpj.get("razao"))
    campo("Situação cadastral", brasil.get("situacao"), open_cnpj.get("situacao"))
    pa, pb = brasil.get("principal") or {}, open_cnpj.get("principal") or {}
    campo("CNAE principal — código", pa.get("codigo"), pb.get("codigo"))
    campo("CNAE principal — descrição", pa.get("descricao"), pb.get("descricao"))
    campo("CNAEs secundários — códigos", codigos(brasil.get("secundarios")),
          codigos(open_cnpj.get("secundarios")))
    def descricoes_secundarias(itens):
        if itens is None or any(not i.get("descricao") for i in itens):
            return None
        return tuple(sorted(f"{i['codigo']} — {i['descricao']}" for i in itens))

    campo("CNAEs secundários — descrições", descricoes_secundarias(brasil.get("secundarios")),
          descricoes_secundarias(open_cnpj.get("secundarios")))
    campo("CNAEs informados — códigos", codigos(brasil.get("todos")), codigos(open_cnpj.get("todos")))

    atividades = []
    descricoes = {}
    for tipo, itens in (("Principal", [pa] if pa else []),
                        ("Secundária", brasil.get("secundarios") or [])):
        for item in itens:
            descricoes.setdefault(item["codigo"], {})[tipo] = item.get("descricao")
    todos_a = brasil.get("todos")
    todos_b = open_cnpj.get("todos")
    classificados_a = ([pa] if pa else []) + (brasil.get("secundarios") or [])
    mapa_a = {i["codigo"]: i.get("descricao") for i in classificados_a}
    mapa_b = {i["codigo"]: i.get("descricao") for i in todos_b or []}
    for codigo in sorted(set(descricoes) | set(mapa_a) | set(mapa_b)):
        campo(f"CNAE {codigo} — descrição", mapa_a.get(codigo), mapa_b.get(codigo))
        tipos = descricoes.get(codigo) or {"Não informado": None}
        descricao = exibicao(mapa_a.get(codigo), mapa_b.get(codigo))
        for tipo in tipos:
            atividades.append({"CNPJ": cnpj, "Tipo": tipo, "Código": codigo,
                               "Descrição": descricao or "Não informada"})

    resumo = {
        "CNPJ": exibicao(brasil.get("cnpj"), open_cnpj.get("cnpj")),
        "Razão social": exibicao(brasil.get("razao"), open_cnpj.get("razao")),
        "Situação cadastral": exibicao(brasil.get("situacao"), open_cnpj.get("situacao")),
        "CNAE principal": exibicao(formato_atividade(pa), formato_atividade(pb)),
        "CNAEs secundários": exibicao(formato_lista(brasil.get("secundarios")),
                                      formato_lista(open_cnpj.get("secundarios"))),
    }
    return {"resumo": resumo, "atividades": atividades, "conferencia": linhas,
            "avisos": avisos or {}}


def formato_atividade(item):
    if not item:
        return None
    return " — ".join(v for v in (item.get("codigo"), item.get("descricao")) if v)


def formato_lista(itens):
    if itens is None:
        return None
    return "; ".join(formato_atividade(i) for i in itens) or "Nenhum informado"


def exibicao(a, b):
    if a is None:
        return b
    if b is None or equivalente(a) == equivalente(b):
        return a
    return f"BrasilAPI: {a} | OpenCNPJ: {b}"


def apresentar(valor):
    if valor is None:
        return "Sem dados"
    if isinstance(valor, tuple):
        return ", ".join(valor) or "Nenhum informado"
    return str(valor)


def formatar_codigo_cnae(valor):
    codigo = codigo_cnae(valor)
    return f"{codigo[:4]}-{codigo[4]}/{codigo[5:]}" if codigo else "Código não informado"


def grupos_cnaes(resultado):
    grupos = {"Principal": [], "Secundários": [], "Sem classificação": []}
    for item in resultado["atividades"]:
        tipo = {"Principal": "Principal", "Secundária": "Secundários"}.get(item["Tipo"], "Sem classificação")
        codigo = formatar_codigo_cnae(item["Código"])
        descricao = item.get("Descrição") or "Não informada"
        grupos[tipo].append(f"{codigo} — {descricao}")
    return [(tipo, itens) for tipo, itens in grupos.items() if itens]


def resumo_apresentacao(resultado):
    resumo = resultado["resumo"]
    grupos = grupos_cnaes(resultado)
    cnaes = "\n".join(f"{tipo}:\n" + "\n".join(itens) for tipo, itens in grupos) or "Sem dados"
    return {"CNPJ": apresentar(resumo.get("CNPJ")),
            "Situação cadastral": apresentar(resumo.get("Situação cadastral")),
            "Razão social": apresentar(resumo.get("Razão social")),
            "CNAEs": cnaes}


def gerar_excel_detalhado(resultado):
    wb = Workbook()
    resumo = wb.active
    resumo.title = "Resumo"
    linha = resumo_apresentacao(resultado)
    resumo.append(list(linha))
    # O Excel limita cada célula a 32.767 caracteres. As atividades completas
    # permanecem na aba Atividades quando o resumo excede esse limite.
    valores = list(linha.values())
    if len(valores[3]) > 32767:
        valores[3] = "Lista extensa. Consulte a aba Atividades."
    resumo.append(valores)
    resumo.row_dimensions[2].height = min(409, max(32, 16 * (valores[3].count("\n") + 1)))
    atividades = wb.create_sheet("Atividades")
    atividades.append(["CNPJ", "Tipo de atividade", "Código CNAE", "Descrição"])
    for item in resultado["atividades"]:
        atividades.append([item["CNPJ"], item["Tipo"], formatar_codigo_cnae(item["Código"]), item["Descrição"]])
    conferencia = wb.create_sheet("Conferência")
    conferencia.append(["Campo analisado", "BrasilAPI", "OpenCNPJ", "Situação"])
    for item in resultado["conferencia"]:
        conferencia.append([item["Campo"], apresentar(item["BrasilAPI"]),
                            apresentar(item["OpenCNPJ"]), item["Situação"]])
    for planilha, larguras in ((resumo, [22, 24, 45, 100]), (atividades, [22, 23, 18, 85]),
                                (conferencia, [42, 65, 65, 22])):
        planilha.freeze_panes = "A2"
        planilha.auto_filter.ref = planilha.dimensions
        for indice, largura in enumerate(larguras, 1):
            planilha.column_dimensions[get_column_letter(indice)].width = largura
        for linha in planilha:
            for celula in linha:
                if isinstance(celula.value, str):
                    celula.data_type = "s"
                celula.alignment = Alignment(vertical="top", wrap_text=True)
                if celula.row == 1:
                    celula.font = Font(bold=True, color="FFFFFF")
                    celula.fill = PatternFill("solid", fgColor="1F4E78")
    arquivo = io.BytesIO()
    wb.save(arquivo)
    return arquivo.getvalue()

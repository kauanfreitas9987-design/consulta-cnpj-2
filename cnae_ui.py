"""Interface Streamlit para consultas CNAE."""

import io
import json
import math
import re
import sqlite3
import time
from urllib.error import URLError

import pandas as pd
import streamlit as st

from apifordevs import ApiIndisponivel, UFS, buscar_pagina
from cnae import catalogo, codigo_cnae, consultar_atividades, encontrar_codigos
from cota_api import CotaAPI, CotaIndisponivel


def mostrar_cnae():
    st.divider()
    st.header("CNAEs")
    detalhe, busca = st.tabs(["Consultar por CNPJ", "Buscar empresas"])
    with detalhe:
        with st.form("form_detalhe_cnae"):
            entrada = st.text_input("CNPJ", key="cnpj_detalhe_cnae")
            consultar = st.form_submit_button("Consultar atividades")
        if consultar:
            cnpj = re.sub(r"[./\-\s]", "", entrada)
            if not re.fullmatch(r"[0-9]{14}", cnpj):
                st.error("Informe um CNPJ numérico com 14 dígitos.")
            else:
                try:
                    with st.spinner("Consultando BrasilAPI..."):
                        atividades = consultar_atividades(cnpj)
                    if atividades:
                        st.dataframe(pd.DataFrame(atividades), hide_index=True)
                    else:
                        st.info("A fonte não retornou atividades para este CNPJ.")
                except (URLError, TimeoutError, ValueError, OSError):
                    st.error("Não foi possível consultar a BrasilAPI. Tente novamente mais tarde.")
    with busca:
        mostrar_busca()


def executar_busca(parametros, cursor=None):
    try:
        with st.spinner("Consultando ApiForDevs..."):
            return buscar_pagina(**parametros, cursor=cursor)
    except CotaIndisponivel as erro:
        st.warning(f"Cota local esgotada ou histórico desconhecido. Aguarde cerca de {math.ceil(erro.segundos / 60)} minuto(s).")
    except (ApiIndisponivel, ValueError) as erro:
        st.warning(str(erro))
    return None


def mostrar_busca():
    st.caption("Busca por CNAE principal na ApiForDevs. A descrição é pesquisada no catálogo do IBGE.")
    cota = CotaAPI()
    try:
        espera = cota.espera()
        desconhecido = cota.desconhecido()
    except (sqlite3.Error, OSError):
        st.warning("Registro de cota indisponível. Busca suspensa.")
        return
    if espera > 0:
        st.info(f"Busca pausada por cota ou histórico desconhecido. Aguarde cerca de {math.ceil(espera / 60)} minuto(s).")
    if desconhecido:
        with st.expander("Recuperar histórico de cota"):
            st.write("Restaure somente o último arquivo salvo se nenhuma consulta ocorreu depois dele.")
            arquivo = st.file_uploader("Histórico de cota", type=["json"], key="arquivo_cota")
            confirmar = st.checkbox("Confirmo que este histórico está completo e não houve consultas posteriores.")
            if st.button("Restaurar histórico", disabled=not (arquivo and confirmar)):
                try:
                    cota.restaurar(arquivo.getvalue())
                    st.rerun()
                except (ValueError, sqlite3.Error, OSError):
                    st.error("Não foi possível restaurar o histórico.")
            vazio = st.checkbox("Confirmo que nenhum cliente usou esta API nas últimas 24 horas.")
            if st.button("Iniciar histórico vazio", disabled=not vazio):
                try:
                    agora = time.time()
                    cota.restaurar(json.dumps({"versao": 1, "gerado_em": agora,
                                              "bloqueado": 0, "chamadas": []}))
                    st.rerun()
                except (ValueError, sqlite3.Error, OSError):
                    st.error("Não foi possível iniciar o histórico.")

    termo = st.text_input("Código CNAE ou descrição", key="termo_busca_cnae")
    opcoes = encontrar_codigos(termo) if termo else []
    selecionado = ""
    if opcoes:
        if len(opcoes) > 50:
            st.caption("Primeiras 50 atividades. Refine a descrição para ver outras.")
        selecionado = st.selectbox("Atividade principal", [c for c, _ in opcoes[:50]],
                                 format_func=lambda c: f"{c} — {catalogo().get(c, 'Descrição não disponível')}")
    elif termo:
        st.info("Nenhum CNAE encontrado no catálogo para esse termo.")

    situacoes = {"Todas": "", "Ativa": "2", "Nula": "1", "Suspensa": "3", "Inapta": "4", "Baixada": "8"}
    with st.form("form_busca_empresas"):
        uf = st.selectbox("UF (opcional)", [""] + UFS, format_func=lambda x: x or "Todas")
        municipio = st.text_input("Código do município na Receita (opcional)", help="Exemplo: 7107 para São Paulo. Não é o código IBGE.")
        situacao = st.selectbox("Situação cadastral", list(situacoes))
        limite = st.selectbox("Resultados por página", [20, 50, 100, 10, 1])
        pesquisar = st.form_submit_button("Buscar empresas", disabled=not selecionado or espera > 0)
    if pesquisar and selecionado:
        parametros = {"cnae": selecionado, "uf": uf, "municipio": municipio.strip(),
                      "situacao": situacoes[situacao], "limite": limite}
        st.session_state.pop("busca_cnae", None)
        pagina = executar_busca(parametros)
        if pagina is not None:
            st.session_state["busca_cnae"] = {"parametros": parametros, "pagina": pagina,
                                            "cursores": [], "numero": 1}

    estado = st.session_state.get("busca_cnae")
    if not estado:
        if not desconhecido:
            mostrar_historico(cota)
        return
    pagina = estado["pagina"]
    cursor = pagina.get("next_cursor")
    st.caption(f"Página {estado['numero']} · Competência {pagina.get('reference_month') or 'não informada'}"
               f" · Extração {pagina.get('extracted_at') or 'não informada'}")
    if pagina["results"]:
        df = pd.DataFrame(pagina["results"])
        st.dataframe(df, hide_index=True)
        arquivo = io.BytesIO()
        df.to_excel(arquivo, index=False, engine="openpyxl")
        st.download_button("Baixar página em Excel", arquivo.getvalue(), "busca_cnae.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    else:
        st.info("Nenhuma empresa retornada nesta página.")
    repetido = cursor in estado["cursores"] if cursor else False
    if repetido:
        st.warning("A API repetiu o cursor. A paginação foi interrompida.")
    if cursor and pagina["results"] and st.button("Próxima página", disabled=repetido or espera > 0):
        proxima = executar_busca(estado["parametros"], cursor)
        if proxima is not None:
            st.session_state["busca_cnae"] = {
                "parametros": estado["parametros"], "pagina": proxima,
                "cursores": estado["cursores"] + [cursor], "numero": estado["numero"] + 1}
            st.rerun()
    if not desconhecido:
        mostrar_historico(cota)


def mostrar_historico(cota):
    st.download_button("Salvar histórico de cota", cota.exportar(), "historico_cota.json",
                       "application/json", on_click="ignore",
                       help="Salve novamente após cada consulta para recuperar a cota se o Cloud reiniciar.")

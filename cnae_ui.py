"""Interface Streamlit para consulta e busca de CNAEs."""

import io
import os
import re
import sqlite3
from urllib.error import URLError

import pandas as pd
import streamlit as st

from cnae import buscar_empresas, consultar_atividades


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
            if not re.fullmatch(r"\d{14}", cnpj):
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
                    st.error("Não foi possível consultar a BrasilAPI. Verifique o CNPJ e tente novamente.")
    with busca:
        caminho = os.environ.get("CNPJ_CNAE_DB", "cnpj_cnae.sqlite3")
        st.caption("Busca no índice local dos dados abertos da Receita Federal.")
        if not os.path.isfile(caminho):
            st.info("Índice ainda não configurado. Consulte as instruções no README.")
        else:
            with st.form("form_busca_cnae"):
                termo = st.text_input("Código CNAE ou descrição")
                pesquisar = st.form_submit_button("Buscar empresas")
            if pesquisar:
                try:
                    resultados = buscar_empresas(caminho, termo)
                    st.session_state["resultados_busca_cnae"] = resultados
                except (ValueError, sqlite3.Error, OSError):
                    st.session_state.pop("resultados_busca_cnae", None)
                    st.error("Verifique o código informado e a configuração do índice.")
            if "resultados_busca_cnae" in st.session_state:
                resultados = st.session_state["resultados_busca_cnae"]
                if resultados:
                    st.caption("Até 200 correspondências, incluindo atividades secundárias.")
                    df = pd.DataFrame(resultados)
                    st.dataframe(df, hide_index=True)
                    arquivo = io.BytesIO()
                    df.to_excel(arquivo, index=False, engine="openpyxl")
                    st.download_button("Baixar busca em Excel", arquivo.getvalue(),
                                       file_name="busca_cnae.xlsx",
                                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                else:
                    st.info("Nenhuma correspondência no índice.")

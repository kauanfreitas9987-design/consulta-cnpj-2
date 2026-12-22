"""Tela de consulta individual com conferência e exportação."""

import pandas as pd
import streamlit as st

from consulta_detalhada import consultar_fontes, gerar_excel_detalhado, normalizar_entrada, apresentar


def mostrar_individual():
    st.header("Consulta individual")
    with st.form("consulta_individual"):
        entrada = st.text_input("CNPJ", placeholder="00.000.000/0000-00", key="cnpj_individual")
        consultar = st.form_submit_button("Consultar", type="primary")
    if consultar:
        st.session_state.pop("consulta_individual_resultado", None)
        try:
            cnpj = normalizar_entrada(entrada)
            with st.spinner("Consultando BrasilAPI e OpenCNPJ..."):
                st.session_state["consulta_individual_resultado"] = consultar_fontes(cnpj)
        except ValueError as erro:
            st.error(str(erro))

    resultado = st.session_state.get("consulta_individual_resultado")
    if not resultado:
        return
    for fonte, aviso in resultado["avisos"].items():
        st.warning(f"{fonte} — {aviso} Isso não confirma inexistência do CNPJ.")

    resumo = resultado["resumo"]
    st.subheader("Resumo")
    st.write(f"**CNPJ** · {apresentar(resumo['CNPJ'])}")
    st.write(f"**Razão social** · {apresentar(resumo['Razão social'])}")
    situacao = apresentar(resumo["Situação cadastral"])
    if situacao == "ATIVA":
        st.success(f"Situação cadastral · {situacao}")
    elif situacao in {"BAIXADA", "INAPTA", "SUSPENSA", "NULA"}:
        st.warning(f"Situação cadastral · {situacao}")
    else:
        st.info(f"Situação cadastral · {situacao}")
    st.write(f"**CNAE principal** · {apresentar(resumo['CNAE principal'])}")
    st.subheader("Atividades econômicas")
    if resultado["atividades"]:
        st.dataframe(pd.DataFrame(resultado["atividades"]), hide_index=True, width="stretch")
    else:
        st.info("Nenhuma atividade disponível nas fontes.")
    st.caption("A OpenCNPJ pode retornar CNAEs sem distinguir principal e secundários. "
               "Nesses casos, a classificação aparece como não informada.")
    st.subheader("Conferência entre fontes")
    tabela = [{"Campo": r["Campo"], "BrasilAPI": apresentar(r["BrasilAPI"]),
               "OpenCNPJ": apresentar(r["OpenCNPJ"]), "Situação": r["Situação"]}
              for r in resultado["conferencia"]]
    st.dataframe(pd.DataFrame(tabela), hide_index=True, width="stretch")
    st.download_button("Baixar Excel da consulta", gerar_excel_detalhado(resultado),
                       file_name="consulta_cnpj.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

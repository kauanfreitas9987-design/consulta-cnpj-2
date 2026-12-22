"""Apresentação responsiva da consulta individual e conferência."""

from html import escape

import pandas as pd
import streamlit as st

from consulta_detalhada import (
    consultar_fontes, gerar_excel_detalhado, grupos_cnaes, normalizar_entrada,
    apresentar, resumo_apresentacao,
)


def tabela_resultado_html(resultado):
    resumo = resumo_apresentacao(resultado)
    situacao = resumo["Situação cadastral"]
    classes = {"ATIVA": "ativa", "BAIXADA": "baixada", "INAPTA": "inapta",
               "SUSPENSA": "suspensa", "NULA": "nula"}
    classe = classes.get(situacao, "outra")
    atividades = []
    for tipo, itens in grupos_cnaes(resultado):
        lista = "".join(f"<li>{escape(item)}</li>" for item in itens)
        atividades.append(f"<div class='cnae-grupo'><strong>{escape(tipo)}</strong><ul>{lista}</ul></div>")
    cnaes = "".join(atividades) or "Sem dados"
    return f"""<style>
    .resultado-cnpj {{font-family:inherit;color:inherit;overflow-x:auto}}
    .resultado-cnpj table {{width:100%;border-collapse:collapse;table-layout:fixed}}
    .resultado-cnpj th,.resultado-cnpj td {{text-align:left;vertical-align:top;padding:.8rem;
        border-bottom:1px solid rgba(128,128,128,.28);overflow-wrap:anywhere}}
    .resultado-cnpj th {{font-weight:600;background:rgba(128,128,128,.10)}}
    .resultado-cnpj th:nth-child(1) {{width:17%}}
    .resultado-cnpj th:nth-child(2) {{width:17%}}
    .resultado-cnpj th:nth-child(3) {{width:24%}}
    .resultado-cnpj th:nth-child(4) {{width:42%}}
    .resultado-cnpj .situacao {{display:inline-block;border-radius:1rem;padding:.2rem .6rem;
        font-size:.85rem;font-weight:600;background:#e5e7eb;color:#374151}}
    .resultado-cnpj .ativa {{background:#d8f3e3;color:#14532d}}
    .resultado-cnpj .baixada,.resultado-cnpj .inapta {{background:#fee2e2;color:#7f1d1d}}
    .resultado-cnpj .suspensa,.resultado-cnpj .nula {{background:#fef0c7;color:#713f12}}
    .resultado-cnpj .cnae-grupo + .cnae-grupo {{margin-top:.65rem}}
    .resultado-cnpj ul {{margin:.2rem 0 0;padding-left:1.1rem}}
    .resultado-cnpj li {{margin:.2rem 0}}
    @media(max-width:640px) {{
      .resultado-cnpj table,.resultado-cnpj tbody,.resultado-cnpj tr,.resultado-cnpj td {{display:block;width:auto}}
      .resultado-cnpj thead {{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}}
      .resultado-cnpj td {{padding:.55rem .2rem;border:0}}
      .resultado-cnpj td::before {{content:attr(data-label);display:block;font-weight:600;margin-bottom:.2rem}}
      .resultado-cnpj tr {{border-bottom:1px solid rgba(128,128,128,.28)}}
    }}
    </style><div class="resultado-cnpj"><table><thead><tr>
    <th scope="col">CNPJ</th><th scope="col">Situação cadastral</th>
    <th scope="col">Razão social</th><th scope="col">CNAEs</th></tr></thead><tbody><tr>
    <td data-label="CNPJ">{escape(resumo['CNPJ'])}</td>
    <td data-label="Situação cadastral"><span class="situacao {classe}">{escape(situacao)}</span></td>
    <td data-label="Razão social">{escape(resumo['Razão social'])}</td>
    <td data-label="CNAEs">{cnaes}</td></tr></tbody></table></div>"""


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

    st.subheader("Resultado")
    st.html(tabela_resultado_html(resultado))
    st.download_button("Baixar Excel da consulta", gerar_excel_detalhado(resultado),
                       file_name="consulta_cnpj.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with st.expander("Conferência entre fontes"):
        tabela = [{"Campo": r["Campo"], "BrasilAPI": apresentar(r["BrasilAPI"]),
                   "OpenCNPJ": apresentar(r["OpenCNPJ"]), "Situação": r["Situação"]}
                  for r in resultado["conferencia"]]
        st.dataframe(pd.DataFrame(tabela), hide_index=True, width="stretch")
        st.caption("A OpenCNPJ pode informar CNAEs sem distinguir principal e secundários.")

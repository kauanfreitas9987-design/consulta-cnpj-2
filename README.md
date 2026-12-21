# Consulta de CNPJs 2.0

Aplicativo Streamlit para consultar a situação cadastral de CNPJs individualmente ou em lote, importar CSV/XLSX e exportar resultados em Excel. O limite de entrada é 10.000 CNPJs únicos. A disponibilidade e os limites das APIs externas podem afetar consultas em lote.

## Executar

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

No Streamlit Community Cloud, selecione `app.py` como arquivo principal.

## Atividades econômicas

A seção CNAEs consulta a [BrasilAPI](https://github.com/BrasilAPI/BrasilAPI/blob/main/pages/docs/doc/cnpj.json) por CNPJ e mostra o código e a descrição da atividade principal e das secundárias retornadas. A consulta de CNAE aceita CNPJ numérico de 14 dígitos. A disponibilidade depende da BrasilAPI. Campos de descrição ausentes ficam em branco.

## Buscar empresas por CNAE

A busca usa um índice SQLite local criado com os [dados abertos da Receita Federal](https://www.gov.br/receitafederal/pt-br/assuntos/orientacao-tributaria/cadastros/cnpj/dados-publicos-cnpj) conforme o [layout oficial](https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf). A BrasilAPI não fornece uma busca reversa por CNAE documentada.

Baixe a tabela CNAE e os arquivos de Estabelecimentos da mesma competência. Para exibir a razão social, baixe também os arquivos de Empresas. Extraia os arquivos externos se necessário. O importador aceita CSV sem cabeçalho ou ZIP contendo um único arquivo de dados, com separador ponto e vírgula e codificação Latin-1.

```bash
python importar_cnae.py --destino cnpj_cnae.sqlite3 --cnaes CNAECSV.zip --estabelecimentos Estabelecimentos0.zip Estabelecimentos1.zip --empresas Empresas0.zip Empresas1.zip
```

Inclua **todos** os arquivos de cada conjunto para cobertura nacional. Sem `--empresas`, a busca mostra o CNPJ e os dados da atividade sem razão social. O destino deve ser novo. O índice completo pode exigir bastante espaço e tempo. Configure `CNPJ_CNAE_DB` com o caminho do índice se ele estiver fora do diretório de execução.

A pesquisa aceita código de sete dígitos, inclusive formatado, ou trecho da descrição sem distinção de acentos e maiúsculas. Inclui atividades principais e secundárias e até 200 correspondências por busca. Uma empresa pode aparecer mais de uma vez se corresponder a várias atividades. O resultado pode ser exportado em Excel. Sem índice, a busca fica indisponível e as outras consultas continuam funcionando.

Para atualizar, gere um novo índice com a competência desejada e aponte a configuração para ele. O índice não é incluído no repositório. Em hospedagem na nuvem, disponibilize o arquivo no ambiente de execução e verifique os limites de armazenamento. A busca reflete a competência importada e não confirma a situação atual na Receita.

## Testes

```bash
python -m unittest discover -s tests -v
```

Os testes usam dados sintéticos locais e respostas simuladas. Não substituem a validação com arquivos oficiais e a API em produção.

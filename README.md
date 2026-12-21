# Consulta de CNPJs 2.0

Aplicativo Streamlit para consultar situação cadastral individualmente ou em lote, importar CSV/XLSX, exportar Excel e consultar atividades econômicas.

## Executar localmente

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

O limite de entrada é 10.000 CNPJs únicos. A disponibilidade e os limites das APIs externas podem afetar consultas em lote.

## Consulta de CNAE por CNPJ

A consulta usa o endpoint de CNPJ da [BrasilAPI](https://github.com/BrasilAPI/BrasilAPI/blob/main/pages/docs/doc/cnpj.json) e funciona sem PostgreSQL ou SQLite. Exibe códigos e descrições das atividades principal e secundárias retornadas. Atualmente aceita CNPJ numérico de 14 dígitos. A disponibilidade depende da API e descrições ausentes ficam em branco.

## Busca reversa por CNAE

Para Streamlit Community Cloud, use um PostgreSQL externo com os dados abertos da Receita Federal. O app consulta apenas o banco configurado quando o usuário pesquisa. Ele não baixa nem importa a base na inicialização. Sem configuração ou durante uma falha do banco, a busca informa a indisponibilidade e as consultas por CNPJ continuam disponíveis.

### 1. Preparar o banco

1. Provisione um PostgreSQL gerenciado ou próprio com espaço para a base e os índices. Supabase e Neon são exemplos de serviços gerenciados. Confira os limites e preços atuais antes de contratar.
2. Em uma máquina de importação, baixe os arquivos da mesma competência pelo [catálogo oficial de dados do CNPJ](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj). Consulte o [layout oficial](https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf).
3. Separe a tabela CNAE, todos os arquivos de Estabelecimentos e, para mostrar a razão social, todos os arquivos de Empresas. O importador aceita CSV sem cabeçalho em Latin-1, separado por ponto e vírgula, ou ZIP com um arquivo de dados. Extraia os arquivos externos quando necessário.
4. Instale as dependências na máquina de importação e configure a variável `CNPJ_CNAE_IMPORT_DATABASE_URL` com a conexão do usuário autorizado a criar esquemas e tabelas. Use uma conexão direta ou de sessão compatível com COPY no seu provedor.
5. Execute a importação fora do Streamlit. Exemplo para Linux/macOS, ajustando a competência e os caminhos. Inclua todos os arquivos da competência para cobertura nacional.

```bash
python importar_postgres.py --competencia AAAA-MM --cnaes /dados/CNAECSV.zip --estabelecimentos /dados/Estabelecimentos*.zip --empresas /dados/Empresas*.zip
```

No PowerShell, passe os caminhos dos arquivos como argumentos separados. Sem `--empresas`, a busca retorna CNPJ e atividade sem razão social.

O importador lê os arquivos em fluxo, cria um esquema versionado e publica as views em `cnae_live` após a carga. A publicação ocorre na mesma transação da importação. Uma falha desfaz a carga e preserva a versão publicada. A competência fica em `cnae_live.metadados`. Os esquemas antigos permanecem disponíveis até a limpeza pelo operador.

### 2. Configurar o Streamlit Community Cloud

1. Faça o deploy de `app.py` na branch desejada.
2. Em Settings → Secrets, configure a conexão de um usuário de leitura com acesso ao esquema `cnae_live` e suas views. Use a URL fornecida pelo provedor, incluindo os parâmetros de conexão exigidos por ele.

O administrador pode conceder acesso a um papel de leitura já criado pelo provedor após a primeira importação.

```sql
GRANT USAGE ON SCHEMA cnae_live TO leitor_cnae;
GRANT SELECT ON ALL TABLES IN SCHEMA cnae_live TO leitor_cnae;
```

```toml
CNPJ_CNAE_DATABASE_URL = "postgresql://USUARIO:SENHA@HOST:PORTA/BANCO?sslmode=require"
```

3. Salve os Secrets e reinicie o app se necessário. Faça uma busca por código de sete dígitos ou trecho da descrição. A busca inclui atividades principais e secundárias e limita a saída a 200 correspondências.

Não inclua credenciais no Git. Para execução fora do Cloud, a mesma chave pode ser uma variável de ambiente. Veja a [documentação de Secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

### Custos e manutenção

- O armazenamento local do Community Cloud não tem persistência garantida. Não use o disco do app como repositório permanente da base nacional. [Documentação Streamlit](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data)
- O custo do PostgreSQL depende do tamanho das tabelas e índices, processamento, backups, tráfego e retenção de versões. Meça uma carga real antes de contratar. Durante a atualização, reserve espaço para a versão antiga, a nova e os logs de transação.
- Como referência, o plano gratuito do Supabase informa 500 MB de banco e o Pro parte de US$ 25/mês antes de excedentes. Os valores e limites podem mudar. Não foi medido aqui o tamanho da base nacional. [Preços Supabase](https://supabase.com/pricing) · [Custos de banco](https://supabase.com/kb/faqs/platform/database-only-cost)
- Atualize com a nova competência quando a Receita publicar os arquivos. Confira a competência, contagens e buscas após cada carga. Faça backups conforme a política do provedor. Remova versões antigas apenas após verificar que as views publicadas apontam para a versão atual.
- A pesquisa por descrição procura um trecho sem diferenciar acentos e maiúsculas. Uma empresa pode aparecer em mais de uma correspondência. Consultas muito amplas podem atingir o tempo limite de 15 segundos.

### SQLite local opcional

Para desenvolvimento, o importador anterior continua disponível.

```bash
python importar_cnae.py --destino cnpj_cnae.sqlite3 --cnaes CNAECSV.zip --estabelecimentos Estabelecimentos0.zip --empresas Empresas0.zip
```

Inclua todos os arquivos para cobertura completa. O destino deve ser novo. O app lê `cnpj_cnae.sqlite3` no diretório de execução ou o caminho de `CNPJ_CNAE_DB`. A configuração PostgreSQL tem prioridade.

## Testes

```bash
python -m unittest discover -s tests -v
```

Os testes usam dados sintéticos e conexões simuladas. A validação de uma carga nacional e de um PostgreSQL hospedado deve ser feita no ambiente de implantação.

Para testar também a importação e a troca de versão em um PostgreSQL temporário, instale `pgserver` e execute os testes com `CNAE_TESTE_POSTGRES_LOCAL=1` no ambiente. No PowerShell, use `$env:CNAE_TESTE_POSTGRES_LOCAL="1"`. Esse teste cria seu próprio servidor local com dados sintéticos.

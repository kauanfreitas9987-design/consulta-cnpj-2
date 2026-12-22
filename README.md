# Consulta de CNPJs 2.0

Aplicativo pessoal Streamlit para consultar CNPJs individualmente ou em lote, importar CSV/XLSX, exportar Excel, consultar CNAEs de um CNPJ e buscar empresas pelo CNAE principal.

## Executar

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

O lote aceita até 10.000 CNPJs únicos. A velocidade e a disponibilidade dependem das APIs de consulta cadastral. A consulta de CNAEs por CNPJ usa a BrasilAPI e não depende da busca reversa.

## Consulta individual e conferência

Informe um CNPJ na seção **Consulta individual** e clique em **Consultar**. O aplicativo consulta BrasilAPI e OpenCNPJ uma vez cada e exibe razão social, situação e atividades. A conferência identifica dados iguais, divergentes, disponíveis em uma fonte ou ausentes. Falhas e limites de serviço não confirmam inexistência do CNPJ.

A OpenCNPJ retorna uma lista de CNAEs sem identificar a atividade principal no formato observado. O aplicativo compara o conjunto de códigos e as descrições e identifica como **Não informado** o tipo que nenhuma fonte classificou. A classificação principal/secundária vem dos campos específicos da BrasilAPI. A comparação não pressupõe que a primeira posição da lista seja a principal.

O botão **Baixar Excel da consulta** gera as abas Resumo, Atividades e Conferência. O relatório inclui apenas os campos solicitados. A consulta individual aceita CNPJ numérico ou alfanumérico de 14 caracteres, com ou sem a formatação usual. A disponibilidade para formatos novos depende de cada fonte. A entrada em lote mantém o processamento numérico existente.

## Busca por CNAE

A [ApiForDevs](https://apifordevs.com/apis/listagem-de-pessoas-juridicas) documenta `GET https://api.apifordevs.com/api/v1/cnpj` como público e gratuito, com limite de 20 consultas por minuto e 300 por dia. A disponibilidade e os termos podem mudar.

- Digite o código de sete dígitos ou palavras da descrição. Para descrição, o app pesquisa no catálogo local de subclasses do IBGE e permite selecionar um código.
- UF, município e situação cadastral são opcionais. O município usa o **código da Receita Federal**, por exemplo 7107 para São Paulo. O código IBGE é diferente.
- A API filtra somente pelo **CNAE principal**. A busca por atividades secundárias de empresas não é oferecida por esse endpoint.
- Cada clique em Buscar ou Próxima página faz uma consulta. O cursor vem de `data[0].next_cursor`. A competência vem de `data[0].reference_month`. A exportação contém a página exibida.

Na verificação realizada, a API respondeu HTTP 200 com os filtros de UF, município, CNAE e situação. A segunda página com cursor também respondeu 200. A resposta continha `success`, `data[0].results`, `reference_month`, `extracted_at` e `next_cursor`. Foram observados cabeçalhos de cota por minuto. A cota diária não foi informada nos cabeçalhos observados.

## Controle de consultas

O app registra cada tentativa antes de enviá-la. Um arquivo SQLite pequeno compartilha o controle entre sessões e processos que usam o mesmo disco. As janelas são móveis de 60 segundos e 24 horas, com um segundo adicional de margem. Falhas também consomem a reserva. Não há repetição automática. Ao receber HTTP 429, o app pausa conforme Retry-After ou por 24 horas se ele estiver ausente.

Quando o histórico local é novo ou desaparece, a busca aguarda 24 horas desde a criação do registro. Essa espera conservadora evita presumir uma cota diária livre. As demais consultas permanecem disponíveis. A tela atualiza a espera quando o Streamlit executa novamente.

Para iniciar antes desse prazo, a seção **Recuperar histórico de cota** permite confirmar que nenhum cliente usou a API nas últimas 24 horas. Use a opção de histórico vazio somente quando isso for verdadeiro. Depois de cada consulta, baixe o histórico atualizado. Se o Cloud reiniciar, restaure o último arquivo salvo somente se não houve nenhuma consulta posterior à geração do arquivo. Se não puder confirmar o histórico, aguarde o prazo. O arquivo contém horários de chamadas e bloqueios, sem resultados de empresas.

O controle pressupõe **uma única instância** e uso pessoal exclusivo da API. Outros clientes, usuários ou réplicas podem compartilhar a cota do provedor sem aparecer no registro local. A API pode limitar por origem de rede, e o escopo exato não está documentado nesta integração. Não é possível garantir a cota global sem um contador compartilhado por todos os clientes. O app respeita os avisos de limite recebidos e não tenta contorná-los.

## Streamlit Community Cloud

1. Faça o deploy de `app.py` na branch desejada. Não são necessários PostgreSQL, credenciais da ApiForDevs ou importação nacional.
2. O registro de cota usa o diretório temporário local. O [Cloud não garante persistência do disco](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data). Guarde o histórico atualizado no seu dispositivo após cada consulta. Sem uma cópia confiável, a espera de 24 horas recomeça. Reinícios frequentes podem interromper a busca.
3. Em uma instalação local com disco persistente, `CNAE_RATE_LIMIT_DB` pode apontar para um arquivo SQLite em diretório existente e gravável. Não apague o registro para liberar a cota.

O catálogo `cnae_subclasses_ibge.json` é uma fotografia da [API de subclasses do IBGE](https://servicodados.ibge.gov.br/api/v2/cnae/subclasses). Para atualizá-lo manualmente, execute `python atualizar_catalogo_cnae.py` e versione o arquivo atualizado. O app não baixa uma base nacional na inicialização.

## Testes

```bash
python -m unittest discover -s tests -v
```

Os testes simulam respostas da API e verificam filtros, paginação, limites, falhas e a interface Streamlit. A disponibilidade futura dos serviços externos não é garantida.

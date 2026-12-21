"""Acesso ao catálogo nacional hospedado em PostgreSQL."""

from cnae import preparar_busca


class BancoIndisponivel(Exception):
    """A busca está temporariamente indisponível."""


def buscar_postgres(dsn, termo, limite=200):
    consulta, parametros = preparar_busca(termo, limite, postgres=True)
    if consulta is None:
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError:
        raise BancoIndisponivel("Driver PostgreSQL não instalado.") from None
    try:
        with psycopg.connect(dsn, connect_timeout=8, row_factory=dict_row,
                             options="-c statement_timeout=15000") as conexao:
            conexao.execute("SET TRANSACTION READ ONLY")
            return conexao.execute(consulta, parametros).fetchall()
    except psycopg.Error:
        # Não expor a URL de conexão ou detalhes do servidor na interface.
        raise BancoIndisponivel("Banco de busca indisponível.") from None

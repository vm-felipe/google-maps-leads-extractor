# Extrator de Leads do Google Maps para Google Sheets

Script em Python para buscar estabelecimentos no Google Maps (Places API), enriquecer com dados do site (e-mail/WhatsApp) e salvar resultados em uma aba do Google Sheets com controle de duplicidade por `Place ID`.

## O que este projeto faz

- Busca leads por termo (ex.: `psicologos em curitiba`).
- Pagina resultados do Google Maps.
- Evita duplicados comparando `Place ID` com o que ja existe na planilha.
- Consulta detalhes do local: endereco, telefone, site, rating e quantidade de avaliacoes.
- Tenta extrair e-mail e link de WhatsApp do site do lead.
- Salva tudo na planilha Google automaticamente.

## Stack

- Python 3.10+
- [googlemaps](https://pypi.org/project/googlemaps/)
- [gspread](https://pypi.org/project/gspread/)
- [google-auth](https://pypi.org/project/google-auth/)
- [requests](https://pypi.org/project/requests/)
- [beautifulsoup4](https://pypi.org/project/beautifulsoup4/)
- [python-dotenv](https://pypi.org/project/python-dotenv/)

## Estrutura esperada

- `leads_maps_v4.py`
- `requirements.txt`
- `credentials.json` 
- `.env`

## 1) Criar e ativar ambiente virtual

PowerShell (Windows):

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2) Configurar Google Maps Places API (API Key)

1. Acesse: <https://console.cloud.google.com/>
2. Crie um projeto novo (ou use um existente).
3. Ative faturamento no projeto (Google Maps Platform exige billing).
4. Abra `APIs e servicos` > `Biblioteca`.
5. Habilite uma das opcoes (conforme seu plano):
   - `Places API` (Legacy), ou
   - `Places API (New)`
6. Va em `APIs e servicos` > `Credenciais`.
7. Clique em `Criar credenciais` > `Chave de API`.
8. Copie a chave e configure no ambiente em `GOOGLE_MAPS_API_KEY`.
9. (Recomendado) Restrinja a chave:
   - Restricao de API: permitir apenas `Places API`.
   - Restricao de aplicacao: IP do servidor/maquina que executa o script.

Observacao: os nomes exatos dos menus no Google Cloud podem variar ao longo do tempo, mas o fluxo geral e este.

## 3) Configurar Google Sheets (conta de servico + JSON)

Importante: para este script, **nao** e usada "chave de API do Sheets". O acesso e feito por **Service Account** com arquivo JSON.
O mesmo `credentials.json` continua valido na versao atual (nao precisa gerar novas credenciais so por causa da modernizacao da biblioteca).

1. No mesmo projeto do Google Cloud, abra `APIs e servicos` > `Biblioteca`.
2. Habilite:
   - `Google Sheets API`
   - `Google Drive API`
3. Va em `APIs e servicos` > `Credenciais`.
4. Clique em `Criar credenciais` > `Conta de servico`.
5. Finalize a criacao da conta.
6. Entre na conta criada > aba `Chaves` > `Adicionar chave` > `Criar nova chave` > `JSON`.
7. Baixe o arquivo JSON e salve como `credentials.json` na raiz do projeto
   (ou use outro nome e ajuste `SHEETS_CREDENTIALS_FILE`).
8. Abra sua planilha Google e compartilhe com o e-mail da conta de servico
   (ex.: `nome-da-conta@projeto.iam.gserviceaccount.com`) com permissao de `Editor`.

Sem esse compartilhamento, o script nao consegue abrir a planilha.

## 4) Configurar variaveis de ambiente

1. Copie `.env.example` para `.env`.
2. Preencha os valores.

PowerShell:

```powershell
Copy-Item .env.example .env
```

Exemplo de `.env`:

```env
GOOGLE_MAPS_API_KEY=sua_chave_aqui
SHEETS_CREDENTIALS_FILE=credentials.json
SHEET_NAME=nome_da_planilha
WORKSHEET_NAME=nome_da_aba
HTTP_TIMEOUT=8
```

Importante: o script carrega o arquivo `.env` automaticamente na inicializacao.
Se alguma variavel nao estiver no `.env`, ele tenta ler do ambiente do sistema/sessao.

## 5) Executar

```powershell
python .\leads_maps_v4.py
```

O script pedira:

- termo de busca
- quantidade maxima de novos leads

## Colunas criadas na planilha

Quando a aba estiver vazia, o script cria este cabecalho:

1. Nome
2. Endereco
3. Telefone (Maps)
4. Site Real
5. E-mail
6. Instagram
7. Link WhatsApp
8. Rating
9. Qtd Avaliacoes
10. Obs
11. Place ID


## Solucao de problemas

- `GOOGLE_MAPS_API_KEY nao configurada`:
  - Defina a variavel de ambiente no PowerShell ou no sistema operacional.
- Erro ao conectar no Sheets:
  - Confirme se `credentials.json` existe.
  - Confirme se a planilha foi compartilhada com o e-mail da conta de servico.
  - Verifique `SHEET_NAME` e `WORKSHEET_NAME`.
- Sem resultados:
  - Teste outro termo de busca.
  - Verifique se a API Places esta ativa e com billing habilitado.

## Licenca

Este projeto esta sob a licenca MIT. Veja o arquivo `LICENSE` para os detalhes completos.

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

import googlemaps
import gspread
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials


EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?=\s|[\"'<>]|$)")
WHATSAPP_LINK_REGEX = re.compile(r"wa\.me|api\.whatsapp\.com|whatsapp\.com", re.IGNORECASE)
INSTAGRAM_LINK_REGEX = re.compile(r"instagram\.com|instagr\.am", re.IGNORECASE)
NON_DIGITS_REGEX = re.compile(r"\D")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
}


@dataclass(frozen=True)
class Settings:
    maps_api_key: str
    sheets_credentials_file: str
    sheet_name: str
    worksheet_name: str
    http_timeout: int


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def load_settings() -> Settings:
    required_vars = [
        "GOOGLE_MAPS_API_KEY",
        "SHEETS_CREDENTIALS_FILE",
        "SHEET_NAME",
        "WORKSHEET_NAME",
        "HTTP_TIMEOUT",
    ]
    missing = [var for var in required_vars if not os.getenv(var)]
    if missing:
        raise ValueError(
            "Variaveis obrigatorias ausentes no .env/ambiente: "
            + ", ".join(missing)
        )

    return Settings(
        maps_api_key=os.environ["GOOGLE_MAPS_API_KEY"],
        sheets_credentials_file=os.environ["SHEETS_CREDENTIALS_FILE"],
        sheet_name=os.environ["SHEET_NAME"],
        worksheet_name=os.environ["WORKSHEET_NAME"],
        http_timeout=int(os.environ["HTTP_TIMEOUT"]),
    )


def prompt_positive_int(message: str) -> int:
    while True:
        raw = input(message).strip()
        if raw.isdigit() and int(raw) > 0:
            return int(raw)
        logging.warning("Valor invalido. Digite um numero inteiro positivo.")


def conectar_sheets(settings: Settings) -> gspread.Worksheet:
    scopes = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive",
    ]
    try:
        creds = Credentials.from_service_account_file(
            settings.sheets_credentials_file,
            scopes=scopes,
        )
        client = gspread.authorize(creds)
        return client.open(settings.sheet_name).worksheet(settings.worksheet_name)
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"Arquivo de credenciais nao encontrado: {settings.sheets_credentials_file}"
        ) from exc
    except gspread.GSpreadException as exc:
        raise RuntimeError(
            "Falha ao conectar no Google Sheets. "
            "Verifique permissoes da conta de servico e nomes da planilha/aba."
        ) from exc


def carregar_ids_existentes(sheet: gspread.Worksheet) -> set[str]:
    try:
        dados = sheet.get_all_values()
    except gspread.GSpreadException as exc:
        logging.error("Erro ao ler planilha para carregar Place IDs: %s", exc)
        return set()

    if not dados:
        return set()

    cabecalho = dados[0]
    try:
        index_id = cabecalho.index("Place ID")
    except ValueError:
        logging.warning("Coluna 'Place ID' nao encontrada no cabecalho.")
        return set()

    ids = {
        linha[index_id].strip()
        for linha in dados[1:]
        if len(linha) > index_id and linha[index_id].strip()
    }
    return ids


def limpar_telefone(telefone: Optional[str]) -> Optional[str]:
    if not telefone:
        return None
    cleaned = NON_DIGITS_REGEX.sub("", telefone)
    return cleaned or None


def extrair_emails_do_texto(texto: str) -> list[str]:
    emails = EMAIL_REGEX.findall(texto)
    emails_validos = [
        email for email in emails if not email.lower().endswith(("png", "jpg", "jpeg", "gif", "js", "css"))
    ]
    return sorted(set(emails_validos))


def extrair_whatsapp_do_href(href: str) -> Optional[str]:
    numeros = re.findall(r"\d+", href)
    if not numeros:
        return None
    return "".join(numeros)


def buscar_na_pagina(url: str, timeout: int) -> tuple[list[str], Optional[str]]:
    try:
        response = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        logging.debug("Falha ao acessar %s: %s", url, exc)
        return [], None

    soup = BeautifulSoup(response.text, "html.parser")
    texto = soup.get_text(separator=" ")
    emails = extrair_emails_do_texto(texto)

    whatsapp_site = None
    for link in soup.find_all("a", href=True):
        href = link["href"]
        if WHATSAPP_LINK_REGEX.search(href):
            whatsapp_site = extrair_whatsapp_do_href(href)
            if whatsapp_site:
                break

    return emails, whatsapp_site


def normalizar_url(url_base: str) -> str:
    if url_base.startswith(("http://", "https://")):
        return url_base
    return f"http://{url_base}"


def minerar_site_inteligente(url_base: str, timeout: int) -> dict[str, Optional[str]]:
    dados: dict[str, Optional[str]] = {"email": "Nao encontrado", "whatsapp_site": None}
    url_base = normalizar_url(url_base)

    emails, whatsapp = buscar_na_pagina(url_base, timeout)
    if whatsapp:
        dados["whatsapp_site"] = whatsapp

    if not emails:
        url_contato = urljoin(url_base, "/contato")
        emails_contato, whatsapp_contato = buscar_na_pagina(url_contato, timeout)
        if emails_contato:
            emails = emails_contato
        if not whatsapp and whatsapp_contato:
            dados["whatsapp_site"] = whatsapp_contato

    if emails:
        dados["email"] = emails[0]

    return dados


def garantir_cabecalho(sheet: gspread.Worksheet) -> None:
    cabecalho = [
        "Nome",
        "Endereco",
        "Telefone (Maps)",
        "Site Real",
        "E-mail",
        "Instagram",
        "Link WhatsApp",
        "Rating",
        "Qtd Avaliacoes",
        "Obs",
        "Place ID",
    ]
    registros = sheet.get_all_values()
    if not registros:
        sheet.append_row(cabecalho)


def is_whatsapp_url(url: str) -> bool:
    return bool(WHATSAPP_LINK_REGEX.search(url))


def is_instagram_url(url: str) -> bool:
    return bool(INSTAGRAM_LINK_REGEX.search(url))


def main() -> int:
    setup_logging()
    env_path = Path(__file__).with_name(".env")
    load_dotenv(dotenv_path=env_path, encoding="utf-8-sig")

    try:
        settings = load_settings()
    except ValueError as exc:
        logging.error(str(exc))
        return 1

    termo_pesquisa = input("Digite o termo de busca: ").strip()
    if not termo_pesquisa:
        logging.error("Termo de busca vazio.")
        return 1

    qtd_maxima = prompt_positive_int("Quantos NOVOS leads deseja analisar? ")

    try:
        gmaps = googlemaps.Client(key=settings.maps_api_key)
        sheet = conectar_sheets(settings)
    except Exception as exc:
        logging.error("Erro de inicializacao: %s", exc)
        return 1

    try:
        garantir_cabecalho(sheet)
        ids_existentes = carregar_ids_existentes(sheet)
    except gspread.GSpreadException as exc:
        logging.error("Falha ao preparar planilha: %s", exc)
        return 1

    logging.info("Leads ja registrados em memoria: %s", len(ids_existentes))

    logging.info("Buscando por '%s'...", termo_pesquisa)
    try:
        places_result = gmaps.places(query=termo_pesquisa)
    except Exception as exc:
        logging.error("Erro ao buscar no Google Maps: %s", exc)
        return 1

    novos_leads_processados = 0
    token_paginacao = places_result.get("next_page_token")
    resultados = places_result.get("results", [])

    while novos_leads_processados < qtd_maxima:
        if not resultados and token_paginacao:
            logging.info("Carregando proxima pagina do Google...")
            time.sleep(2)
            try:
                places_result = gmaps.places(query=termo_pesquisa, page_token=token_paginacao)
            except Exception as exc:
                logging.warning("Erro ao carregar pagina seguinte: %s", exc)
                break
            resultados = places_result.get("results", [])
            token_paginacao = places_result.get("next_page_token")

        if not resultados:
            logging.info("Fim dos resultados disponiveis no Google.")
            break

        batch_atual = list(resultados)
        resultados = []

        for place in batch_atual:
            if novos_leads_processados >= qtd_maxima:
                break

            place_id = (place.get("place_id") or "").strip()
            nome = (place.get("name") or "Sem nome").strip()

            if not place_id:
                logging.debug("Resultado sem place_id ignorado: %s", nome)
                continue

            if place_id in ids_existentes:
                logging.info("Pulando duplicado: %s", nome)
                continue

            try:
                detalhes = gmaps.place(
                    place_id=place_id,
                    fields=[
                        "formatted_address",
                        "international_phone_number",
                        "website",
                        "rating",
                        "user_ratings_total",
                    ],
                )
                info = detalhes.get("result", {})
            except Exception as exc:
                logging.warning("Erro API ao consultar '%s': %s", nome, exc)
                continue

            raw_website = info.get("website")
            telefone_maps = info.get("international_phone_number")
            endereco = info.get("formatted_address")
            rating = info.get("rating")
            qtd_avaliacoes = info.get("user_ratings_total", 0)

            email_final = "Nao encontrado"
            site_final = raw_website if raw_website else "Nao encontrado"
            instagram_final = "Nao encontrado"
            link_whatsapp_final = "Nao encontrado"
            obs = ""

            processar_site = False
            whatsapp_do_link_site = None

            if raw_website:
                if is_instagram_url(raw_website):
                    instagram_final = raw_website
                    site_final = "Nao encontrado"
                    obs = "Site era Instagram"
                elif is_whatsapp_url(raw_website):
                    obs = "Site era link de WhatsApp"
                    site_final = "Link WhatsApp (Maps)"
                    whatsapp_do_link_site = extrair_whatsapp_do_href(raw_website)
                else:
                    processar_site = True

            if processar_site and raw_website:
                logging.info("Processando site do lead: %s", nome)
                dados_site = minerar_site_inteligente(raw_website, settings.http_timeout)
                email_final = dados_site.get("email") or "Nao encontrado"
                if dados_site.get("whatsapp_site"):
                    whatsapp_do_link_site = dados_site["whatsapp_site"]

            numero_para_link = limpar_telefone(telefone_maps) or whatsapp_do_link_site
            if numero_para_link:
                link_whatsapp_final = f"https://wa.me/{numero_para_link}"
                if not telefone_maps and whatsapp_do_link_site:
                    obs = (obs + " | Zap via Site").strip(" |")

            nova_linha = [
                nome,
                endereco,
                telefone_maps,
                site_final,
                email_final,
                instagram_final,
                link_whatsapp_final,
                rating,
                qtd_avaliacoes,
                obs,
                place_id,
            ]

            try:
                sheet.append_row(nova_linha)
            except gspread.GSpreadException as exc:
                logging.warning("Falha ao salvar lead '%s' na planilha: %s", nome, exc)
                continue

            ids_existentes.add(place_id)
            novos_leads_processados += 1
            logging.info("Salvo com sucesso: %s", nome)

    logging.info("Finalizado. Novos leads extraidos: %s", novos_leads_processados)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

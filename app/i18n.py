import json
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Request
from jinja2 import pass_context

LANGUAGE_COOKIE = "dala_dami_lang"
LANGUAGES = ("kk", "ru")
RU = json.loads((Path(__file__).parent / "locales" / "ru.json").read_text(encoding="utf-8"))
RU_MESSAGES = RU["ui"] | RU["client"] | RU["errors"]


def get_language(request: Request) -> str:
    return "ru" if request.cookies.get(LANGUAGE_COOKIE) == "ru" else "kk"


def translate(language: str, text: str, **values) -> str:
    message = RU_MESSAGES.get(text, text) if language == "ru" else text
    return message.format(**values) if values else message


def catalog_text(value: str, language: str) -> str:
    return RU["catalog"].get(value, value) if language == "ru" else value


@pass_context
def t(context, text: str, **values) -> str:
    return translate(get_language(context["request"]), text, **values)


@pass_context
def localized_catalog(context, value: str) -> str:
    return catalog_text(value, get_language(context["request"]))


def language_link(request: Request, language: str) -> str:
    target = request.url.path
    if request.url.query:
        target += "?" + request.url.query
    return f"/language/{language}?" + urlencode({"next": target})


def client_messages(request: Request) -> dict[str, dict[str, str]]:
    if get_language(request) != "ru":
        return {}
    return {"messages": RU_MESSAGES, "catalog": RU["catalog"]}

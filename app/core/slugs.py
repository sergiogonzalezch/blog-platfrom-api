# re: expresiones regulares; secrets: sufijos aleatorios seguros
import re
import secrets


# "Web Development" -> "web-development"
def slugify(text: str) -> str:
    # minúsculas; todo lo que no sea letra o número se vuelve un guion
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower())
    # quita los guiones que hayan quedado al inicio o al final
    return slug.strip("-")


# "Introducción a FastAPI" -> "introducci-n-a-fastapi-3f9a1c"
def unique_slug(text: str) -> str:
    # el sufijo aleatorio evita el choque cuando dos posts tienen el mismo título
    # la columna es String(200) y el sufijo ocupa 7 ("-" + 6 hex): un título de 200
    # caracteres daría un slug de 207 y el INSERT fallaría con un 500
    base = slugify(text)[:193].rstrip("-")
    return f"{base}-{secrets.token_hex(3)}"

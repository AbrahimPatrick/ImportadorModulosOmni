#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import base64
import csv
import re
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


# ==========================
# Utils
# ==========================

def sanitize_filename(name: str) -> str:
    name = (name or "").strip()
    name = re.sub(r'[<>:"/\\|?*]', '_', name)  # inválidos no Windows
    name = re.sub(r'\s+', ' ', name)
    return name[:150]


def normalize_env_url(env_url: str) -> str:
    env_url = (env_url or "").strip()
    return env_url[:-1] if env_url.endswith("/") else env_url


def basic_auth_b64(user: str, password: str) -> str:
    token = f"{user}:{password}".encode("utf-8")
    return base64.b64encode(token).decode("ascii")


def normalize_header_name(h: str) -> str:
    """
    Normaliza nome de coluna:
    - remove BOM
    - remove aspas duplas e simples nas pontas
    - remove espaços
    - lowercase
    Ex.: ' id_module"' -> 'id_module'
    """
    if h is None:
        return ""
    h = h.replace("\ufeff", "").strip()
    # remove aspas nas pontas repetidamente
    while len(h) >= 2 and ((h[0] == '"' and h[-1] == '"') or (h[0] == "'" and h[-1] == "'")):
        h = h[1:-1].strip()
    # remove aspas soltas no começo/fim (caso venha quebrado tipo id_module")
    h = h.strip('"').strip("'").strip()
    return h.lower()


# ==========================
# CSV
# ==========================

def read_modules_from_csv(csv_path: Path) -> list[dict]:
    modules: list[dict] = []

    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f, delimiter=";", quotechar='"')

        if not reader.fieldnames:
            return []

        # Mapa: nome_normalizado -> nome_original
        header_map = {}
        for original in reader.fieldnames:
            key = normalize_header_name(original)
            if key:
                header_map[key] = original

        id_col = header_map.get("id_module")
        name_col = header_map.get("ds_module")

        if not id_col or not name_col:
            cols = ", ".join(reader.fieldnames)
            raise RuntimeError(
                "CSV sem colunas esperadas. Precisa ter 'id_module' e 'ds_module'. "
                f"Colunas encontradas: {cols}"
            )

        for row in reader:
            raw_id = (row.get(id_col) or "").strip()
            raw_name = (row.get(name_col) or "").strip()

            # id pode vir como texto, então pega o primeiro número
            m = re.search(r"\d+", raw_id)
            if not m:
                continue

            module_id = m.group(0)
            module_name = sanitize_filename(raw_name) or f"module_{module_id}"

            modules.append({"id": module_id, "name": module_name})

    # remove duplicados por ID, mantendo o primeiro
    seen = set()
    out = []
    for m in modules:
        if m["id"] not in seen:
            seen.add(m["id"])
            out.append(m)

    return out


# ==========================
# HTTP
# ==========================

def http_get_to_file(url: str, auth_b64: str, out_file: Path) -> None:
    req = Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Basic {auth_b64}",
            "User-Agent": "python-downloader/1.0",
        },
    )

    out_file.parent.mkdir(parents=True, exist_ok=True)

    try:
        with urlopen(req) as resp, out_file.open("wb") as f:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
    except HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} ao baixar {url}") from e
    except URLError as e:
        raise RuntimeError(f"Erro de rede ao baixar {url}: {e.reason}") from e


# ==========================
# ZIP
# ==========================

def flatten_if_single_root_dir(dest_dir: Path) -> None:
    items = [p for p in dest_dir.iterdir()]
    if len(items) == 1 and items[0].is_dir():
        root = items[0]
        for child in root.iterdir():
            target = dest_dir / child.name
            if target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            shutil.move(str(child), str(dest_dir))
        shutil.rmtree(root)


def extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as z:
        z.extractall(dest_dir)

    flatten_if_single_root_dir(dest_dir)


# ==========================
# Main
# ==========================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lê CSV (id_module + ds_module), baixa package e nomeia usando o nome do módulo."
    )
    parser.add_argument("--csv", required=True, help="Caminho do CSV")
    parser.add_argument(
        "--env-url",
        required=True,
        help="URL base do ambiente. Ex: https://atento-vivovpe-preprod2.plusoftomni.com.br/",
    )
    parser.add_argument("--user", help="Usuário (Basic Auth)")
    parser.add_argument("--password", help="Senha (Basic Auth)")
    parser.add_argument("--auth-b64", help='Opcional: Base64 de "usuario:senha"')
    parser.add_argument("--out", default="downloads", help="Pasta de saída")

    args = parser.parse_args()

    csv_path = Path(args.csv).expanduser().resolve()
    if not csv_path.exists():
        print(f"ERRO: CSV não encontrado: {csv_path}", file=sys.stderr)
        return 1

    env_url = normalize_env_url(args.env_url)

    if args.auth_b64:
        auth_b64 = args.auth_b64.strip()
    else:
        if not args.user or not args.password:
            print("ERRO: informe --auth-b64 OU (--user e --password).", file=sys.stderr)
            return 1
        auth_b64 = basic_auth_b64(args.user, args.password)

    out_dir = Path(args.out).expanduser().resolve()
    modules = read_modules_from_csv(csv_path)

    if not modules:
        print("ERRO: nenhum módulo válido encontrado no CSV.", file=sys.stderr)
        return 1

    print(f"Ambiente: {env_url}")
    print(f"Módulos encontrados: {len(modules)}")
    print(f"Saída: {out_dir}")

    ok = 0
    fail = 0

    for m in modules:
        module_id = m["id"]
        module_name = m["name"]

        url = f"{env_url}/api/studio/modules/{module_id}/package"

        base_name = f"module {module_id} - {module_name}"
        zip_file = out_dir / f"{base_name}.zip"
        extract_dir = out_dir / base_name

        print(f"\n== {base_name} ==")
        print(f"GET {url}")

        try:
            http_get_to_file(url, auth_b64, zip_file)
            extract_zip(zip_file, extract_dir)
            zip_file.unlink(missing_ok=True)
            print(f"OK: extraído em {extract_dir}")
            ok += 1
        except Exception as e:
            print(f"FALHA: {e}", file=sys.stderr)
            if zip_file.exists():
                try:
                    zip_file.unlink()
                except Exception:
                    pass
            fail += 1

    print(f"\nConcluído. OK={ok} | FALHA={fail}")
    return 0 if fail == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())

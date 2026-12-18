import argparse
import csv
import os
import time
from datetime import datetime
import requests

SITE_ID = "MLM"  # Mercado Libre México
BASE_URL = "https://api.mercadolibre.com"

QUERIES = [
    "accesorios mascotas",
    "biberones bebe",
    "balon futbol",
    "freidora de aire",
    "inflables alberca",
]

COMISION_EST = 0.16       # 16%
ENVIO_FULL_EST = 95.0     # Estimado MXN
IMPUESTOS_EST = 0.05      # Estimado retenciones/impuestos sobre venta

CAMPOS_CSV = [
    "fecha_consulta",
    "origen",
    "query",
    "ml_id",
    "titulo",
    "precio_ml",
    "vendidos_estimados",
    "es_full",
    "margen_techo_sin_costo_compra",
    "permalink",
    "estado_consulta",
]


def construir_headers(token: str | None) -> dict:
    headers = {
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AMProductos-Bot/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def buscar_productos(query: str, headers: dict, limit: int = 25, retries: int = 2):
    url = f"{BASE_URL}/sites/{SITE_ID}/search"
    params = {"q": query, "limit": limit}

    for intento in range(retries + 1):
        resp = requests.get(url, params=params, headers=headers, timeout=15)
        if resp.status_code == 429 and intento < retries:
            espera = 2 * (intento + 1)
            print(f"[Aviso] Rate limit (429) en '{query}'. Reintentando en {espera}s...")
            time.sleep(espera)
            continue
        resp.raise_for_status()
        return resp.json().get("results", [])
    return []


def evaluar_candidato(item: dict, query: str, origen: str = "api_ml"):
    precio = float(item.get("price") or 0)
    if precio <= 0:
        return None

    shipping = item.get("shipping") or {}
    logistic_type = str(shipping.get("logistic_type") or "").lower()
    es_full = "SI" if logistic_type == "fulfillment" else "NO"
    vendidos = int(item.get("sold_quantity") or 0)

    cargo_fijo = 25.0 if precio < 299 else 0.0
    comision = precio * COMISION_EST + cargo_fijo
    impuestos = precio * IMPUESTOS_EST

    costo_neto_disponible = precio - comision - ENVIO_FULL_EST - impuestos
    margen_techo = (costo_neto_disponible / precio) * 100 if precio else 0

    return {
        "fecha_consulta": datetime.now().strftime("%Y-%m-%d"),
        "origen": origen,
        "query": query,
        "ml_id": item.get("id", ""),
        "titulo": item.get("title", ""),
        "precio_ml": round(precio, 2),
        "vendidos_estimados": vendidos,
        "es_full": es_full,
        "margen_techo_sin_costo_compra": round(margen_techo, 1),
        "permalink": item.get("permalink", ""),
        "estado_consulta": "OK",
    }


def cargar_seed_manual(seed_path: str):
    filas = []
    with open(seed_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            try:
                precio = float(r.get("precio_ml") or 0)
            except ValueError:
                precio = 0
            vendidos = int(float(r.get("vendidos_estimados") or 0))
            item = {
                "id": r.get("ml_id", ""),
                "title": r.get("titulo", ""),
                "price": precio,
                "sold_quantity": vendidos,
                "shipping": {"logistic_type": "fulfillment" if str(r.get("es_full", "")).upper() == "SI" else ""},
                "permalink": r.get("permalink", ""),
            }
            evaluado = evaluar_candidato(item, r.get("query", "manual"), origen="seed_manual")
            if evaluado:
                evaluado["estado_consulta"] = "SEED_MANUAL"
                filas.append(evaluado)
    return filas


def main():
    parser = argparse.ArgumentParser(description="Cazador de candidatos ML")
    parser.add_argument("--seed", help="CSV opcional con candidatos manuales si la API devuelve 403")
    parser.add_argument("--min-vendidos", type=int, default=20)
    parser.add_argument("--min-margen-techo", type=float, default=45.0)
    args = parser.parse_args()

    token = os.getenv("ML_ACCESS_TOKEN")
    headers = construir_headers(token)

    if not token:
        print("[Aviso] No se detectó ML_ACCESS_TOKEN. Si ML responde 403, configura tu token OAuth.")

    candidatos = []
    bloqueos_403 = 0

    for q in QUERIES:
        try:
            items = buscar_productos(q, headers=headers, limit=25)
            for item in items:
                row = evaluar_candidato(item, q, origen="api_ml")
                if not row:
                    continue
                if row["vendidos_estimados"] >= args.min_vendidos and row["margen_techo_sin_costo_compra"] >= args.min_margen_techo:
                    candidatos.append(row)
            time.sleep(0.6)
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "HTTP"
            if status == 403:
                bloqueos_403 += 1
            print(f"[Error] Consulta '{q}' ({status}): {e}")
        except requests.RequestException as e:
            print(f"[Error] Red en '{q}': {e}")

    if bloqueos_403 == len(QUERIES) and args.seed and os.path.exists(args.seed):
        print(f"[Fallback] API bloqueada (403). Cargando candidatos desde {args.seed}...")
        candidatos.extend(cargar_seed_manual(args.seed))

    candidatos.sort(key=lambda x: x["vendidos_estimados"], reverse=True)

    output_csv = f"candidatos_ml_{datetime.now().strftime('%Y%m%d')}.csv"
    with open(output_csv, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_CSV)
        writer.writeheader()
        writer.writerows(candidatos)

    print(f"Listo: se guardaron {len(candidatos)} candidatos en {output_csv}")


if __name__ == "__main__":
    main()
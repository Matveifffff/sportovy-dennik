# 🏃 Športový denník

Semestrálny projekt z predmetu **Tvorba softvéru v IKT**. Webová aplikácia na evidenciu športových aktivít, prácu s používateľskými účtami, import dát z CSV a prehľadovú analytiku.

## Architektúra a technológie

Projekt je navrhnutý ako trojvrstvová aplikácia s oddeleným klientom, serverom a databázou:

* **Prezentačná vrstva (`Streamlit`)** — používateľské rozhranie (prihlasovanie, formuláre, tabuľky, grafy a administrácia); s dátami komunikuje výhradne cez REST API (HTTP/JSON + token).
* **Biznis vrstva (`FastAPI` + `Pydantic`)** — API endpointy, validácia vstupných a výstupných dát, autentifikácia, kontrola rolí a oprávnení.
* **Dátová vrstva (`DuckDB`)** — lokálna analytická databáza; súbor databázy otvára iba server.
* **Analytika (`SQL` v `DuckDB` / `pandas`)** — agregácie, súhrny a príprava podkladov pre grafy.

## Hlavné funkcie

* Registrácia, prihlásenie a práca s tokenmi a rolami používateľov.
* Vytváranie, zobrazovanie a správa športových záznamov.
* Hromadný import vzorových alebo vlastných dát zo súboru CSV (`data/import_vzor.csv`).
* Štatistiky, agregácie a grafické prehľady aktivít.
* Administrátorské funkcie na správu používateľov a dát.

## Štruktúra projektu

```text
Project/
├── data/
│   └── import_vzor.csv       # Vzorové dáta na testovanie importu
├── klient/
│   └── app.py                # Klient v Streamlit (UI, grafy, volania API)
├── server/
│   ├── __init__.py           # Označenie priečinka server ako balíka
│   ├── api.py                # FastAPI endpointy, import CSV a analytika
│   ├── auth.py               # Autentifikácia, tokeny, roly a skupiny
│   ├── db.py                 # Pripojenie k DuckDB, schéma a hashovanie hesiel
│   └── modely.py             # Pydantic modely požiadaviek a odpovedí
├── .gitignore                # Vylúčenie cache, prostredia a súborov *.duckdb
├── README.md                 # Dokumentácia projektu
└── requirements.txt          # Zoznam závislostí projektu
```

## Spustenie

1. Nainštalujte závislosti:
   ```bash
   python3 -m pip install -r requirements.txt
   ```
2. V prvom termináli spustite backend server (`FastAPI`):
   ```bash
   python3 -m uvicorn server.api:app --reload
   ```
3. V druhom termináli spustite klientsku aplikáciu (`Streamlit`):
   ```bash
   python3 -m streamlit run klient/app.py
   ```
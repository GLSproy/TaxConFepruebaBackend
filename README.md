# Tax Con Fe — Backend, Motor IA y Pipeline de Datos

Backend oficial de **Tax Con Fe** (FastAPI + Supabase `pgvector`/FTS + Cross-Encoder Reranker + `Qwen3-14B` QLoRA en Modal GPU `L4`).

## Requisitos
- Python 3.12
- Cuenta de Modal (para entrenamientos/despliegues GPU)

## Inicio rápido
1. Copia `.env.example` a `.env` y completa las credenciales proporcionadas por el líder de proyecto.
2. Crea entorno virtual e instala dependencias:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

3. Ejecuta las pruebas unitarias antes de abrir un Pull Request:

```bash
pytest -v
```

## Estructura principal
- `backend/`: API FastAPI, servicios RAG/Reranker, Auth0 y migraciones SQL (`backend/db/migrations/`).
- `ai_model_core/`: núcleo PyTorch, wrapper de prompts y tokenizer.
- `tax_engine/`: reglas deterministas y automatizaciones FV 621 / FV 617 / SIRE.
- `data_pipeline/`: scrapers de fuentes oficiales y búsqueda en vivo Gob.pe / SUNAT-SBS.
- `data/datasets/`: datasets `.jsonl` versionados (incluye línea base `train_balanced_v0.5.jsonl`).
- `scripts/`: ingesta, evaluación (`eval_adapter.py`) y mantenimiento.
- `modal_app.py`: despliegue y entrenamiento GPU L4 en Modal.

## Flujo de trabajo en GitHub
- La rama `main` está protegida.
- Crea ramas con los prefijos `feat/carlos-<feature>` o `data/andres-<lote>` y abre Pull Request hacia `main`.
- Toda migración SQL nueva debe seguir la numeración correlativa en `backend/db/migrations/` (`007_*.sql`, etc.).
- Nunca subas archivos `.env`, llaves ni tokens al repositorio.

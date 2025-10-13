# tests/gx_audio_metadata_validation.py
from pathlib import Path
import great_expectations as gx
from great_expectations.exceptions import DataContextError
from great_expectations.checkpoint import SimpleCheckpoint


# ---- Paths ----
ROOT_DIR = Path(__file__).resolve().parents[1]  # taed2-sentiment_analysis/
CSV_PATH = ROOT_DIR / "data" / "processed" / "audio_metadata.csv"
if not CSV_PATH.exists():
    raise FileNotFoundError(f"No encuentro el CSV en {CSV_PATH}")

# ---- Names aligned with file ----
SCRIPT_NAME = "gx_audio_metadata_validation"
DATASOURCE_NAME = "pandas_ds"
ASSET_NAME = "audio_metadata_csv"
SUITE_NAME = f"{SCRIPT_NAME}_suite"

# ---- Context ----
context = gx.get_context(mode="file", project_root_dir=ROOT_DIR)

# ---- Datasource & Asset (reusar si ya existen) ----
try:
    ds = context.sources.add_pandas(name=DATASOURCE_NAME)
except DataContextError:
    # Ya existía: recupéralo del contexto
    ds = context.get_datasource(DATASOURCE_NAME)

# Intenta recuperar el asset; si no existe, créalo
try:
    # Algunas versiones no exponen get_asset; si falla, creamos el asset
    asset = ds.get_asset(ASSET_NAME)  # type: ignore[attr-defined]
except Exception:
    asset = ds.add_csv_asset(name=ASSET_NAME, filepath_or_buffer=str(CSV_PATH))

# Batch request (equivalente al antiguo batch_definition)
batch_request = asset.build_batch_request()

# ---- Suite & Validator (reset suite para evitar reglas viejas) ----

# Borra la suite si ya existe (así no hereda el regex ^\d{2}$ antiguo)
try:
    context.delete_expectation_suite(expectation_suite_name=SUITE_NAME)
except DataContextError:
    pass

# Crea la suite vacía de nuevo
context.add_or_update_expectation_suite(expectation_suite_name=SUITE_NAME)

# Crea el validator usando el NOMBRE de la suite
validator = context.get_validator(
    batch_request=batch_request,
    expectation_suite_name=SUITE_NAME,
)



# ====== EXPECTATIONS ======
required_cols = [
    "filename","modality","vocal_channel","emotion","emotion_code",
    "intensity","intensity_code","statement","statement_code",
    "repetition","actor","actor_code","valid","relative_path",
]
for col in required_cols:
    validator.expect_column_to_exist(col)
    validator.expect_column_values_to_not_be_null(col)

# filename
validator.expect_column_values_to_match_regex("filename", r"^\d{2}(?:-\d{2}){6}\.wav$")
validator.expect_column_values_to_be_unique("filename")

# emotion (texto)
validator.expect_column_values_to_be_in_set(
    "emotion", ["neutral","calm","happy","sad","angry","fearful","disgust","surprised"]
)

# intensity (texto)
validator.expect_column_values_to_be_in_set("intensity", ["normal","strong"])

# statement (texto)
validator.expect_column_values_to_be_in_set(
    "statement", ["Kids are talking by the door","Dogs are sitting by the door"]
)

# --- Códigos NUMÉRICOS (sin cero a la izquierda) ---
# tipos admitidos (según cómo los lea pandas)
num_types = ["int64","int32","int","float64"]

for col in ["emotion_code","intensity_code","statement_code","repetition","actor_code","modality","vocal_channel"]:
    validator.expect_column_values_to_be_in_type_list(col, num_types)

# sets / rangos específicos
validator.expect_column_values_to_be_in_set("emotion_code", list(range(1,9)))   # 1..8
validator.expect_column_values_to_be_in_set("intensity_code", [1,2])
validator.expect_column_values_to_be_in_set("statement_code", [1,2])
validator.expect_column_values_to_be_in_set("repetition", [1,2])
validator.expect_column_values_to_be_between("actor_code", min_value=1, max_value=24)
# si modality y vocal_channel son 1..3 y 1..2 (ajusta si sabes el dominio exacto)
validator.expect_column_values_to_be_in_set("modality", [1,2,3])
validator.expect_column_values_to_be_in_set("vocal_channel", [1,2])

# actor / relative_path (acepta 1 o 2 dígitos)
validator.expect_column_values_to_match_regex("actor", r"^Actor_\d{1,2}$")
validator.expect_column_values_to_match_regex("relative_path", r"^Actor_\d{1,2}/.*\.wav$")

# valid (bool o string)
validator.expect_column_values_to_be_in_set("valid", [True, "True"])

# Guarda la suite
context.add_or_update_expectation_suite(expectation_suite=validator.expectation_suite)

# ---- Ejecuta validación con SimpleCheckpoint (0.18.8) ----
CHECKPOINT_NAME = f"{SCRIPT_NAME}_checkpoint"

# crea o reutiliza el checkpoint
try:
    context.get_checkpoint(CHECKPOINT_NAME)
except DataContextError:
    checkpoint = SimpleCheckpoint(
        name=CHECKPOINT_NAME,
        data_context=context,
        validations=[{
            "batch_request": batch_request,
            "expectation_suite_name": SUITE_NAME,
        }],
        # acciones para almacenar resultados y generar Data Docs
        action_list=[
            {"name": "store_validation_result",
             "action": {"class_name": "StoreValidationResultAction"}},
            {"name": "store_evaluation_params",
             "action": {"class_name": "StoreEvaluationParametersAction"}},
            {"name": "update_data_docs",
             "action": {"class_name": "UpdateDataDocsAction"}},
        ],
    )
    context.add_or_update_checkpoint(checkpoint=checkpoint)

# ejecuta el checkpoint por nombre
context.run_checkpoint(checkpoint_name=CHECKPOINT_NAME, run_name=f"{SCRIPT_NAME}_run")

# ---- Data Docs ----
context.build_data_docs()
for url in context.get_docs_sites_urls():
    print(f"Data Docs: {url['site_name']} -> {url['site_url']}")

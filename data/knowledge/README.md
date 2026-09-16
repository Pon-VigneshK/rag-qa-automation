# Enterprise Knowledge Layer

Each directory here backs one knowledge source the QE agents reason over. Drop
documents in and run the ingestion:

```bash
python training/ingest_knowledge.py --list              # show sources and counts
python training/ingest_knowledge.py --source api_specs  # ingest one source
python training/ingest_knowledge.py                     # ingest everything
```

| Directory | Source key | What belongs here |
|-----------|-----------|-------------------|
| `product_docs/` | `product_docs` | Feature specs, user guides, business rules |
| `api_specs/` | `api_specs` | OpenAPI/Swagger files, endpoint contracts (`.json`, `.yaml`, `.md`) |
| `fhir_docs/` | `fhir_docs` | FHIR resource definitions, profiles, interoperability rules |
| `release_notes/` | `release_notes` | Per-release change logs |
| `architecture_docs/` | `architecture_docs` | Design docs, service boundaries, data flows |
| `historical_bugs/` | `historical_bugs` | Defect write-ups, root causes, regressions caused |
| `requirements/` | `requirements` | Acceptance criteria and requirement statements |

Three more sources live outside this directory because they are read from where
they already exist:

| Source key | Default location | Override with |
|------------|------------------|---------------|
| `test_cases` | `data/test_cases/` | `--dir` |
| `jira_history` | `data/jira_tickets/` | `--dir` |
| `playwright_tests` | `tests/e2e/` | `--dir /path/to/your/e2e/tests` |
| `source_code_index` | `src/` | `--dir /path/to/your/app/src` |

For the two code sources, point `--dir` at the real repository:

```bash
python training/ingest_knowledge.py --source source_code_index --dir ../my-app/src
python training/ingest_knowledge.py --source playwright_tests --dir ../my-app/tests/e2e
```

Dependency and build directories (`node_modules`, `.git`, `dist`, `venv`, …) are
skipped automatically, as are code files over 400 KB.

Supported file types are per source: prose sources read `.md`, `.txt` and `.json`;
API specs also read `.yaml`/`.yml`; code sources read the language extensions.
JSON files are rendered one record per block before chunking.

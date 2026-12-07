# Score import pipeline

```mermaid
flowchart LR
    U[CSV upload or command line] --> A[1. Acquire]
    A --> V[2. Validate]
    V -->|valid rows| C[3. Clean]
    V -->|bad rows| X[(Rejected rows)]
    V -->|wrong columns| F[Run fails, nothing saved]
    C -->|duplicates| X
    C --> P[4. Process: transmute and compute]
    P --> S[5. Store]
    S --> D[(SQLite)]
    S --> R[6. Serve]
    R --> O[Grade report CSV]
    D --> API[REST API]
    API --> W[Pages and statistics]
    API -->|counts per grade| Q[QuickChart]
```

| Stage | File | Input | Output | What can go wrong |
|---|---|---|---|---|
| Acquire | `pipeline/acquire.py` | CSV bytes or a path | Rows with line numbers | `FileReadError`: empty, over 1 MB, or not a CSV |
| Validate | `pipeline/validate.py` | Rows | Valid rows | `SchemaError` stops the run; `RowError` rejects one row |
| Clean | `pipeline/clean.py` | Valid rows | One tidy row per student | A repeated student number is rejected; the first row stays |
| Process | `pipeline/process.py` | Tidy rows and saved scores | Grades for the whole class | Scores are checked again by `Student.set_score()` |
| Store | `pipeline/store.py` | Rows and grades | Database records | Any database error undoes the whole import |
| Serve | `pipeline/serve.py` | Grades | `data/processed/class_N_grades.csv` | A disk error marks the run as failed, but the saved grades stay |

`pipeline/run.py` runs the stages in order. For each one it logs the status
(done, failed or skipped), records in, records out, rejected rows and time. The
log is kept in the `pipeline_runs`, `pipeline_stages` and `rejected_rows` tables.

```
python -m pipeline.run
python -m pipeline.run --class-id 3 --file path/to/scores.csv
python -m pipeline.run --ask
```

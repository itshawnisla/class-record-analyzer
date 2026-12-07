"""Run the six stages in order and log what each one did.

    python -m pipeline.run                     import the sample file
    python -m pipeline.run --class-id 3 --file my_scores.csv
    python -m pipeline.run --ask               type the class and file instead
"""

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from models.errors import AppError
from pipeline.acquire import AcquireStage
from pipeline.base import ImportContext
from pipeline.clean import CleanStage
from pipeline.process import ProcessStage
from pipeline.serve import ServeStage
from pipeline.store import StoreStage
from pipeline.validate import ValidateStage
from services import records, runs

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_FILE = ROOT / "data" / "raw" / "scores_sample.csv"
OUTPUT_FOLDER = ROOT / "data" / "processed"

log = logging.getLogger("pipeline")


def run_stages(stages: list, context: ImportContext) -> tuple:
    """Run stages in order. Returns (stage log, error message or None).

    After a failure the remaining stages are logged as skipped.
    """
    entries = []
    error = None
    for stage in stages:
        entry = {"name": stage.name, "status": "skipped", "records_in": 0,
                 "records_out": 0, "errors": 0, "duration_ms": 0.0, "message": ""}
        entries.append(entry)
        if error:
            continue
        rejected_before = len(context.rejected)
        entry["records_in"] = stage.count(context)
        started = perf_counter()
        try:
            entry["message"] = stage.run(context)
        except AppError as exc:
            entry["status"] = "failed"
            entry["message"] = error = str(exc)
        except Exception:
            # A bug or a disk/database problem: the details stay in the server log.
            log.exception("Stage %s crashed", stage.name)
            entry["status"] = "failed"
            entry["message"] = error = "Something went wrong on the server during this stage."
        else:
            entry["status"] = "done"
            entry["records_out"] = stage.count(context)
        finally:
            entry["duration_ms"] = round((perf_counter() - started) * 1000, 2)
            entry["errors"] = len(context.rejected) - rejected_before
            log.info("%s %s in=%d out=%d errors=%d %s", stage.name, entry["status"],
                     entry["records_in"], entry["records_out"], entry["errors"], entry["message"])
    return entries, error


def import_scores(db, class_id: int, user_id, filename: str, source,
                  output_folder=OUTPUT_FOLDER) -> dict:
    """Build the stages for one class, run them, and save the run log."""
    context = ImportContext(class_id=class_id, filename=filename, source=source,
                            assessments=records.load_assessments(db, class_id))
    stages = [
        AcquireStage(),
        ValidateStage(),
        CleanStage(),
        ProcessStage(records.load_gradebook(db, class_id), records.load_students(db, class_id)),
        StoreStage(db),
        ServeStage(output_folder),
    ]
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entries, error = run_stages(stages, context)
    run_id = runs.save_run(db, class_id, user_id, filename, started_at, error,
                           entries, context.rejected)
    return runs.get_run(db, run_id)


def print_run(run: dict) -> None:
    print(f"\nRun {run['id']}: {run['status']} - {run['filename']}")
    print(f"{'Stage':<10}{'Status':<9}{'In':>5}{'Out':>5}{'Errors':>8}{'ms':>9}  Message")
    for stage in run["stages"]:
        print(f"{stage['name']:<10}{stage['status']:<9}{stage['records_in']:>5}"
              f"{stage['records_out']:>5}{stage['errors']:>8}{stage['duration_ms']:>9.2f}"
              f"  {stage['message']}")
    for row in run["rejected"]:
        print(f"  rejected row {row['row_number']} ({row['student_no'] or 'no number'}): {row['reason']}")


def ask_for_class(db) -> int:
    """Keep asking until the user types the number of a class that exists."""
    known = {row["id"] for row in db.execute("SELECT id FROM classes")}
    while True:
        answer = input("Class id: ").strip()
        if answer.isdecimal() and int(answer) in known:
            return int(answer)
        print("There is no class with that id. Try again.")


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(description="Import a scores CSV into a class.")
    parser.add_argument("--class-id", type=int, default=1)
    parser.add_argument("--file", default=str(SAMPLE_FILE))
    parser.add_argument("--ask", action="store_true", help="type the class id and file path")
    options = parser.parse_args(arguments)

    from scripts.seed import open_seeded_database  # here because seed.py imports this module

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=OUTPUT_FOLDER / "pipeline.log", level=logging.INFO,
                        format="%(asctime)s %(message)s", encoding="utf-8")
    db = open_seeded_database()
    try:
        if options.ask:
            options.class_id = ask_for_class(db)
            options.file = input("CSV file path: ").strip().strip('"')
        records.get_class(db, options.class_id)
        run = import_scores(db, options.class_id, None, Path(options.file).name, options.file)
    except AppError as exc:
        print(f"Error: {exc}")
        return 1
    finally:
        db.close()
    print_run(run)
    return 0 if run["status"] == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())

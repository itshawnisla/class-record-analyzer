# AI slop version

This folder is the "before" side of the comparison. Do not deploy it and do not
import it from the real system.

| File | What it is |
|---|---|
| `dashboard.html` | The unreviewed main screen, with fake numbers and buttons that do nothing |
| `grades.py` | The unreviewed import and grade computation |
| `compare_tests.py` | Runs the same ten checks on both versions |

```
python ai-slop/compare_tests.py
```

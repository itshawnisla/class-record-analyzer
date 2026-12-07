# Reviewer para sa defense

Basahin ito habang nakabukas ang code. Sagutin sa sariling salita, at buksan ang file kapag tinanong.

## Live demo, sunod-sunod

1. Buksan ang live URL ilang minuto bago mag-present, dahil natutulog ang free plan.
2. `/architecture`, tapos `/pipeline`.
3. **Register** bilang instructor. Kailangan ang value ng `INSTRUCTOR_SIGNUP_CODE`.
4. **New class**, tapos **Import** ng `data/raw/scores_wrong_column.csv`. Titigil ito sa Validate.
5. Import ng `data/raw/scores_sample.csv`. 24 ang papasok at 3 ang tatanggihan, may dahilan bawat isa.
6. **Record**: pindutin ang isang student, lagyan ng 99 ang Quiz 1 (error), tapos tamang score (magbabago ang grade).
7. **Statistics** (dito lalabas ang QuickChart), **Export grades**, at pag-delete ng student.
8. Register ng bagong student, tapos **Join class** gamit ang class code.
9. Mag-sign in bilang `student01` at `instructor01`.

## Mga malamang itanong

**Ano ang nangyayari sa row na may maling score?**
Sa `pipeline/validate.py`, nagra-raise ang `parse_score()` ng `RowError`. Sinasalo iyon ng `ValidateStage.run()`, inilalagay ang row sa rejected list, at tuloy ang ibang rows. Makikita ito sa Import tab, sa `/pipeline`, at sa table na `rejected_rows`.

**Paano kung mali ang column?**
`SchemaError` iyon mula sa `check_header()`. Buong run ang hihinto, skipped ang natitirang stages, at walang score na mase-save.

**Nasaan ang inheritance at polymorphism?**
`PipelineStage` ang base class sa `pipeline/base.py`. May sariling `run()` ang anim na stages, pero iisang loop lang sa `run_stages()` ang tumatawag sa lahat. Ganoon din ang `Transmuter`: magkakaiba ang `_convert()` ng `Base50`, `Base60` at `ZeroBased`.

**Nasaan ang recursion, at ano ang base case?**
`CriteriaGroup.compute()` sa `models/grading.py`. Tinatawag nito ang `compute()` ng bawat laman, na puwedeng group din. Base case ang `AssessmentGroup`, dahil scores na ang laman nito. Bagay ang recursion dahil puwedeng may criteria sa loob ng criteria (Midterm, tapos Quizzes).

**Ano ang pagkakaiba ng `_rule` at `__scores`?**
Ang isang underscore ay kasunduan lang na internal ito. Ang dalawa ay pinapalitan ng Python ang pangalan (`_Student__scores`), kaya hindi basta nagagalaw sa labas. Sa `set_score()` lang ito napapalitan, at doon may check.

**Bakit may sariling `round_half_up()`?**
Ang `round(74.5)` sa Python ay 74, dahil sa pinakamalapit na even number ito pumupunta. Babagsak ang estudyanteng dapat pasado.

**Bakit `?` sa SQL?**
Para data lang ang turing ng SQLite sa tinype ng user, hindi bahagi ng command. Iwas SQL injection.

**Paano kung down ang QuickChart?**
May `timeout=6` sa `services/charts.py`. Nagiging `ChartServiceError` ang problema, 503 ang sagot ng API, at table ang makikita sa page. Naka-cache din ang dating charts.

**Bakit fake ang QuickChart sa tests?**
Para gumana ang tests kahit walang internet, at para masubukan ang timeout kahit kailan. Nasa `tests/test_charts.py` ang `patch("services.charts.requests.get")`.

**Paano kung mag-error sa gitna ng pag-save?**
Nasa loob ng `with self._db:` ang `StoreStage`. Isang transaction iyon: kapag may pumalya, babalik ang lahat sa dati.

**Puwede bang makita ng student ang grade ng iba?**
Hindi. Tinitingnan ng `show_student()` sa `routes/api.py` kung sa kanya ang record, at 403 ang sagot kung hindi. Sa server ang check, hindi lang nakatago sa page.

**Ano ang ginagawa ng Flask na hindi kaya ng `python -m http.server`?**
Nagpapatakbo ito ng Python code: routes, database, login at API. Files lang ang ibinibigay ng `http.server`.

**Bakit may virtual environment? Ano ang `pip list` at `pip freeze`?**
Para hiwalay ang modules ng project sa ibang project. Table na madaling basahin ang `pip list`; format na puwedeng gawing `requirements.txt` ang `pip freeze`.

**Bakit 0 ang missing score, pero hindi kasama ang quiz na wala pang kumuha?**
Kung may kumuha na, ibig sabihin ay naibigay na ang quiz at wala kang score. Kung wala pang kumuha, hindi pa ito naibibigay, kaya hindi dapat makababa ng grade. "Partial" ang tawag sa grade na iyon.

## Mga limitasyon na dapat alam ninyo

- Napapalitan ang password kapag naka-sign in, pero walang reset kapag nakalimutan. Wala ring email notice.
- Nawawala ang bagong data kapag nag-restart ang free Render service; sample data lang ang bumabalik.
- Ang point scale sa `models/scale.py` ay dapat ikumpara sa opisyal na table ng registrar.

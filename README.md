# Pandas_datetime_chunk_sorter

Реализация алгоритма лежит в `solution.py`.

Модуль содержит только основной код без тестов, demo-блока и импорта `pytest`.

```python
from solution import iter_datetime_chunks

chunks = list(
    iter_datetime_chunks(
        df,
        by="dt",
        chunk_size=5,
        sort_if_needed=True,
        sort_kind="stable",
    )
)
```

Функция не разделяет строки с одинаковым datetime между разными чанками.
Пустые datetime (`None`/`NaT`) считаются одним общим значением: после сортировки
они попадают в конец dataframe и остаются в одном чанке.

Реализация сделана на pandas-операциях:

- `Series.shift()`, `ne()` и `cumsum()` находят подряд идущие группы одинакового
  datetime;
- `groupby().size()` считает размер каждой группы;
- накопительная сумма размеров групп определяет номер чанка;
- финальная выдача идет через `DataFrame.groupby(..., sort=False)`.

По умолчанию колонка `by` должна быть отсортирована по возрастанию. Для
автоматической сортировки можно передать `sort_if_needed=True`. Алгоритм
сортировки pandas задается параметром `sort_kind`, который напрямую передается
в `sort_values(kind=sort_kind)`.

Примеры допустимых значений `sort_kind`:

- `"quicksort"`
- `"mergesort"`
- `"heapsort"`
- `"stable"`

Для сравнения разных вариантов сортировки можно сохранить CSV-отчет:

```python
from solution import save_sort_kind_report

report = save_sort_kind_report(
    df,
    by="dt",
    chunk_size=5,
    output_path="sort_kind_report.csv",
    sort_kinds=("quicksort", "mergesort", "heapsort", "stable"),
)
```

В отчете к исходным строкам добавляются колонки `sort_kind` и `chunk_id`.

Тесты для финального решения лежат в `test_solution.py`.

## Генерация случайного отчета

Скрипт `generate_random_report.py` генерирует случайный dataframe, выбирает
случайный `chunk_size`, прогоняет решение для разных `sort_kind` и сохраняет
результаты:

```bash
python final/generate_random_report.py --seed 42
```

Чтобы увеличить долю пустых datetime в случайном входе:

```bash
python final/generate_random_report.py --seed 42 --null-probability 0.5
```

По умолчанию файлы сохраняются в `final/generated_reports/`:

- `input_dataframe.csv` - случайный входной dataframe;
- `sort_kind_report.csv` - результат чанкинга для разных алгоритмов сортировки;
- `metadata.json` - параметры запуска.

Документация по алгоритмам сортировки лежит в `SORTING_ALGORITHMS.md`.

## Бенчмарк на 1 млн строк

Замер выполнялся для `iter_datetime_chunks(...)` отдельно от генерации
dataframe и записи файлов.

Параметры входа:

- строк: `1_000_000`;
- уникальных datetime: `10_000`;
- пустых datetime (`NaT`): `49_645`;
- `chunk_size`: `55_479`;
- повторов: `5` на каждый `sort_kind`.

Окружение:

- Python `3.14.5`;
- pandas `2.3.3`;
- numpy `2.4.6`;
- Linux, `16` logical CPU / `8` physical CPU;
- RAM `62.7 GB`.

| sort_kind | wall mean, sec | CPU sec mean | CPU % от 1 ядра | peak RSS, MB | RSS increase, MB | chunks |
|---|---:|---:|---:|---:|---:|---:|
| quicksort | 0.1242 | 0.124 | 99.84% | 214.61 | 67.40 | 18 |
| mergesort | 0.1296 | 0.128 | 98.74% | 214.70 | 68.56 | 18 |
| heapsort | 0.1113 | 0.110 | 98.84% | 214.71 | 68.54 | 18 |
| stable | 0.1197 | 0.122 | 101.83% | 214.71 | 68.54 | 18 |

Все `NaT`-значения попали в один чанк для каждого алгоритма сортировки.


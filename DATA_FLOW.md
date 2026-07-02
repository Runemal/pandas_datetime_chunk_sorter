# Цепочка движения данных

Документ описывает, как данные проходят через функции из `solution.py`.
Основная идея решения: сначала pandas-операциями найти подряд идущие группы
одинаковых datetime, затем назначить этим группам номера чанков и вернуть
соответствующие части dataframe. Пустые datetime (`None`/`NaT`) считаются одной
общей группой.

## `iter_datetime_chunks`

Сигнатура:

```python
iter_datetime_chunks(
    df,
    by,
    chunk_size,
    sort_if_needed=False,
    sort_kind="mergesort",
)
```

Функция возвращает итератор чанков `pd.DataFrame`.

### Шаг 1. Проверка размера чанка

```python
if chunk_size <= 0:
    raise ValueError(...)
```

На входе `chunk_size` должен быть положительным числом. Если передать `0` или
отрицательное значение, функция останавливается до любых операций с dataframe.

### Шаг 2. Получение datetime-серии

```python
series = df[by] if isinstance(by, str) else by
```

`by` может быть:

- строкой с именем колонки, например `"dt"`;
- готовой `pd.Series`.

В обоих случаях дальше функция работает с переменной `series`.

### Шаг 3. Проверка совместимости `series` и `df`

```python
if len(series) != len(df):
    raise ValueError(...)
if not series.index.equals(df.index):
    raise ValueError(...)
```

Серия должна иметь такую же длину и такой же индекс, как исходный dataframe.
Это важно, потому что позже рассчитанные номера чанков будут мапиться обратно
на строки `df`.

### Шаг 4. Пустой dataframe

```python
if len(df) == 0:
    return
```

Если строк нет, функция ничего не возвращает. Так как функция содержит `yield`,
`return` просто завершает генератор.

### Шаг 5. Проверка сортировки

```python
if not series.is_monotonic_increasing:
    ...
```

Алгоритм строит чанки как непрерывные группы строк. Для этого одинаковые
datetime должны идти рядом, а сама колонка должна быть отсортирована.

В коде используется не прямой `series.is_monotonic_increasing`, а функция
`is_sorted_with_missing_last(series)`. Причина: pandas считает серию с `NaT`
не монотонной, даже если все пустые значения уже стоят в конце. Для нашей
задачи такой порядок допустим.

Если `series` не отсортирована и `sort_if_needed=False`, функция выбрасывает
ошибку.

Если `series` не отсортирована и `sort_if_needed=True`, dataframe сортируется:

```python
df = df.sort_values(by, kind=sort_kind)
series = df[by]
```

`sort_kind` напрямую передается в pandas `sort_values`. Например:

- `"quicksort"`
- `"mergesort"`
- `"heapsort"`
- `"stable"`

После сортировки `series` берется заново из уже отсортированного `df`, чтобы
индексы и порядок строк совпадали.

`sort_values` по умолчанию оставляет пустые значения в конце. Поэтому после
сортировки все `NaT` оказываются рядом и могут быть обработаны как одна группа.

### Шаг 6. Быстрый возврат маленького dataframe

```python
if len(df) <= chunk_size:
    yield df
    return
```

Если весь dataframe помещается в один чанк, дальнейшие вычисления не нужны.
Функция возвращает весь `df` одним куском.

Важно: эта проверка стоит после возможной сортировки. Поэтому при
`sort_if_needed=True` даже маленький неотсортированный dataframe сначала будет
отсортирован выбранным `sort_kind`.

### Шаг 7. Нумерация групп одинакового datetime

```python
group_id = build_group_id(series)
```

Внутри `build_group_id` pandas делает несколько операций:

1. `series.shift()` сдвигает значения на одну строку вниз.
2. `series.ne(...)` сравнивает каждое значение с предыдущим.
3. `series.isna() & previous.isna()` находит соседние пустые значения.
4. Соседние пустые значения исключаются из мест изменения группы.
5. `cumsum()` превращает места изменений в номера групп.

Пример:

```text
series:
0   2023-01-01 00:00:01
1   2023-01-01 00:00:01
2   2023-01-01 00:00:02
3   2023-01-01 00:00:02
4   2023-01-01 00:00:02
5   2023-01-01 00:00:03
```

После `series.ne(series.shift())`:

```text
0     True
1    False
2     True
3    False
4    False
5     True
```

После `cumsum()`:

```text
0    1
1    1
2    2
3    2
4    2
5    3
```

Теперь каждая подряд идущая группа одинакового datetime имеет свой `group_id`.

Для пустых значений:

```text
series:
0   2023-01-01 00:00:01
1                   NaT
2                   NaT
```

Обычное `series.ne(series.shift())` считало бы строки `1` и `2` разными,
потому что `NaT != NaT`. `build_group_id` исправляет это и дает:

```text
0    1
1    2
2    2
```

То есть соседние `NaT` остаются одной группой.

### Шаг 8. Размеры групп

```python
group_sizes = group_id.groupby(group_id, sort=False).size()
```

`group_sizes` хранит, сколько строк в каждой группе.

Для примера выше:

```text
group_id  size
1         2
2         3
3         1
```

`sort=False` сохраняет порядок появления групп в dataframe.

### Шаг 9. Сколько строк было перед каждой группой

```python
rows_before_group = group_sizes.cumsum().shift(fill_value=0)
```

Сначала `group_sizes.cumsum()` считает накопленное количество строк:

```text
group_id  cumulative_rows
1         2
2         5
3         6
```

Затем `shift(fill_value=0)` сдвигает эти значения вниз:

```text
group_id  rows_before_group
1         0
2         2
3         5
```

Получается количество строк, которое уже было обработано до начала каждой
группы.

### Шаг 10. Номер чанка для каждой группы

```python
chunk_id_by_group = rows_before_group // chunk_size
```

Целочисленное деление показывает, в какой чанк попадает группа.

Например, при `chunk_size=3`:

```text
group_id  rows_before_group  chunk_id
1         0                  0
2         2                  0
3         5                  1
```

Группы `1` и `2` попадают в чанк `0`. Это дает первый чанк размера `5`: группа
с datetime `00:00:02` не разрывается, хотя из-за нее размер чанка превышает
`chunk_size`.

### Шаг 11. Номер чанка для каждой строки

```python
chunk_id_by_row = group_id.map(chunk_id_by_group)
```

`group_id` есть у каждой строки. `chunk_id_by_group` есть у каждой группы.
`map` переносит номер чанка с группы на каждую строку.

Для примера при `chunk_size=3`:

```text
row  group_id  chunk_id
0    1         0
1    1         0
2    2         0
3    2         0
4    2         0
5    3         1
```

### Шаг 12. Возврат чанков

```python
for _, chunk in df.groupby(chunk_id_by_row, sort=False):
    yield chunk
```

Финальный `groupby` группирует строки dataframe по рассчитанному номеру чанка.
Каждая группа dataframe возвращается наружу через `yield`.

На этом этапе данные идут наружу так:

```text
chunk_id=0 -> строки 0..4
chunk_id=1 -> строка 5
```

## `build_sort_kind_report`

Сигнатура:

```python
build_sort_kind_report(
    df,
    by,
    chunk_size,
    sort_kinds=DEFAULT_SORT_KINDS,
)
```

Функция строит общий dataframe-отчет, где один и тот же входной dataframe
прогоняется через разные варианты `sort_values(kind=...)`.

### Шаг 1. Подготовка контейнера

```python
reports = []
```

В список будут складываться части отчета. Каждая часть соответствует одному
чанку при одном варианте `sort_kind`.

### Шаг 2. Перебор алгоритмов сортировки

```python
for sort_kind in sort_kinds:
    ...
```

Например, если `sort_kinds=("mergesort", "stable")`, функция выполнит весь
чанкинг два раза:

1. с `sort_kind="mergesort"`;
2. с `sort_kind="stable"`.

### Шаг 3. Получение чанков для одного `sort_kind`

```python
chunks = iter_datetime_chunks(
    df,
    by=by,
    chunk_size=chunk_size,
    sort_if_needed=True,
    sort_kind=sort_kind,
)
```

Здесь всегда используется `sort_if_needed=True`, потому что цель отчета -
сравнить поведение pandas-сортировки. Если вход не отсортирован, он будет
отсортирован выбранным `kind`.

### Шаг 4. Нумерация чанков

```python
for chunk_id, chunk in enumerate(chunks):
    ...
```

`enumerate` добавляет порядковый номер чанка:

```text
0, 1, 2, ...
```

Этот номер будет сохранен в отчете как `chunk_id`.

### Шаг 5. Копия чанка для отчета

```python
report_chunk = chunk.copy()
```

Копия нужна, потому что дальше к данным добавляются служебные колонки. Исходный
`chunk` и исходный `df` не изменяются.

### Шаг 6. Добавление служебных колонок

```python
report_chunk.insert(0, "sort_kind", sort_kind)
report_chunk.insert(1, "chunk_id", chunk_id)
```

К каждой строке чанка добавляются:

- `sort_kind`: каким алгоритмом pandas сортировал данные;
- `chunk_id`: в какой чанк попала строка.

### Шаг 7. Накопление частей отчета

```python
reports.append(report_chunk)
```

Каждый размеченный чанк добавляется в список. После всех сортировок список
может содержать много dataframe-кусочков.

### Шаг 8. Пустой результат

```python
if not reports:
    return pd.DataFrame()
```

Если вход пустой или список `sort_kinds` пустой, возвращается пустой dataframe.

### Шаг 9. Склейка отчета

```python
return pd.concat(reports)
```

Все размеченные чанки объединяются в один dataframe. Индекс исходных строк
сохраняется, чтобы можно было увидеть, откуда пришла каждая строка.

## `save_sort_kind_report`

Сигнатура:

```python
save_sort_kind_report(
    df,
    by,
    chunk_size,
    output_path,
    sort_kinds=DEFAULT_SORT_KINDS,
)
```

Функция строит отчет через `build_sort_kind_report`, сохраняет его в CSV и
возвращает тот же отчет как `pd.DataFrame`.

### Шаг 1. Построение отчета

```python
report = build_sort_kind_report(
    df=df,
    by=by,
    chunk_size=chunk_size,
    sort_kinds=sort_kinds,
)
```

Вся логика сравнения сортировок находится в `build_sort_kind_report`. На этом
шаге получается dataframe с исходными колонками плюс `sort_kind` и `chunk_id`.

### Шаг 2. Подготовка пути

```python
path = Path(output_path)
path.parent.mkdir(parents=True, exist_ok=True)
```

`output_path` приводится к объекту `Path`.

Если родительской папки нет, она создается. Например, путь
`"reports/sort_kind_report.csv"` автоматически создаст папку `reports`.

### Шаг 3. Сохранение CSV

```python
report.to_csv(path, index=True, index_label="source_index")
```

Отчет сохраняется в CSV.

Индекс сохраняется как колонка `source_index`, чтобы было видно, какой индекс
был у строки в исходном dataframe или после сортировки pandas.

### Шаг 4. Возврат отчета

```python
return report
```

Функция возвращает тот же dataframe, который был сохранен. Это позволяет сразу
посмотреть результат в коде, не читая CSV обратно с диска.

## Общая схема

```text
исходный df
    |
    v
выбор series по by
    |
    v
проверка сортировки
    |
    +-- если надо: df.sort_values(by, kind=sort_kind)
    |
    v
series.shift() -> сравнение с предыдущей строкой -> cumsum()
    |
    v
group_id для каждой строки
    |
    v
groupby(group_id).size()
    |
    v
chunk_id для каждой группы
    |
    v
map: group_id строки -> chunk_id строки
    |
    v
df.groupby(chunk_id_by_row)
    |
    v
чанки dataframe
```

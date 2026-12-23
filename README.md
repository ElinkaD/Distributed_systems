# Distributed Information Dissemination Lab

Лабораторный проект по дисциплине «Распределённые системы».

Воспроизводимый лабораторный стенд для сравнения шести способов распространения одного обновления в кластере логических узлов с задержками, потерями и отказами. Модель запускается в одном процессе Python и не требует Docker или внешних сервисов.

[Скачать отчёт в Word](docs/Отчёт%20по%20распределённым%20системам%20—%20Дусаева%20Элина.docx)

## Архитектура

`Simulation` создаёт независимые `Node`, начальный сценарий `FaultInjector`, сеть `Network` и выбранный протокол. Каждый узел хранит собственный набор известных сообщений и статический список адресов. Протоколы используют только локальное состояние и `Network.send`; `MetricsCollector` наблюдает доставки, не влияя на решения узлов. `ExperimentRunner` перебирает сценарии с одним изменяемым параметром, а `analytics.py` и Streamlit читают сохранённые CSV.

Сеть моделирует очередь и исходящий канал каждого узла. Логическая отправка занимает канал на `8 × размер_пакета / скорость`; затем сеть реплицирует копии адресатам и независимо выбирает задержку и потерю каждой копии. Размер пакета включает 64 байта модельного заголовка. Отказавший узел не отправляет и не обрабатывает сообщения.

| Алгоритм | Механизм |
| --- | --- |
| Unicast | Одна отдельная отправка каждому адресату |
| Multicast | Одна отправка каждой группе заданного размера |
| Broadcast | Одна логическая отправка всему кластеру |
| Gossip Push | Периодическая отправка данных от информированных узлов |
| Gossip Pull | Периодический запрос от узлов без данных и ответ с данными |
| Gossip Push-Pull | Информированный инициатор отправляет данные; неинформированный запрашивает их |

## Установка

Нужен Python 3.12. Команды выполняются из корня репозитория.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

**macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

Локальные тесты выполнены на Python 3.12.16 и 3.13.3 в Windows 11. GitHub Actions настроен на проверку Python 3.12 на Windows и macOS.

## Запуск

```bash
python -m dissemination.cli run --config configs/base.yaml --algorithm gossip_push_pull --seed 42
python -m dissemination.cli experiments --config configs/smoke.yaml --output results/smoke
python scripts/benchmark.py
python -m dissemination.cli experiments --config configs/full.yaml --output results/full --workers 6
python scripts/record_environment.py results/full
python -m dissemination.analytics --results results/full
python scripts/verify_results.py results/full
streamlit run app/streamlit_app.py
pytest -q
ruff check .
ruff format --check .
```

Все параметры одиночного запуска задаются в YAML. `configs/full.yaml` задаёт E1–E5 и 30 повторений; E4–E5 запускают только Gossip-варианты. Полная серия содержит 3600 запусков и может выполняться десятки минут. `--workers` ускоряет расчёт независимых запусков и не меняет их seed. Для запуска с другим набором параметров скопируйте YAML и измените значения.

`results/<suite>/config.yaml` хранит конфигурацию, `environment.yaml` — версии локального окружения, `runs.csv` — метрики и seed каждого запуска, `coverage.csv` — покрытие с шагом 50 мс, `node_load.csv` — число отправок каждого узла, `timeouts.csv` — признаки недостигнутых порогов, `aggregates.csv` — медианы, квартили и доли успеха, `plots/` — графики. `results/benchmark.csv` содержит реальные замеры скорости модели. Полные сетевые события не сохраняются.

## Структура

- `src/dissemination/model.py`, `network.py`, `simulation.py`, `faults.py`, `metrics.py` — ядро.
- `src/dissemination/protocols/` — шесть алгоритмов.
- `src/dissemination/experiments/` — серии экспериментов и CSV.
- `src/dissemination/analytics.py` — агрегация и девять графиков.
- `app/` — Streamlit-интерфейс.
- `configs/`, `tests/`, `results/`, `docs/` — параметры, проверки, данные и отчёты.

## Границы модели

Список адресов известен узлам заранее, но отказы и глобальное покрытие им неизвестны. Топология полносвязная; внутренние сетевые каналы и конкуренция за них не моделируются. Multicast/Broadcast предполагают репликацию внутри сети: исходящий канал источника занят один раз на группу/кластер, а число копий учитывается отдельно. Поэтому модельные байты не следует трактовать как фактический трафик Ethernet или IP-сети. Основные сценарии используют начальные `crash-stop` отказы; детектор отказов, восстановление, коррелированные потери и повторные прямые рассылки не входят в реализованную модель. Горизонт наблюдения одинаков для алгоритмов, Gossip продолжает работать до конца без глобального условия остановки.

Подробные определения: [методология](docs/methodology.md), [результаты](docs/research.md), [сценарий защиты](docs/defense.md).

## Источники

- [Demers et al., *Epidemic Algorithms for Replicated Database Maintenance*, 1987](https://www.cis.upenn.edu/~bcpierce/courses/dd/papers/demers-epidemic.pdf).
- [Van Renesse et al., *A Gossip-Style Failure Detection Service*, 1998](https://ecommons.cornell.edu/entities/publication/2d0056ba-4eba-4fa3-ac99-cb128383fb20).
- [Karp et al., *Randomized Rumor Spreading*, 2000](https://disco.ethz.ch/courses/ws0304/seminar/papers/randomized_rumor.pdf).
- [Das et al., *SWIM*, 2002](https://www.cs.cornell.edu/projects/Quicksilver/public_pdfs/SWIM.pdf).
- [FoundationDB, *Simulation and Testing*](https://apple.github.io/foundationdb/testing.html).
- [HashiCorp memberlist](https://github.com/hashicorp/memberlist).
- [Официальная документация SimPy](https://simpy.readthedocs.io/en/stable/).

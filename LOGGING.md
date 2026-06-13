# Логирование добавлено в DroidDash

## Что было сделано

### 1. Создан модуль логирования (`logger.py`)
- Централизованная настройка логирования
- Вывод в консоль (stdout) + файл `logs/app.log`
- Формат: `timestamp | level | logger_name | message`
- Отдельные логгеры для каждого модуля

### 2. Добавлено логирование во все модули

**main.py** (DroidDash):
- Старт/остановка сервера
- Информация о загруженных скриптах
- Все HTTP запросы (GET/POST/DELETE)
- Ошибки API

**scheduler.py** (Scheduler):
- Создание/удаление расписаний
- Срабатывание задач по расписанию
- Поиск свободных устройств
- Время следующего запуска

**jobs.py** (Jobs):
- Создание задач
- Запуск/завершение процессов
- Exit code и количество строк вывода
- Терминация/kill процессов

**devices.py** (Devices):
- Количество найденных ADB устройств
- Статус устройств (online/offline)
- Ошибки ADB

**config.py** (Config):
- Загрузка скриптов из .env
- Предупреждение, если скрипты не найдены

### 3. Дополнительные файлы
- `run.py` - удобный запуск с параметрами
- `README.md` - документация проекта
- `env.example` - пример конфигурации

## Как запустить

```bash
# Создать .env файл (по примеру env.example)
# Добавить скрипты: SCRIPT_name=path

# Запуск
python run.py

# Или с параметрами
python run.py --host 0.0.0.0 --port 9000
```

## Примеры логов

```
2026-06-12 20:45:30 | INFO     | DroidDash           | ============================================================
2026-06-12 20:45:30 | INFO     | DroidDash           | DroidDash starting...
2026-06-12 20:45:30 | INFO     | Config              | Loaded 3 scripts from .env: ['test', 'benchmark', 'health']
2026-06-12 20:45:30 | INFO     | DroidDash           | Loaded scripts: ['test', 'benchmark', 'health']
2026-06-12 20:45:30 | INFO     | Scheduler           | Loading 2 saved schedules
2026-06-12 20:45:30 | INFO     | Scheduler           | Restoring schedule abc-123: script='test'
2026-06-12 20:45:30 | INFO     | Scheduler           | Scheduling next run for 'test' in 87.3s (at 20:47:57)
2026-06-12 20:45:30 | INFO     | DroidDash           | Scheduler started
2026-06-12 20:45:30 | INFO     | DroidDash           | ============================================================
2026-06-12 20:45:35 | INFO     | DroidDash           | GET /devices: found 2 devices
2026-06-12 20:45:40 | INFO     | DroidDash           | POST /jobs: created job xyz-789 for script 'test' on devices ['emulator-5554']
2026-06-12 20:45:40 | INFO     | Jobs                | Created job xyz-789 for script 'test' on 1 device(s)
2026-06-12 20:45:40 | INFO     | Jobs                | Job xyz-789: starting script 'test' on devices ['emulator-5554']
2026-06-12 20:45:45 | INFO     | Jobs                | Job xyz-789: finished with exit code 0 (142 lines)
2026-06-12 20:47:57 | INFO     | Scheduler           | Schedule abc-123 fired for script 'test'
2026-06-12 20:47:57 | INFO     | Scheduler           | Found 1 free devices: {'emulator-5554'}
```

## Почему молчал

До этого сервер запускался **без логов**:
- Не было видно, на каком порту слушает (по умолчанию :8000)
- Не было видно, какие скрипты загружены
- Не было видно HTTP запросы
- Не было видно работу scheduler

Теперь все видно!

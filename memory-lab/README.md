# Учебный стенд защиты областей памяти

Стенд моделирует обращение виртуальной машины к зарезервированной области памяти. Перед записью сервис проверяет право инициатора и весь диапазон. Аудит сохраняет результат, Prometheus собирает показатели, Grafana отображает временные ряды.

## Запуск в Windows

Открой Docker Desktop и дождись **Engine running**. Открой PowerShell в папке проекта, где лежат `Dockerfile` и каталоги `prototype` и `deploy`. Выполни эту команду.

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\deploy\lab.ps1 start
```

При первом запуске скрипт загружает [k3d v5.9.0 для Windows x64](https://github.com/k3d-io/k3d/releases/tag/v5.9.0) и проверяет SHA-256. Затем он собирает образ, создаёт или запускает кластер `memory-lab` и ждёт готовности сервисов. Скачивание образов при первом запуске занимает несколько минут. `kubectl` доступен в составе Docker Desktop. Параметр `-ExecutionPolicy` применяется к запускаемому процессу PowerShell.

## Проверка работы

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\deploy\lab.ps1 check
```

Проверка показывает статус шести Pod, доступность источника `memory-guard` в Prometheus и состояние Grafana. При успехе появляются статусы `1/1 Running` и итоговая строка `OK`.

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\deploy\lab.ps1 test
```

Команда выполняет разрешённую запись, проверяет отказ при выходе за границу и отказ при обращении к чужой области. Для каждого ответа она находит событие в аудите по `request_id`. Ожидаемые коды HTTP — `200`, `403`, `403`. Затем `deploy/verify-memory.py` в контейнере памяти сравнивает байты в отдельном экземпляре модели. При разрешённой записи меняются два байта в `vm1.exchange`, при каждом отказе все три области остаются прежними.

## Команды kubectl в новом окне PowerShell

После запуска стенда открой PowerShell в корне проекта и выбери файл доступа к кластеру. Эта настройка действует в текущем окне PowerShell.

```powershell
$env:KUBECONFIG = (Resolve-Path '.local/kubeconfig.yaml').Path
kubectl get nodes
kubectl -n memory-lab get pods
```

## Интерфейсы мониторинга

В PowerShell с выбранным файлом доступа запусти временный проброс порта. Если используешь новое окно, сначала повтори настройку `KUBECONFIG` из предыдущего раздела. Закрыть проброс можно сочетанием `Ctrl+C` в этом окне.

| Интерфейс | Команда | Адрес |
| --- | --- | --- |
| Prometheus | `kubectl -n memory-lab port-forward service/prometheus 9090:9090` | <http://127.0.0.1:9090/targets> |
| Grafana | `kubectl -n memory-lab port-forward service/grafana 3000:3000` | <http://127.0.0.1:3000/> |

В Grafana имя пользователя `admin`, пароль создаётся при первом развёртывании. Следующие команды выводят его в локальном PowerShell.

```powershell
$encoded = kubectl -n memory-lab get secret lab-credentials -o 'jsonpath={.data.grafana-password}'
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
```

В разделе **Dashboards** открой витрину **«Контроль записи в области памяти»**. Если её ещё нет, выбери **New → Import dashboard** и загрузи `deploy/grafana-dashboard.json`. Нажми **Import**. Чтобы увидеть ступени на графиках, повтори команду `test` несколько раз с паузами дольше пятисекундного интервала опроса Prometheus. На панели результатов показаны накопленные значения за время работы сервиса защиты.

## Файлы проекта

- `prototype/` — четыре прикладных сервиса на Python и общие модули.
- `deploy/lab.ps1` — команды запуска и проверки стенда.
- `deploy/verify-memory.py` — побайтовая проверка модели памяти.
- `deploy/grafana-dashboard.json` — четыре панели мониторинга для Grafana.
- `deploy/deploy.ps1` — сборка образа и развёртывание компонентов.
- `deploy/*.yaml`, `deploy/*.yml` — параметры кластера, конфигурации сервисов и политики сети.
- `Dockerfile` и `.dockerignore` — инструкция и контекст сборки образа.

Для публикации исходников используй каталоги `prototype/` и `deploy/` и файлы `Dockerfile`, `.dockerignore`, `.gitignore`, `README.md` в корне репозитория. Каталог `.local/` предназначен для локального инструмента запуска и файла доступа к кластеру. Пароль Grafana и служебные ключи хранятся в Kubernetes Secret на твоём стенде.

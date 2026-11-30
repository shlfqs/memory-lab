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

Команда также выполняет запись в своей тестовой области, проверяет отказ при выходе за границы и отказ при обращении к чужой области. Для каждого ответа она находит событие в журнале аудита по идентификатору запроса. Ожидаемые коды HTTP — `200`, `403`, `403`.

## Интерфейсы мониторинга

В отдельном PowerShell, открытом в папке проекта, запусти временный проброс порта. Закрыть проброс можно сочетанием `Ctrl+C` в этом окне.

| Интерфейс | Команда | Адрес |
| --- | --- | --- |
| Prometheus | `kubectl --kubeconfig .local/kubeconfig.yaml -n memory-lab port-forward service/prometheus 9090:9090` | <http://127.0.0.1:9090/targets> |
| Grafana | `kubectl --kubeconfig .local/kubeconfig.yaml -n memory-lab port-forward service/grafana 3000:3000` | <http://127.0.0.1:3000/> |

В Grafana имя пользователя `admin`, пароль создаётся при первом развёртывании. Следующие команды выводят его в локальном PowerShell.

```powershell
$encoded = kubectl --kubeconfig .local/kubeconfig.yaml -n memory-lab get secret lab-credentials -o 'jsonpath={.data.grafana-password}'
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
```

## Файлы проекта

- `prototype/` — четыре прикладных сервиса на Python и общие модули.
- `deploy/lab.ps1` — команды запуска и проверки стенда.
- `deploy/deploy.ps1` — сборка образа и развёртывание компонентов.
- `deploy/*.yaml`, `deploy/*.yml` — параметры кластера, конфигурации сервисов и политики сети.
- `Dockerfile` и `.dockerignore` — инструкция и контекст сборки образа.

Для публикации исходников используй каталоги `prototype/` и `deploy/` и файлы `Dockerfile`, `.dockerignore`, `.gitignore`, `README.md` в корне репозитория. Каталог `.local/` предназначен для локального инструмента запуска и файла доступа к кластеру. Пароль Grafana и служебные ключи хранятся в Kubernetes Secret на твоём стенде.

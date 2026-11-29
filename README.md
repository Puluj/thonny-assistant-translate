# thonny-assistant-translate

[English](#english) | [Українська](#українська)

---

## English

`thonny-assistant-translate` (`v0.1.0`) is a plugin for **Thonny IDE 5.0.1** that translates Assistant diagnostics into Ukrainian (or a configured target language) while preserving RST formatting and code blocks.

### 1. Quick Start: Portable Windows Version

1. Download the portable archive (`thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0.zip`) from Releases.
2. Extract the ZIP archive to any folder (for example, `C:\ThonnyPortable`).
3. Run `thonny.exe`. The plugin is preinstalled and `Server URL` is preconfigured to `https://tr-thonny.bala.pp.ua`.
4. Open **Tools → Options... → Assistant Translate**, enter your `API Key`, and click **OK**.

### 2. Standard Installation in Existing Thonny 5.0.1

#### Option A: Via Thonny UI (`Manage plug-ins`)
1. Open Thonny and go to **Tools → Manage plug-ins...**.
2. Search for `thonny-assistant-translate` (or install from a local `.whl` file) and click **Install**.
3. Restart Thonny.

#### Option B: Via `pip`
```bash
pip install thonny-assistant-translate
```
Or install from a local wheel:
```bash
pip install dist/thonny_assistant_translate-0.1.0-py3-none-any.whl
```

### 3. Plugin Settings (`Server URL` & `API Key`)

Go to **Tools → Options... → Assistant Translate**:
- **Server URL**: translation backend URL (public instance: `https://tr-thonny.bala.pp.ua`).
- **API Key**: your access key issued by the server administrator (placeholder: `<YOUR_API_KEY>`).
- **Source Language / Target Language**: defaults to `en` → `uk`.

### 4. Building a Portable Windows ZIP (Public & Classroom)

Requirements: Python 3.10+ with `pip` and `wheel`.

#### Public archive (without API key)
```bash
python scripts/build_windows_portable.py
```
This downloads and caches `thonny-5.0.1-windows-portable-x64.zip` in `build/cache/` and creates `dist/thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0.zip` with `Server URL` set to `https://tr-thonny.bala.pp.ua` and an empty `API Key`.

#### Classroom archive (with embedded `--api-key`)
```bash
python scripts/build_windows_portable.py --api-key "<YOUR_API_KEY>"
```
This creates a separate archive ending in `-with-key.zip` (`dist/thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0-with-key.zip`) and prints a `stderr` warning.

> **WARNING:** Never publish or upload a `-with-key.zip` archive to public repositories or file shares — it contains your private `API Key` in `user_data/configuration.ini`.

---

## Українська

`thonny-assistant-translate` (`v0.1.0`) — це плагін для **Thonny IDE 5.0.1**, який перекладає повідомлення Асистента українською мовою (або іншою заданою мовою) зі збереженням RST-розмітки та фрагментів коду.

### 1. Швидкий старт: портативна версія для Windows

1. Завантажте портативний архів (`thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0.zip`) зі сторінки релізів.
2. Розпакуйте ZIP-архів у будь-яку теку (наприклад, `C:\ThonnyPortable`).
3. Запустіть `thonny.exe`. Плагін уже попередньо встановлений, а `Server URL` налаштований на `https://tr-thonny.bala.pp.ua`.
4. Відкрийте **Tools → Options... → Assistant Translate**, введіть свій `API Key` і натисніть **OK**.

### 2. Стандартне встановлення у вже встановлений Thonny 5.0.1

#### Варіант А: через інтерфейс Thonny (`Manage plug-ins`)
1. Відкрийте Thonny і перейдіть у **Tools → Manage plug-ins...**.
2. Знайдіть `thonny-assistant-translate` (або встановіть із локального `.whl`-файлу) та натисніть **Install**.
3. Перезапустіть Thonny.

#### Варіант Б: через `pip`
```bash
pip install thonny-assistant-translate
```
Або встановлення з локального wheel-файлу:
```bash
pip install dist/thonny_assistant_translate-0.1.0-py3-none-any.whl
```

### 3. Налаштування плагіна (`Server URL` та `API Key`)

Перейдіть у **Tools → Options... → Assistant Translate**:
- **Server URL**: адреса сервера перекладів (публічний інстанс: `https://tr-thonny.bala.pp.ua`).
- **API Key**: ключ доступу, виданий адміністратором сервера (приклад плейсхолдера: `<YOUR_API_KEY>`).
- **Source Language / Target Language**: за замовчуванням `en` → `uk`.

### 4. Локальна збірка портативного Windows ZIP (публічний та «класний»)

Вимоги: Python 3.10+ із `pip` та `wheel`.

#### Публічний архів (без API-ключа)
```bash
python scripts/build_windows_portable.py
```
Скрипт завантажить і закешує `thonny-5.0.1-windows-portable-x64.zip` у `build/cache/` та створить `dist/thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0.zip` із `Server URL` = `https://tr-thonny.bala.pp.ua` та порожнім `API Key`.

#### «Класний» архів (зі вшитим `--api-key`)
```bash
python scripts/build_windows_portable.py --api-key "<YOUR_API_KEY>"
```
Скрипт створить окремий архів із суфіксом `-with-key.zip` (`dist/thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0-with-key.zip`) і виведе попередження в `stderr`.

> **УВАГА:** Ніколи не публікуйте та не викладайте архів `-with-key.zip` у відкритий доступ — він містить ваш приватний `API Key` у файлі `user_data/configuration.ini`.

# Modern Warfare 4 Новости (RU)

Проект состоит из двух частей:
1. **Облачный парсер + переводчик (`scraper/`)**: запускается бесплатно в **GitHub Actions** каждые 6 часов, собирает новости **только по Modern Warfare 4** и текущему Warzone этой эпохи, включая сливы и слухи инсайдеров, переводит на русский язык и сохраняет в `docs/news.json`. Если английский текст всё же попал в ленту, приложение допереводит его само. Сборки оружия пишутся в `docs/loadouts.json`: только стволы MW4 в текущем Warzone, с тирами META, A и B.
2. **Android-приложение (`android/`)**: нативное приложение на Kotlin + Jetpack Compose, которое скачивает готовый `docs/news.json` и `docs/loadouts.json` с **GitHub Pages** — поэтому на телефоне **не нужен VPN**.

Новости обновляются через `news.json`. Пересобирать APK для свежей ленты не нужно: приложение само скачивает новый JSON. APK собирается только когда меняется код в `android/`.

## Как запустить бесплатно за 5 минут

1. Создайте репозиторий на GitHub (публичный — чтобы GitHub Actions и GitHub Pages были полностью бесплатными без лимитов).
2. Загрузите папку `cod-news-app` в корень репозитория.
3. В настройках репозитория:
   - **Settings → Pages → Source**: выберите `Deploy from a branch`, ветка `main`, папка `/docs`.
   - **Settings → Actions → General → Workflow permissions**: включите `Read and write permissions`.
4. *(Необязательно, для более качественного игрового перевода)*: добавьте API-ключ DeepSeek в **Settings → Secrets and variables → Actions** как `DEEPSEEK_API_KEY`. Без него будет использоваться бесплатный Google Переводчик.
5. Запустите workflow **Update Call of Duty News** во вкладке **Actions** (или дождитесь автозапуска).
6. Запустите workflow **Build Android APK** во вкладке **Actions** и скачайте готовый `cod-news-android-apk` (`app-debug.apk`) прямо на телефон.
7. В приложении нажмите **⚙ (Настройки)** и вставьте ссылку на вашу ленту:
   `https://<ВАШ_ЛОГИН>.github.io/<ИМЯ_РЕПОЗИТОРИЯ>/news.json`

## Настройка источников (`scraper/sources.json`)
Вы можете добавлять любые аккаунты Twitter/X в массив `twitter_accounts`, а также сайты и RSS-ленты.

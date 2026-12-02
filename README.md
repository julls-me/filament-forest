# Філаментна майстерня

Склад філаменту та лог помилок двох Bambu P1S. Flask + SQLite, окремий логін для кожної людини.

## Можливості

- Випадні списки з раніше введеними кольорами, виробниками, помилками та кодами (беруться з наявних записів).
- Позиція з 15 котушками або менше позначена червоним «ДОЗАМОВИТИ» (поріг: `LOW_STOCK` в `app.py`).
- Статистика за тиждень, місяць, рік і весь час. Витратою вважається лише натискання «−»; зміна кількості через «Змінити» вважається виправленням. Помилкове списання скасовується на сторінці статистики.

## Запуск на комп'ютері

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app app add-user sage      # попросить пароль
flask --app app run
```

Відкрий http://127.0.0.1:5000

## Викласти на GitHub

Створи на github.com порожній репозиторій, потім у папці проєкту:

```bash
git init
git add .
git commit -m "Філаментна майстерня"
git branch -M main
git remote add origin https://github.com/ТВІЙ_ЛОГІН/filament-app.git
git push -u origin main
```

База (`instance/`) у Git не потрапляє: вона в `.gitignore`. Не додавай її вручну.

GitHub лише зберігає код. GitHub Pages цей додаток не запустить, потрібен сервер.

## Спільний доступ через PythonAnywhere

1. Зареєструйся на pythonanywhere.com.
2. У Bash-консолі:
   ```bash
   git clone https://github.com/ТВІЙ_ЛОГІН/filament-app.git
   cd filament-app
   mkvirtualenv filament --python=python3.13
   pip install -r requirements.txt
   flask --app app add-user sage
   flask --app app add-user tato
   ```
   (Якщо репозиторій приватний, для clone потрібен GitHub-токен. Якщо Python 3.13 недоступний, візьми новішу з доступних версій.)
3. Web → Add a new web app → Manual configuration → та сама версія Python.
4. Virtualenv: `/home/ТВІЙ_PA_ЛОГІН/.virtualenvs/filament`
5. У WSGI-файлі заміни весь вміст на:
   ```python
   import os, sys
   sys.path.insert(0, "/home/ТВІЙ_PA_ЛОГІН/filament-app")
   os.environ["COOKIE_SECURE"] = "1"
   from app import app as application
   ```
6. Увімкни Force HTTPS і натисни Reload.

Адреса буде `ТВІЙ_PA_ЛОГІН.pythonanywhere.com` (для EU-акаунта `.eu.pythonanywhere.com`).

**Безкоштовний план:** сайт треба продовжувати кнопкою на вкладці Web щонайменше раз на місяць.

## Люди та доступ

```bash
flask --app app add-user ім'я      # новий користувач або новий пароль
flask --app app remove-user ім'я   # забрати доступ
```

Усі користувачі мають однакові права: бачать, змінюють і видаляють записи.

## Оновлення та резервна копія

```bash
cd ~/filament-app && git pull      # потім Reload на вкладці Web
cp instance/workshop.db ~/backup.db
```

## Тести

```bash
python -m unittest discover -s tests -t .
```

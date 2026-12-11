#  ToDo и Short URL Сервисы

## 1. Запуск через Docker

### Необходимо скачать образы:

```
docker pull andre1chirkov/todo-service:latest

docker pull andre1chirkov/shorturl-service:latest
```
### Создать и запустить контейнеры:

Запуск ToDo-сервиса (доступен на http://localhost:8000)

```
docker run -d --name todo_service -p 8000:80 -v todo_data:/app/data <ваш_логин>/todo-service:latest
```

Запуск Short URL сервиса (доступен на http://localhost:8001)

docker run -d --name shorturl_service -p 8001:80 -v shorturl_data:/app/data <ваш_логин>/shorturl-service:latest



## 2. Локальный запуск

### Склонировать репозиторий:
```
git clone https://github.com/andreich1rkov/my-fastapi-project

cd my-fastapi-project
```
### Запуск ToDo сервиса:
```
cd todo_app

python -m venv .venv
```
#### Активация среды:

Windows: 
```
.venv\Scripts\activate
```
Mac/Linux: 
```
source .venv/bin/activate
```

#### Установка зависимостей и запуск:
```
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```



### Запуск Short URL сервиса
```
cd shorturl_app

python -m venv .venv
```
#### Активация среды:

Windows: 
```
.venv\Scripts\activate
```
Mac/Linux: 
```
source .venv/bin/activate
```

#### Установка зависимостей и запуск:
```
pip install -r requirements.txt
uvicorn main:app --reload --port 8001
```


## Проверка работы сервисов

Документация ToDo: http://localhost:8000/docs

Документация Short URL: http://localhost:8001/docs
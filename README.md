# NIKSTREET — интернет-магазин

Фронтенд: **React 18 + Vite + React Router**. Бэкенд: **Python + FastAPI**. База данных: **SQLite** (файл `backend/nikstreet.db`, создаётся автоматически и заполняется демо-товарами при первом запуске).

## Структура

```
nikstreet/
├── backend/
│   ├── app/
│   │   ├── main.py          # приложение FastAPI, раздача фронтенда и /uploads
│   │   ├── db.py            # подключение к SQLite и схема таблиц
│   │   ├── seed.py          # демо-данные (10 товаров, 3 образа, промокод NIK10)
│   │   ├── schemas.py       # валидация запросов (Pydantic)
│   │   ├── security.py      # вход администратора и сессии
│   │   ├── catalog.py       # сборка товаров с размерами
│   │   ├── routes_public.py # каталог, образы, промокод, заказы
│   │   └── routes_admin.py  # товары, остатки, заказы, загрузка фото
│   ├── tests/test_api.py    # автотесты API
│   └── requirements.txt
└── frontend/
    └── src/
        ├── pages/           # главная, каталог, товар, корзина, образы, инфо-страницы
        ├── admin/           # админ-панель
        ├── components/      # шапка, подвал, карточка товара
        ├── api.js, cart.jsx # клиент API и корзина (localStorage)
        └── styles.css
```

## Запуск для разработки

В двух терминалах:

```bash
# 1. API (http://127.0.0.1:8000, документация: /docs)
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# 2. Сайт (http://localhost:5173)
cd frontend
npm install
npm run dev
```

## Запуск одним сервером

```bash
cd frontend && npm install && npm run build
cd ../backend && uvicorn app.main:app --port 8000
```

Сайт и API откроются на http://127.0.0.1:8000.

## Админ-панель

Адрес: `/admin`. По умолчанию логин `admin`, пароль `admin123`.
**Перед публикацией смените их** переменными окружения `ADMIN_LOGIN` и `ADMIN_PASSWORD`.

Возможности: сводка (новые заказы, выручка, заканчивающиеся размеры), создание и редактирование товаров с размерами, остатками, цветами и фото, смена статуса заказов. При отмене заказа товары возвращаются на склад. Товар из заказов при удалении скрывается с витрины, чтобы сохранить историю.

## Основные эндпоинты

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/products` | каталог; фильтры `category, sub, q, size, collection, price_min, price_max, sale, new, sort` |
| GET | `/api/products/{id}` | карточка товара и похожие |
| GET | `/api/collections`, `/api/looks` | коллекции, образы |
| POST | `/api/promo/check` | проверка промокода |
| POST | `/api/orders` | оформление заказа (проверка остатков, расчёт суммы на сервере) |
| POST | `/api/admin/login` | вход, возвращает токен |
| GET/POST/PUT/DELETE | `/api/admin/products` | управление товарами |
| GET/PATCH | `/api/admin/orders` | заказы и статусы |

## Тесты

```bash
cd backend && python -m pytest
```

## Что сделано условно

Оплата имитируется (заказ сохраняется без платёжного шлюза), e-mail-уведомления не отправляются, цены и товары демонстрационные, вместо фото стоят заглушки до загрузки через админ-панель.

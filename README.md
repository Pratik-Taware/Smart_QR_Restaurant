# Smart QR Restaurant Management System

**Stack:** Python Flask + PostgreSQL + SQLAlchemy + Bootstrap + QR Code.

## Requirements
- Python 3.10+
- PostgreSQL 14+
- VS Code (recommended)

## 1. Create database
In pgAdmin Query Tool (connected to the `postgres` database) run:
```sql
CREATE DATABASE smart_qr_restaurant;
```

## 2. Install dependencies (Windows PowerShell)
Open this project folder in VS Code terminal:
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```
If PowerShell blocks activation, use Command Prompt:
```bat
venv\Scripts\activate
```

## 3. Configure `.env`
Replace `YOUR_PASSWORD` with your local PostgreSQL password:
```env
SECRET_KEY=use-a-long-random-secret
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/smart_qr_restaurant
FLASK_DEBUG=1
```
Change `postgres` if your PostgreSQL username differs. URL-encode special password characters.

## 4. Create tables and sample data
```powershell
flask --app app init-db
```
This creates the tables, sample food categories, sample menu items, 10 tables and demo admin.

## 5. Run
```powershell
python app.py
```
Open **http://127.0.0.1:5000**

## Demo admin
- Username: `admin`
- Password: `admin123`

Change the demo password before any real deployment.

## Test customer ordering
Open `http://127.0.0.1:5000/menu?table=1`, add items, open cart and place an order.

## Admin / kitchen
- Admin login: `http://127.0.0.1:5000/admin/login`
- Admin dashboard: `http://127.0.0.1:5000/admin`
- Kitchen dashboard: `http://127.0.0.1:5000/kitchen` (admin login required)

Admin features: manage menu, categories, tables, download table QR images, view orders, update order status, mark payment and print bills.
Kitchen flow: Received -> Preparing -> Ready. Staff can use the order dashboard to mark Served.

## QR on a phone using the same Wi-Fi
The default QR URL uses localhost, which only works on the laptop itself. To use phones on the same Wi-Fi, run Flask on `0.0.0.0`, then use the laptop IPv4 address (find it with `ipconfig`) as the base URL when generating QR codes. Do not expose Flask's debug server to the public internet.

## Project notes
- Payments are recorded manually; no real UPI/card payment gateway is integrated.
- Menu images are remote URLs and need internet access; ordering works without images.
- Order tracking is refreshed manually, not via live push notifications.
- This is a college demonstration project, not production-ready. Before public deployment add CSRF protection, password-change flow, HTTPS, rate limiting, secure production hosting and backups.

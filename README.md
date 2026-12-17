# TRINETRA

TRINETRA is a data-driven fictional digital-mystery investigation platform.

## Stack

- React 18+, TypeScript, React Router, Zustand, Axios
- React Three Fiber, Drei, Three.js, Framer Motion
- Flask, SQLAlchemy, SQLite, Flask-JWT-Extended
- Google OAuth 2.0 / OpenID Connect

## Setup

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
python seed.py
python app.py
```

Set `GOOGLE_CLIENT_ID` and `JWT_SECRET_KEY` in `.env`. The platform requests only `openid email profile`.

## Environment

Create `.env.example` in the repository root:

```env
GOOGLE_CLIENT_ID=
JWT_SECRET_KEY=replace-with-a-random-secret
SESSION_MINUTES=30
COOKIE_SECURE=false
CORS_ORIGINS=http://localhost:5173
DATABASE_URL=sqlite:///trinetra.db
```

## Safety

All devices, evidence, credentials and cases are fictional. The simulated device interfaces never execute code or access real networks or file systems.

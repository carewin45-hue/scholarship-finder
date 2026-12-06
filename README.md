# ScholarSync

ScholarSync is a student scholarship assistant for Indian government scholarship discovery, profile-based matching, and application guidance.

## Project Structure

- `frontend/`: React app
- `backend/`: FastAPI backend for scholarships, recommendations, and Gemini-backed chatbot replies
- `database/`: project schema reference

## Prerequisites

- Node.js 18+
- Python 3.10+
- A Firebase project with Authentication and Firestore enabled
- A Firebase service account key file for full backend access
- A Gemini API key for full AI responses

## 1. Clone The Repository

```bash
git clone https://github.com/carewin45-hue/scholarship-finder.git
cd scholarship-finder
```

## 2. Backend Setup

Create a Python virtual environment and install dependencies:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Add your Firebase service account file here for full backend access:

- `backend/serviceAccountKey.json`

Create `backend/.env` with:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Start the backend:

```bash
uvicorn app:app --reload --host 0.0.0.0 --port 8000

## Demo Mode

The backend can still run without `backend/.env` and without `backend/serviceAccountKey.json`.

In demo mode:

- official scholarship data still loads from the built-in catalog
- the AI assistant still works with built-in chatbot guidance
- Gemini-generated responses are replaced with local fallback responses
- provider-backed Firestore data is not loaded

This is useful for hackathon judging and quick local review.
```

## 3. Frontend Setup

Open a new terminal:

```bash
cd frontend
npm install
npm start
```

The frontend runs on `http://localhost:3000`.

## 4. Firebase Setup Notes

The Firebase client config is already present in:

- `frontend/src/firebase.js`

Make sure the matching Firebase project is active and that:

- Email/password authentication is enabled
- Firestore is enabled
- The `users` collection is writable for authenticated users under your rules

## 5. What The App Does

- Starts from authentication on each fresh load
- Sends users to the profile page after sign up or sign in
- Blocks scholarship recommendations until the profile is fully completed
- Shows all scholarships in Availabilities
- Uses the AI assistant for profile-based recommendations and application guidance

## 6. Important Files

- `frontend/src/pages/Auth.js`
- `frontend/src/pages/Profile.js`
- `frontend/src/pages/Chatbot.js`
- `frontend/src/pages/Recommendations.js`
- `backend/app.py`
- `backend/scholarship_catalog.py`

## 7. Security Notes

These files should never be committed:

- `backend/.env`
- `backend/serviceAccountKey.json`

They are already ignored by the repository `.gitignore`.

## Optional local discovery and Telegram demo

An alternative local prototype with conversational profile collection, Tavily web discovery, Supabase account storage, multilingual replies, and opt-in Telegram deadline messages is available in [`QUICK-DEMO.md`](QUICK-DEMO.md). It runs separately from the React/FastAPI/Firebase application. Use your own provider settings; no accounts or API keys are bundled.

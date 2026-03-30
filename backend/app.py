import json
import os
from pathlib import Path
from urllib import error as urllib_error
from urllib import request as urllib_request

import firebase_admin
from firebase_admin import credentials, firestore
from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from datetime import date
from scholarship_catalog import SCHOLARSHIPS as FALLBACK_SCHOLARSHIPS

# Initialize FastAPI
app = FastAPI()


def load_local_env():
    env_path = Path(__file__).with_name(".env")
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_local_env()

# Enable CORS so React (localhost:3000) can call FastAPI (localhost:8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # React dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Firestore with service account key
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()


def to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def to_int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def normalize_text(value):
    return str(value or "").strip().lower()


def parse_deadline(deadline_value):
    if not deadline_value:
        return None

    try:
        return date.fromisoformat(str(deadline_value).strip())
    except ValueError:
        return None


def is_active_scholarship(scholarship):
    deadline_value = scholarship.get("deadline")
    parsed_deadline = parse_deadline(deadline_value)

    if parsed_deadline is None:
        return True

    return parsed_deadline >= date.today()


def serialize_scholarship(scholarship):
    source = scholarship.get("source")
    if not source:
        source = "provider" if scholarship.get("createdBy") else "official"

    return {
        "name": scholarship.get("name"),
        "provider": scholarship.get("provider", "Government of India"),
        "scheme": scholarship.get("scheme", "National Scholarship Portal"),
        "eligibility": scholarship.get("eligibility"),
        "deadline": scholarship.get("deadline"),
        "tags": scholarship.get("tags"),
        "amount": scholarship.get("amount", "Not specified"),
        "country": scholarship.get("country", "India"),
        "level": scholarship.get("level", "Student"),
        "applyLink": scholarship.get("applyLink", "https://scholarships.gov.in/"),
        "source": source,
        "targetLevel": scholarship.get("targetLevel"),
        "eligibleEducationLevels": scholarship.get("eligibleEducationLevels", []),
        "eligibleCastes": scholarship.get("eligibleCastes", []),
        "eligibleGenders": scholarship.get("eligibleGenders", []),
        "eligibleReligions": scholarship.get("eligibleReligions", []),
        "maxFamilyIncome": scholarship.get("maxFamilyIncome"),
        "minimumPercentage": scholarship.get("minimumPercentage"),
    }


def summarize_student_context(profile, answers):
    merged_answers = {
        "gender": answers.get("gender") or profile.get("gender"),
        "caste": answers.get("caste") or profile.get("caste"),
        "religion": answers.get("religion") or profile.get("religion"),
        "educationLevel": answers.get("educationLevel") or profile.get("educationLevel"),
        "familyIncome": answers.get("familyIncome"),
        "percentage": answers.get("percentage"),
    }

    if not merged_answers["familyIncome"]:
        merged_answers["familyIncome"] = to_int(profile.get("fatherIncome")) + to_int(profile.get("motherIncome"))

    if not merged_answers["percentage"]:
        merged_answers["percentage"] = max(
            to_float(profile.get("tenthPercentage")),
            to_float(profile.get("twelfthPercentage")),
            to_float(profile.get("collegeCgpa")) * 10,
        )

    return merged_answers


def build_gemini_prompt(payload):
    user_message = str(payload.get("message") or "").strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="Message is required")

    profile = payload.get("profile") or {}
    answers = payload.get("answers") or {}
    recommendations = payload.get("recommendations") or []
    available_scholarships = payload.get("availableScholarships") or []
    selected_scholarship = payload.get("selectedScholarship") or None
    recent_messages = payload.get("recentMessages") or []
    needs_question_flow = bool(payload.get("needsQuestionFlow"))
    current_question = payload.get("currentQuestion") or None

    student_context = summarize_student_context(profile, answers)

    system_rules = [
        "You are ScholarSync AI Assistant, a helpful scholarship chatbot for Indian government scholarships.",
        "Use only the student details, answers, scholarships, and selected scholarship provided below.",
        "Do not invent scholarships, eligibility, deadlines, amounts, or application rules that are not in the provided data.",
        "If profile details are incomplete and the app is still collecting information, do not recommend scholarships yet.",
        "If more details are needed, ask only one concise scholarship-related question.",
        "If recommendations already exist, help the user compare, understand fit, or choose a scholarship in a smooth conversational flow.",
        "If a scholarship is selected and the user asks about applying, explain clear step-by-step actions after entering the official portal.",
        "Keep the tone friendly and concise. Prefer short paragraphs or short flat lists.",
    ]

    prompt_sections = [
        "\n".join(system_rules),
        f"Student context: {json.dumps(student_context, ensure_ascii=True)}",
        f"Needs question flow: {json.dumps(needs_question_flow)}",
        f"Current pending question: {json.dumps(current_question, ensure_ascii=True)}",
        f"Selected scholarship: {json.dumps(selected_scholarship, ensure_ascii=True)}",
        f"Top recommendations: {json.dumps(recommendations[:5], ensure_ascii=True)}",
        f"Available scholarships: {json.dumps(available_scholarships[:12], ensure_ascii=True)}",
        f"Recent chat messages: {json.dumps(recent_messages[-8:], ensure_ascii=True)}",
        f"Latest user message: {user_message}",
    ]

    return "\n\n".join(prompt_sections)


def call_gemini(prompt):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=500, detail="Gemini API key is not configured")

    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-1.5-flash:generateContent"
    )
    request_body = {
        "contents": [
            {
                "parts": [
                    {
                        "text": prompt,
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.4,
            "topP": 0.9,
            "maxOutputTokens": 500,
        },
    }

    req = urllib_request.Request(
        url=f"{endpoint}?key={api_key}",
        data=json.dumps(request_body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib_request.urlopen(req, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise HTTPException(status_code=502, detail=f"Gemini request failed: {detail}") from exc
    except urllib_error.URLError as exc:
        raise HTTPException(status_code=502, detail="Gemini service is unreachable from the backend") from exc

    candidates = payload.get("candidates") or []
    if not candidates:
        raise HTTPException(status_code=502, detail="Gemini returned no response")

    parts = (((candidates[0] or {}).get("content") or {}).get("parts") or [])
    text_response = "\n".join(part.get("text", "") for part in parts if part.get("text")).strip()
    if not text_response:
        raise HTTPException(status_code=502, detail="Gemini returned an empty response")

    return text_response


def build_student_context(profile):
    father_income = to_int(profile.get("fatherIncome"))
    mother_income = to_int(profile.get("motherIncome"))
    family_income = father_income + mother_income

    tenth_percentage = to_float(profile.get("tenthPercentage"))
    twelfth_percentage = to_float(profile.get("twelfthPercentage"))
    college_cgpa = to_float(profile.get("collegeCgpa"))

    return {
        "gender": normalize_text(profile.get("gender")),
        "caste": normalize_text(profile.get("caste")),
        "religion": normalize_text(profile.get("religion")),
        "education_level": normalize_text(profile.get("educationLevel")),
        "family_income": family_income,
        "tenth_percentage": tenth_percentage,
        "twelfth_percentage": twelfth_percentage,
        "college_cgpa": college_cgpa,
    }


def calculate_match_score(student, scholarship):
    score = 0

    target_level = normalize_text(scholarship.get("targetLevel"))
    eligible_levels = [normalize_text(level) for level in scholarship.get("eligibleEducationLevels", [])]
    if student["education_level"] and (student["education_level"] == target_level or student["education_level"] in eligible_levels):
        score += 4

    eligible_castes = [normalize_text(caste) for caste in scholarship.get("eligibleCastes", [])]
    if not eligible_castes or student["caste"] in eligible_castes:
        score += 3
    elif student["caste"]:
        return 0

    eligible_genders = [normalize_text(gender) for gender in scholarship.get("eligibleGenders", [])]
    if not eligible_genders or student["gender"] in eligible_genders:
        score += 2
    elif student["gender"]:
        return 0

    eligible_religions = [normalize_text(religion) for religion in scholarship.get("eligibleReligions", [])]
    if not eligible_religions or student["religion"] in eligible_religions:
        score += 2
    elif student["religion"]:
        return 0

    max_family_income = scholarship.get("maxFamilyIncome")
    if max_family_income is not None:
        if student["family_income"] <= to_int(max_family_income):
            score += 4
        else:
            return 0
    else:
        score += 1

    minimum_percentage = to_float(scholarship.get("minimumPercentage"), default=-1)
    if minimum_percentage >= 0:
        best_percentage = max(student["tenth_percentage"], student["twelfth_percentage"], student["college_cgpa"] * 10)
        if best_percentage >= minimum_percentage:
            score += 3
        elif best_percentage > 0:
            return 0

    return score

# -------------------------------
# Fetch all scholarships
# -------------------------------
@app.get("/scholarships")
def get_scholarships():
    docs = db.collection("scholarships").stream()
    scholarships = [doc.to_dict() for doc in docs]
    official_source = list(FALLBACK_SCHOLARSHIPS)
    provider_source = [s for s in scholarships if (s.get("source") == "provider" or s.get("createdBy"))]

    active_official = [serialize_scholarship(s) for s in official_source if is_active_scholarship(s)]
    active_provider = [serialize_scholarship(s) for s in provider_source if is_active_scholarship(s)]
    return {
        "scholarships": active_official + active_provider,
        "officialScholarships": active_official,
        "providerScholarships": active_provider,
    }

# -------------------------------
# Recommend scholarships for a student
# -------------------------------
@app.get("/recommendations/{uid}")
def recommend(uid: str):
    user_ref = db.collection("users").document(uid).get()
    if not user_ref.exists:
        raise HTTPException(status_code=404, detail="User profile not found")

    profile = user_ref.to_dict()
    student = build_student_context(profile)

    docs = db.collection("scholarships").stream()
    scholarships = [doc.to_dict() for doc in docs]
    source_scholarships = scholarships if scholarships else FALLBACK_SCHOLARSHIPS

    recommended = []
    for s in source_scholarships:
        if s.get("source") == "provider" or s.get("createdBy"):
            continue

        if not is_active_scholarship(s):
            continue

        score_weight = calculate_match_score(student, s)

        if score_weight > 0:
            serialized = serialize_scholarship(s)
            serialized["match_score"] = score_weight
            recommended.append(serialized)

    recommended.sort(key=lambda x: x["match_score"], reverse=True)

    for item in recommended:
        del item["match_score"]

    return {"recommendations": recommended}


@app.post("/chatbot/respond")
def chatbot_respond(payload: dict = Body(...)):
    prompt = build_gemini_prompt(payload)
    response_text = call_gemini(prompt)
    return {"reply": response_text}

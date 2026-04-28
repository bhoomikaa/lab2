import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional, List
from pydantic import BaseModel
import uuid
import aiofiles
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from bson import ObjectId
from bson.errors import InvalidId
from common.config import get_settings
from common.mongodb import get_database, init_collections
from common.auth import (
    hash_password, verify_password, create_access_token,
    create_session, invalidate_session, get_current_user, get_optional_user, oauth2_scheme,
)
from common.schemas import (
    UserSignup, UserLogin, UserResponse, Token, UserUpdate,
    PreferenceCreate, PreferenceResponse, RestaurantResponse, RestaurantPhotoResponse,
)
from common.kafka_utils import publish_event

import logging
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_collections()
    yield


settings = get_settings()
_allowed_origins = [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]

app = FastAPI(title="User Service", redirect_slashes=False, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "profiles"), exist_ok=True)

if os.path.exists(settings.UPLOAD_DIR):
    app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


def _delete_upload_file(url: str):
    """Delete a file from the upload directory given its /uploads/... URL."""
    if not url:
        return
    try:
        relative = url.lstrip("/")
        abs_path = os.path.join(settings.UPLOAD_DIR, *relative.split("/")[1:])
        if os.path.exists(abs_path):
            os.remove(abs_path)
            logger.info(f"Deleted upload file: {abs_path}")
    except OSError as e:
        logger.warning(f"Could not delete upload file {url}: {e}")


def _validate_object_id(id_str: str, label: str = "id") -> ObjectId:
    try:
        return ObjectId(id_str)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail=f"Invalid {label}: '{id_str}'")


def _user_response(user: dict) -> dict:
    return {
        "id": str(user["_id"]),
        "name": user.get("name", ""),
        "email": user.get("email", ""),
        "role": user.get("role", "user"),
        "phone": user.get("phone"),
        "about_me": user.get("about_me"),
        "city": user.get("city"),
        "state": user.get("state"),
        "country": user.get("country"),
        "languages": user.get("languages"),
        "gender": user.get("gender"),
        "profile_picture": user.get("profile_picture"),
        "created_at": user.get("created_at"),
    }


# ─── Auth Routes ───
@app.post("/api/auth/signup", response_model=Token)
def signup(data: UserSignup):
    db = get_database()
    email = data.email.strip().lower()
    if db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email already registered")

    role = "owner" if data.role and data.role.lower() == "owner" else "user"
    user_doc = {
        "name": data.name.strip(),
        "email": email,
        "hashed_password": hash_password(data.password),
        "role": role,
        "phone": None,
        "about_me": None,
        "city": data.restaurant_location if role == "owner" else None,
        "state": None,
        "country": None,
        "languages": None,
        "gender": None,
        "profile_picture": None,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    result = db.users.insert_one(user_doc)
    user_doc["_id"] = result.inserted_id

    token = create_access_token(data={"sub": str(result.inserted_id)})
    create_session(str(result.inserted_id), token)

    try:
        publish_event("user.created", str(result.inserted_id), {
            "user_id": str(result.inserted_id),
            "name": data.name,
            "email": email,
            "role": role,
        })
    except Exception as e:
        logger.warning(f"Failed to publish user.created event: {e}")

    return Token(access_token=token, token_type="bearer", user=UserResponse(**_user_response(user_doc)))


@app.post("/api/auth/login", response_model=Token)
def login(data: UserLogin):
    db = get_database()
    email = data.email.strip().lower()
    user = db.users.find_one({"email": email})
    if not user or not verify_password(data.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(data={"sub": str(user["_id"])})
    create_session(str(user["_id"]), token)

    return Token(access_token=token, token_type="bearer", user=UserResponse(**_user_response(user)))


@app.post("/api/auth/logout")
def logout(token: Optional[str] = Depends(oauth2_scheme)):
    if token:
        invalidate_session(token)
    return {"message": "Logged out successfully"}


# ─── User Routes ───
@app.get("/api/users/me", response_model=UserResponse)
def get_me(current_user: dict = Depends(get_current_user)):
    return UserResponse(**_user_response(current_user))


@app.put("/api/users/me", response_model=UserResponse)
def update_me(data: UserUpdate, current_user: dict = Depends(get_current_user)):
    db = get_database()
    update_data = {k: v for k, v in data.model_dump().items() if v is not None}
    if update_data:
        update_data["updated_at"] = datetime.now(timezone.utc)
        db.users.update_one({"_id": current_user["_id"]}, {"$set": update_data})
        try:
            publish_event("user.updated", str(current_user["_id"]), {
                "user_id": str(current_user["_id"]),
                **update_data,
            })
        except Exception as e:
            logger.warning(f"Failed to publish user.updated event: {e}")
    user = db.users.find_one({"_id": current_user["_id"]})
    return UserResponse(**_user_response(user))


@app.post("/api/users/me/profile-picture", response_model=UserResponse)
async def upload_profile_picture(file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    if file.content_type not in ["image/jpeg", "image/png", "image/gif", "image/webp"]:
        raise HTTPException(status_code=400, detail="Invalid file type")
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 5 MB)")
    ext = file.filename.split(".")[-1] if "." in file.filename else "jpg"
    filename = f"{uuid.uuid4()}.{ext}"
    filepath = os.path.join(settings.UPLOAD_DIR, "profiles", filename)
    async with aiofiles.open(filepath, "wb") as f:
        await f.write(content)
    db = get_database()
    url = f"/uploads/profiles/{filename}"
    old_url = current_user.get("profile_picture")
    db.users.update_one({"_id": current_user["_id"]}, {"$set": {"profile_picture": url, "updated_at": datetime.now(timezone.utc)}})
    if old_url:
        _delete_upload_file(old_url)
    user = db.users.find_one({"_id": current_user["_id"]})
    return UserResponse(**_user_response(user))


@app.get("/api/users/{user_id}", response_model=UserResponse)
def get_user(user_id: str):
    db = get_database()
    oid = _validate_object_id(user_id, "user_id")
    user = db.users.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse(**_user_response(user))


# ─── Preference Routes ───
@app.get("/api/preferences", response_model=PreferenceResponse)
def get_preferences(current_user: dict = Depends(get_current_user)):
    db = get_database()
    pref = db.user_preferences.find_one({"user_id": str(current_user["_id"])})
    if not pref:
        pref = {
            "user_id": str(current_user["_id"]),
            "cuisine_preferences": [],
            "price_range": None,
            "preferred_locations": [],
            "search_radius": 10,
            "dietary_needs": [],
            "ambiance_preferences": [],
            "sort_preference": "rating",
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
        result = db.user_preferences.insert_one(pref)
        pref["_id"] = result.inserted_id
    return PreferenceResponse(id=str(pref["_id"]), **{k: v for k, v in pref.items() if k not in ("_id",)})


@app.put("/api/preferences", response_model=PreferenceResponse)
def update_preferences(data: PreferenceCreate, current_user: dict = Depends(get_current_user)):
    db = get_database()
    update_data = data.model_dump(exclude_none=True)
    update_data["updated_at"] = datetime.now(timezone.utc)
    update_data["user_id"] = str(current_user["_id"])

    result = db.user_preferences.update_one(
        {"user_id": str(current_user["_id"])},
        {"$set": update_data, "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    pref = db.user_preferences.find_one({"user_id": str(current_user["_id"])})
    return PreferenceResponse(id=str(pref["_id"]), **{k: v for k, v in pref.items() if k not in ("_id",)})


# ─── Favourites Routes ───
@app.post("/api/favourites/{restaurant_id}")
def add_favourite(restaurant_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")
    existing = db.favourites.find_one({"user_id": str(current_user["_id"]), "restaurant_id": restaurant_id})
    if existing:
        raise HTTPException(status_code=400, detail="Already in favourites")
    restaurant = db.restaurants.find_one({"_id": oid})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    db.favourites.insert_one({
        "user_id": str(current_user["_id"]),
        "restaurant_id": restaurant_id,
        "created_at": datetime.now(timezone.utc),
    })
    return {"message": "Added to favourites"}


@app.delete("/api/favourites/{restaurant_id}")
def remove_favourite(restaurant_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    result = db.favourites.delete_one({"user_id": str(current_user["_id"]), "restaurant_id": restaurant_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Favourite not found")
    return {"message": "Removed from favourites"}


def _restaurant_response(r: dict) -> dict:
    db = get_database()
    photos = list(db.restaurant_photos.find({"restaurant_id": str(r["_id"])}))
    photo_list = [{"id": str(p["_id"]), "url": p["url"], "caption": p.get("caption"), "created_at": p.get("created_at")} for p in photos]
    return {
        "id": str(r["_id"]),
        "name": r.get("name", ""),
        "cuisine_type": r.get("cuisine_type", ""),
        "city": r.get("city", ""),
        "description": r.get("description"),
        "address": r.get("address"),
        "state": r.get("state"),
        "zip_code": r.get("zip_code"),
        "country": r.get("country"),
        "phone": r.get("phone"),
        "email": r.get("email"),
        "website": r.get("website"),
        "price_range": r.get("price_range"),
        "hours_of_operation": r.get("hours_of_operation"),
        "amenities": r.get("amenities"),
        "average_rating": r.get("average_rating", 0.0),
        "review_count": r.get("review_count", 0),
        "is_claimed": r.get("is_claimed", False),
        "owner_id": r.get("owner_id"),
        "created_by": r.get("created_by"),
        "latitude": r.get("latitude"),
        "longitude": r.get("longitude"),
        "photos": photo_list,
        "created_at": r.get("created_at"),
    }


@app.get("/api/favourites")
def get_favourites(current_user: dict = Depends(get_current_user)):
    db = get_database()
    favs = list(db.favourites.find({"user_id": str(current_user["_id"])}))
    restaurants = []
    for fav in favs:
        r = db.restaurants.find_one({"_id": ObjectId(fav["restaurant_id"])})
        if r:
            restaurants.append(RestaurantResponse(**_restaurant_response(r)))
    return restaurants


@app.get("/api/favourites/check/{restaurant_id}")
def check_favourite(restaurant_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    existing = db.favourites.find_one({"user_id": str(current_user["_id"]), "restaurant_id": restaurant_id})
    return {"is_favourite": existing is not None}


# ─── Viewing History Routes ───
@app.post("/api/history/{restaurant_id}")
def record_view(restaurant_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")
    restaurant = db.restaurants.find_one({"_id": oid})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    uid = str(current_user["_id"])
    db.viewing_history.update_one(
        {"user_id": uid, "restaurant_id": restaurant_id},
        {"$set": {"viewed_at": datetime.now(timezone.utc)},
         "$setOnInsert": {"user_id": uid, "restaurant_id": restaurant_id}},
        upsert=True,
    )
    return {"message": "View recorded"}


@app.get("/api/history")
def get_viewing_history(current_user: dict = Depends(get_current_user)):
    db = get_database()
    uid = str(current_user["_id"])
    history = list(db.viewing_history.find({"user_id": uid}).sort("viewed_at", -1).limit(50))
    results = []
    for entry in history:
        r = db.restaurants.find_one({"_id": ObjectId(entry["restaurant_id"])})
        if r:
            resp = _restaurant_response(r)
            resp["viewed_at"] = entry.get("viewed_at")
            results.append(resp)
    return results


# ─── AI Assistant Chatbot ───
class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str
    conversation_history: List[ChatMessage] = []


def _format_restaurants_for_llm(restaurants: list) -> str:
    if not restaurants:
        return "No restaurants available."
    lines = []
    for r in restaurants:
        lines.append(
            f"ID:{str(r['_id'])} | {r['name']} | Cuisine:{r.get('cuisine_type','')} | "
            f"City:{r.get('city','')},{r.get('state','')} | Rating:{r.get('average_rating',0):.1f} | "
            f"Price:{r.get('price_range','?')} | Amenities:{r.get('amenities','')} | "
            f"Desc:{r.get('description','')}"
        )
    return "\n".join(lines)


@app.post("/api/ai-assistant/chat")
def chat(request: ChatRequest, current_user: dict = Depends(get_optional_user)):
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not groq_key:
        raise HTTPException(status_code=503, detail="AI assistant is not configured (missing GROQ_API_KEY)")

    try:
        from langchain_groq import ChatGroq
        from langchain.schema import SystemMessage, HumanMessage, AIMessage
    except ImportError as e:
        logger.error(f"AI libraries not installed: {e}")
        raise HTTPException(status_code=503, detail="AI assistant libraries are not available")

    db = get_database()

    preferences = {}
    if current_user:
        try:
            pref = db.user_preferences.find_one({"user_id": str(current_user["_id"])})
            if pref:
                preferences = {
                    "cuisine": pref.get("cuisine_preferences", []),
                    "price_range": pref.get("price_range"),
                    "locations": pref.get("preferred_locations", []),
                    "dietary_needs": pref.get("dietary_needs", []),
                    "ambiance": pref.get("ambiance_preferences", []),
                }
        except Exception as e:
            logger.warning(f"Failed to load user preferences for chatbot: {e}")

    tavily_context = ""
    tavily_key = os.environ.get("TAVILY_API_KEY", "").strip()
    if tavily_key:
        try:
            from tavily import TavilyClient
            tavily = TavilyClient(api_key=tavily_key)
            result = tavily.search(
                query=f"restaurant recommendation {request.message}",
                max_results=3,
                search_depth="basic",
            )
            if result.get("results"):
                snippets = [r.get("content", "")[:300] for r in result["results"][:3]]
                tavily_context = "\n\nAdditional web context about restaurants:\n" + "\n".join(snippets)
        except ImportError:
            logger.info("Tavily library not installed — skipping web search enrichment")
        except Exception as e:
            logger.warning(f"Tavily search failed (non-fatal): {e}")

    all_restaurants = list(db.restaurants.find({}).sort("average_rating", -1))
    restaurant_list = _format_restaurants_for_llm(all_restaurants)

    pref_str = "User is not logged in, no saved preferences."
    if preferences:
        pref_str = (
            f"User's saved preferences:\n"
            f"- Favourite cuisines: {', '.join(preferences.get('cuisine', [])) or 'not set'}\n"
            f"- Price range preference: {preferences.get('price_range') or 'not set'}\n"
            f"- Preferred locations: {', '.join(preferences.get('locations', [])) or 'not set'}\n"
            f"- Dietary needs: {', '.join(preferences.get('dietary_needs', [])) or 'none'}\n"
            f"- Ambiance preferences: {', '.join(preferences.get('ambiance', [])) or 'not set'}"
        )

    system_prompt = (
        "ABSOLUTE RULE #1 — READ THIS FIRST:\n"
        "You may ONLY mention restaurants that appear in the DATABASE below with their exact ID. "
        "Never name, reference, or invent any restaurant that is not in the database.\n\n"
        "You are Yelpie — a friendly, conversational restaurant discovery assistant.\n\n"
        f"{pref_str}\n\n"
        f"DATABASE OF ALL AVAILABLE RESTAURANTS:\n{restaurant_list}\n"
        f"{tavily_context}\n\n"
        "HOW TO RESPOND:\n"
        "- Greeting only → Greet back warmly. Ask what they're in the mood for. Do NOT recommend yet.\n"
        "- Vague request → Ask ONE focused question to clarify before recommending.\n"
        "- Specific request → Recommend 2-3 restaurants FROM THE DATABASE that best match.\n"
        "- Follow-up → Refine based on the new constraint, still only from the database.\n\n"
        "RECOMMENDATION FORMAT:\n"
        '"You\'d love **Pasta Palace** [ID:507f1f77bcf86cd799439011] — family-run spot!"\n\n'
        "CRITICAL ID RULES:\n"
        "- ONLY place [ID:xxx] after a restaurant you are positively recommending.\n"
        "- NEVER place [ID:xxx] after a restaurant you are dismissing or mentioning negatively.\n"
        "- If a restaurant is not in the DATABASE, you cannot mention it.\n\n"
        "CONVERSATION RULES:\n"
        "- One question at a time. Be concise. Warm and casual tone.\n"
        "- Never say 'as an AI'. Always reference conversation history."
    )

    try:
        llm = ChatGroq(
            model="llama-3.3-70b-versatile",
            groq_api_key=groq_key,
            max_tokens=1024,
        )

        messages = [SystemMessage(content=system_prompt)]
        for msg in request.conversation_history[-8:]:
            if msg.role == "user":
                messages.append(HumanMessage(content=msg.content))
            else:
                messages.append(AIMessage(content=msg.content))
        messages.append(HumanMessage(content=request.message))

        response = llm.invoke(messages)
        reply = response.content
    except Exception as e:
        logger.error(f"LLM invocation failed: {e}")
        raise HTTPException(status_code=502, detail="AI assistant is temporarily unavailable — please try again later")

    import re
    mentioned_ids = re.findall(r'\[ID:([a-f0-9]{24})\]', reply)
    reply_clean = re.sub(r'\s*\[ID:[a-f0-9]{24}\]', '', reply)
    mentioned_ids = list(dict.fromkeys(mentioned_ids))[:3]

    recommended = []
    for rid in mentioned_ids:
        try:
            r = db.restaurants.find_one({"_id": ObjectId(rid)})
            if r:
                photos = list(db.restaurant_photos.find({"restaurant_id": str(r["_id"])}))
                photo_list = [{"id": str(p["_id"]), "url": p["url"]} for p in photos]
                recommended.append({
                    "id": str(r["_id"]),
                    "name": r["name"],
                    "cuisine_type": r["cuisine_type"],
                    "city": r.get("city", ""),
                    "state": r.get("state", ""),
                    "average_rating": r.get("average_rating", 0),
                    "price_range": r.get("price_range", ""),
                    "description": r.get("description", ""),
                    "photos": photo_list,
                })
        except (InvalidId, TypeError) as e:
            logger.warning(f"Could not resolve recommended restaurant {rid}: {e}")

    return {
        "message": reply_clean,
        "restaurants": recommended,
    }


# ─── Health ───
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "user-service"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


# ─── User Schemas ───
class UserSignup(BaseModel):
    name: str
    email: str
    password: str
    role: str = "user"
    restaurant_location: Optional[str] = None


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    phone: Optional[str] = None
    about_me: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    languages: Optional[str] = None
    gender: Optional[str] = None
    profile_picture: Optional[str] = None
    created_at: Optional[datetime] = None


class Token(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse


class UserUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    about_me: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    languages: Optional[str] = None
    gender: Optional[str] = None


# ─── Restaurant Schemas ───
class RestaurantCreate(BaseModel):
    name: str
    cuisine_type: str
    city: str
    description: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    country: str = "US"
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    price_range: Optional[str] = None
    hours_of_operation: Optional[str] = None
    amenities: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class RestaurantUpdate(BaseModel):
    name: Optional[str] = None
    cuisine_type: Optional[str] = None
    city: Optional[str] = None
    description: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    country: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    price_range: Optional[str] = None
    hours_of_operation: Optional[str] = None
    amenities: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class RestaurantPhotoResponse(BaseModel):
    id: str
    url: str
    caption: Optional[str] = None
    created_at: Optional[datetime] = None


class RestaurantResponse(BaseModel):
    id: str
    name: str
    cuisine_type: str
    city: str
    description: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    country: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    price_range: Optional[str] = None
    hours_of_operation: Optional[str] = None
    amenities: Optional[str] = None
    average_rating: float = 0.0
    review_count: int = 0
    is_claimed: bool = False
    owner_id: Optional[str] = None
    created_by: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    photos: List[RestaurantPhotoResponse] = []
    created_at: Optional[datetime] = None


class RestaurantListResponse(BaseModel):
    restaurants: List[RestaurantResponse]
    total: int
    page: int
    per_page: int


# ─── Review Schemas ───
class ReviewCreate(BaseModel):
    rating: float = Field(..., ge=1, le=5)
    comment: Optional[str] = None
    restaurant_id: str


class ReviewUpdate(BaseModel):
    rating: Optional[float] = Field(None, ge=1, le=5)
    comment: Optional[str] = None


class ReviewResponse(BaseModel):
    id: str
    rating: float
    comment: Optional[str] = None
    photo_url: Optional[str] = None
    user_id: str
    restaurant_id: str
    user_name: Optional[str] = None
    user_profile_picture: Optional[str] = None
    restaurant_name: Optional[str] = None
    status: Optional[str] = "completed"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ─── Preference Schemas ───
class PreferenceCreate(BaseModel):
    cuisine_preferences: Optional[List[str]] = None
    price_range: Optional[str] = None
    preferred_locations: Optional[List[str]] = None
    search_radius: Optional[int] = 10
    dietary_needs: Optional[List[str]] = None
    ambiance_preferences: Optional[List[str]] = None
    sort_preference: Optional[str] = "rating"


class PreferenceResponse(BaseModel):
    id: str
    user_id: str
    cuisine_preferences: Optional[List[str]] = None
    price_range: Optional[str] = None
    preferred_locations: Optional[List[str]] = None
    search_radius: Optional[int] = 10
    dietary_needs: Optional[List[str]] = None
    ambiance_preferences: Optional[List[str]] = None
    sort_preference: Optional[str] = "rating"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

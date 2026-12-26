from typing import Optional
from pydantic import BaseModel, Field


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="veg", description="veg | jain | eggetarian | nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: int = Field(default=500, ge=0)


class EvalTokenResponse(BaseModel):
    token: str
    user_id: int
    diet: str
    allergens: list[str]
    city: str
    budget: int


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=4)
    name: str = "Twiggy User"
    city: str = "Bengaluru"
    address: Optional[str] = None
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=0)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    diet: Optional[str] = None
    allergens: Optional[list[str]] = None
    budget: Optional[int] = Field(default=None, ge=0)


class UserProfileResponse(BaseModel):
    id: int
    email: str
    name: str
    city: str
    address: str
    lat: float
    lng: float
    diet: str
    allergens: list[str]
    budget: int


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
    notes: str = ""


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = Field(default_factory=list)
    hinglish: bool = False
    weather: str = "clear"  # clear | rainy | hot | cold


class GroupCreateRequest(BaseModel):
    restaurant_id: str
    title: str = "Team Lunch"


class GroupAddItemRequest(BaseModel):
    participant_name: str
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)

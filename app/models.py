from typing import List, Optional, Any
from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field, EmailStr, validator
from bson import ObjectId

# Function to convert ObjectId to string
def convert_object_id(id):
    if isinstance(id, ObjectId):
        return str(id)
    if isinstance(id, str) and ObjectId.is_valid(id):
        return str(ObjectId(id))
    raise ValueError("Invalid ObjectId")

# Simple string type with ObjectId validation
PydanticObjectId = str

class TicketStatus(str, Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    ON_HOLD = "on_hold"
    RESOLVED = "resolved"
    CLOSED = "closed"

class TicketPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class UserRole(str, Enum):
    USER = "user"
    AGENT = "agent"
    ADMIN = "admin"

class Comment(BaseModel):
    id: Optional[str] = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    content: str
    created_by: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    is_internal: bool = False

    class Config:
        populate_by_name = True
        json_encoders = {
            ObjectId: str
        }

class TicketBase(BaseModel):
    title: str
    description: str
    status: TicketStatus = TicketStatus.OPEN
    priority: TicketPriority = TicketPriority.MEDIUM
    category: str
    deadline: Optional[datetime] = None
    project: Optional[str] = None
    team: Optional[str] = None
    tags: Optional[List[str]] = Field(default_factory=list)

    
class TicketCreate(TicketBase):
    pass

class Ticket(TicketBase):
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    created_by: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    assigned_to: Optional[str] = None
    comments: List[Comment] = []

    class Config:
        populate_by_name = True
        json_encoders = {
            ObjectId: str
        }

class TicketUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[TicketStatus] = None
    priority: Optional[TicketPriority] = None
    category: Optional[str] = None
    assigned_to: Optional[str] = None
    
class CommentCreate(BaseModel):
    content: str
    is_internal: bool = False

class UserBase(BaseModel):
    email: EmailStr
    name: str
    
class UserCreate(UserBase):
    password: str
    
    @validator('password')
    def password_strength(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        return v

class User(UserBase):
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    role: UserRole = UserRole.USER
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {
            ObjectId: str
        }

class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    name: Optional[str] = None
    role: Optional[UserRole] = None

class UserInDB(User):
    hashed_password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: str
    email: str
    role: UserRole
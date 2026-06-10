from typing import List, Optional, Dict, Any
from pydantic import BaseModel, EmailStr
from core.schema.schema import (
    Message, WorkflowMetrics, ExecutionPlan, PentestScope, PentestInputProfile
)

class RawScopePayload(BaseModel):
    text: str

class ScopeResponse(BaseModel):
    data: int

class ChatRequest(BaseModel):
    message: Optional[str] = None

class ChatResponse(BaseModel):
    messages: List[Message]

class StatusResponse(BaseModel):
    current_node: str

class LLMSettings(BaseModel):
    provider: str
    api_key: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    top_k: Optional[int] = None
    base_url: Optional[str] = None
    project: Optional[str] = None
    location: Optional[str] = None

class Token(BaseModel):
    access_token: str
    token_type: str

class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    role: str = "READER"

class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    role: Optional[str] = None
    active: Optional[bool] = None
    password: Optional[str] = None

class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    role: str
    active: bool

class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None

class ProjectResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    created_at: str
    user_role: str

class ProjectUserResponse(BaseModel):
    id: str
    username: str
    email: str
    user_role: str

class InvestigationCreate(BaseModel):
    name: str

class InvestigationResponse(BaseModel):
    id: str
    name: str
    status: str
    current_node: str
    created_at: str

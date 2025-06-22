from fastapi import APIRouter, HTTPException, Depends, Query, status
from typing import List, Optional
from datetime import datetime

from app.models import User, UserCreate, UserUpdate, UserInDB, UserRole
from app.database import get_all_users, get_user, get_user_by_email, create_user, update_user, delete_user
from app.routes.auth import get_current_user, get_current_active_user, get_password_hash, verify_admin

router = APIRouter()

@router.get("/", response_model=List[User])
async def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: User = Depends(verify_admin)
):
    """
    Get a list of users (admin only)
    """
    users = await get_all_users(skip=skip, limit=limit)
    return users

@router.get("/me", response_model=User)
async def get_current_user_profile(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get current user profile
    """
    return current_user

@router.get("/{user_id}", response_model=User)
async def get_user_by_id(
    user_id: str,
    current_user: User = Depends(get_current_active_user)
):
    """
    Get user details
    """
    # Regular users can only get their own profile
    if current_user.role == UserRole.USER and str(current_user.id) != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access other user profiles")
    
    user = await get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.put("/{user_id}", response_model=User)
async def update_user_by_id(
    user_id: str,
    user_update: UserUpdate,
    current_user: User = Depends(get_current_active_user)
):
    """
    Update user information
    """
    # Check if user exists
    existing_user = await get_user(user_id)
    if not existing_user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check permissions
    is_self_update = str(current_user.id) == user_id
    
    # Regular users can only update their own profile
    if current_user.role == UserRole.USER and not is_self_update:
        raise HTTPException(status_code=403, detail="Not authorized to update other user profiles")
    
    # Only admins can change roles
    if user_update.role is not None and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only admins can change user roles")
    
    # Prepare update data
    update_data = {k: v for k, v in user_update.dict().items() if v is not None}
    
    # Update user
    updated_user = await update_user(user_id, update_data)
    if not updated_user:
        raise HTTPException(status_code=400, detail="Failed to update user")
    return updated_user

@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_by_id(
    user_id: str,
    current_user: User = Depends(verify_admin)
):
    """
    Deactivate/delete user account (admin only)
    """
    # Check if user exists
    existing_user = await get_user(user_id)
    if not existing_user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Delete user
    result = await delete_user(user_id)
    if not result:
        raise HTTPException(status_code=400, detail="Failed to delete user")
    return None
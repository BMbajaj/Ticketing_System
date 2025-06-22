from fastapi import APIRouter, HTTPException, Depends, Query, status
from fastapi.responses import JSONResponse
from typing import List, Optional, Dict
from datetime import datetime
from bson import ObjectId

from app.models import (
    Ticket, TicketCreate, TicketUpdate,
    Comment, CommentCreate,
    TicketStatus, TicketPriority
)
from app.database import (
    get_all_tickets, get_ticket, create_ticket,
    update_ticket, delete_ticket, add_comment,
    get_ticket_stats
)
from app.routes.auth import get_current_user, get_current_active_user
from app.models import User, UserRole

router = APIRouter()

@router.get("/", response_model=List[Ticket])
async def list_tickets(
    status: Optional[TicketStatus] = None,
    priority: Optional[TicketPriority] = None,
    category: Optional[str] = None,
    assigned_to: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get a list of tickets with optional filtering
    """
    # Build filters based on parameters
    filters = {}
    if status:
        filters["status"] = status
    if priority:
        filters["priority"] = priority
    if category:
        filters["category"] = category
    if assigned_to:
        filters["assigned_to"] = assigned_to
        
    # Regular users can only see their own tickets
    if current_user.role == UserRole.USER:
        filters["created_by"] = str(current_user.id)
    
    tickets = await get_all_tickets(skip=skip, limit=limit, filters=filters)
    return tickets

@router.post("/", response_model=Ticket, status_code=status.HTTP_201_CREATED)
async def create_new_ticket(
    ticket: TicketCreate,
    current_user: User = Depends(get_current_active_user)
):
    """
    Create a new ticket
    """
    ticket_dict = ticket.dict()
    ticket_dict["created_by"] = str(current_user.id)
    ticket_dict["created_at"] = datetime.utcnow()
    ticket_dict["updated_at"] = ticket_dict["created_at"]
    ticket_dict["comments"] = []
    
    result = await create_ticket(ticket_dict)
    if not result:
        raise HTTPException(status_code=400, detail="Failed to create ticket")
    return result

@router.get("/stats")
async def get_tickets_stats(current_user: User = Depends(get_current_active_user)):
    return await get_ticket_stats()

@router.get("/{ticket_id}", response_model=Ticket)
async def get_ticket_by_id(
    ticket_id: str,
    current_user: User = Depends(get_current_active_user)
):
    """
    Get a specific ticket by ID
    """
    ticket = await get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
        
    # Check permissions
    if (current_user.role == UserRole.USER and 
        str(current_user.id) != ticket["created_by"]):
        raise HTTPException(status_code=403, detail="Not authorized to access this ticket")
        
    return ticket

@router.put("/{ticket_id}", response_model=Ticket)
async def update_ticket_by_id(
    ticket_id: str,
    ticket_update: TicketUpdate,
    current_user: User = Depends(get_current_active_user)
):
    """
    Update a ticket
    """
    # Check if ticket exists
    existing_ticket = await get_ticket(ticket_id)
    if not existing_ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Check permissions
    if current_user.role == UserRole.USER:
        # Users can only update their own tickets
        if str(current_user.id) != existing_ticket["created_by"]:
            raise HTTPException(status_code=403, detail="Not authorized to update this ticket")
        
        # Users can only update certain fields
        restricted_fields = ["assigned_to"]
        for field in restricted_fields:
            if getattr(ticket_update, field) is not None:
                raise HTTPException(status_code=403, detail=f"Not authorized to update {field}")
    
    # Prepare update data
    update_data = {k: v for k, v in ticket_update.dict().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()
    
    # Update ticket
    updated_ticket = await update_ticket(ticket_id, update_data)
    if not updated_ticket:
        raise HTTPException(status_code=400, detail="Failed to update ticket")
    return updated_ticket

@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket_by_id(
    ticket_id: str,
    current_user: User = Depends(get_current_active_user)
):
    """
    Delete a ticket
    """
    # Only agents and admins can delete tickets
    if current_user.role == UserRole.USER:
        raise HTTPException(status_code=403, detail="Not authorized to delete tickets")
    
    # Check if ticket exists
    existing_ticket = await get_ticket(ticket_id)
    if not existing_ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Delete ticket
    result = await delete_ticket(ticket_id)
    if not result:
        raise HTTPException(status_code=400, detail="Failed to delete ticket")
    return JSONResponse(status_code=204, content={})

@router.post("/{ticket_id}/comments", response_model=Ticket)
async def add_comment_to_ticket(
    ticket_id: str,
    comment: CommentCreate,
    current_user: User = Depends(get_current_active_user)
):
    """
    Add a comment to a ticket
    """
    # Check if ticket exists
    existing_ticket = await get_ticket(ticket_id)
    if not existing_ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Check permissions for internal notes
    if comment.is_internal and current_user.role == UserRole.USER:
        raise HTTPException(status_code=403, detail="Not authorized to create internal notes")
    
    # Regular users can only comment on their own tickets
    if (current_user.role == UserRole.USER and 
        str(current_user.id) != existing_ticket["created_by"]):
        raise HTTPException(status_code=403, detail="Not authorized to comment on this ticket")
    
    # Create comment
    comment_data = comment.dict()
    comment_data["_id"] = str(ObjectId())
    comment_data["created_by"] = str(current_user.id)
    comment_data["created_at"] = datetime.utcnow()
    
    # Add comment to ticket
    updated_ticket = await add_comment(ticket_id, comment_data)
    if not updated_ticket:
        raise HTTPException(status_code=400, detail="Failed to add comment")
    return updated_ticket


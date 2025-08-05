from fastapi import APIRouter, HTTPException, Depends, Query, status, BackgroundTasks
from fastapi.responses import JSONResponse
from typing import List, Optional, Dict
from datetime import datetime, timedelta
from bson import ObjectId
from dateutil.parser import parse as parse_datetime

from app.models import (
    Ticket, TicketCreate, TicketUpdate,
    Comment, CommentCreate,
    TicketStatus, TicketPriority
)
from app.database import (
    get_all_tickets, get_ticket, create_ticket,
    update_ticket, delete_ticket, add_comment,
    get_ticket_stats, send_ticket_update_email, get_user
)
from app.routes.auth import get_current_user, get_current_active_user
from app.models import User, UserRole
import logging
import traceback

logger = logging.getLogger(__name__)
router = APIRouter()

def fix_ticket_for_response(ticket):
    if "_id" in ticket:
        ticket["id"] = ticket.pop("_id")
    for field in ["created_at", "updated_at", "sla_due_at"]:
        if field in ticket and isinstance(ticket[field], str):
            ticket[field] = parse_datetime(ticket[field])
    if "comments" in ticket:
        for comment in ticket["comments"]:
            if "_id" in comment:
                comment["id"] = comment.pop("_id")
            if "created_at" in comment and isinstance(comment["created_at"], str):
                comment["created_at"] = parse_datetime(comment["created_at"])
    return ticket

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
    filters = {}
    if status:
        filters["status"] = status
    if priority:
        filters["priority"] = priority
    if category:
        filters["category"] = category
    if assigned_to:
        filters["assigned_to"] = assigned_to
    if current_user.role == UserRole.USER:
        filters["created_by"] = str(current_user.id)
    tickets = await get_all_tickets(skip=skip, limit=limit, filters=filters)
    return [fix_ticket_for_response(ticket) for ticket in tickets]

@router.post("/", response_model=Ticket, status_code=status.HTTP_201_CREATED)
async def create_new_ticket(
    ticket: TicketCreate,
    current_user: User = Depends(get_current_active_user)
):
    ticket_dict = ticket.dict()
    ticket_dict["created_by"] = str(current_user.id)
    ticket_dict["created_at"] = datetime.utcnow()
    ticket_dict["updated_at"] = ticket_dict["created_at"]
    ticket_dict["comments"] = []
    sla_hours = ticket_dict.get("sla_hours", 24) or 24
    ticket_dict["sla_due_at"] = ticket_dict["created_at"] + timedelta(hours=sla_hours)
    ticket_dict["sla_status"] = "ok"
    ticket_dict["sla_type"] = f"{sla_hours}h resolution"
    ticket_dict["sla_hours"] = sla_hours
    result = await create_ticket(ticket_dict)
    if not result:
        raise HTTPException(status_code=400, detail="Failed to create ticket")
    return fix_ticket_for_response(result)

@router.get("/stats")
async def get_tickets_stats(current_user: User = Depends(get_current_active_user)):
    return await get_ticket_stats()

@router.get("/{ticket_id}", response_model=Ticket)
async def get_ticket_by_id(
    ticket_id: str,
    current_user: User = Depends(get_current_active_user)
):
    ticket = await get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if (current_user.role == UserRole.USER and 
        str(current_user.id) != ticket["created_by"]):
        raise HTTPException(status_code=403, detail="Not authorized to access this ticket")
    return fix_ticket_for_response(ticket)

@router.put("/{ticket_id}", response_model=Ticket)
async def update_ticket_by_id(
    ticket_id: str,
    ticket_update: TicketUpdate,
    current_user: User = Depends(get_current_active_user)
):
    existing_ticket = await get_ticket(ticket_id)
    if not existing_ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if current_user.role == UserRole.USER:
        if str(current_user.id) != existing_ticket["created_by"]:
            raise HTTPException(status_code=403, detail="Not authorized to update this ticket")
        restricted_fields = ["assigned_to"]
        for field in restricted_fields:
            if getattr(ticket_update, field) is not None:
                raise HTTPException(status_code=403, detail=f"Not authorized to update {field}")
    update_data = {k: v for k, v in ticket_update.dict().items() if v is not None}
    if "sla_hours" in update_data:
        sla_hours = update_data["sla_hours"]
        update_data["sla_due_at"] = existing_ticket["created_at"] + timedelta(hours=sla_hours)
        update_data["sla_type"] = f"{sla_hours}h resolution"
    update_data["updated_at"] = datetime.utcnow()
    updated_ticket = await update_ticket(ticket_id, update_data)
    if not updated_ticket:
        raise HTTPException(status_code=400, detail="Failed to update ticket")
    creator = await get_user(existing_ticket["created_by"])
    if creator:
        send_ticket_update_email(
            creator["email"],
            "Your Ticket Was Updated",
            f"Hello {creator['name']}, your ticket '{existing_ticket['title']}' was updated."
        )
    return fix_ticket_for_response(updated_ticket)

@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket_by_id(
    ticket_id: str,
    current_user: User = Depends(get_current_active_user)
):
    if current_user.role == UserRole.USER:
        raise HTTPException(status_code=403, detail="Not authorized to delete tickets")
    existing_ticket = await get_ticket(ticket_id)
    if not existing_ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    result = await delete_ticket(ticket_id)
    if not result:
        raise HTTPException(status_code=400, detail="Failed to delete ticket")
    creator = await get_user(existing_ticket["created_by"])
    if creator:
        send_ticket_update_email(
            creator["email"],
            "Your Ticket Was Deleted",
            f"Hello {creator['name']}, your ticket '{existing_ticket['title']}' was deleted."
        )
    return JSONResponse(status_code=204, content={})

@router.post("/sla-check", tags=["SLA"])
async def check_sla_and_send_alerts():
    return await _check_sla_and_send_alerts()

# Internal function for both FastAPI and direct Lambda use
async def _check_sla_and_send_alerts():
    logger.info("SLA checker started")
    tickets = await get_all_tickets(filters={"status": {"$nin": ["resolved", "closed"]}})
    now = datetime.utcnow()
    logger.info(f"Found {len(tickets)} open tickets")
    for ticket in tickets:
        sla_due_at = ticket.get("sla_due_at")
        sla_hours = ticket.get("sla_hours", 24)
        logger.info(f"Checking ticket {ticket.get('_id')} - sla_due_at: {sla_due_at}, sla_hours: {sla_hours}")
        if not sla_due_at:
            logger.warning(f"Ticket {ticket.get('_id')} has no sla_due_at, skipping")
            continue
        time_left = (sla_due_at - now).total_seconds() / 3600
        creator = await get_user(ticket["created_by"])
        logger.info(f"Ticket {ticket.get('_id')} time_left: {time_left}, current sla_status: {ticket.get('sla_status')}")
        # Breached
        if time_left <= 0 and ticket.get("sla_status") != "breached":
            logger.info(f"Ticket {ticket.get('_id')} breached SLA, updating status and sending alert")
            await update_ticket(ticket["_id"], {"sla_status": "breached"})
            if creator:
                send_ticket_update_email(
                    creator["email"],
                    "Ticket SLA Breached",
                    f"Your ticket '{ticket['title']}' has breached its SLA deadline."
                )
        # Warning (1/4th of SLA left)
        elif 0 < time_left <= (sla_hours / 4) and ticket.get("sla_status") == "ok":
            logger.info(f"Ticket {ticket.get('_id')} in SLA warning window, updating status and sending warning")
            await update_ticket(ticket["_id"], {"sla_status": "warning"})
            if creator:
                send_ticket_update_email(
                    creator["email"],
                    "Ticket SLA Warning",
                    f"Your ticket '{ticket['title']}' is close to breaching its SLA deadline."
                )
    logger.info("SLA checker finished")
    return {"detail": "SLA check complete"}
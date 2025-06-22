from datetime import datetime
from typing import Dict, List, Any, Optional
import re
from bson import ObjectId

def is_valid_object_id(id_str: str) -> bool:
    """
    Validate if a string is a valid MongoDB ObjectId
    """
    return ObjectId.is_valid(id_str)

def format_datetime(dt: datetime, format: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    Format a datetime object to string
    """
    return dt.strftime(format)

def is_valid_email(email: str) -> bool:
    """
    Validate email format
    """
    pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
    return bool(re.match(pattern, email))

def filter_dict_none_values(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Remove None values from dictionary
    """
    return {k: v for k, v in data.items() if v is not None}

def paginate_results(items: List[Dict], page: int = 1, page_size: int = 10) -> Dict:
    """
    Paginate list of items
    """
    start = (page - 1) * page_size
    end = start + page_size
    
    total_items = len(items)
    total_pages = (total_items + page_size - 1) // page_size
    
    paginated_items = items[start:end]
    
    return {
        "items": paginated_items,
        "total": total_items,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages
    }

def calculate_sla_status(ticket: Dict, sla_rules: Dict) -> Dict:
    """
    Calculate SLA status for a ticket
    """
    priority = ticket.get("priority")
    created_at = ticket.get("created_at")
    status = ticket.get("status")
    
    if not all([priority, created_at, status]):
        return {"status": "unknown", "breach": False}
    
    # Skip closed tickets
    if status in ["resolved", "closed"]:
        return {"status": "completed", "breach": False}
    
    # Get SLA target time for priority
    target_hours = sla_rules.get(priority, 24)  # Default to 24 hours
    
    # Calculate elapsed time in hours
    current_time = datetime.utcnow()
    elapsed_hours = (current_time - created_at).total_seconds() / 3600
    
    # Calculate remaining time
    remaining_hours = target_hours - elapsed_hours
    
    if remaining_hours <= 0:
        return {"status": "breached", "breach": True, "hours_breached": -remaining_hours}
    elif remaining_hours <= 2:
        return {"status": "warning", "breach": False, "hours_remaining": remaining_hours}
    else:
        return {"status": "ok", "breach": False, "hours_remaining": remaining_hours}
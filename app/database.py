import os
import motor.motor_asyncio
from pymongo import ReturnDocument
from bson import ObjectId
import logging
from typing import Dict, List, Any
from datetime import datetime

logger = logging.getLogger(__name__)

# Get MongoDB connection string from environment variable
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DATABASE_NAME = os.getenv("DATABASE_NAME", "ticketing-local")

client = None
db = None

def fix_mongo_id(document):
    """Convert _id in a MongoDB document to string."""
    if document and "_id" in document and isinstance(document["_id"], ObjectId):
        document["_id"] = str(document["_id"])
    return document


def fix_mongo_ids(documents):
    """Convert _id in a list of MongoDB documents to string."""
    return [fix_mongo_id(doc) for doc in documents]


async def initialize_db():
    global client, db
    try:
        client = motor.motor_asyncio.AsyncIOMotorClient(MONGODB_URI)
        db = client[DATABASE_NAME]
        await db.tickets.create_index("created_by")
        await db.tickets.create_index("assigned_to")
        await db.tickets.create_index("status")
        await db.users.create_index("email", unique=True)
        logger.info(f"Connected to MongoDB at {MONGODB_URI}")
        logger.info(f"Using database: {DATABASE_NAME}")
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB: {e}")
        raise

async def close_db_connection():
    """Close the database connection"""
    global client
    if client:
        client.close()
        logger.info("Closed MongoDB connection")

# Ticket database operations

async def get_all_tickets(skip: int = 0, limit: int = 100, filters: Dict = None) -> List[Dict]:
    if filters is None:
        filters = {}
    tickets = await db.tickets.find(filters).skip(skip).limit(limit).to_list(length=limit)
    return fix_mongo_ids(tickets)

async def get_ticket(ticket_id: str) -> Dict:
    try:
        ticket = await db.tickets.find_one({"_id": ObjectId(ticket_id)})
        return fix_mongo_id(ticket)
    except Exception as e:
        logger.error(f"Error finding ticket by ID: {e}")
        return None

async def create_ticket(ticket_data):
    # Parse deadline if provided as string
    if "deadline" in ticket_data and ticket_data["deadline"]:
        try:
            ticket_data["deadline"] = datetime.fromisoformat(ticket_data["deadline"])
        except Exception:
            ticket_data["deadline"] = None
    else:
        ticket_data["deadline"] = None

    ticket_data.setdefault("project", None)
    ticket_data.setdefault("team", None)
    ticket_data.setdefault("tags", [])
    ticket_data["created_at"] = datetime.utcnow()
    result = await db.tickets.insert_one(ticket_data)
    ticket_data["_id"] = result.inserted_id
    return ticket_data

async def update_ticket(ticket_id: str, ticket_data: Dict) -> Dict:
    try:
        ticket_data["updated_at"] = ticket_data.get("updated_at", datetime.utcnow())
        ticket = await db.tickets.find_one_and_update(
            {"_id": ObjectId(ticket_id)},
            {"$set": ticket_data},
            return_document=ReturnDocument.AFTER
        )
        return fix_mongo_id(ticket)
    except Exception as e:
        logger.error(f"Error updating ticket: {e}")
        return None

async def delete_ticket(ticket_id: str) -> bool:
    """Delete a ticket"""
    try:
        result = await db.tickets.delete_one({"_id": ObjectId(ticket_id)})
        return result.deleted_count > 0
    except Exception as e:
        logger.error(f"Error deleting ticket: {e}")
        return False

async def add_comment(ticket_id: str, comment_data: Dict) -> Dict:
    try:
        ticket = await db.tickets.find_one_and_update(
            {"_id": ObjectId(ticket_id)},
            {"$push": {"comments": comment_data}, 
            "$set": {"updated_at": comment_data.get("created_at", datetime.utcnow())}},
            return_document=ReturnDocument.AFTER
        )
        return fix_mongo_id(ticket)
    except Exception as e:
        logger.error(f"Error adding comment: {e}")
        return None

async def get_all_users(skip: int = 0, limit: int = 100) -> List[Dict]:
    try:
        users = await db.users.find().skip(skip).limit(limit).to_list(length=limit)
        return fix_mongo_ids(users)
    except Exception as e:
        logger.error(f"Error getting users: {e}")
        return []

async def get_user(user_id: str) -> Dict:
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        return fix_mongo_id(user)
    except Exception as e:
        logger.error(f"Error finding user by ID: {e}")
        return None

async def get_user_by_email(email: str) -> Dict:
    try:
        user = await db.users.find_one({"email": email})
        return fix_mongo_id(user)
    except Exception as e:
        logger.error(f"Error finding user by email: {e}")
        return None

async def create_user(user_data: Dict) -> Dict:
    try:
        result = await db.users.insert_one(user_data)
        user = await db.users.find_one({"_id": result.inserted_id})
        return fix_mongo_id(user)
    except Exception as e:
        logger.error(f"Error creating user: {e}")
        logger.error(f"Full error: {str(e)}")
        return None

async def update_user(user_id: str, user_data: Dict) -> Dict:
    try:
        user = await db.users.find_one_and_update(
            {"_id": ObjectId(user_id)},
            {"$set": user_data},
            return_document=ReturnDocument.AFTER
        )
        return fix_mongo_id(user)
    except Exception as e:
        logger.error(f"Error updating user: {e}")
        return None

async def delete_user(user_id: str) -> bool:
    """Delete a user"""
    try:
        result = await db.users.delete_one({"_id": ObjectId(user_id)})
        return result.deleted_count > 0
    except Exception as e:
        logger.error(f"Error deleting user: {e}")
        return False

async def get_ticket_stats():
    global db
    pipeline = [
        {
            "$addFields": {
                "created_by_obj": {
                    "$cond": [
                        { "$eq": [ { "$type": "$created_by" }, "objectId" ] },
                        "$created_by",
                        { "$toObjectId": "$created_by" }
                    ]
                }
            }
        },
        {
            "$lookup": {
                "from": "users",
                "localField": "created_by_obj",
                "foreignField": "_id",
                "as": "creator"
            }
        },
        {"$unwind": "$creator"},
        {
            "$group": {
                "_id": {
                    "status": "$status",
                    "creator_id": "$created_by",
                    "creator_name": "$creator.name"
                },
                "count": {"$sum": 1}
            }
        }
    ]
    results = await db.tickets.aggregate(pipeline).to_list(None)
    stats = [
        {
            "status": item["_id"]["status"],
            "creator_id": str(item["_id"]["creator_id"]),
            "creator_name": item["_id"]["creator_name"],
            "count": item["count"]
        }
        for item in results
    ]
    return {"by_status_and_creator": stats}
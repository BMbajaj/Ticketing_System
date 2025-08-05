import asyncio
from app.database import initialize_db
from app.routes.tickets import _check_sla_and_send_alerts

def lambda_handler(event, context):
    loop = asyncio.get_event_loop()
    # Ensure DB is initialized
    loop.run_until_complete(initialize_db())
    # Now run the SLA check
    result = loop.run_until_complete(_check_sla_and_send_alerts())
    return result
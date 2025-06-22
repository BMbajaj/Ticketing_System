import logging 
import json

logger= logging.getLogger()
logger.setLevel(logging.INFO)

def lamda_handler(event, context):
    """
    Lambda function handler to process incoming events.
    """

    message = event.get('message', 'No message provided')
    logger.info(message)
    
    return {
        'statusCode': 200,
        'body': json.dumps('Message logged successfully') 
    }



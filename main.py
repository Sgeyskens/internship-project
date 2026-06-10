"""
Astatine Main Entry Point

This script serves as the primary entry point for launching the Astatine platform.
It loads environment variables, displays the application banner, and starts
the FastAPI web server using uvicorn.
"""

import logging
import os
import uvicorn
from dotenv import load_dotenv

import core.utils.utils as utils
from core.api.api import app

# Load environment variables from .env file
load_dotenv(override=False)

# Configure global logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)



def main():
    """
    Initializes the platform and starts the API server.
    """
    print(utils.banner())

    logger.info(f"Astatine v{os.getenv('VERSION')} starting...")
    logger.info("Starting API server...")
    
    # Run the FastAPI server using uvicorn
    # Configuration is pulled from environment variables (FAST_API_ALLOWED_HOST, FAST_API_PORT)
    uvicorn.run(app, host=os.getenv("FAST_API_ALLOWED_HOST", "0.0.0.0"), port=int(os.getenv("FAST_API_PORT", 8000)))

if __name__ == "__main__":
    main()

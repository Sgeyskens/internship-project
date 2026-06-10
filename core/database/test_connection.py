import logging
from sqlalchemy import text
from core.database.db import get_db, Base, engine

# Configure a logger for this test script
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_database_connection():
    """
    Tests the database connection, creates a test table, writes to it, and reads from it.
    """
    logger.info("--- Starting Database Connection Test ---")
    
    # 1. Get a database session
    db_session_generator = get_db()
    db = next(db_session_generator, None)

    if db is None:
        logger.error("Failed to get a database session. Aborting test.")
        return

    try:
        # 2. Test basic connectivity by executing a simple query
        logger.info("Step 1: Testing basic connectivity...")
        result = db.execute(text("SELECT 1"))
        if result.scalar_one() == 1:
            logger.info(" -> Connection successful. Database responded.")
        else:
            logger.error(" -> Basic connectivity test failed.")
            return

        # 3. Create a simple test table
        logger.info("Step 2: Creating a test table ('test_users')...")
        # Define a simple table structure for testing purposes
        from sqlalchemy import Table, Column, Integer, String
        test_table = Table(
            'test_users', Base.metadata,
            Column('id', Integer, primary_key=True),
            Column('name', String(50))
        )
        # Drop the table first to ensure a clean state, then create it
        Base.metadata.drop_all(bind=engine, tables=[test_table])
        Base.metadata.create_all(bind=engine, tables=[test_table])
        logger.info(" -> 'test_users' table created successfully.")

        # 4. Write data to the table
        logger.info("Step 3: Inserting data into 'test_users'...")
        db.execute(text("INSERT INTO test_users (id, name) VALUES (1, 'Alice')"))
        db.commit()
        logger.info(" -> Data inserted and committed.")

        # 5. Read the data back
        logger.info("Step 4: Reading data from 'test_users'...")
        select_result = db.execute(text("SELECT name FROM test_users WHERE id = 1")).scalar_one_or_none()
        
        if select_result == 'Alice':
            logger.info(f" -> Successfully read back the correct data: '{select_result}'")
            logger.info("\n✅ All database tests passed successfully!")
        else:
            logger.error(f" -> Data mismatch! Expected 'Alice' but got '{select_result}'.")

    except Exception as e:
        logger.error(f"An error occurred during the database test: {e}", exc_info=True)
        db.rollback() # Rollback any changes on error
    finally:
        # 6. Close the session
        logger.info("--- Test Finished. Closing session. ---")
        db.close()

if __name__ == "__main__":
    test_database_connection()
